"""Audit: OGNI capacita' e' uno strumento richiamabile dal modello, con schema valido, regola di
permesso e conferma, e viene pilotata dal vero loop tool-calling con un modello finto.
Nel test del loop i corpi degli strumenti sono sostituiti da registratori (niente effetti veri);
il comportamento di ogni corpo e' provato nei test dedicati di ciascun modulo."""
import dataclasses
import json
from pathlib import Path

import pytest

from app.agent import controls as c
from app.agent.actionlog import ActionLog
from app.agent.loop import run_agent_loop
from app.agent.permissions import Decision, Mode, decide
from app.agent.safety import SecretFilter
from app.agent.tools import ALL_TOOLS, TOOLS_BY_NAME, ToolContext
from app.connectors import CONNECTORS
from app.providers.base import ProviderResponse, ToolCall
from app.providers.registry import ProviderRegistry

CONFIG = Path(__file__).resolve().parents[2] / "config" / "providers.yaml"

# argomenti validi per ogni strumento (stesso insieme di ALL_TOOLS: lo verifica un test)
ARGS = {
    "read_file": {"path": "a.txt"}, "write_file": {"path": "a.txt", "content": "x"},
    "list_dir": {"path": "."}, "shell": {"command": "ls"},
    "web_search": {"query": "meteo"}, "fetch_url": {"url": "https://example.com"},
    "python_exec": {"code": "print(1)"}, "google_read": {"kind": "google_calendar.list_events"},
    "connector_read": {"service": "github", "action": "repo", "args": {}},
    "connector_write": {"service": "google", "action": "gmail_draft",
                        "args": {"to": "a@b.it", "subject": "s", "body": "b"}},
    "admin_shell": {"command": "apt list --installed"}, "admin_write": {"path": "/tmp/x.txt", "content": "x"},
    "admin_rollback": {"backup_id": "20260101-000000-1"},
    "sandbox_shell": {"command": "uname -a"}, "sandbox_gui": {"action": "click", "x": 5, "y": 5},
    "sandbox_screenshot": {}, "describe_image": {"path": "foto.png"}, "screen_look": {},
    "schedule_job": {"kind": "once", "schedule": "2026-12-01T09:00", "task": "promemoria"},
    "proactive_feedback": {"category": "meteo", "action": "less"}, "save_skill": {"name": "s", "procedure": "1"},
    "propose_tool": {"name": "t", "code": "pass", "tests": "pass"},
    "connect_service": {"action": "start", "service": "github"},
    "clipboard_read": {}, "clipboard_write": {"text": "ciao"}, "notify": {"body": "ciao"},
    "system_info": {}, "time_now": {}, "unit_convert": {"value": 1, "from": "km", "to": "mi"},
    "read_document": {"path": "a.pdf"}, "ocr_image": {"path": "s.png"},
    "image_generate": {"prompt": "un gatto"}, "speech_to_text": {"path": "v.wav"},
    "text_to_speech": {"text": "ciao"}, "rss_read": {"url": "https://example.com/feed"},
    "weather": {"place": "Modena"}, "geocode": {"query": "Modena"},
    "route": {"from": "Modena", "to": "Bologna"}, "memory_save": {"text": "nota"},
    "memory_search": {"query": "nota"},
}


class OneShot:
    """Modello finto: prima una tool-call, poi una risposta finale."""

    def __init__(self, name, args):
        self.step, self.name, self.args = 0, name, args

    def chat_with_fallback(self, active, messages, tools=None, stream=False, on_fallback=None):
        self.step += 1
        if self.step == 1:
            assert any(t["name"] == self.name for t in tools), "lo strumento non e' offerto al modello"
            return ProviderResponse(text="", tool_calls=[ToolCall(name=self.name, arguments=self.args)])
        return ProviderResponse(text="fatto")


@pytest.fixture(autouse=True)
def clean(monkeypatch, tmp_path):
    monkeypatch.setenv("ATLAS_ADMIN_DIR", str(tmp_path / "adm"))
    c.CONTROLS.__init__()
    yield
    c.CONTROLS.__init__()


def test_args_table_covers_every_registered_tool():
    assert set(ARGS) == {t.name for t in ALL_TOOLS}
    assert len({t.name for t in ALL_TOOLS}) == len(ALL_TOOLS)          # nomi unici


@pytest.mark.parametrize("tool", ALL_TOOLS, ids=lambda t: t.name)
def test_every_tool_has_valid_schema(tool):
    assert tool.description.strip() and len(tool.description) > 20
    p = tool.parameters
    assert p["type"] == "object" and isinstance(p["properties"], dict)
    assert set(p.get("required", [])) <= set(p["properties"])
    for pname, spec in p["properties"].items():
        assert spec.get("type") in ("string", "integer", "number", "boolean", "object", "array"), (tool.name, pname)
    json.dumps(tool.spec())                                              # serializzabile
    for r in ARGS[tool.name]:
        assert r in p["properties"] or tool.name in ("connector_read", "connector_write", "google_read"), (tool.name, r)


def test_every_connector_action_is_reachable_from_a_tool_description():
    rd, wr = TOOLS_BY_NAME["connector_read"].description, TOOLS_BY_NAME["connector_write"].description
    for conn in CONNECTORS.values():
        for a in conn.actions.values():
            assert f"{conn.name}.{a.name}" in (wr if a.write else rd) or a.name in (wr if a.write else rd), \
                f"{conn.name}.{a.name} non e' descritta al modello"


@pytest.mark.parametrize("tool", ALL_TOOLS, ids=lambda t: t.name)
def test_permission_rule_exists_for_every_tool_and_mode(tool, tmp_path):
    for mode in Mode:
        d, why = decide(mode, tool.name, ARGS[tool.name], tmp_path)
        assert isinstance(d, Decision) and why


def test_default_gated_tools_are_denied_and_writes_confirmed(tmp_path):
    for name in ("admin_shell", "admin_write", "admin_rollback", "sandbox_shell", "sandbox_gui",
                 "sandbox_screenshot", "screen_look"):
        for mode in Mode:
            assert decide(mode, name, ARGS[name], tmp_path)[0] is Decision.DENY, name
    from app.agent import autonomy
    autonomy.configure(tmp_path)
    autonomy.save(autonomy.AutonomyConfig(mode="assist"))
    for mode in Mode:
        assert decide(mode, "connector_write", ARGS["connector_write"], tmp_path)[0] is Decision.ASK
    for name in ("write_file", "shell", "image_generate", "text_to_speech", "clipboard_write", "memory_save"):
        assert decide(Mode.ASK, name, ARGS[name], tmp_path)[0] is Decision.ASK, name


def _drive(monkeypatch, tmp_path, name, mode, approve=True):
    called = []

    def recorder(args, ctx):
        called.append(dict(args))
        return f"simulato {name}"
    original = TOOLS_BY_NAME[name]
    monkeypatch.setitem(TOOLS_BY_NAME, name, dataclasses.replace(original, run=recorder))
    asked = []
    ctx = ToolContext(workspace=tmp_path, secrets=SecretFilter([]))
    log = ActionLog(tmp_path / "logs" / "a.log", SecretFilter([]))
    res = run_agent_loop(OneShot(name, ARGS[name]), "x", [{"role": "user", "content": "fai"}], ctx, mode, log,
                         ask_fn=lambda q: asked.append(q) or approve)
    return called, asked, res


@pytest.mark.parametrize("tool", ALL_TOOLS, ids=lambda t: t.name)
def test_each_tool_runs_through_the_real_loop_with_a_fake_model(tool, monkeypatch, tmp_path):
    # i toggle locali (solo Fred li accende davvero) sono accesi qui per provare l'instradamento
    c.CONTROLS.admin = c.CONTROLS.sandbox = c.CONTROLS.screen = True
    called, asked, res = _drive(monkeypatch, tmp_path, tool.name, Mode.ASK)
    assert called == [ARGS[tool.name]], f"{tool.name}: il loop non l'ha eseguito ({res.notes})"
    assert res.text == "fatto" and any("eseguito" in n for n in res.notes)
    d, _ = decide(Mode.ASK, tool.name, ARGS[tool.name], tmp_path)
    assert bool(asked) == (d is Decision.ASK)


@pytest.mark.parametrize("tool", ALL_TOOLS, ids=lambda t: t.name)
def test_refusal_stops_every_tool_that_asks(tool, monkeypatch, tmp_path):
    c.CONTROLS.admin = c.CONTROLS.sandbox = c.CONTROLS.screen = True
    d, _ = decide(Mode.ASK, tool.name, ARGS[tool.name], tmp_path)
    if d is not Decision.ASK:
        pytest.skip("non chiede conferma in modo ask")
    called, asked, res = _drive(monkeypatch, tmp_path, tool.name, Mode.ASK, approve=False)
    assert called == [] and asked and any("non approvato" in n for n in res.notes)


@pytest.mark.parametrize("tool", ALL_TOOLS, ids=lambda t: t.name)
def test_gated_tools_never_reach_the_body_when_toggles_are_off(tool, monkeypatch, tmp_path):
    if tool.name not in ("admin_shell", "admin_write", "admin_rollback", "sandbox_shell", "sandbox_gui",
                         "sandbox_screenshot", "screen_look"):
        pytest.skip("non protetto da interruttore")
    called, asked, res = _drive(monkeypatch, tmp_path, tool.name, Mode.YOLO)
    assert called == [] and any("negato" in n for n in res.notes)


# --- tool-calling nativo: formato di ogni provider + ripiego per modelli senza ------------------

def _registry():
    env = {"GEMINI_API_KEY": "k-gemini-123456", "ANTHROPIC_API_KEY": "k-anthropic-12345",
           "OPENAI_API_KEY": "k-openai-123456", "GROQ_API_KEY": "k-groq-1234567"}
    return ProviderRegistry.from_file(CONFIG, env=env)


def test_every_tool_is_offered_in_each_providers_native_function_calling_format():
    reg = _registry()
    specs = [t.spec() for t in ALL_TOOLS]
    msgs = [{"role": "user", "content": "ciao"}]
    seen = {}
    for name in ("gemini", "groq", "anthropic", "ollama_local"):
        try:
            prov = reg.get(name)
        except Exception:  # noqa: BLE001
            continue
        payload = prov._payload(msgs, specs, False)
        tools = payload["tools"]
        assert len(tools) == len(ALL_TOOLS), name
        if name == "anthropic":
            assert all({"name", "description", "input_schema"} <= set(t) for t in tools)
            assert {t["name"] for t in tools} == {s["name"] for s in specs}
        else:
            assert all(t["type"] == "function" and t["function"]["parameters"]["type"] == "object" for t in tools)
            assert {t["function"]["name"] for t in tools} == {s["name"] for s in specs}
        seen[name] = type(prov).__name__
    assert {"AnthropicProvider", "OpenAICompatProvider"} <= set(seen.values()) and "ollama_local" in seen


def test_each_provider_format_parses_tool_calls_back():
    from app.providers.ollama import OllamaProvider
    from app.providers.openai_compat import OpenAICompatProvider
    oa = OpenAICompatProvider._tool_calls_from_message(
        {"tool_calls": [{"id": "1", "type": "function", "function": {"name": "weather", "arguments": '{"place": "Modena"}'}}]})
    assert oa[0].name == "weather" and oa[0].arguments == {"place": "Modena"}
    ol = OllamaProvider._tool_calls({"tool_calls": [{"function": {"name": "time_now", "arguments": {"add_days": 2}}}]})
    assert ol[0].name == "time_now" and ol[0].arguments == {"add_days": 2}


@pytest.mark.parametrize("name", ["weather", "connect_service", "sandbox_gui", "memory_save", "route"])
def test_fallback_for_models_without_native_tool_calling(name, monkeypatch, tmp_path):
    """Un modello che scrive la chiamata come JSON nel testo la ottiene lo stesso."""
    c.CONTROLS.sandbox = True
    called = []
    monkeypatch.setitem(TOOLS_BY_NAME, name, dataclasses.replace(
        TOOLS_BY_NAME[name], run=lambda a, ctx: called.append(a) or "ok"))

    class TextOnly:
        n = 0

        def chat_with_fallback(self, *a, **k):
            self.n += 1
            if self.n == 1:
                return ProviderResponse(text="```json\n" + json.dumps({"name": name, "arguments": ARGS[name]}) + "\n```")
            return ProviderResponse(text="fatto")
    ctx = ToolContext(workspace=tmp_path, secrets=SecretFilter([]))
    res = run_agent_loop(TextOnly(), "x", [{"role": "user", "content": "fai"}], ctx, Mode.YOLO,
                         ActionLog(tmp_path / "l.log", SecretFilter([])), ask_fn=lambda q: True)
    assert called == [ARGS[name]] and any("fallback JSON" in n for n in res.notes)

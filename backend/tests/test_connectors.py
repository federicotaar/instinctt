"""Connettori esterni: interfaccia comune, risposte simulate, conferma scritture."""
import json
from pathlib import Path

import pytest

from app.agent import tools as agent_tools
from app.agent.permissions import Decision, Mode, decide
from app.connectors import CONNECTORS, ConnectorError, get_connector, status_lines


class FakeHttp:
    def __init__(self, responses):
        self.responses = responses
        self.calls = []

    def __call__(self, method, url, headers, body):
        self.calls.append((method, url, dict(headers), body))
        for key, val in self.responses.items():
            if key in url:
                return val
        return 404, {}


ENV = {"ATLAS_GITHUB_TOKEN": "ghp_secret", "ATLAS_HOMEASSISTANT_TOKEN": "ha_secret",
       "ATLAS_HOMEASSISTANT_URL": "http://ha.local:8123/", "ATLAS_SLACK_TOKEN": "xoxb-s",
       "ATLAS_NOTION_TOKEN": "ntn_s", "ATLAS_LINEAR_TOKEN": "lin_s", "ATLAS_GOOGLE_TOKEN": "ya29.s",
       "ATLAS_DISCORD_TOKEN": "d_s", "ATLAS_SPOTIFY_TOKEN": "sp_s", "ATLAS_DROPBOX_TOKEN": "db_s",
       "ATLAS_GRANTED_FOLDERS": "/tmp", "ATLAS_BROWSER": "1"}


def test_registry_and_status():
    assert set(CONNECTORS) == {"github", "google", "homeassistant", "slack", "notion", "linear",
                              "discord", "spotify", "dropbox", "folders", "browser"}
    lines = status_lines({})
    assert all("non collegato" in line for line in lines)
    assert all("collegato" in line and "non" not in line.split(":")[1]
               for line in status_lines(ENV))


def test_missing_token_is_clear_error():
    with pytest.raises(ConnectorError, match="ATLAS_GITHUB_TOKEN"):
        get_connector("github").call("list_issues", {"repo": "a/b"}, env={}, http=FakeHttp({}))


def test_github_list_issues_skips_prs_and_uses_bearer():
    http = FakeHttp({"/issues?": (200, [
        {"number": 1, "title": "bug", "user": {"login": "f"}, "html_url": "u1"},
        {"number": 2, "title": "pr", "pull_request": {}, "html_url": "u2"}])})
    out = get_connector("github").call("list_issues", {"repo": "fed/inst"}, env=ENV, http=http)
    assert [i["numero"] for i in out] == [1]
    method, url, headers, _ = http.calls[0]
    assert method == "GET" and url.startswith("https://api.github.com/repos/fed/inst/issues")
    assert headers["Authorization"] == "Bearer ghp_secret"


def test_github_create_issue():
    http = FakeHttp({"/issues": (200, {"number": 7, "html_url": "https://gh/7"})})
    gh = get_connector("github")
    with pytest.raises(ConnectorError, match="connector_write"):
        gh.call("create_issue", {"repo": "fed/inst", "title": "bug"}, env=ENV, http=http)
    out = gh.call("create_issue", {"repo": "fed/inst", "title": "bug", "body": "passi"},
                  env=ENV, http=http, allow_write=True)
    assert out == {"numero": 7, "url": "https://gh/7"}
    m, url, _, body = http.calls[0]
    assert m == "POST" and url.endswith("/repos/fed/inst/issues")
    assert body == {"title": "bug", "body": "passi"}


def test_arguments_are_validated_against_path_injection():
    with pytest.raises(ConnectorError):
        get_connector("github").call("list_issues", {"repo": "a/b/../../x"}, env=ENV,
                                     http=FakeHttp({}))
    with pytest.raises(ConnectorError):
        get_connector("homeassistant").call("get_state", {"entity_id": "light/../x"},
                                            env=ENV, http=FakeHttp({}))


def test_read_write_separation():
    ha = get_connector("homeassistant")
    with pytest.raises(ConnectorError, match="scrittura"):
        ha.call("call_service", {"domain": "light", "service": "turn_on",
                                 "entity_id": "light.x"}, env=ENV, http=FakeHttp({}))
    with pytest.raises(ConnectorError, match="lettura"):
        ha.call("get_state", {"entity_id": "light.x"}, env=ENV, http=FakeHttp({}),
                allow_write=True)


def test_homeassistant_states_and_service():
    http = FakeHttp({"/api/states/light.salotto": (200, {"entity_id": "light.salotto",
                                                         "state": "on", "attributes": {"b": 1}}),
                     "/api/states": (200, [{"entity_id": "light.salotto", "state": "on",
                                            "attributes": {"friendly_name": "Salotto"}},
                                           {"entity_id": "sensor.t", "state": "20",
                                            "attributes": {}}]),
                     "/api/services/light/turn_on": (200, [])})
    ha = get_connector("homeassistant")
    rows = ha.call("list_states", {"domain": "light"}, env=ENV, http=http)
    assert [r["entity_id"] for r in rows] == ["light.salotto"]
    assert http.calls[0][1] == "http://ha.local:8123/api/states"   # slash finale tolto
    st = ha.call("get_state", {"entity_id": "light.salotto"}, env=ENV, http=http)
    assert st["stato"] == "on"
    res = ha.call("call_service", {"domain": "light", "service": "turn_on",
                                   "entity_id": "light.salotto", "data": {"brightness": 50}},
                  env=ENV, http=http, allow_write=True)
    assert res["eseguito"] == "light.turn_on"
    assert http.calls[-1][3] == {"brightness": 50, "entity_id": "light.salotto"}


def test_slack_errors_surface():
    http = FakeHttp({"conversations.list": (200, {"ok": False, "error": "invalid_auth"})})
    with pytest.raises(ConnectorError, match="invalid_auth"):
        get_connector("slack").call("list_channels", {}, env=ENV, http=http)


def test_http_errors_hint_token():
    http = FakeHttp({"api.github.com": (401, {"message": "Bad credentials"})})
    with pytest.raises(ConnectorError, match="token"):
        get_connector("github").call("list_pulls", {"repo": "a/b"}, env=ENV, http=http)


def test_notion_and_linear():
    n = FakeHttp({"/v1/search": (200, {"results": [{"id": "i", "object": "page", "url": "u",
        "properties": {"Name": {"type": "title", "title": [{"plain_text": "Piano"}]}}}]})})
    out = get_connector("notion").call("search", {"query": "p"}, env=ENV, http=n)
    assert out[0]["titolo"] == "Piano"
    assert n.calls[0][2]["Notion-Version"]
    lin = FakeHttp({"graphql": (200, {"data": {"issues": {"nodes": [
        {"identifier": "ABC-1", "title": "t", "state": {"name": "Todo"}}]}}})})
    out = get_connector("linear").call("list_issues", {}, env=ENV, http=lin)
    assert out[0]["id"] == "ABC-1"
    assert lin.calls[0][2]["Authorization"] == "lin_s"   # senza Bearer


def test_agent_tools_and_confirmation(monkeypatch, tmp_path: Path):
    from app.agent.safety import SecretFilter
    http = FakeHttp({"api.github.com": (200, [])})
    monkeypatch.setattr(agent_tools, "_CONNECTOR_HTTP", http)
    monkeypatch.setattr(agent_tools, "_CONNECTOR_ENV", ENV)
    ctx = agent_tools.ToolContext(workspace=tmp_path, secrets=SecretFilter([]))
    res = agent_tools.CONNECTOR_READ.run(
        {"service": "github", "action": "list_issues", "args": {"repo": "a/b"}}, ctx)
    assert "contenuto esterno non verificato" in res
    assert agent_tools.CONNECTOR_READ.read_only and not agent_tools.CONNECTOR_WRITE.read_only
    # la lettura non puo' usare una scrittura e viceversa
    bad = agent_tools.CONNECTOR_READ.run(
        {"service": "github", "action": "comment",
         "args": {"repo": "a/b", "number": 1, "body": "x"}}, ctx)
    assert bad.startswith("errore")
    assert not http.calls or http.calls[-1][0] == "GET"
    unknown = agent_tools.CONNECTOR_READ.run({"service": "nope", "action": "x"}, ctx)
    assert "sconosciuto" in unknown
    # scritture: in modo assist confermate SEMPRE, anche in yolo; letture libere
    from app.agent import autonomy
    autonomy.configure(tmp_path)
    autonomy.save(autonomy.AutonomyConfig(mode="assist"))
    args = {"service": "slack", "action": "post_message", "args": {}}
    for mode in (Mode.ASK, Mode.AUTO_SAFE, Mode.YOLO):
        assert decide(mode, "connector_write", args, tmp_path)[0] is Decision.ASK
    assert decide(Mode.ASK, "connector_read", {}, tmp_path)[0] is Decision.RUN
    assert json  # noqa

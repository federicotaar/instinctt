"""Collegamento servizi da chat con link sicuri monouso: archivio segreti, server locale
reale su 127.0.0.1 (nessuna rete esterna), OAuth Google simulato."""
import json
import os
import stat
import urllib.error
import urllib.parse
import urllib.request

import pytest

from app.agent import connect
from app.agent import secrets_store as ss
from app.agent.permissions import Decision, Mode, decide
from app.agent.safety import SecretFilter
from app.agent.securelink import SecureLinks
from app.agent.tools import TOOLS_BY_NAME, ToolContext


@pytest.fixture()
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("ATLAS_SECRETS_FILE", str(tmp_path / "sec" / "secrets.json"))
    for k in list(os.environ):
        if k.startswith("ATLAS_") and k not in ("ATLAS_SECRETS_FILE",):
            monkeypatch.delenv(k, raising=False)
    connect._PENDING.clear()
    links = SecureLinks()
    monkeypatch.setattr(connect, "_LINKS", links)
    yield links
    links.close()
    connect._PENDING.clear()


@pytest.fixture()
def ctx(tmp_path):
    return ToolContext(workspace=tmp_path, secrets=SecretFilter([]))


def http(method, url, data=None, host=None):
    req = urllib.request.Request(url, data=data, method=method)
    if host:
        req.add_header("Host", host)
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req, timeout=5) as r:
            return r.status, r.read().decode(), dict(r.headers)
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode(), dict(e.headers)


# --- archivio segreti -----------------------------------------------------------------------

def test_store_is_private_write_only_and_atlas_names_only(env, tmp_path):
    ss.save("ATLAS_GITHUB_TOKEN", "ghp_supersecretvalue")
    p = ss.secrets_path()
    assert stat.S_IMODE(p.stat().st_mode) == 0o600 and stat.S_IMODE(p.parent.stat().st_mode) == 0o700
    assert os.environ["ATLAS_GITHUB_TOKEN"] == "ghp_supersecretvalue"
    assert ss.names() == ["ATLAS_GITHUB_TOKEN"]
    for bad in ("PATH", "LD_PRELOAD", "atlas_x", "ATLAS_", "HOME"):
        with pytest.raises(ss.SecretsError):
            ss.save(bad, "valore-lungo-abc")
    with pytest.raises(ss.SecretsError):
        ss.save("ATLAS_X_TOKEN", "a\nb")
    assert ss.delete("ATLAS_GITHUB_TOKEN") and "ATLAS_GITHUB_TOKEN" not in os.environ
    assert not ss.delete("ATLAS_GITHUB_TOKEN")


def test_load_into_env_does_not_override_dotenv(env):
    ss.save("ATLAS_SLACK_TOKEN", "xoxb-from-store")
    ss.save("ATLAS_NOTION_TOKEN", "ntn-from-store")
    fake_env = {"ATLAS_SLACK_TOKEN": "xoxb-from-dotenv"}
    assert ss.load_into_env(fake_env) == ["ATLAS_NOTION_TOKEN"]
    assert fake_env["ATLAS_SLACK_TOKEN"] == "xoxb-from-dotenv"


# --- server dei link ----------------------------------------------------------------------------

def test_form_link_is_single_use_local_and_hardened(env):
    saved = {}
    url, tok = env.create_form("Prova", [ss_field("ATLAS_LINEAR_TOKEN")], lambda v: saved.update(v) or "ok")
    assert url.startswith("http://127.0.0.1:") and f"/s/{tok}" in url
    code, body, hdr = http("GET", url)
    assert code == 200 and 'type="password"' in body and "ATLAS_LINEAR_TOKEN" in body
    assert hdr["Cache-Control"] == "no-store" and hdr["Referrer-Policy"] == "no-referrer"
    assert "default-src 'none'" in hdr["Content-Security-Policy"] and hdr["X-Frame-Options"] == "DENY"
    data = urllib.parse.urlencode({"ATLAS_LINEAR_TOKEN": "lin_api_secretvalue123"}).encode()
    code, body, _ = http("POST", url, data)
    assert code == 200 and "Salvato" in body and "lin_api_secretvalue123" not in body
    assert saved == {"ATLAS_LINEAR_TOKEN": "lin_api_secretvalue123"}
    assert http("GET", url)[0] == 404 and http("POST", url, data)[0] == 404       # monouso
    assert env.state(tok) == "used"


def test_link_expires(env):
    now = [1000.0]
    links = SecureLinks(ttl=600, clock=lambda: now[0])
    try:
        url, tok = links.create_form("X", [ss_field("ATLAS_X_TOKEN")], lambda v: "ok")
        now[0] += 601
        assert http("GET", url)[0] == 404 and links.state(tok) == "expired"
        data = urllib.parse.urlencode({"ATLAS_X_TOKEN": "valore-abcdef"}).encode()
        assert http("POST", url, data)[0] == 404
    finally:
        links.close()


def test_wrong_token_bad_host_and_bad_values(env):
    url, tok = env.create_form("X", [ss_field("ATLAS_X_TOKEN")], lambda v: pytest.fail("non deve salvare"))
    base = url.rsplit("/s/", 1)[0]
    assert http("GET", base + "/s/" + "a" * 43)[0] == 404
    assert http("GET", base + "/")[0] == 404
    assert http("GET", url, host="evil.example.com")[0] == 421           # anti DNS-rebinding
    assert http("POST", url, b"", )[0] == 400
    assert http("POST", url, urllib.parse.urlencode({"ATLAS_X_TOKEN": ""}).encode())[0] == 400
    assert http("GET", url)[0] == 404        # un POST valido-ma-vuoto consuma comunque il link


def test_failed_save_reports_error_without_leaking(env):
    def boom(v):
        raise RuntimeError("dettaglio-interno-con-il-segreto " + v["ATLAS_X_TOKEN"])
    url, tok = env.create_form("X", [ss_field("ATLAS_X_TOKEN")], boom)
    code, body, _ = http("POST", url, urllib.parse.urlencode({"ATLAS_X_TOKEN": "sssssssss-123"}).encode())
    assert code == 500 and "sssssssss" not in body and "dettaglio" not in body
    assert "sssssssss" not in env.result(tok)


def test_tunnel_is_opt_in_and_host_allowed_only_when_active(env, monkeypatch):
    calls = []
    stopped = []
    links = SecureLinks(tunnel_starter=lambda port: calls.append(port) or
                        ("https://abc-def.trycloudflare.com", lambda: stopped.append(1)))
    try:
        url, _ = links.create_form("X", [ss_field("ATLAS_X_TOKEN")], lambda v: "ok")
        assert url.startswith("http://127.0.0.1:") and not calls            # spento di default
    finally:
        links.close()
    links = SecureLinks(env={"ATLAS_SECURE_TUNNEL": "1"}, tunnel_starter=lambda port: calls.append(port) or
                        ("https://abc-def.trycloudflare.com", lambda: stopped.append(1)))
    try:
        url, tok = links.create_form("X", [ss_field("ATLAS_X_TOKEN")], lambda v: "ok")
        assert url == f"https://abc-def.trycloudflare.com/s/{tok}" and calls
        local = f"http://127.0.0.1:{links.port}/s/{tok}"
        assert http("GET", local, host="abc-def.trycloudflare.com")[0] == 200
        http("POST", local, urllib.parse.urlencode({"ATLAS_X_TOKEN": "valore-abcdef"}).encode())
        assert stopped                                      # tunnel chiuso a fine uso
        assert http("GET", local, host="abc-def.trycloudflare.com")[0] == 421
    finally:
        links.close()


def test_too_many_pending_links(env):
    for _ in range(20):
        env.create_form("X", [ss_field("ATLAS_X_TOKEN")], lambda v: "ok")
    with pytest.raises(RuntimeError):
        env.create_form("X", [ss_field("ATLAS_X_TOKEN")], lambda v: "ok")


def ss_field(name):
    from app.agent.securelink import Field
    return Field(name, name, True)


# --- connect_service da chat -----------------------------------------------------------------------

def test_list_and_unknown_service(env, ctx):
    out = connect.run({"action": "list"}, ctx)
    assert "github: non collegato" in out and "dropbox" in out and "folders:" not in out.split("\n")[1]
    assert connect.run({"action": "start", "service": "facebook"}, ctx).startswith("errore")
    assert connect.run({"action": "boh", "service": "github"}, ctx).startswith("errore")


def test_token_service_flow_via_chat_secret_never_in_tool_output(env, ctx):
    out = connect.run({"action": "start", "service": "github"}, ctx)
    url = next(w for w in out.split() if w.startswith("http://127.0.0.1:"))
    assert "Non scriverlo in chat" in out
    assert connect.run({"action": "status", "service": "github"}, ctx).count("pending") == 1
    secret = "github_pat_VERYSECRET123456"
    code, _, _ = http("POST", url, urllib.parse.urlencode({"ATLAS_GITHUB_TOKEN": secret}).encode())
    assert code == 200
    status = connect.run({"action": "status", "service": "github"}, ctx)
    assert "collegato (archivio segreti)" in status and secret not in status
    assert "link used" in status
    assert ctx.secrets.redact(f"il token e' {secret}") == "il token e' [REDACTED]"
    assert secret in json.loads(ss.secrets_path().read_text()).values()
    assert "collegato" in connect.run({"action": "list"}, ctx).split("github: ")[1].split("\n")[0]
    out = connect.run({"action": "disconnect", "service": "github"}, ctx)
    assert "tolti dall'archivio segreti 1" in out and "ATLAS_GITHUB_TOKEN" not in os.environ


def test_homeassistant_asks_url_and_token_in_one_form(env, ctx):
    out = connect.run({"action": "start", "service": "homeassistant"}, ctx)
    url = next(w for w in out.split() if w.startswith("http://127.0.0.1:"))
    code, body, _ = http("GET", url)
    assert code == 200 and body.count("<input") == 2
    assert 'name="ATLAS_HOMEASSISTANT_URL" type="text"' in body
    assert 'name="ATLAS_HOMEASSISTANT_TOKEN" type="password"' in body


def test_disconnect_warns_when_value_comes_from_dotenv(env, ctx, monkeypatch):
    monkeypatch.setenv("ATLAS_SLACK_TOKEN", "xoxb-from-dotenv")
    out = connect.run({"action": "disconnect", "service": "slack"}, ctx)
    assert "Restano impostati in .env" in out and os.environ["ATLAS_SLACK_TOKEN"] == "xoxb-from-dotenv"
    assert "collegato (.env o ambiente)" in connect.run({"action": "status", "service": "slack"}, ctx)


def test_google_needs_client_first_then_oauth_with_pkce(env, ctx, monkeypatch):
    out = connect.run({"action": "start", "service": "google"}, ctx)
    url = next(w for w in out.split() if w.startswith("http://127.0.0.1:"))
    assert "client OAuth" in out and "Google Cloud Console" in out
    http("POST", url, urllib.parse.urlencode({"ATLAS_GOOGLE_CLIENT_ID": "cid.apps.googleusercontent.com",
                                              "ATLAS_GOOGLE_CLIENT_SECRET": "GOCSPX-clientsecret1"}).encode())
    assert "client OAuth salvato" in connect.run({"action": "status", "service": "google"}, ctx)

    seen = {}

    def fake_http(method, u, headers, body):
        seen.update(method=method, url=u, body=body)
        return 200, {"refresh_token": "1//refresh-token-secret", "access_token": "ya29.access-secret"}
    monkeypatch.setattr(connect, "_HTTP", fake_http)
    out = connect.run({"action": "start", "service": "google"}, ctx)
    consent = next(w for w in out.split() if w.startswith("https://accounts.google.com/"))
    q = urllib.parse.parse_qs(urllib.parse.urlparse(consent).query)
    assert q["code_challenge_method"] == ["S256"] and q["access_type"] == ["offline"]
    assert q["redirect_uri"][0].startswith("http://127.0.0.1:") and q["redirect_uri"][0].endswith("/cb")
    assert "gmail.compose" in q["scope"][0] and "/autonomy off" in out
    state, redirect = q["state"][0], q["redirect_uri"][0]
    # il redirect di Google torna sul PC, con state e code
    code, body, _ = http("GET", f"{redirect}?code=4%2Fauthcode&state={state}")
    assert code == 200 and "Collegato" in body
    form = urllib.parse.parse_qs(seen["body"])
    assert form["code"] == ["4/authcode"] and form["code_verifier"][0] and form["grant_type"] == ["authorization_code"]
    assert form["client_secret"] == ["GOCSPX-clientsecret1"]
    assert os.environ["ATLAS_GOOGLE_REFRESH_TOKEN"] == "1//refresh-token-secret"
    assert ctx.secrets.redact("1//refresh-token-secret") == "[REDACTED]"
    assert "collegato" in connect.run({"action": "status", "service": "google"}, ctx)
    assert http("GET", f"{redirect}?code=x&state={state}")[0] == 404                 # monouso
    assert http("GET", f"{redirect}?code=x&state=sbagliato")[0] == 404


def test_google_oauth_denied_or_failed(env, ctx, monkeypatch):
    monkeypatch.setenv("ATLAS_GOOGLE_CLIENT_ID", "cid")
    monkeypatch.setenv("ATLAS_GOOGLE_CLIENT_SECRET", "GOCSPX-secret-12345")
    out = connect.run({"action": "start", "service": "google"}, ctx)
    q = urllib.parse.parse_qs(urllib.parse.urlparse(next(w for w in out.split()
                              if w.startswith("https://accounts.google.com/"))).query)
    code, body, _ = http("GET", f"{q['redirect_uri'][0]}?error=access_denied&state={q['state'][0]}")
    assert code == 400 and "annullato" in body
    monkeypatch.setattr(connect, "_HTTP", lambda *a: (400, {"error": "invalid_grant"}))
    out = connect.run({"action": "start", "service": "google"}, ctx)
    q = urllib.parse.parse_qs(urllib.parse.urlparse(next(w for w in out.split()
                              if w.startswith("https://accounts.google.com/"))).query)
    code, _, _ = http("GET", f"{q['redirect_uri'][0]}?code=zzz&state={q['state'][0]}")
    assert code == 500 and "ATLAS_GOOGLE_REFRESH_TOKEN" not in os.environ


def test_permissions_for_connect_service(tmp_path):
    assert TOOLS_BY_NAME["connect_service"]
    for mode in Mode:
        assert decide(mode, "connect_service", {"action": "list"}, tmp_path)[0] is Decision.RUN
        assert decide(mode, "connect_service", {"action": "status", "service": "github"}, tmp_path)[0] is Decision.RUN
    for action in ("start", "disconnect"):
        assert decide(Mode.ASK, "connect_service", {"action": action}, tmp_path)[0] is Decision.ASK
        assert decide(Mode.AUTO_SAFE, "connect_service", {"action": action}, tmp_path)[0] is Decision.ASK
        assert decide(Mode.YOLO, "connect_service", {"action": action}, tmp_path)[0] is Decision.RUN


def test_connected_token_is_used_by_the_connector(env, ctx, monkeypatch):
    """Dal collegamento in chat alla chiamata del connettore: il token salvato arriva davvero."""
    from app.connectors import get_connector
    from tests.test_connectors import FakeHttp
    ss.save("ATLAS_GITHUB_TOKEN", "ghp_used-by-connector")
    h = FakeHttp({"api.github.com": (200, [])})
    get_connector("github").call(next(iter(get_connector("github").actions)), {"repo": "a/b", "limit": 1},
                                 http=h)
    assert h.calls and h.calls[0][2]["Authorization"].endswith("ghp_used-by-connector")

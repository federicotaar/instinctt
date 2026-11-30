"""Gmail (leggi, bozze, invio solo via coda di uscita): risposte simulate, nessun account reale."""
import base64
import email
from pathlib import Path

import pytest

from app.connectors import ConnectorError, get_connector
from tests.test_connectors import FakeHttp

G = get_connector("google")
ENV = {"ATLAS_GOOGLE_TOKEN": "ya29.s"}


def _b64(text):
    return base64.urlsafe_b64encode(text.encode()).decode().rstrip("=")


def test_gmail_search_returns_metadata():
    http = FakeHttp({
        "/messages/m1111111?": (200, {"snippet": "ciao", "payload": {"headers": [
            {"name": "From", "value": "Prof <prof@scuola.it>"}, {"name": "Subject", "value": "Verifica"},
            {"name": "Date", "value": "Mon"}]}}),
        "/messages?": (200, {"messages": [{"id": "m1111111"}]})})
    out = G.call("gmail_search", {"query": "from:prof is:unread", "limit": 3}, env=ENV, http=http)
    assert out == [{"id": "m1111111", "da": "Prof <prof@scuola.it>", "oggetto": "Verifica",
                    "data": "Mon", "anteprima": "ciao"}]
    assert "maxResults=3" in http.calls[0][1] and "q=from%3Aprof%20is%3Aunread" in http.calls[0][1]
    assert all(m == "GET" for m, *_ in http.calls)


def test_gmail_read_decodes_plain_text_and_flags_untrusted():
    payload = {"headers": [{"name": "Subject", "value": "Hey"}], "mimeType": "multipart/alternative",
               "parts": [{"mimeType": "text/plain", "body": {"data": _b64("Testo della mail")}},
                         {"mimeType": "text/html", "body": {"data": _b64("<b>x</b>")}}]}
    http = FakeHttp({"/messages/abc12345?": (200, {"payload": payload})})
    out = G.call("gmail_read", {"message_id": "abc12345"}, env=ENV, http=http)
    assert out["testo"] == "Testo della mail" and "non verificato" in out["nota"]
    with pytest.raises(ConnectorError):
        G.call("gmail_read", {"message_id": "../../x"}, env=ENV, http=http)


def test_gmail_draft_needs_write_permission_and_never_sends():
    http = FakeHttp({"/drafts": (200, {"id": "r-1"})})
    args = {"to": "amico@example.com", "subject": "Ciao", "body": "Ci vediamo domani"}
    with pytest.raises(ConnectorError, match="connector_write"):
        G.call("gmail_draft", args, env=ENV, http=http)
    assert not http.calls
    out = G.call("gmail_draft", args, env=ENV, http=http, allow_write=True)
    assert out["bozza_creata"] and "NON inviata" in out["nota"]
    method, url, _, body = http.calls[0]
    assert method == "POST" and url.endswith("/users/me/drafts")
    raw = body["message"]["raw"]
    msg = email.message_from_bytes(base64.urlsafe_b64decode(raw + "=" * (-len(raw) % 4)))
    assert msg["To"] == "amico@example.com" and msg["Subject"] == "Ciao"
    assert "Ci vediamo domani" in msg.get_payload(decode=True).decode()


def test_gmail_draft_rejects_header_injection():
    http = FakeHttp({"/drafts": (200, {"id": "r"})})
    for bad in ({"to": "a@b.it\nBcc: x@y.it", "subject": "s", "body": "b"},
                {"to": "a@b.it, c@d.it", "subject": "s", "body": "b"},
                {"to": "a@b.it", "subject": "s\nBcc: x@y.it", "body": "b"},
                {"to": "non-un-indirizzo", "subject": "s", "body": "b"}):
        with pytest.raises(ConnectorError):
            G.call("gmail_draft", bad, env=ENV, http=http, allow_write=True)
    assert not http.calls


def test_send_goes_only_through_the_outbox(tmp_path):
    """L'invio esiste solo come gmail_send (bozza + coda + ritardo), mai diretto."""
    from app.agent import autonomy
    autonomy.configure(tmp_path)
    autonomy.save(autonomy.AutonomyConfig(mode="autonomous", outbox_delay_seconds=120))
    src = (Path(__file__).resolve().parents[1] / "app" / "connectors" / "google.py").read_text()
    assert src.count("drafts/send") == 1 and "messages/send" not in src
    http = FakeHttp({"/drafts": (200, {"id": "r-1"})})
    args = {"to": "a@b.it", "subject": "Ciao", "body": "x", "reason": "test"}
    out = G.call("gmail_send", args, env=ENV, http=http, allow_write=True)
    assert out["in_coda"] and out["parte_tra_secondi"] == 120
    assert all("/send" not in u for _, u, *_ in http.calls)  # nulla e' partito
    assert [p["id"] for p in autonomy.pending()] == [out["numero"]]


def test_outbox_sends_after_delay_and_respects_cancel_and_cap(tmp_path):
    from app.agent import autonomy
    autonomy.configure(tmp_path)
    autonomy.save(autonomy.AutonomyConfig(mode="autonomous", outbox_delay_seconds=0, daily_send_cap=2))
    http = FakeHttp({"/drafts/send": (200, {"id": "sent"}), "/drafts/r-1": (200, {"id": "r-1"}),
                     "/drafts": (200, {"id": "r-1"})})
    msgs = []
    a = {"to": "a@b.it", "subject": "S", "body": "x", "reason": "r"}
    n1 = G.call("gmail_send", {**a, "reply_to_message_id": "msg12345"}, env=ENV, http=http, allow_write=True)["numero"]
    with pytest.raises(ConnectorError, match="gia' risposto"):
        G.call("gmail_send", {**a, "reply_to_message_id": "msg12345"}, env=ENV, http=http, allow_write=True)
    n2 = G.call("gmail_send", a, env=ENV, http=http, allow_write=True)["numero"]
    with pytest.raises(ConnectorError, match="tetto"):
        G.call("gmail_send", a, env=ENV, http=http, allow_write=True)
    assert "annullata" in autonomy.cancel(n2)
    assert autonomy.process_outbox(G, http, ENV, msgs.append) == 1
    assert any(m == "POST" and u.endswith("/drafts/send") for m, u, *_ in http.calls)
    assert autonomy.get_item(n1)["status"] == "sent" and "Ho mandato" in msgs[0]
    assert autonomy.get_item(n2)["status"] == "canceled"
    assert "gia'" in autonomy.cancel(n1)


def test_outbox_skips_when_draft_deleted_or_autonomy_off(tmp_path):
    from app.agent import autonomy
    autonomy.configure(tmp_path)
    autonomy.save(autonomy.AutonomyConfig(mode="autonomous", outbox_delay_seconds=0))
    a = {"to": "a@b.it", "subject": "S", "body": "x", "reason": "r"}
    http = FakeHttp({"/drafts/r-1": (404, {}), "/drafts": (200, {"id": "r-1"})})
    n = G.call("gmail_send", a, env=ENV, http=http, allow_write=True)["numero"]
    assert autonomy.process_outbox(G, http, ENV, lambda m: None) == 0
    assert autonomy.get_item(n)["status"] == "canceled"
    autonomy.save(autonomy.AutonomyConfig(mode="off"))
    with pytest.raises(ConnectorError, match="spenta"):
        G.call("gmail_send", a, env=ENV, http=http, allow_write=True)


def test_autonomy_permissions_and_switch(tmp_path):
    from app.agent import autonomy
    from app.agent.permissions import Decision, Mode, decide
    autonomy.configure(tmp_path)  # nessun file: default ACCESO
    send = {"service": "google", "action": "gmail_send", "args": {}}
    assert autonomy.load().mode == "autonomous"
    assert decide(Mode.ASK, "connector_write", send, tmp_path)[0] is Decision.RUN
    # cio' che non e' nell'elenco chiede ancora conferma
    other = {"service": "homeassistant", "action": "call_service", "args": {}}
    assert decide(Mode.YOLO, "connector_write", other, tmp_path)[0] is Decision.ASK
    # da chat si spegne, non si riaccende
    assert "SPENTA" in autonomy.set_mode("off", "telegram", ("cli", "webui", "desktop"))
    assert decide(Mode.YOLO, "connector_write", send, tmp_path)[0] is Decision.DENY
    assert "solo ridurla" in autonomy.set_mode("autonomous", "telegram", ("cli", "webui", "desktop"))
    assert autonomy.load().mode == "off"
    assert "ACCESA" in autonomy.set_mode("autonomous", "cli", ("cli", "webui", "desktop"))
    assert any(r["kind"] == "mode" for r in autonomy.read_log())


def test_decision_round_is_throttled_and_nothing_is_silent(tmp_path):
    from app.agent import autonomy
    autonomy.configure(tmp_path)
    autonomy.save(autonomy.AutonomyConfig(mode="autonomous", decide_interval_minutes=30))
    assert not autonomy.decision_due(0, now=1_000)  # primo avvio: aspetta
    assert autonomy.decision_due(1, now=10_000)
    assert "gmail_send" in autonomy.decision_task(now=10_000)
    assert not autonomy.decision_due(2, now=10_000 + 60)
    assert autonomy.decision_due(3, now=10_000 + 31 * 60)
    assert autonomy.is_nothing("NIENTE.") and not autonomy.is_nothing("Ho risposto a Marco")
    autonomy.save(autonomy.AutonomyConfig(mode="assist"))
    assert not autonomy.decision_due(4, now=10_000 + 99 * 60)

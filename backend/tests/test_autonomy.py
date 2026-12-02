"""Test dell'autonomia: config, guardrail, coda di uscita, registro.

Non servono database esterni ne' provider: l'autonomia usa un suo SQLite nel
workspace, quindi questi test girano ovunque (sandbox compresa).
"""
import json
import time

import pytest

from app.agent import autonomy as a


@pytest.fixture()
def ws(tmp_path):
    """Workspace isolato per l'autonomia; ripristina lo stato globale alla fine."""
    previous = a.workspace()
    a.configure(tmp_path)
    yield tmp_path
    a.configure(previous) if previous else _unset()


def _unset():
    a._WORKSPACE = None


# --- config -------------------------------------------------------------------

def test_load_defaults_when_missing(ws):
    cfg = a.load()
    assert cfg.mode == "autonomous"
    assert cfg.daily_send_cap == 20
    assert cfg.outbox_delay_seconds == 120
    assert cfg.decide_interval_minutes == 30


def test_load_ignores_corrupt_json(ws):
    (ws / "config").mkdir()
    (ws / "config" / "autonomy.json").write_text("{non e' json")
    assert a.load().mode == "autonomous"  # mai bloccare l'avvio


def test_load_ignores_invalid_values(ws):
    (ws / "config").mkdir()
    (ws / "config" / "autonomy.json").write_text(json.dumps({
        "mode": "onnipotente", "daily_send_cap": -5,
        "outbox_delay_seconds": "tanto", "decide_interval_minutes": 10,
    }))
    cfg = a.load()
    assert cfg.mode == "autonomous"          # modo sconosciuto scartato
    assert cfg.daily_send_cap == 20          # negativo scartato
    assert cfg.outbox_delay_seconds == 120   # tipo sbagliato scartato
    assert cfg.decide_interval_minutes == 10 # valore valido tenuto


def test_save_and_reload_roundtrip(ws):
    cfg = a.AutonomyConfig(mode="assist", daily_send_cap=3, outbox_delay_seconds=5)
    a.save(cfg)
    again = a.load()
    assert again.mode == "assist"
    assert again.daily_send_cap == 3
    assert again.outbox_delay_seconds == 5


def test_save_without_workspace_raises():
    previous = a.workspace()
    a._WORKSPACE = None
    try:
        with pytest.raises(RuntimeError):
            a.save(a.AutonomyConfig())
    finally:
        a._WORKSPACE = previous


# --- interruttore e livelli ---------------------------------------------------

def test_set_mode_down_from_any_channel(ws):
    msg = a.set_mode("off", "telegram", ("cli", "webui", "desktop"))
    assert "SPENTA" in msg
    assert a.mode() == "off"


def test_set_mode_up_requires_local_channel(ws):
    a.set_mode("off", "cli", ("cli",))
    refused = a.set_mode("autonomous", "telegram", ("cli", "webui"))
    assert "CLI o la web UI locale" in refused
    assert a.mode() == "off"  # immutato
    ok = a.set_mode("autonomous", "cli", ("cli", "webui"))
    assert "ACCESA" in ok
    assert a.mode() == "autonomous"


def test_set_mode_unknown(ws):
    assert "sconosciuto" in a.set_mode("tutto", "cli", ("cli",)).lower()


def test_set_mode_logs_the_change(ws):
    a.set_mode("assist", "cli", ("cli",))
    kinds = [(r["kind"], r["detail"]) for r in a.read_log(5)]
    assert ("mode", "autonomia -> assist") in kinds


def test_write_allowed_without_confirm(ws):
    assert a.write_allowed_without_confirm("google", "gmail_send")
    assert a.write_allowed_without_confirm("google", "calendar_create")
    assert not a.write_allowed_without_confirm("google", "drive_delete")
    assert a.write_allowed_without_confirm("google", "docs_create")
    assert a.write_allowed_without_confirm("google", "tasks_complete")
    # modifiche distruttive e issue pubbliche restano solo con conferma
    assert not a.write_allowed_without_confirm("google", "calendar_delete")
    assert not a.write_allowed_without_confirm("google", "calendar_update")
    assert not a.write_allowed_without_confirm("github", "create_issue")
    assert not a.write_allowed_without_confirm("github", "close_issue")
    assert not a.write_allowed_without_confirm("github", "label_issue")
    # riproduzione e caricamenti additivi autonomi; il volume resta con conferma
    assert a.write_allowed_without_confirm("spotify", "play")
    assert a.write_allowed_without_confirm("spotify", "next_track")
    assert a.write_allowed_without_confirm("slack", "reply_thread")
    assert a.write_allowed_without_confirm("google", "drive_upload")
    assert not a.write_allowed_without_confirm("spotify", "volume")
    a.set_mode("assist", "cli", ("cli",))
    assert not a.write_allowed_without_confirm("google", "gmail_send")


# --- coda di uscita -----------------------------------------------------------

def _enqueue(ws, **kw):
    args = dict(to_addr="bob@example.com", subject="ciao", draft_id="d1",
                reply_to="msg-1", reason="risponde a Bob", delay_seconds=120, now=1000.0)
    args.update(kw)
    return a.enqueue(**args)


def test_enqueue_due_pending_mark(ws):
    iid = _enqueue(ws)
    assert a.due(now=1000.0) == []                 # non ancora scaduta
    due = a.due(now=1000.0 + 121)
    assert [d["id"] for d in due] == [iid]
    assert [p["id"] for p in a.pending()] == [iid]
    a.mark(iid, "sent")
    assert a.pending() == []
    assert a.get_item(iid)["status"] == "sent"
    assert a.get_item(99999) is None


def test_mark_sets_sent_at_only_when_sent(ws):
    iid = _enqueue(ws)
    a.mark(iid, "canceled", "annullata")
    assert a.get_item(iid)["sent_at"] is None
    iid2 = _enqueue(ws, reply_to="msg-2")
    a.mark(iid2, "sent")
    assert a.get_item(iid2)["sent_at"] is not None


def test_already_replied(ws):
    assert not a.already_replied("")
    assert not a.already_replied("msg-1")
    _enqueue(ws)
    assert a.already_replied("msg-1")


def test_sent_today_counts_pending_and_sent(ws):
    now = time.time()
    i1 = _enqueue(ws, now=now)
    _enqueue(ws, reply_to="msg-2", now=now)
    a.mark(i1, "sent")
    assert a.sent_today(now) == 2


def test_cancel_flow(ws):
    assert "Nessuna mail" in a.cancel(4242)
    iid = _enqueue(ws)
    msg = a.cancel(iid)
    assert f"#{iid}" in msg and "annullata" in msg
    assert a.get_item(iid)["status"] == "canceled"
    again = a.cancel(iid)
    assert "non si puo' annullare" in again


# --- giro decisionale ---------------------------------------------------------

def test_decision_due_first_run_then_interval(ws):
    now = 5000.0
    assert not a.decision_due(1, now)          # primo avvio: mai subito
    assert not a.decision_due(2, now + 60)     # troppo presto
    a.kv_set("last_decision", str(now - 31 * 60))
    assert a.decision_due(3, now)              # intervallo passato


def test_decision_due_only_in_autonomous(ws):
    a.kv_set("last_decision", "0")
    a.set_mode("assist", "cli", ("cli",))
    assert not a.decision_due(1, 99999.0)


def test_decision_due_survives_corrupt_kv(ws):
    a.kv_set("last_decision", "non-un-numero")
    assert not a.decision_due(1, 5000.0)       # valore corrotto: riparte da adesso
    assert a.kv_get("last_decision") == "5000.0"
    a.kv_set("last_decision", str(5000.0 - 31 * 60))
    assert a.decision_due(2, 5000.0)           # poi torna a funzionare


def test_decision_task_survives_corrupt_kv(ws):
    a.kv_set("last_decision", "xyz")
    task = a.decision_task(now=7777.0)         # niente ValueError
    assert "Giro autonomo" in task
    assert a.kv_get("last_decision") == "7777.0"


def test_decision_task_updates_last_decision(ws):
    task = a.decision_task(now=7777.0)
    assert "Giro autonomo" in task
    assert "NIENTE" in task
    assert a.kv_get("last_decision") == "7777.0"


def test_is_nothing():
    assert a.is_nothing("")
    assert a.is_nothing("NIENTE")
    assert a.is_nothing("  niente. ")
    assert a.is_nothing("NIENTE!")
    assert not a.is_nothing("ho risposto a Bob")


# --- invio dalla coda ---------------------------------------------------------

class _Connector:
    def __init__(self, draft_there=True, boom=None):
        self.draft_there = draft_there
        self.boom = boom
        self.sent = []

    def draft_exists(self, http, env, draft_id):
        return self.draft_there

    def send_draft(self, http, env, draft_id):
        if self.boom:
            raise self.boom
        self.sent.append(draft_id)


def test_process_outbox_sends_and_notifies(ws):
    iid = _enqueue(ws)
    notes = []
    conn = _Connector()
    sent = a.process_outbox(conn, None, None, notes.append, now=1000.0 + 121)
    assert sent == 1
    assert conn.sent == ["d1"]
    assert a.get_item(iid)["status"] == "sent"
    assert any("bob@example.com" in n for n in notes)
    assert any(r["kind"] == "send" for r in a.read_log(5))


def test_process_outbox_cancels_when_draft_gone(ws):
    iid = _enqueue(ws)
    notes = []
    sent = a.process_outbox(_Connector(draft_there=False), None, None,
                            notes.append, now=1000.0 + 121)
    assert sent == 0
    assert a.get_item(iid)["status"] == "canceled"
    assert any("annullata" in n for n in notes)


def test_process_outbox_marks_failed_on_error(ws):
    iid = _enqueue(ws)
    notes = []
    conn = _Connector(boom=RuntimeError("Gmail giu'"))
    sent = a.process_outbox(conn, None, None, notes.append, now=1000.0 + 121)
    assert sent == 0
    assert a.get_item(iid)["status"] == "failed"
    assert "Gmail giu'" in a.get_item(iid)["note"]
    assert any("NON inviata" in n for n in notes)


def test_process_outbox_off_mode_cancels_without_sending(ws):
    iid = _enqueue(ws)
    a.set_mode("off", "cli", ("cli",))
    conn = _Connector()
    sent = a.process_outbox(conn, None, None, lambda m: None, now=1000.0 + 121)
    assert sent == 0
    assert conn.sent == []
    assert a.get_item(iid)["status"] == "canceled"


def test_process_outbox_leaves_future_items(ws):
    iid = _enqueue(ws)
    conn = _Connector()
    sent = a.process_outbox(conn, None, None, lambda m: None, now=1000.0)
    assert sent == 0
    assert conn.sent == []
    assert a.get_item(iid)["status"] == "pending"


# --- registro -----------------------------------------------------------------

def test_log_event_and_read_log(ws):
    for i in range(20):
        a.log_event("check", f"giro {i}", "test", "ok")
    rows = a.read_log(15)
    assert len(rows) == 15
    assert rows[0]["detail"] == "giro 19"  # prima il piu' recente


def test_log_event_truncates_long_fields(ws):
    a.log_event("check", "x" * 1000, "y" * 1000, "z" * 1000)
    row = a.read_log(1)[0]
    assert len(row["detail"]) == 500
    assert len(row["reason"]) == 500
    assert len(row["result"]) == 300

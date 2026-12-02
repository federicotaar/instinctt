from __future__ import annotations

from urllib.parse import urlencode

from .base import Action, Connector, ConnectorError


class Slack(Connector):
    name = "slack"
    label = "Slack"
    token_env = "ATLAS_SLACK_TOKEN"
    free_note = "API gratuita (bot token del tuo workspace)"
    actions = {
        "list_channels": Action("list_channels", "Canali del workspace",
                                params={"limit": "max risultati"}),
        "history": Action("history", "Ultimi messaggi di un canale",
                          params={"channel": "id canale", "limit": "max risultati"},
                          required=("channel",)),
        "post_message": Action("post_message", "Pubblica un messaggio",
                               write=True,
                               params={"channel": "id canale", "text": "testo"},
                               required=("channel", "text")),
        "thread": Action("thread", "Risposte di una discussione",
                         params={"channel": "id canale", "thread_ts": "ts del messaggio radice",
                                 "limit": "max risposte"},
                         required=("channel", "thread_ts")),
        "reply_thread": Action("reply_thread", "Risponde dentro una discussione",
                               write=True,
                               params={"channel": "id canale", "thread_ts": "ts del messaggio radice",
                                       "text": "testo"},
                               required=("channel", "thread_ts", "text")),
    }

    _TS = r"\d{1,20}\.\d{1,10}"

    def _run(self, action, args, token, http, env):
        h = {"Authorization": f"Bearer {token}"}
        if action == "list_channels":
            q = urlencode({"limit": self.limit(args, 50, 200)})
            st, body = http("GET", f"https://slack.com/api/conversations.list?{q}", h, None)
            r = self._slack_ok(st, body)
            return [{"id": c.get("id"), "nome": c.get("name")} for c in r.get("channels", [])]
        channel = self.check(args["channel"], r"[A-Z0-9]{6,20}", "channel")
        if action == "history":
            q = urlencode({"channel": channel, "limit": self.limit(args)})
            st, body = http("GET", f"https://slack.com/api/conversations.history?{q}", h, None)
            r = self._slack_ok(st, body)
            return [{"utente": m.get("user"), "testo": m.get("text"), "ts": m.get("ts")}
                    for m in r.get("messages", [])]
        if action == "thread":
            ts = self.check(args["thread_ts"], self._TS, "thread_ts")
            q = urlencode({"channel": channel, "ts": ts, "limit": self.limit(args)})
            st, body = http("GET", f"https://slack.com/api/conversations.replies?{q}", h, None)
            r = self._slack_ok(st, body)
            return [{"utente": m.get("user"), "testo": m.get("text"), "ts": m.get("ts")}
                    for m in r.get("messages", [])]
        if action == "reply_thread":
            ts = self.check(args["thread_ts"], self._TS, "thread_ts")
            st, body = http("POST", "https://slack.com/api/chat.postMessage", h,
                            {"channel": channel, "text": str(args["text"]), "thread_ts": ts})
            r = self._slack_ok(st, body)
            return {"ts": r.get("ts"), "channel": channel, "thread_ts": ts}
        st, body = http("POST", "https://slack.com/api/chat.postMessage", h,
                        {"channel": channel, "text": str(args["text"])})
        r = self._slack_ok(st, body)
        return {"ts": r.get("ts"), "channel": channel}

    def _slack_ok(self, st, body):
        body = self.ok(st, body, "Slack")
        if not isinstance(body, dict) or not body.get("ok"):
            err = body.get("error") if isinstance(body, dict) else "risposta inattesa"
            raise ConnectorError(f"Slack: {err}")
        return body

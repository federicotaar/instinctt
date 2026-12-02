from __future__ import annotations

from .base import Action, Connector

_API = "https://api.spotify.com/v1"


class Spotify(Connector):
    name = "spotify"
    label = "Spotify"
    token_env = "ATLAS_SPOTIFY_TOKEN"
    free_note = "API gratuita; il controllo della riproduzione richiede Spotify Premium"
    actions = {
        "now_playing": Action("now_playing", "Brano in riproduzione adesso"),
        "top_tracks": Action("top_tracks", "I tuoi brani piu' ascoltati",
                             params={"limit": "max brani"}),
        "pause": Action("pause", "Mette in pausa la riproduzione (serve Premium)", write=True),
        "play": Action("play", "Riprende la riproduzione (serve Premium)", write=True),
        "next_track": Action("next_track", "Passa al brano successivo (serve Premium)", write=True),
        "previous_track": Action("previous_track", "Torna al brano precedente (serve Premium)",
                               write=True),
        "volume": Action("volume", "Imposta il volume (serve Premium)", write=True,
                         params={"percent": "volume da 0 a 100"}, required=("percent",)),
    }

    def _run(self, action, args, token, http, env):
        h = {"Authorization": f"Bearer {token}"}
        if action == "now_playing":
            st, body = http("GET", f"{_API}/me/player/currently-playing", h, None)
            body = self.ok(st, body, "Spotify")
            item = (body or {}).get("item") if isinstance(body, dict) else None
            if not item:
                return {"in_riproduzione": False}
            return {"in_riproduzione": bool(body.get("is_playing")), "brano": item.get("name"),
                    "artisti": [a.get("name") for a in item.get("artists", [])]}
        if action == "top_tracks":
            st, body = http("GET", f"{_API}/me/top/tracks?limit={self.limit(args)}", h, None)
            return [{"brano": t.get("name"), "artisti": [a.get("name") for a in t.get("artists", [])]}
                    for t in (self.ok(st, body, "Spotify") or {}).get("items", [])]
        _PLAYER = "Spotify (richiede Premium e un dispositivo attivo)"
        if action == "pause":
            st, body = http("PUT", f"{_API}/me/player/pause", h, None)
            self.ok(st, body, _PLAYER)
            return {"in_pausa": True}
        if action == "play":
            st, body = http("PUT", f"{_API}/me/player/play", h, None)
            self.ok(st, body, _PLAYER)
            return {"riproduzione_avviata": True}
        if action == "next_track":
            st, body = http("POST", f"{_API}/me/player/next", h, None)
            self.ok(st, body, _PLAYER)
            return {"brano_successivo": True}
        if action == "previous_track":
            st, body = http("POST", f"{_API}/me/player/previous", h, None)
            self.ok(st, body, _PLAYER)
            return {"brano_precedente": True}
        pct = self.check(args["percent"], r"(100|[1-9]?[0-9])", "percent")
        st, body = http("PUT", f"{_API}/me/player/volume?volume_percent={pct}", h, None)
        self.ok(st, body, _PLAYER)
        return {"volume": int(pct)}

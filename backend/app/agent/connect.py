"""connect_service: Fred dice in chat "connetti GitHub" e l'agente fa il giro da solo.

- Servizi a token: genera un link sicuro monouso (127.0.0.1, 10 minuti); Fred scrive il
  token nella pagina, va nell'archivio locale dei segreti, mai in chat o nei log.
- Google: flusso OAuth con PKCE sul redirect locale. Se mancano client id/secret chiede
  prima quelli (sempre con link sicuro). Resta a carico di Fred creare il client OAuth
  gratuito su Google Cloud (vedi docs/CONNECTORS.md): Google non permette di farlo da
  codice.
- status / disconnect / list da chat. I valori salvati non si possono rileggere.
"""
from __future__ import annotations

import base64
import hashlib
import os
import secrets as _secrets
import urllib.parse
from typing import Any, Callable

from ..connectors import CONNECTORS
from ..connectors.base import urllib_transport
from . import secrets_store
from .securelink import LINKS, Field, SecureLinks

GOOGLE_SCOPES = (
    "https://www.googleapis.com/auth/calendar.events",
    "https://www.googleapis.com/auth/drive.readonly",
    "https://www.googleapis.com/auth/documents.readonly",
    "https://www.googleapis.com/auth/spreadsheets.readonly",
    "https://www.googleapis.com/auth/tasks",
    "https://www.googleapis.com/auth/classroom.courses.readonly",
    "https://www.googleapis.com/auth/classroom.coursework.me.readonly",
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.compose",
)
GOOGLE_VARS = ("ATLAS_GOOGLE_CLIENT_ID", "ATLAS_GOOGLE_CLIENT_SECRET",
               "ATLAS_GOOGLE_REFRESH_TOKEN", "ATLAS_GOOGLE_TOKEN")

_HTTP: Callable[..., tuple[int, Any]] | None = None     # solo test
_LINKS: SecureLinks | None = None                        # solo test
_PENDING: dict[str, tuple[str, str]] = {}                # service -> (token, link-kind)

# nomi leggibili (non segreti) per il modulo
_LABELS = {
    "ATLAS_GITHUB_TOKEN": "Token GitHub (fine-grained, sola lettura consigliata)",
    "ATLAS_HOMEASSISTANT_URL": "Indirizzo di Home Assistant (es. http://homeassistant.local:8123)",
    "ATLAS_HOMEASSISTANT_TOKEN": "Token di accesso a lungo termine di Home Assistant",
    "ATLAS_SLACK_TOKEN": "Token Slack (xoxb-...)",
    "ATLAS_NOTION_TOKEN": "Token di integrazione Notion",
    "ATLAS_LINEAR_TOKEN": "Chiave API Linear",
    "ATLAS_DISCORD_TOKEN": "Token del bot Discord",
    "ATLAS_SPOTIFY_TOKEN": "Token di accesso Spotify",
    "ATLAS_DROPBOX_TOKEN": "Token di accesso Dropbox",
}


def _links() -> SecureLinks:
    return _LINKS or LINKS


def _service_fields(name: str) -> list[Field]:
    c = CONNECTORS[name]
    out = []
    for var in tuple(c.extra_env) + ((c.token_env,) if c.token_env else ()):
        secret = var == c.token_env
        out.append(Field(var, _LABELS.get(var, var), secret))
    return out


def _connectable() -> list[str]:
    """Servizi che hanno un token da inserire (esclusi cartelle e browser)."""
    return [n for n, c in CONNECTORS.items()
            if c.token_env and n not in ("folders", "browser")]


def _source(var: str) -> str:
    if var in secrets_store.names():
        return "archivio segreti"
    return ".env o ambiente" if os.environ.get(var) else ""


def _state(name: str) -> str:
    c = CONNECTORS[name]
    if name == "google":
        vars_ = [v for v in GOOGLE_VARS if os.environ.get(v)]
        if os.environ.get("ATLAS_GOOGLE_TOKEN") or os.environ.get("ATLAS_GOOGLE_REFRESH_TOKEN"):
            where = _source("ATLAS_GOOGLE_REFRESH_TOKEN") or _source("ATLAS_GOOGLE_TOKEN")
            return f"collegato ({where})"
        return "client OAuth salvato, manca l'autorizzazione" if len(vars_) >= 2 else "non collegato"
    if c.configured():
        return f"collegato ({_source(c.token_env) or 'ambiente'})"
    return "non collegato"


def _remember(ctx: Any, value: str) -> None:
    try:
        ctx.secrets.add(value)
    except Exception:  # noqa: BLE001
        pass


def _save_values(ctx: Any, service: str, values: dict[str, str]) -> str:
    for var, val in values.items():
        secrets_store.save(var, val)
        _remember(ctx, val)
    return f"{service}: salvato"


def _pkce() -> tuple[str, str]:
    verifier = _secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    return verifier, challenge


def _start_google(ctx: Any) -> str:
    cid = os.environ.get("ATLAS_GOOGLE_CLIENT_ID", "").strip()
    csec = os.environ.get("ATLAS_GOOGLE_CLIENT_SECRET", "").strip()
    links = _links()
    if not (cid and csec):
        url, tok = links.create_form(
            "Google (client OAuth)",
            [Field("ATLAS_GOOGLE_CLIENT_ID", "ID client OAuth (Google Cloud Console)", False),
             Field("ATLAS_GOOGLE_CLIENT_SECRET", "Segreto client OAuth")],
            lambda v: _save_values(ctx, "google", v))
        _PENDING["google"] = (tok, "form")
        return ("Per collegare Google serve prima un client OAuth gratuito (tipo 'App desktop', "
                "app in modalita' test, solo tu come utente): lo crei nella Google Cloud Console, "
                "e' l'unico passaggio che Google non permette di fare da codice (guida: "
                "docs/CONNECTORS.md). Poi apri questo link sicuro e incolla ID e segreto "
                f"(monouso, 10 minuti, solo su questo PC):\n{url}\n"
                "Quando hai salvato, chiedimi di nuovo 'connetti Google' e ti do il link di consenso.")
    verifier, challenge = _pkce()
    http = _HTTP or urllib_transport

    def build(redirect: str, state: str) -> str:
        q = {"client_id": cid, "redirect_uri": redirect, "response_type": "code",
             "scope": " ".join(GOOGLE_SCOPES), "access_type": "offline", "prompt": "consent",
             "state": state, "code_challenge": challenge, "code_challenge_method": "S256"}
        return "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode(q)

    def on_code(code: str) -> str:
        form = urllib.parse.urlencode({
            "code": code, "client_id": cid, "client_secret": csec, "grant_type": "authorization_code",
            "redirect_uri": links.redirect_uri(), "code_verifier": verifier})
        st, body = http("POST", "https://oauth2.googleapis.com/token", {}, form)
        if st >= 400 or not isinstance(body, dict) or not body.get("refresh_token"):
            raise RuntimeError("Google non ha restituito un refresh token (riprova il consenso)")
        secrets_store.save("ATLAS_GOOGLE_REFRESH_TOKEN", body["refresh_token"])
        _remember(ctx, body["refresh_token"])
        if body.get("access_token"):
            _remember(ctx, body["access_token"])
        secrets_store.delete("ATLAS_GOOGLE_TOKEN")
        return "google collegato"

    url, tok = links.create_oauth("Google", build, on_code)
    _PENDING["google"] = (tok, "oauth")
    return ("Apri questo link di consenso Google su QUESTO PC (il ritorno e' sul computer, non "
            f"funziona dal telefono):\n{url}\n"
            "Permessi richiesti: calendario (eventi), Drive/Documenti/Fogli in sola lettura, "
            "Attivita', Classroom in lettura, Gmail lettura, bozze e invio. Nota onesta: il permesso "
            "Gmail 'compose' per Google puo' anche inviare; Instinctt lo usa solo con l'autonomia "
            "accesa (default), con coda di uscita annullabile, tetto giornaliero e registro. "
            "Si spegne con /autonomy off. Il link e' monouso e "
            "vale 10 minuti. Poi chiedimi 'stato di Google'.")


def run(args: dict[str, Any], ctx: Any) -> str:
    action = str(args.get("action", "list")).strip().lower()
    name = str(args.get("service", "")).strip().lower()
    if action == "list" or (action == "status" and not name):
        lines = [f"{n}: {_state(n)}" for n in _connectable()]
        return ("Servizi collegabili da chat (i valori salvati non si rileggono):\n" + "\n".join(lines) +
                "\nCartelle: ATLAS_GRANTED_FOLDERS; browser: ATLAS_BROWSER=1.")
    if name not in _connectable():
        return f"errore: servizio sconosciuto '{name}'. Disponibili: {', '.join(_connectable())}"
    if action == "status":
        out = f"{name}: {_state(name)}"
        pend = _PENDING.get(name)
        if pend:
            st = _links().state(pend[0])
            if st != "unknown":
                res = _links().result(pend[0])
                out += f"; link {st}" + (f" ({res})" if res else "")
        return out
    if action == "disconnect":
        gone = []
        names = GOOGLE_VARS if name == "google" else tuple(f.name for f in _service_fields(name))
        for var in names:
            if secrets_store.delete(var):
                gone.append(var)
        left = [v for v in names if os.environ.get(v)]
        msg = f"{name}: tolti dall'archivio segreti {len(gone)} valore/i."
        if left:
            msg += (f" Restano impostati in .env/ambiente ({', '.join(left)}): "
                    "toglili da li' per scollegare del tutto.")
        return msg
    if action != "start":
        return "errore: action deve essere list, start, status o disconnect"
    if name == "google":
        return _start_google(ctx)
    fields = _service_fields(name)
    url, tok = _links().create_form(CONNECTORS[name].label, fields,
                                    lambda v: _save_values(ctx, name, v))
    _PENDING[name] = (tok, "form")
    return (f"Apri questo link sicuro e scrivi {', '.join(f.label for f in fields)} "
            f"(monouso, scade tra 10 minuti, il valore va solo nell'archivio locale):\n{url}\n"
            f"Non scriverlo in chat. Poi chiedimi 'stato di {name}'.")

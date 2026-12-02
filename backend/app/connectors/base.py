"""Interfaccia standard dei connettori e trasporto HTTP iniettabile."""
from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Mapping, Protocol

MAX_BYTES = 1_000_000
TIMEOUT = 15


class ConnectorError(Exception):
    """Errore comprensibile all'utente (token mancante, argomento non valido...)."""


class HttpTransport(Protocol):
    def __call__(self, method: str, url: str, headers: Mapping[str, str],
                 body: Any | None) -> tuple[int, Any]: ...


def urllib_transport(method: str, url: str, headers: Mapping[str, str],
                     body: Any | None) -> tuple[int, Any]:
    """Trasporto reale: JSON in, JSON out, byte e tempo limitati, nessun proxy
    ereditato dall'ambiente. Restituisce (status, corpo decodificato)."""
    hdrs = dict(headers)
    if isinstance(body, bytes):        # corpo gia' codificato (es. multipart Drive):
        data = body                    # il chiamante imposta Content-Type
    elif isinstance(body, str):        # corpo gia' codificato (form), es. token OAuth
        data = body.encode()
        hdrs.setdefault("Content-Type", "application/x-www-form-urlencoded")
    else:
        data = None if body is None else json.dumps(body).encode()
        if data is not None:
            hdrs.setdefault("Content-Type", "application/json")
    req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(req, timeout=TIMEOUT) as resp:
            raw = resp.read(MAX_BYTES + 1)
            status = resp.status
    except urllib.error.HTTPError as exc:
        raw = exc.read(MAX_BYTES + 1)
        status = exc.code
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise ConnectorError(f"servizio non raggiungibile: {exc}") from exc
    if len(raw) > MAX_BYTES:
        raise ConnectorError("risposta troppo grande, troncata dal limite di sicurezza")
    try:
        return status, json.loads(raw.decode("utf-8", errors="replace") or "null")
    except json.JSONDecodeError:
        return status, {"testo": raw.decode("utf-8", errors="replace")[:2000]}


@dataclass(frozen=True)
class Action:
    name: str
    description: str
    write: bool = False                    # True: richiede sempre conferma
    params: Mapping[str, str] = field(default_factory=dict)   # nome -> descrizione
    required: tuple[str, ...] = ()


class Connector:
    """Un servizio esterno. Le sottoclassi definiscono `actions` e `_run`."""
    name: str = ""
    label: str = ""
    free_note: str = "API gratuita"
    token_env: str = ""                    # es. ATLAS_GITHUB_TOKEN
    extra_env: tuple[str, ...] = ()        # variabili non segrete richieste (URL)
    actions: Mapping[str, Action] = {}

    def token(self, env: Mapping[str, str] | None = None) -> str | None:
        e = os.environ if env is None else env
        value = (e.get(self.token_env) or "").strip()
        return value or None

    def configured(self, env: Mapping[str, str] | None = None) -> bool:
        return self.token(env) is not None

    def call(self, action: str, args: dict[str, Any], *,
             http: HttpTransport | None = None,
             env: Mapping[str, str] | None = None,
             allow_write: bool = False) -> Any:
        spec = self.actions.get(action)
        if spec is None:
            raise ConnectorError(
                f"azione sconosciuta per {self.name}: {action}. "
                f"Disponibili: {', '.join(sorted(self.actions))}")
        if spec.write and not allow_write:
            raise ConnectorError(f"{self.name}.{action} e' una scrittura: usa connector_write")
        if not spec.write and allow_write:
            raise ConnectorError(f"{self.name}.{action} e' una lettura: usa connector_read")
        missing = [k for k in spec.required if args.get(k) in (None, "")]
        if missing:
            raise ConnectorError(f"argomenti mancanti: {', '.join(missing)}")
        token = self.token(env)
        if token is None:
            raise ConnectorError(
                f"{self.label} non collegato: metti {self.token_env} nel file .env "
                "(vedi docs/CONNECTORS.md), poi riprova.")
        return self._run(action, args, token, http or urllib_transport,
                         os.environ if env is None else env)

    def _run(self, action: str, args: dict[str, Any], token: str,
             http: HttpTransport, env: Mapping[str, str]) -> Any:
        raise NotImplementedError

    # --- aiuti comuni ---
    @staticmethod
    def ok(status: int, body: Any, what: str) -> Any:
        if status >= 400:
            hint = ""
            if status in (401, 403):
                hint = " (token non valido o senza permessi)"
            raise ConnectorError(f"{what}: errore HTTP {status}{hint}")
        return body

    @staticmethod
    def check(value: Any, pattern: str, what: str) -> str:
        text = str(value)
        if not re.fullmatch(pattern, text):
            raise ConnectorError(f"{what} non valido: {text!r}")
        return text

    @staticmethod
    def limit(args: dict[str, Any], default: int = 10, cap: int = 50) -> int:
        try:
            n = int(args.get("limit", default))
        except (TypeError, ValueError):
            n = default
        return max(1, min(n, cap))

"""Modi di permesso (spec sez. 4): ask (default), auto-safe, yolo.

Regole fisse, qualunque sia il modo:
- blocklist (safety.is_blocked): SEMPRE negato, anche in yolo;
- fuori dal workspace: SEMPRE da approvare esplicitamente;
- i file dello strato di sicurezza non si toccano (hard limit self-improving:
  la scrittura su app/agent/{safety,permissions}.py e' vietata ai tool).
"""
from __future__ import annotations

import re
from enum import Enum
from pathlib import Path
from typing import Any

from .controls import CONTROLS, admin_denied
from .execsafe import validate as validate_command
from .safety import is_blocked, resolve_in_workspace
from .tools import TOOLS_BY_NAME, _is_protected_path

# Strato di sicurezza: TUTTO app/agent/ + agent_cli.py read-only per gli
# strumenti dell'agente (spec sez. 8, hard limit): safety, permissions,
# execsafe, seal, loop, tools - chi applica il confine non puo' riscriverlo.
PROTECTED_PARTS = ("app/agent/", "app/agent_cli.py", "/.git/")

# .env mai in pasto ai tool (spec sez. 6: mai eco di chiavi o .env). Il token
# deve essere esattamente ".env": .env.example resta leggibile.
_ENV_TOKEN = re.compile(r"(?<![\w.\-/])\.env(?![\w.\-])")


class Mode(Enum):
    ASK = "ask"            # default: conferma ogni azione shell e di scrittura
    AUTO_SAFE = "auto-safe"  # letture automatiche, il resto chiede
    YOLO = "yolo"          # nessuna conferma (esplicito, mai default)


class Decision(Enum):
    RUN = "run"        # esegui senza chiedere
    ASK = "ask"        # chiedi conferma all'utente
    DENY = "deny"      # vietato sempre (blocklist, file protetti)


def parse_mode(text: str) -> Mode:
    for mode in Mode:
        if mode.value == text.strip().lower():
            return mode
    raise ValueError(f"modo sconosciuto: {text!r} (ask, auto-safe, yolo)")


def _is_protected(workspace: Path, path: str) -> bool:
    target, _ = resolve_in_workspace(workspace, path)
    norm = str(target).replace("\\", "/")
    return any(part in norm for part in PROTECTED_PARTS)


def _touches_protected(command: str) -> str | None:
    """Comandi shell che puntano a file protetti o a .env: motivo o None."""
    norm = command.replace("\\", "/").lower()
    for part in PROTECTED_PARTS:
        if part in norm:
            return f"il comando tocca {part}: strato di sicurezza read-only"
    if _ENV_TOKEN.search(norm):
        return "il comando tocca .env: mai in lettura/scrittura per i tool"
    return None


def _shell_path_escape(command: str, workspace: Path) -> bool:
    """Euristica: il comando cita percorsi fuori dal workspace (assoluti o
    con ..). NON e' contenimento: cwd non imprigiona una shell. Serve per
    chiedere conferma esplicita in yolo; nei modi ask/auto-safe ogni shell
    la chiede gia'. URL e flag non contano come percorsi."""
    base = str(workspace).lower()
    for token in command.replace('"', " ").replace("'", " ").split():
        low = token.lower()
        if "://" in low or low.startswith("-"):
            continue
        if ".." in token:
            return True
        if low.startswith("/") and not low.startswith(base):
            return True
    return False


def decide(mode: Mode, tool_name: str, args: dict[str, Any],
           workspace: Path) -> tuple[Decision, str]:
    """Ritorna (decisione, motivo). La motivazione finisce nel log azioni."""
    if tool_name not in TOOLS_BY_NAME:
        return Decision.DENY, f"strumento sconosciuto: {tool_name}"

    if tool_name == "shell":
        command = str(args.get("command", ""))
        reason = is_blocked(command)
        if reason:
            return Decision.DENY, f"blocklist: {reason}"
        protected = _touches_protected(command)
        if protected:
            return Decision.DENY, protected
        # Superficie ristretta: validazione strutturale PRIMA dell'esecuzione.
        check = validate_command(command, workspace,
                                 resolve_in_workspace, _is_protected_path)
        if not check.ok:
            return Decision.DENY, check.reason
        if check.outside_paths:
            # Fuori workspace: approvazione esplicita del SINGOLO comando in
            # ogni modo (yolo compreso); non sblocca nient'altro.
            return Decision.ASK, ("comando con percorsi fuori dal workspace "
                                  f"({', '.join(check.outside_paths)}): "
                                  "approvi questo comando specifico?")

    # --- modo admin sul PC reale: SEMPRE conferma (anche con mode=yolo), tranne
    # yolo-admin scelto da Fred; lista nera e dischi protetti negati sempre.
    if tool_name in ("admin_shell", "admin_write", "admin_rollback"):
        if not CONTROLS.admin:
            return Decision.DENY, ("modo admin spento: lo accende solo Fred con /admin on "
                                   "(CLI o web UI locale)")
        if tool_name == "admin_shell":
            why = admin_denied(str(args.get("command", "")), CONTROLS.protected,
                               strict=CONTROLS.yolo_admin)
        elif tool_name == "admin_write":
            why = admin_denied("touch " + str(args.get("path", "")), CONTROLS.protected)
        else:
            why = None
        if why:
            return Decision.DENY, why
        if CONTROLS.yolo_admin:
            return Decision.RUN, "yolo-admin (scelto da te per questa sessione)"
        return Decision.ASK, "MODO ADMIN sul tuo PC: confermi questa azione?"

    # --- computer isolato: libero ma solo se acceso da Fred.
    if tool_name in ("sandbox_shell", "sandbox_gui", "sandbox_screenshot"):
        if not CONTROLS.sandbox:
            return Decision.DENY, "computer isolato spento: lo accende Fred con /sandbox on"
        return Decision.RUN, "computer isolato: confinato, nessun accesso ai tuoi file"

    # --- schermo reale: solo con l'interruttore; in ask/auto-safe ogni cattura
    # viene mostrata e confermata.
    if tool_name == "screen_look":
        if not CONTROLS.screen:
            return Decision.DENY, "visione dello schermo spenta: la accende Fred con /vision screen on"
        if mode is Mode.YOLO:
            return Decision.RUN, "yolo: schermata su tua richiesta"
        return Decision.ASK, "catturo una schermata del tuo PC: confermi?"

    if tool_name in ("write_file", "read_file", "read_document", "ocr_image", "describe_image",
                     "speech_to_text"):
        path = str(args.get("path", ""))
        if _is_protected(workspace, path):
            return Decision.DENY, "file dello strato di sicurezza: read-only per l'agente"
        if _ENV_TOKEN.search(path.replace("\\", "/").lower()):
            return Decision.DENY, ".env mai in lettura/scrittura per i tool"

    # Fuori dal workspace: serve approvazione esplicita in OGNI modo.
    for key in ("path",):
        if key in args:
            _, inside = resolve_in_workspace(workspace, str(args[key]))
            if not inside:
                return Decision.ASK, "fuori dal workspace: serve la tua approvazione"

    # --- collegare/scollegare servizi: elencare e vedere lo stato e' libero; creare un link
    # segreti o scollegare chiede conferma (in yolo no).
    if tool_name == "connect_service":
        if str(args.get("action", "list")).lower() in ("list", "status"):
            return Decision.RUN, "stato dei servizi: sola lettura"
        if mode is Mode.YOLO:
            return Decision.RUN, "yolo: collegamento servizio su tua richiesta"
        return Decision.ASK, "creo un link sicuro monouso per il servizio (o lo scollego): confermi?"

    # --- appunti: possono contenere password o dati privati.
    if tool_name == "clipboard_read":
        return (Decision.RUN, "yolo: appunti su tua richiesta") if mode is Mode.YOLO else \
            (Decision.ASK, "leggo gli appunti del tuo PC: confermi?")

    # --- immagine/voce che mandano testo fuori dal PC solo se Fred ha acceso il cloud.
    if tool_name == "connector_write":
        # Scrittura su un servizio esterno. Modo autonomia (config/autonomy.json,
        # default autonomous, spegni con /autonomy off): le azioni dell'elenco
        # partono da sole, con coda di uscita, tetto e registro. Altrimenti conferma.
        from . import autonomy
        key = (str(args.get("service", "")), str(args.get("action", "")))
        amode = autonomy.mode()
        if amode == "off" and key in autonomy.SEND_ACTIONS:
            return Decision.DENY, "autonomia spenta: niente invii (/autonomy on da CLI)"
        if amode == "autonomous" and key in autonomy.AUTONOMOUS_WRITES:
            return Decision.RUN, "autonomia accesa: agisco da solo (guardrail attivi)"
        return Decision.ASK, "scrittura su un servizio esterno: serve la tua conferma"

    if mode is Mode.YOLO:
        if tool_name == "shell" and _shell_path_escape(
                str(args.get("command", "")), workspace):
            return Decision.ASK, "yolo: il comando cita percorsi fuori dal workspace"
        return Decision.RUN, "yolo: nessuna conferma"
    # ask e auto-safe coincidono qui: letture libere, scritture/shell chiedono
    # (spec sez. 4: ask conferma ogni azione shell e di scrittura; auto-safe
    # esegue da solo solo le letture).
    if TOOLS_BY_NAME[tool_name].read_only:
        return Decision.RUN, f"{mode.value}: azione di sola lettura"
    return Decision.ASK, f"{mode.value}: azione {tool_name} da confermare"

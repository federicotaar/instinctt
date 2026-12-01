"""Instinctt come servizio in background: `instinctt start|stop|restart|status|open|logs|enable|disable`.

Nessuna finestra: il server locale gira sempre (Linux: servizio systemd utente avviato al login;
macOS: launchd; Windows: Task Scheduler) e la dashboard si apre nel browser su 127.0.0.1.
Il comando e' lo stesso binario del backend: `atlas-backend service <comando>`.

Stato di verifica: la logica e' provata con test che simulano systemctl/launchctl/schtasks, la rete e il browser.
Su macOS e Windows NON e' stata provata su una macchina vera.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

APP_ID = "com.fredrichlabs.atlas"          # identificatore dell'app (invariato dopo la rinomina)
UNIT = "instinctt"
LABEL = "com.fredrichlabs.instinctt"
TASK = "Instinctt"
DEFAULT_PORT = 8100
PORTS = (8000, 8100, 8101, 8102, 8103, 8104, 8105, 8106, 8107, 8108)
SYSTEM_UNIT = Path("/usr/lib/systemd/user/instinctt.service")

HELP = """Uso: instinctt <comando>
  start      avvia Instinctt in background (se non e' gia' attivo)
  stop       lo ferma
  restart    stop + start
  status     dice se e' attivo, dove e' la dashboard e se parte al login
  open       apre la dashboard nel browser (avvia il servizio se serve)
  logs       ultime righe del registro
  upgrade    aggiorna il codice all'ultima versione da GitHub e riavvia
  enable     parte da solo al login (e lo avvia ora)
  disable    non parte piu' al login (non lo ferma)
"""

_RUN = None      # hook test: (argv, timeout) -> (rc, out)
_HEALTH = None   # hook test: (port) -> dict | None
_OPEN = None     # hook test: (url) -> None
_SLEEP = time.sleep


def _platform() -> str:
    if sys.platform.startswith("win"):
        return "windows"
    if sys.platform == "darwin":
        return "macos"
    return "linux"


def data_dir() -> Path:
    """Stessa cartella dati dell'app desktop: niente dati persi passando al servizio."""
    env = os.environ.get("ATLAS_DESKTOP_DATA_DIR")
    if env:
        return Path(env)
    home = Path.home()
    p = _platform()
    if p == "windows":
        return Path(os.environ.get("APPDATA", str(home / "AppData" / "Roaming"))) / APP_ID
    if p == "macos":
        return home / "Library" / "Application Support" / APP_ID
    return Path(os.environ.get("XDG_DATA_HOME", str(home / ".local" / "share"))) / APP_ID


def log_path() -> Path:
    return data_dir() / "instinctt.log"


def service_port() -> int:
    try:
        return int(os.environ.get("ATLAS_SERVICE_PORT", DEFAULT_PORT))
    except ValueError:
        return DEFAULT_PORT


def exe_command() -> list[str]:
    """Come rilanciare questo programma: il binario impacchettato oppure python + desktop_main."""
    if getattr(sys, "frozen", False):
        return [sys.executable]
    return [sys.executable, str(Path(__file__).resolve().parent.parent / "desktop_main.py")]


def run(argv: list[str], timeout: float = 20) -> tuple[int, str]:
    if _RUN is not None:
        return _RUN(argv, timeout)
    try:
        p = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except (OSError, subprocess.TimeoutExpired) as e:
        return 127, str(e)


def health(port: int) -> dict | None:
    if _HEALTH is not None:
        return _HEALTH(port)
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=1.5) as r:
            d = json.loads(r.read().decode())
        return d if d.get("app") == "atlas" and d.get("api") == "v1" else None
    except Exception:  # noqa: BLE001
        return None


def find_instance() -> tuple[int, dict] | None:
    """Istanza Instinctt gia' attiva (porta del servizio per prima)."""
    for port in dict.fromkeys((service_port(), *PORTS)):
        d = health(port)
        if d:
            return port, d
    return None


def wait_up(timeout: float = 30.0) -> tuple[int, dict] | None:
    for _ in range(max(1, int(timeout / 0.5))):
        inst = find_instance()
        if inst:
            return inst
        _SLEEP(0.5)
    return find_instance()


def open_browser(url: str) -> None:
    if _OPEN is not None:
        _OPEN(url)
        return
    p = _platform()
    if p == "windows":
        subprocess.Popen(["cmd", "/C", "start", "", url], creationflags=0x08000000)
    elif p == "macos":
        subprocess.Popen(["open", url])
    else:
        subprocess.Popen(["xdg-open", url], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _env() -> dict[str, str]:
    return {"ATLAS_PORT": str(service_port()), "ATLAS_DESKTOP_DATA_DIR": str(data_dir())}


# ---------------------------------------------------------------- Linux (systemd utente) ----------

def user_unit_path() -> Path:
    return Path(os.environ.get("XDG_CONFIG_HOME", str(Path.home() / ".config"))) / "systemd" / "user" / f"{UNIT}.service"


def unit_text(cmd: list[str]) -> str:
    quoted = " ".join(f'"{c}"' if " " in c else c for c in [*cmd, "service", "run"])
    return (
        "[Unit]\nDescription=Instinctt (assistente locale)\nAfter=network-online.target\n\n"
        f"[Service]\nType=simple\nExecStart={quoted}\n"
        f"Environment=ATLAS_PORT={service_port()}\n"
        "Environment=ATLAS_DESKTOP_DATA_DIR=%h/.local/share/" + APP_ID + "\n"
        "Restart=on-failure\nRestartSec=5\n\n[Install]\nWantedBy=default.target\n"
    )


def systemd_user_ok() -> bool:
    rc, _ = run(["systemctl", "--user", "show-environment"], 5)
    return rc == 0


def linux_unit_installed() -> bool:
    return SYSTEM_UNIT.exists() or user_unit_path().exists()


def linux_ensure_unit() -> None:
    if SYSTEM_UNIT.exists() or user_unit_path().exists():
        return
    path = user_unit_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(unit_text(exe_command()))
    run(["systemctl", "--user", "daemon-reload"])


def spawn_detached() -> int:
    """Senza systemd (container, WSL, sessioni minime): processo staccato con registro e pidfile."""
    data_dir().mkdir(parents=True, exist_ok=True)
    env = {**os.environ, **_env(), "ATLAS_SERVICE": "1"}
    log = open(log_path(), "ab")  # noqa: SIM115 - resta aperto per il figlio
    kwargs: dict = {"env": env, "stdout": log, "stderr": log, "stdin": subprocess.DEVNULL}
    if _platform() == "windows":
        kwargs["creationflags"] = 0x00000008 | 0x08000000  # DETACHED_PROCESS | CREATE_NO_WINDOW
    else:
        kwargs["start_new_session"] = True
    if _RUN is not None:
        rc, _ = _RUN([*exe_command(), "service", "run"], 0)
        return rc
    proc = subprocess.Popen([*exe_command(), "service", "run"], **kwargs)
    (data_dir() / "instinctt.pid").write_text(str(proc.pid))
    return 0


# ---------------------------------------------------------------- macOS (launchd) --------------

def plist_path() -> Path:
    return Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"


def plist_text(cmd: list[str]) -> str:
    args = "".join(f"<string>{c}</string>" for c in [*cmd, "service", "run"])
    env = "".join(f"<key>{k}</key><string>{v}</string>" for k, v in _env().items())
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" '
        '"http://www.apple.com/DTDs/PropertyList-1.0.dtd">\n<plist version="1.0"><dict>'
        f"<key>Label</key><string>{LABEL}</string><key>ProgramArguments</key><array>{args}</array>"
        f"<key>EnvironmentVariables</key><dict>{env}</dict><key>RunAtLoad</key><true/>"
        f"<key>KeepAlive</key><true/><key>StandardOutPath</key><string>{log_path()}</string>"
        f"<key>StandardErrorPath</key><string>{log_path()}</string></dict></plist>\n"
    )


def _uid() -> int:
    return os.getuid() if hasattr(os, "getuid") else 0


# ---------------------------------------------------------------- comandi ---------------------

def autostart_enabled() -> bool | None:
    p = _platform()
    if p == "linux":
        rc, out = run(["systemctl", "--user", "is-enabled", UNIT], 5)
        word = out.strip().splitlines()[0] if out.strip() else ""
        if word in ("enabled", "enabled-runtime", "static", "alias"):
            return True
        return False if word in ("disabled", "masked") or (rc != 0 and "not-found" in out) else None
    if p == "macos":
        return plist_path().exists()
    rc, _ = run(["schtasks", "/Query", "/TN", TASK], 10)
    return rc == 0


def cmd_enable() -> str:
    p = _platform()
    if p == "linux":
        if not systemd_user_ok():
            return ("systemd utente non disponibile in questa sessione: niente avvio automatico al login. "
                    "Puoi comunque usare `instinctt start`.")
        linux_ensure_unit()
        rc, out = run(["systemctl", "--user", "enable", UNIT])
        return "partira' da solo al login" if rc == 0 else f"errore: {out.strip()[:200]}"
    if p == "macos":
        plist_path().parent.mkdir(parents=True, exist_ok=True)
        data_dir().mkdir(parents=True, exist_ok=True)
        plist_path().write_text(plist_text(exe_command()))
        return "partira' da solo al login (launchd)"
    cmd = " ".join(f'"{c}"' for c in [*exe_command(), "service", "run"])
    rc, out = run(["schtasks", "/Create", "/TN", TASK, "/SC", "ONLOGON", "/TR", cmd, "/F"], 20)
    return "partira' da solo al login (Utilita' di pianificazione)" if rc == 0 else f"errore: {out.strip()[:200]}"


def cmd_disable() -> str:
    p = _platform()
    if p == "linux":
        rc, out = run(["systemctl", "--user", "disable", UNIT])
        return "non partira' piu' al login" if rc == 0 else f"errore: {out.strip()[:200]}"
    if p == "macos":
        run(["launchctl", "bootout", f"gui/{_uid()}", str(plist_path())])
        plist_path().unlink(missing_ok=True)
        return "non partira' piu' al login"
    rc, out = run(["schtasks", "/Delete", "/TN", TASK, "/F"], 20)
    return "non partira' piu' al login" if rc == 0 else f"errore: {out.strip()[:200]}"


def _start_platform() -> str | None:
    """Avvia il servizio. Ritorna un errore in chiaro oppure None."""
    p = _platform()
    if p == "linux":
        if systemd_user_ok():
            linux_ensure_unit()
            rc, out = run(["systemctl", "--user", "start", UNIT])
            return None if rc == 0 else f"systemctl: {out.strip()[:200]}"
        return None if spawn_detached() == 0 else "avvio non riuscito"
    if p == "macos":
        if not plist_path().exists():
            plist_path().parent.mkdir(parents=True, exist_ok=True)
            data_dir().mkdir(parents=True, exist_ok=True)
            plist_path().write_text(plist_text(exe_command()))
        run(["launchctl", "bootstrap", f"gui/{_uid()}", str(plist_path())])
        rc, out = run(["launchctl", "kickstart", f"gui/{_uid()}/{LABEL}"])
        return None if rc == 0 else f"launchctl: {out.strip()[:200]}"
    return None if spawn_detached() == 0 else "avvio non riuscito"


def cmd_start() -> str:
    inst = find_instance()
    if inst:
        return f"gia' attivo: http://127.0.0.1:{inst[0]}/"
    err = _start_platform()
    if err:
        return f"errore: {err}"
    inst = wait_up()
    if not inst:
        return f"avviato ma non risponde entro 30s: guarda `instinctt logs` ({log_path()})"
    return f"attivo: http://127.0.0.1:{inst[0]}/"


def _quit_request(port: int) -> bool:
    try:
        req = urllib.request.Request(f"http://127.0.0.1:{port}/desktop/quit", method="POST",
                                     headers={"X-Instinctt-Quit": "1"})
        urllib.request.urlopen(req, timeout=3).read()
        return True
    except Exception:  # noqa: BLE001
        return False


def cmd_stop() -> str:
    inst = find_instance()
    if not inst:
        return "non era attivo"
    p = _platform()
    if p == "linux" and systemd_user_ok() and linux_unit_installed():
        run(["systemctl", "--user", "stop", UNIT])
    elif p == "macos" and plist_path().exists():
        run(["launchctl", "bootout", f"gui/{_uid()}/{LABEL}"])
    else:
        _quit_request(inst[0])
    for _ in range(20):
        if not health(inst[0]):
            return "fermato"
        _SLEEP(0.3)
    return "non si e' fermato: controlla `instinctt status`"


def cmd_status() -> str:
    inst = find_instance()
    auto = autostart_enabled()
    auto_txt = {True: "si'", False: "no", None: "non determinabile"}[auto]
    if not inst:
        return f"fermo. Avvio al login: {auto_txt}. Usa `instinctt start`."
    port, d = inst
    return f"attivo (versione {d.get('version', '?')}): http://127.0.0.1:{port}/ . Avvio al login: {auto_txt}."


def cmd_open() -> str:
    msg = cmd_start()
    inst = find_instance()
    if not inst:
        return msg
    open_browser(f"http://127.0.0.1:{inst[0]}/")
    return f"dashboard aperta nel browser: http://127.0.0.1:{inst[0]}/"


def cmd_logs() -> str:
    if _platform() == "linux" and systemd_user_ok() and linux_unit_installed():
        rc, out = run(["journalctl", "--user", "-u", UNIT, "-n", "100", "--no-pager"], 10)
        if rc == 0:
            return out.strip() or "(registro vuoto)"
    lp = log_path()
    if lp.is_file():
        return "\n".join(lp.read_text(errors="replace").splitlines()[-100:]) or "(registro vuoto)"
    return "(nessun registro ancora)"


COMMANDS = {"start": cmd_start, "stop": cmd_stop, "status": cmd_status, "open": cmd_open,
            "logs": cmd_logs, "enable": cmd_enable, "disable": cmd_disable}


def cmd_upgrade() -> str:
    from . import upgrade
    return upgrade.cmd_upgrade()


def main(argv: list[str]) -> int:
    """Ritorna il codice di uscita. `run` e' gestito dal chiamante (avvia il server in primo piano)."""
    if not argv or argv[0] in ("-h", "--help", "help"):
        print(HELP)
        return 0
    cmd = argv[0]
    if cmd == "upgrade":
        out = cmd_upgrade()
        return 1 if out.startswith("errore") else 0
    if cmd == "restart":
        print(cmd_stop())
        print(cmd_start())
        return 0
    if cmd == "install":
        print(cmd_enable())
        print(cmd_start())
        return 0
    fn = COMMANDS.get(cmd)
    if fn is None:
        print(f"comando sconosciuto: {cmd}\n{HELP}")
        return 2
    out = fn()
    print(out)
    return 1 if out.startswith("errore") else 0

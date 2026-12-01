"""`instinctt upgrade`: aggiorna il codice all'ultimo main e riavvia il servizio.

Stesse regole dell'installer (scripts/install.sh): tarball di GitHub, ambiente
Python aggiornato, dashboard ricostruita, cartella del codice sostituita solo a
lavoro finito. Dati, config, memoria e collegamenti NON si toccano: stanno
fuori da src/. Se qualcosa fallisce prima dello scambio, l'installazione
attuale resta com'era.

Uscita terminale curata (banner, colori ANSI, spinner, barra di avanzamento)
quando stdout e' un terminale; su log/pipe (no TTY, NO_COLOR, TERM=dumb) stampa
righe semplici. Solo libreria standard.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import urllib.request
from pathlib import Path

REPO = "federicotaar/instinctt"
MAX_DOWNLOAD = 400 * 1024 * 1024  # tetto di sicurezza sul tarball

# Hook per i test (stesso stile di service.py).
_URL_OPEN = None          # (url, timeout) -> risposta con .headers/.read()
_RUN = None               # (argv, cwd) -> (rc, output)
_FIND_INSTANCE = None     # () -> (port, dict) | None
_STOP = None              # () -> str
_START = None             # () -> str
_TTY = None               # forza pretty/plain nei test

BANNER = r"""
  ██╗███╗   ██╗███████╗████████╗██╗███╗   ██╗ ██████╗████████╗████████╗
  ██║████╗  ██║██╔════╝╚══██╔══╝██║████╗  ██║██╔════╝╚══██╔══╝╚══██╔══╝
  ██║██╔██╗ ██║███████╗   ██║   ██║██╔██╗ ██║██║        ██║      ██║
  ██║██║╚██╗██║╚════██║   ██║   ██║██║╚██╗██║██║        ██║      ██║
  ██║██║ ╚████║███████║   ██║   ██║██║ ╚████║╚██████╗   ██║      ██║
  ╚═╝╚═╝  ╚═══╝╚══════╝   ╚═╝   ╚═╝╚═╝  ╚═══╝ ╚═════╝   ╚═╝      ╚═╝
""".strip("\n")

_FRAMES = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"


class Ui:
    """Terminale curato se TTY, righe semplici altrove."""

    def __init__(self, out=None, pretty: bool | None = None):
        self.out = out if out is not None else sys.stdout
        if pretty is None:
            pretty = self._detect_pretty()
        self.pretty = pretty
        self._spin_stop: threading.Event | None = None
        self._spin_thread: threading.Thread | None = None

    def _detect_pretty(self) -> bool:
        if _TTY is not None:
            return _TTY
        if os.environ.get("NO_COLOR") or os.environ.get("TERM") == "dumb":
            return False
        try:
            if not self.out.isatty():
                return False
        except Exception:  # noqa: BLE001 - oggetto out qualsiasi nei test
            return False
        if sys.platform.startswith("win"):
            try:
                os.system("")  # abilita le sequenze VT sulla console Windows
            except Exception:  # noqa: BLE001 - mai bloccare per i colori
                return False
        return True

    def _c(self, code: str, text: str) -> str:
        return f"\x1b[{code}m{text}\x1b[0m" if self.pretty else text

    def cyan(self, t: str) -> str:
        return self._c("36;1", t)

    def green(self, t: str) -> str:
        return self._c("32;1", t)

    def red(self, t: str) -> str:
        return self._c("31;1", t)

    def dim(self, t: str) -> str:
        return self._c("2", t)

    def _w(self, text: str) -> None:
        print(text, file=self.out, flush=True)

    def banner(self) -> None:
        self._w(self.cyan(BANNER))
        self._w(self.dim("  aggiornamento dal ramo main di GitHub — dati e memoria al sicuro"))
        self._w("")

    def step(self, i: int, n: int, label: str) -> None:
        tag = self.cyan(f"[{i}/{n}]") if self.pretty else f"[{i}/{n}]"
        self._w(f"{tag} {label}")

    def info(self, msg: str) -> None:
        self._w(self.dim(f"      {msg}"))

    def done(self, msg: str) -> None:
        mark = self.green("  ✓ ") if self.pretty else "  OK "
        self._w(f"{mark}{msg}")

    def fail(self, msg: str) -> None:
        mark = self.red("  ✗ ") if self.pretty else "  ERRORE "
        self._w(f"{mark}{msg}")

    def spin_start(self, label: str) -> None:
        """Spinner animato durante un passo lungo (solo su TTY)."""
        if not self.pretty:
            self._w(f"      {label} ...")
            return
        self._spin_stop = threading.Event()

        def _run() -> None:
            i = 0
            while not self._spin_stop.is_set():
                frame = _FRAMES[i % len(_FRAMES)]
                print(f"\r\x1b[36m{frame}\x1b[0m {label}   ",
                      end="", file=self.out, flush=True)
                i += 1
                time.sleep(0.08)

        self._spin_thread = threading.Thread(target=_run, daemon=True)
        self._spin_thread.start()

    def spin_stop(self, ok: bool = True, note: str = "") -> None:
        if not self.pretty:
            if note:
                self._w(f"      {note}")
            return
        if self._spin_stop is not None:
            self._spin_stop.set()
            if self._spin_thread is not None:
                self._spin_thread.join(timeout=1)
        mark = self.green("✓") if ok else self.red("✗")
        print(f"\r{mark} {note}          ", file=self.out, flush=True)

    def progress(self, done: int, total: int | None) -> None:
        if not self.pretty:
            return  # in modalita' semplice non si riscrivono righe
        width = 26
        if total:
            frac = min(done / total, 1.0)
            fill = int(width * frac)
            bar = "█" * fill + "░" * (width - fill)
            line = (f"\r      {self.cyan(bar)} {frac * 100:5.1f}%  "
                    f"({done / 1e6:.1f}/{total / 1e6:.1f} MB)")
        else:
            line = f"\r      {done / 1e6:.1f} MB scaricati..."
        print(line, end="", file=self.out, flush=True)

    def progress_end(self) -> None:
        if self.pretty:
            print("", file=self.out, flush=True)


class UpgradeError(Exception):
    pass


# --- passi dell'aggiornamento ---------------------------------------------------

def find_root() -> Path | None:
    """Radice dell'installazione (quella di install.sh): venv/ e src/ devono esserci."""
    env = os.environ.get("INSTINCTT_HOME")
    root = Path(env) if env else Path(__file__).resolve().parents[3]
    venv_py = root / "venv" / ("Scripts/python.exe" if sys.platform.startswith("win")
                               else "bin/python")
    if (root / "src").is_dir() and venv_py.is_file():
        return root
    return None


def tarball_url() -> str:
    branch = os.environ.get("INSTINCTT_BRANCH", "main")
    return f"https://github.com/{REPO}/archive/refs/heads/{branch}.tar.gz"


def venv_python(root: Path) -> Path:
    if sys.platform.startswith("win"):
        return root / "venv" / "Scripts" / "python.exe"
    return root / "venv" / "bin" / "python"


def download(url: str, dest: Path, ui: Ui) -> int:
    """Scarica il tarball con barra di avanzamento e tetto byte. Ritorna i byte."""
    opener = _URL_OPEN or urllib.request.urlopen
    try:
        resp = opener(url, timeout=60)
    except Exception as exc:  # noqa: BLE001 - rete giu', URL errato, TLS...
        raise UpgradeError(f"scaricamento fallito: {type(exc).__name__}") from exc
    total = None
    try:
        total = int(resp.headers.get("Content-Length") or 0) or None
    except Exception:  # noqa: BLE001 - intestazione qualsiasi
        total = None
    done = 0
    with open(dest, "wb") as fh:
        while True:
            chunk = resp.read(262144)
            if not chunk:
                break
            done += len(chunk)
            if done > MAX_DOWNLOAD:
                raise UpgradeError(
                    f"scaricamento oltre il limite di {MAX_DOWNLOAD // 2**20} MB")
            fh.write(chunk)
            ui.progress(done, total)
    ui.progress_end()
    return done


def extract(tar_path: Path, dest: Path) -> None:
    """Estrae il tarball di GitHub (una sola cartella radice) dentro dest, senza
    la radice. filter='data': niente path traversal o file speciali."""
    dest.mkdir(parents=True, exist_ok=True)
    with tarfile.open(tar_path) as tar:
        with tempfile.TemporaryDirectory(dir=dest.parent) as raw:
            tar.extractall(raw, filter="data")
            roots = list(Path(raw).iterdir())
            if len(roots) != 1 or not roots[0].is_dir():
                raise UpgradeError("tarball inatteso: nessuna cartella radice unica")
            for item in roots[0].iterdir():
                shutil.move(str(item), dest / item.name)


def pip_install(root: Path, src_backend: Path, ui: Ui) -> None:
    runner = _RUN or _default_run
    rc, out = runner([str(venv_python(root)), "-m", "pip", "install",
                      "--quiet", str(src_backend)], None)
    if rc != 0:
        raise UpgradeError(f"pip install fallito: {out.strip()[-300:]}")


def npm_build(src_frontend: Path) -> None:
    npm = shutil.which("npm") or shutil.which("npm.cmd")
    if not npm:
        raise UpgradeError("npm non trovato: serve Node.js 18+ per ricostruire "
                           "la dashboard (il codice nuovo resta parcheggiato, "
                           "l'installazione attuale non e' stata toccata)")
    runner = _RUN or _default_run
    rc, out = runner([npm, "ci", "--no-audit", "--no-fund", "--loglevel=error"],
                     str(src_frontend))
    if rc != 0:
        raise UpgradeError(f"npm ci fallito: {out.strip()[-300:]}")
    rc, out = runner([npm, "run", "build", "--silent"], str(src_frontend))
    if rc != 0:
        raise UpgradeError(f"build della dashboard fallita: {out.strip()[-300:]}")


def _default_run(argv: list[str], cwd: str | None) -> tuple[int, str]:
    proc = subprocess.run(argv, cwd=cwd, capture_output=True, text=True,
                          timeout=1800)
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def read_version(src: Path) -> str:
    init = src / "backend" / "app" / "__init__.py"
    try:
        for line in init.read_text().splitlines():
            if line.startswith("__version__"):
                return line.split("=", 1)[1].strip().strip('"\'')
    except OSError:
        pass
    return "?"


def swap(root: Path) -> None:
    """Scambia src.new con src (src finisce in src.old). Rollback se fallisce."""
    src, new, old = root / "src", root / "src.new", root / "src.old"
    if old.exists():
        shutil.rmtree(old)
    moved = False
    try:
        src.rename(old)
        moved = True
        new.rename(src)
    except OSError as exc:
        if moved and not src.exists():
            old.rename(src)  # rollback: tutto com'era
        raise UpgradeError(f"sostituzione del codice fallita: {exc}") from exc
    shutil.rmtree(old, ignore_errors=True)


def restart_if_running(ui: Ui) -> str:
    from . import service
    find = _FIND_INSTANCE or service.find_instance
    if not find():
        return "servizio non attivo: avvialo con `instinctt open`"
    stop = _STOP or service.cmd_stop
    start = _START or service.cmd_start
    stop()
    msg = start()
    return f"servizio riavviato ({msg})"


def cmd_upgrade() -> str:
    ui = Ui()
    ui.banner()
    root = find_root()
    if root is None:
        ui.fail("installazione non trovata")
        return ("errore: non trovo un'installazione esistente (venv/ e src/). "
                "Installa prima con: curl -fsSL https://raw.githubusercontent.com/"
                f"{REPO}/main/scripts/install.sh | sh")
    steps = 6
    try:
        ui.step(1, steps, "Scarico il codice nuovo da GitHub")
        tar_path = root / "src.tar.gz"
        size = download(tarball_url(), tar_path, ui)
        ui.done(f"scaricati {size / 1e6:.1f} MB ({REPO})")

        ui.step(2, steps, "Estraggo in una cartella a parte (quella attuale resta intatta)")
        extract(tar_path, root / "src.new")
        tar_path.unlink(missing_ok=True)
        version = read_version(root / "src.new")
        ui.done(f"pronta la versione {version}")

        ui.step(3, steps, "Aggiorno l'ambiente Python")
        ui.spin_start("pip install")
        try:
            pip_install(root, root / "src.new" / "backend", ui)
        except UpgradeError:
            ui.spin_stop(ok=False, note="pip install fallito")
            raise
        ui.spin_stop(note="ambiente Python aggiornato")

        ui.step(4, steps, "Ricostruisco la dashboard (npm, puo' richiedere minuti)")
        ui.spin_start("npm ci + build")
        try:
            npm_build(root / "src.new" / "frontend")
        except UpgradeError:
            ui.spin_stop(ok=False, note="build dashboard fallita")
            raise
        ui.spin_stop(note="dashboard ricostruita")

        ui.step(5, steps, "Sostituisco il codice")
        swap(root)
        ui.done(f"codice alla versione {version}")

        ui.step(6, steps, "Riavvio il servizio")
        msg = restart_if_running(ui)
        ui.done(msg)

        ui._w("")
        ui._w(ui.green(f"  ✦ Instinctt {version} installato. Buon lavoro, Fred."))
        return f"aggiornato alla versione {version}"
    except UpgradeError as exc:
        ui.fail(str(exc))
        # Pulizia: il codice parcheggiato non resta in giro; src/ non e'
        # mai stato toccato (lo scambio e' il penultimo passo).
        shutil.rmtree(root / "src.new", ignore_errors=True)
        (root / "src.tar.gz").unlink(missing_ok=True)
        return f"errore: {exc}"

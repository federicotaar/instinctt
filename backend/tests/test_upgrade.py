"""Test di `instinctt upgrade`: logica vera, rete e processi simulati dove serve.

Il download e' provato contro un server HTTP vero su loopback; pip/npm/systemd
sono sostituiti dagli hook del modulo (_RUN, _FIND_INSTANCE, _STOP, _START).
La grafica del terminale e' testata sui contenuti (ANSI solo in modo pretty).
"""
import io
import tarfile
from pathlib import Path

import pytest

from app import upgrade as up


@pytest.fixture(autouse=True)
def _reset_hooks():
    up._URL_OPEN = None
    up._RUN = None
    up._FIND_INSTANCE = None
    up._STOP = None
    up._START = None
    up._TTY = None
    yield
    up._URL_OPEN = None
    up._RUN = None
    up._FIND_INSTANCE = None
    up._STOP = None
    up._START = None
    up._TTY = None


def _ui(pretty: bool):
    out = io.StringIO()
    return up.Ui(out=out, pretty=pretty), out


# --- grafica del terminale ----------------------------------------------------

def test_ui_plain_has_no_ansi():
    ui, out = _ui(pretty=False)
    ui.banner()
    ui.step(1, 6, "Scarico")
    ui.spin_start("pip install")
    ui.spin_stop(note="ambiente aggiornato")
    ui.progress(100, 200)
    ui.progress_end()
    ui.done("fatto")
    ui.fail("rotto")
    text = out.getvalue()
    assert "\x1b[" not in text
    assert "Instinctt" in text or "██" in text  # banner presente anche semplice
    assert "[1/6] Scarico" in text
    assert "OK fatto" in text
    assert "ERRORE rotto" in text


def test_ui_pretty_has_ansi_and_spinner():
    ui, out = _ui(pretty=True)
    ui.banner()
    ui.step(2, 6, "Estraggo")
    ui.spin_start("pip install")
    ui.spin_stop(note="ok")
    ui.progress(50, 100)
    ui.progress_end()
    ui.done("fatto")
    text = out.getvalue()
    assert "\x1b[36" in text           # ciano
    assert "\x1b[32" in text           # verde del check
    assert "✓" in text
    assert "█" in text and "░" in text  # barra di avanzamento
    assert "[2/6]" in text and "Estraggo" in text


def test_ui_no_color_env(monkeypatch):
    monkeypatch.setenv("NO_COLOR", "1")
    ui = up.Ui(out=io.StringIO())
    assert ui.pretty is False


def test_ui_non_tty_is_plain():
    assert up.Ui(out=io.StringIO()).pretty is False  # StringIO non e' un TTY


# --- download (server HTTP vero su loopback) -----------------------------------

@pytest.fixture()
def http_server():
    import http.server
    import threading

    class _Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            if self.path == "/repo.tar.gz":
                body = b"tarball-finto" * 1000
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
            else:
                self.send_response(404)
                self.send_header("Content-Length", "0")
                self.end_headers()

    server = http.server.HTTPServer(("127.0.0.1", 0), _Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server
    server.shutdown()


def test_download_real_server(tmp_path, http_server):
    port = http_server.server_address[1]
    ui, out = _ui(pretty=True)
    dest = tmp_path / "x.tar.gz"
    size = up.download(f"http://127.0.0.1:{port}/repo.tar.gz", dest, ui)
    assert size == 13_000
    assert dest.read_bytes() == b"tarball-finto" * 1000
    assert "%" in out.getvalue()  # barra percentuale


def test_download_http_error(tmp_path, http_server):
    port = http_server.server_address[1]
    ui, _ = _ui(pretty=False)
    with pytest.raises(up.UpgradeError, match="scaricamento fallito"):
        up.download(f"http://127.0.0.1:{port}/manca", tmp_path / "x", ui)


# --- extract (tar vero) ---------------------------------------------------------

def _make_tar(path: Path, files: dict, top: str = "instinctt-main"):
    with tarfile.open(path, "w:gz") as tar:
        for name, content in files.items():
            data = content.encode()
            info = tarfile.TarInfo(f"{top}/{name}")
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))


def test_extract_strips_top_dir(tmp_path):
    tar_path = tmp_path / "r.tar.gz"
    _make_tar(tar_path, {"backend/app/__init__.py": "__version__ = \"9.9.9\"\n",
                         "frontend/package.json": "{}"})
    dest = tmp_path / "src.new"
    up.extract(tar_path, dest)
    assert (dest / "backend" / "app" / "__init__.py").is_file()
    assert (dest / "frontend" / "package.json").is_file()
    assert not (dest / "instinctt-main").exists()


def test_extract_rejects_traversal(tmp_path):
    tar_path = tmp_path / "evil.tar.gz"
    with tarfile.open(tar_path, "w:gz") as tar:
        info = tarfile.TarInfo("instinctt-main/../../etc/cron.d/x")
        info.size = 1
        tar.addfile(info, io.BytesIO(b"x"))
    with pytest.raises(Exception):  # noqa: B017 - tarfile rifiuta il percorso (filter=data)
        up.extract(tar_path, tmp_path / "out")
    assert not (tmp_path / "etc").exists()


# --- swap -----------------------------------------------------------------------

def test_swap_replaces_src(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "vecchio.txt").write_text("v1")
    (tmp_path / "src.new").mkdir()
    (tmp_path / "src.new" / "nuovo.txt").write_text("v2")
    up.swap(tmp_path)
    assert (tmp_path / "src" / "nuovo.txt").read_text() == "v2"
    assert not (tmp_path / "src" / "vecchio.txt").exists()
    assert not (tmp_path / "src.old").exists()
    assert not (tmp_path / "src.new").exists()


def test_swap_rollback_on_failure(tmp_path, monkeypatch):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "vecchio.txt").write_text("v1")
    (tmp_path / "src.new").mkdir()
    orig_rename = Path.rename

    def _boom(self, target):
        if self.name == "src.new":
            raise OSError("disco pieno (simulato)")
        return orig_rename(self, target)

    monkeypatch.setattr(Path, "rename", _boom)
    with pytest.raises(up.UpgradeError, match="sostituzione"):
        up.swap(tmp_path)
    assert (tmp_path / "src" / "vecchio.txt").read_text() == "v1"  # tutto com'era


# --- passi esterni (pip, npm) ----------------------------------------------------

def test_pip_install_failure_reports_output(tmp_path):
    up._RUN = lambda argv, cwd: (1, "erno space left on device")
    ui, _ = _ui(pretty=False)
    with pytest.raises(up.UpgradeError, match="pip install fallito"):
        up.pip_install(tmp_path, tmp_path / "backend", ui)


def test_npm_missing(monkeypatch, tmp_path):
    monkeypatch.setattr(up.shutil, "which", lambda name: None)
    with pytest.raises(up.UpgradeError, match="npm non trovato"):
        up.npm_build(tmp_path / "frontend")


def test_npm_build_failure(tmp_path):
    up._RUN = lambda argv, cwd: (1, "BUILD FAILED")
    with pytest.raises(up.UpgradeError, match="npm ci fallito"):
        up.npm_build(tmp_path)


# --- flusso completo --------------------------------------------------------------

def _full_setup(tmp_path, http_server, version="3.1.0"):
    root = tmp_path / "home"
    (root / "src" / "backend").mkdir(parents=True)
    (root / "venv" / "bin").mkdir(parents=True)
    (root / "venv" / "bin" / "python").write_text("")
    (root / "src" / "backend" / "keep.me").write_text("vecchio")

    tar_path = tmp_path / "repo.tar.gz"
    _make_tar(tar_path, {
        "backend/app/__init__.py": f'__version__ = "{version}"\n',
        "backend/desktop_main.py": "# nuovo\n",
        "frontend/package.json": "{}",
    })
    body = tar_path.read_bytes()

    import http.server
    import threading

    class _Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    server = http.server.HTTPServer(("127.0.0.1", 0), _Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return root, server


def test_cmd_upgrade_full_flow(tmp_path, monkeypatch):
    root, server = _full_setup(tmp_path, None)
    port = server.server_address[1]
    monkeypatch.setenv("INSTINCTT_HOME", str(root))
    monkeypatch.setenv("INSTINCTT_BRANCH", "main")
    monkeypatch.setattr(up, "tarball_url", lambda: f"http://127.0.0.1:{port}/repo.tar.gz")
    calls = []
    up._RUN = lambda argv, cwd: (calls.append((argv[1] if len(argv) > 1 else argv[0],
                                               cwd)) or (0, "ok"))
    up._FIND_INSTANCE = lambda: (8100, {"version": "3.0.5"})
    stopped = []
    started = []
    up._STOP = lambda: stopped.append(1) or "fermato"
    up._START = lambda: started.append(1) or "attivo: http://127.0.0.1:8100/"
    up._TTY = False

    out = up.cmd_upgrade()
    server.shutdown()

    assert "aggiornato alla versione 3.1.0" in out
    # codice sostituito
    assert (root / "src" / "backend" / "app" / "__init__.py").read_text().strip() == \
        '__version__ = "3.1.0"'
    assert not (root / "src" / "backend" / "keep.me").exists()
    assert not (root / "src.new").exists() and not (root / "src.old").exists()
    # pip e npm chiamati nell'ordine giusto, sul codice NUOVO
    assert calls[0][0] == "-m"                      # python -m pip install
    assert calls[0][1] is None or "src.new" in calls[0][1]
    assert calls[1][0] == "ci"                      # npm ci
    assert "src.new" in (calls[1][1] or "")
    assert calls[2][0] == "run"                     # npm run build
    # servizio riavviato perche' era attivo
    assert stopped and started


def test_cmd_upgrade_service_not_running(tmp_path, monkeypatch):
    root, server = _full_setup(tmp_path, None)
    port = server.server_address[1]
    monkeypatch.setenv("INSTINCTT_HOME", str(root))
    monkeypatch.setattr(up, "tarball_url", lambda: f"http://127.0.0.1:{port}/x.tar.gz")
    up._RUN = lambda argv, cwd: (0, "ok")
    up._FIND_INSTANCE = lambda: None
    up._TTY = False
    out = up.cmd_upgrade()
    server.shutdown()
    assert "aggiornato" in out


def test_cmd_upgrade_download_fails_install_untouched(tmp_path, monkeypatch):
    root, server = _full_setup(tmp_path, None)
    port = server.server_address[1]
    monkeypatch.setenv("INSTINCTT_HOME", str(root))

    def _boom(url, timeout):
        raise OSError("rete giu' (simulata)")

    up._URL_OPEN = _boom
    up._TTY = False
    out = up.cmd_upgrade()
    server.shutdown()
    assert out.startswith("errore")
    assert (root / "src" / "backend" / "keep.me").read_text() == "vecchio"
    assert not (root / "src.new").exists()
    assert port > 0  # server usato o no, niente eccezioni sporche


def test_cmd_upgrade_no_install_found(tmp_path, monkeypatch):
    monkeypatch.setenv("INSTINCTT_HOME", str(tmp_path / "vuoto"))
    up._TTY = False
    out = up.cmd_upgrade()
    assert out.startswith("errore")
    assert "install.sh" in out


def test_read_version(tmp_path):
    (tmp_path / "backend" / "app").mkdir(parents=True)
    (tmp_path / "backend" / "app" / "__init__.py").write_text('__version__ = "4.2.0"\n')
    assert up.read_version(tmp_path) == "4.2.0"
    assert up.read_version(tmp_path / "manca") == "?"

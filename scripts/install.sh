#!/bin/sh
# Instinctt: installazione da sorgente con un solo comando, senza GitHub Releases.
#
#   curl -fsSL https://raw.githubusercontent.com/federicotaar/instinctt/main/scripts/install.sh | sh
#
# Serve: curl, tar, Python 3.12+ (con venv) e Node.js 18+ con npm.
# Scrive solo nella tua home: ~/.local/share/instinctt (codice e ambiente) e
# ~/.local/bin/instinctt (comando). Non usa sudo. Per aggiornare, rilancia lo stesso comando.
set -eu

REPO="federicotaar/instinctt"
BRANCH="${INSTINCTT_BRANCH:-main}"
ROOT="${INSTINCTT_HOME:-$HOME/.local/share/instinctt}"
BIN="${INSTINCTT_BIN:-$HOME/.local/bin}"

die() { echo "instinctt: $*" >&2; exit 1; }
need() { command -v "$1" >/dev/null 2>&1 || die "manca '$1'. $2"; }

need curl "Installalo con il gestore pacchetti (es. sudo apt install curl)."
need tar "Installalo con il gestore pacchetti."
need npm "Installa Node.js 18+ (es. sudo apt install nodejs npm)."

PY=""
for c in python3.13 python3.12 python3; do
    if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)' 2>/dev/null; then
        PY="$c"; break
    fi
done
[ -n "$PY" ] || die "serve Python 3.12 o piu' recente (es. sudo apt install python3 python3-venv)."
"$PY" -c 'import venv, ensurepip' 2>/dev/null || die "manca il modulo venv (es. sudo apt install python3-venv)."

echo "==> Scarico il codice ($REPO, ramo $BRANCH)"
mkdir -p "$ROOT"
TMP="$ROOT/src.new"
rm -rf "$TMP"; mkdir -p "$TMP"
curl -fsSL "https://github.com/$REPO/archive/refs/heads/$BRANCH.tar.gz" | tar -xz --strip-components=1 -C "$TMP"
rm -rf "$ROOT/src.old"
[ -d "$ROOT/src" ] && mv "$ROOT/src" "$ROOT/src.old"
mv "$TMP" "$ROOT/src"

echo "==> Ambiente Python e dipendenze"
[ -d "$ROOT/venv" ] || "$PY" -m venv "$ROOT/venv"
"$ROOT/venv/bin/pip" install --quiet --upgrade pip
"$ROOT/venv/bin/pip" install --quiet "$ROOT/src/backend"

echo "==> Dashboard (npm, ci' puo' richiedere qualche minuto)"
( cd "$ROOT/src/frontend" && npm ci --no-audit --no-fund --loglevel=error && npm run build --silent )

echo "==> Comando 'instinctt'"
mkdir -p "$BIN"
cat > "$BIN/instinctt" <<LAUNCHER
#!/bin/sh
# Comando \`instinctt\`: gestisce il servizio in background (start, stop, status, open, logs, enable, disable).
exec "$ROOT/venv/bin/python" "$ROOT/src/backend/desktop_main.py" service "\$@"
LAUNCHER
chmod +x "$BIN/instinctt"
rm -rf "$ROOT/src.old"

echo
echo "Instinctt e' installato. Avvialo con:  instinctt open"
case ":$PATH:" in *":$BIN:"*) ;; *) echo "Nota: $BIN non e' nel PATH. Usa $BIN/instinctt oppure aggiungilo al PATH." ;; esac
echo "Altri comandi: instinctt start | stop | status | logs | enable (parte al login) | disable"
echo "Nota: l'installazione da sorgente non e' stata provata su macOS e Windows."

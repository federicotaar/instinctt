#!/bin/sh
# Instinctt: installazione da sorgente con un solo comando, senza GitHub Releases.
#
#   curl -fsSL https://raw.githubusercontent.com/federicotaar/instinctt/main/scripts/install.sh | sh
#
# Serve: curl, tar, Python 3.12+ (con venv) e Node.js 18+ con npm.
# Scrive solo nella tua home: ~/.local/share/instinctt (codice e ambiente) e
# ~/.local/bin/instinctt (comando). Non usa sudo. Per aggiornare, rilancia lo stesso comando.
# Uscita curata su terminale (banner, colori, spinner); su log/pipe stampa righe semplici.
set -eu

REPO="federicotaar/instinctt"
BRANCH="${INSTINCTT_BRANCH:-main}"
ROOT="${INSTINCTT_HOME:-$HOME/.local/share/instinctt}"
BIN="${INSTINCTT_BIN:-$HOME/.local/bin}"

# --- terminale: colori solo se TTY (niente codici ANSI nei log) ---------------
PRETTY=0
if [ -t 1 ] && [ "${TERM:-}" != "dumb" ] && [ -z "${NO_COLOR:-}" ]; then
    PRETTY=1
fi
C_CYAN=''; C_GREEN=''; C_RED=''; C_DIM=''; C_OFF=''
if [ "$PRETTY" = 1 ]; then
    C_CYAN=$(printf '\033[36;1m'); C_GREEN=$(printf '\033[32;1m')
    C_RED=$(printf '\033[31;1m'); C_DIM=$(printf '\033[2m'); C_OFF=$(printf '\033[0m')
fi

say()  { printf '%s\n' "$*"; }
step() { say "${C_CYAN}==>${C_OFF} $*"; }
ok()   { say "${C_GREEN}  ✓${C_OFF} $*"; }
info() { say "${C_DIM}     $*${C_OFF}"; }
die()  { say "${C_RED}  ✗ instinctt: $*${C_OFF}" >&2; exit 1; }

banner() {
    say "${C_CYAN}  ██╗███╗   ██╗███████╗████████╗██╗███╗   ██╗ ██████╗████████╗████████╗
  ██║████╗  ██║██╔════╝╚══██╔══╝██║████╗  ██║██╔════╝╚══██╔══╝╚══██╔══╝
  ██║██╔██╗ ██║███████╗   ██║   ██║██╔██╗ ██║██║        ██║      ██║
  ██║██║╚██╗██║╚════██║   ██║   ██║██║╚██╗██║██║        ██║      ██║
  ██║██║ ╚████║███████║   ██║   ██║██║ ╚████║╚██████╗   ██║      ██║
  ╚═╝╚═╝  ╚═══╝╚══════╝   ╚═╝   ╚═╝╚═╝  ╚═══╝ ╚═════╝   ╚═╝      ╚═╝${C_OFF}"
    say "${C_DIM}  installazione da sorgente — tutto resta nella tua home${C_OFF}"
    say ""
}

# spin <label> -- <comando...>: spinner animato su TTY, riga semplice altrove.
# L'output del comando va in un registro mostrato solo se fallisce.
spin() {
    label=$1; shift
    [ "$1" = "--" ] && shift
    log="$ROOT/.spin.log"
    mkdir -p "$ROOT"
    if [ "$PRETTY" = 1 ]; then
        "$@" >"$log" 2>&1 &
        pid=$!
        i=0
        while kill -0 "$pid" 2>/dev/null; do
            # frame braille hardcoded: cut -c conta byte, non caratteri UTF-8
            case $((i % 4)) in
                0) frame='⠋';; 1) frame='⠙';; 2) frame='⠹';; *) frame='⠸';;
            esac
            printf '\r\033[36m%s\033[0m %s   ' "$frame" "$label"
            i=$((i + 1))
            sleep 0.1 2>/dev/null || sleep 1
        done
        wait "$pid" && rc=0 || rc=$?
        if [ "$rc" = 0 ]; then
            printf '\r\033[32m✓\033[0m %s          \n' "$label"
        else
            printf '\r\033[31m✗\033[0m %s          \n' "$label"
            tail -20 "$log" >&2 || true
        fi
    else
        say "     $label ..."
        "$@" >"$log" 2>&1 && rc=0 || rc=$?
        if [ "$rc" = 0 ]; then ok "$label"; else tail -20 "$log" >&2 || true; fi
    fi
    rm -f "$log"
    [ "$rc" = 0 ] || die "$label fallito (vedi sopra)"
}

need() { command -v "$1" >/dev/null 2>&1 || die "manca '$1'. $2"; }

banner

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
ok "controlli ok (Python $($PY -c 'import platform; print(platform.python_version())'), npm $(npm --version))"

step "Scarico il codice ($REPO, ramo $BRANCH)"
mkdir -p "$ROOT"
TMP="$ROOT/src.new"
rm -rf "$TMP"; mkdir -p "$TMP"
curl -fsSL "https://github.com/$REPO/archive/refs/heads/$BRANCH.tar.gz" | tar -xz --strip-components=1 -C "$TMP"
rm -rf "$ROOT/src.old"
[ -d "$ROOT/src" ] && mv "$ROOT/src" "$ROOT/src.old"
mv "$TMP" "$ROOT/src"
ok "codice scaricato"

step "Ambiente Python e dipendenze"
[ -d "$ROOT/venv" ] || spin "creo l'ambiente virtuale" -- "$PY" -m venv "$ROOT/venv"
spin "aggiorno pip" -- "$ROOT/venv/bin/pip" install --quiet --upgrade pip
spin "installo il backend" -- "$ROOT/venv/bin/pip" install --quiet "$ROOT/src/backend"

step "Dashboard (npm, ci' puo' richiedere qualche minuto)"
spin "npm ci" -- sh -c "cd '$ROOT/src/frontend' && npm ci --no-audit --no-fund --loglevel=error"
spin "npm build" -- sh -c "cd '$ROOT/src/frontend' && npm run build --silent"

step "Comando 'instinctt'"
mkdir -p "$BIN"
cat > "$BIN/instinctt" <<LAUNCHER
#!/bin/sh
# Comando \`instinctt\`: gestisce il servizio in background (start, stop, status, open, logs, upgrade, enable, disable).
exec "$ROOT/venv/bin/python" "$ROOT/src/backend/desktop_main.py" service "\$@"
LAUNCHER
chmod +x "$BIN/instinctt"
rm -rf "$ROOT/src.old"
ok "comando installato in $BIN"

say ""
say "${C_GREEN}  ✦ Instinctt e' installato. Avvialo con:  instinctt open${C_OFF}"
case ":$PATH:" in *":$BIN:"*) ;; *) info "Nota: $BIN non e' nel PATH. Usa $BIN/instinctt oppure aggiungilo al PATH." ;; esac
info "Altri comandi: instinctt start | stop | status | logs | upgrade (si aggiorna da solo) | enable (parte al login) | disable"
info "Nota: l'installazione da sorgente non e' stata provata su macOS e Windows."

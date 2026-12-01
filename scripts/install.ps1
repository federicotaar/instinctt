# Instinctt: installazione da sorgente su Windows, un comando in PowerShell, senza GitHub Releases.
#
#   irm https://raw.githubusercontent.com/federicotaar/instinctt/main/scripts/install.ps1 | iex
#
# Serve: Python 3.12+ (con venv; da python.org o `winget install Python.Python.3.12`)
# e Node.js 18+ con npm (`winget install OpenJS.NodeJS.LTS`). Non serve amministratore.
# Scrive solo nel tuo profilo: %LOCALAPPDATA%\Instinctt (codice e ambiente) e
# %LOCALAPPDATA%\Instinctt\bin\instinctt.cmd (comando, aggiunto al PATH utente).
# Per aggiornare, rilancia lo stesso comando.
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$Repo   = 'federicotaar/instinctt'
$Branch = if ($env:INSTINCTT_BRANCH) { $env:INSTINCTT_BRANCH } else { 'main' }
$Root   = if ($env:INSTINCTT_HOME) { $env:INSTINCTT_HOME } else { Join-Path $env:LOCALAPPDATA 'Instinctt' }
$Bin    = Join-Path $Root 'bin'

function Banner {
    Write-Host ''
    Write-Host '  +------------------------------------------------------+' -ForegroundColor Magenta
    Write-Host '  |   I N S T I N C T T                                  |' -ForegroundColor Magenta
    Write-Host '  |   installazione da sorgente - tutto resta nel profilo |' -ForegroundColor Magenta
    Write-Host '  +------------------------------------------------------+' -ForegroundColor Magenta
    Write-Host ''
}
function Step($msg) { Write-Host ''; Write-Host "==> $msg" -ForegroundColor Cyan }
function Ok($msg)   { Write-Host "  [ok] $msg" -ForegroundColor Green }
function Info($msg) { Write-Host "       $msg" -ForegroundColor DarkGray }
function Die($msg)  { Write-Host "  ERRORE: $msg" -ForegroundColor Red; throw "instinctt: $msg" }

Banner

# --- Python 3.12+ ---
Step 'Controllo prerequisiti (Python 3.12+, npm)'
$PyExe = $null; $PyArgs = @()
$candidates = @(
    @{ Exe = 'py';      Args = @('-3.13') },
    @{ Exe = 'py';      Args = @('-3.12') },
    @{ Exe = 'python';  Args = @() },
    @{ Exe = 'python3'; Args = @() }
)
foreach ($c in $candidates) {
    if (-not (Get-Command $c.Exe -ErrorAction SilentlyContinue)) { continue }
    & $c.Exe @($c.Args) -c 'import sys; sys.exit(0 if sys.version_info >= (3, 12) else 1)' 2>$null
    if ($LASTEXITCODE -eq 0) { $PyExe = $c.Exe; $PyArgs = $c.Args; break }
}
if (-not $PyExe) { Die "serve Python 3.12 o piu' recente. Installalo con: winget install Python.Python.3.12 (poi riapri PowerShell)." }
& $PyExe @PyArgs -c 'import venv, ensurepip' 2>$null
if ($LASTEXITCODE -ne 0) { Die "manca il modulo venv: reinstalla Python da python.org con l'opzione pip e venv." }

# --- Node.js 18+ ---
if (-not (Get-Command npm.cmd -ErrorAction SilentlyContinue)) { Die "serve Node.js 18+ con npm. Installalo con: winget install OpenJS.NodeJS.LTS (poi riapri PowerShell)." }
Ok 'Python e npm trovati'

New-Item -ItemType Directory -Force -Path $Root | Out-Null
$Src = Join-Path $Root 'src'

# --- codice ---
if ($env:INSTINCTT_SRC) {
    # Solo per i test: usa una copia locale invece di scaricare.
    Step "Uso il codice locale ($env:INSTINCTT_SRC)"
    if (Test-Path $Src) { Remove-Item -Recurse -Force $Src }
    New-Item -ItemType Directory -Force -Path $Src | Out-Null
    Copy-Item -Recurse -Force (Join-Path $env:INSTINCTT_SRC '*') $Src
} else {
    Step "Scarico il codice ($Repo, ramo $Branch)"
    $Zip = Join-Path $Root 'src.zip'
    $Tmp = Join-Path $Root 'src.new'
    if (Test-Path $Tmp) { Remove-Item -Recurse -Force $Tmp }
    Info "scarico da https://github.com/$Repo/archive/refs/heads/$Branch.zip"
    Invoke-WebRequest -UseBasicParsing -Uri "https://github.com/$Repo/archive/refs/heads/$Branch.zip" -OutFile $Zip
    Expand-Archive -Path $Zip -DestinationPath $Tmp -Force
    Remove-Item -Force $Zip
    $Inner = Get-ChildItem $Tmp | Select-Object -First 1
    if (Test-Path $Src) { Remove-Item -Recurse -Force $Src }
    Move-Item $Inner.FullName $Src
    Remove-Item -Recurse -Force $Tmp
}
Ok 'codice pronto'

# --- ambiente Python ---
Step 'Ambiente Python e dipendenze'
$Venv = Join-Path $Root 'venv'
if (-not (Test-Path (Join-Path $Venv 'Scripts\python.exe'))) {
    Info 'creo l''ambiente virtuale ...'
    & $PyExe @PyArgs -m venv $Venv
    if ($LASTEXITCODE -ne 0) { Die 'creazione del venv fallita.' }
}
$VPy = Join-Path $Venv 'Scripts\python.exe'
& $VPy -m pip install --quiet --upgrade pip
if ($LASTEXITCODE -ne 0) { Die 'aggiornamento di pip fallito.' }
Info 'installo il backend (ci puo'' richiedere un minuto) ...'
& $VPy -m pip install --quiet (Join-Path $Src 'backend')
if ($LASTEXITCODE -ne 0) { Die 'installazione delle dipendenze fallita.' }
Ok 'backend installato'

# --- dashboard ---
Step "Dashboard (npm, ci' puo' richiedere qualche minuto)"
Push-Location (Join-Path $Src 'frontend')
try {
    Info 'npm ci ...'
    & npm.cmd ci --no-audit --no-fund --loglevel=error
    if ($LASTEXITCODE -ne 0) { Die 'npm ci fallito.' }
    Info 'npm build ...'
    & npm.cmd run build --silent
    if ($LASTEXITCODE -ne 0) { Die 'build della dashboard fallita.' }
} finally { Pop-Location }
Ok 'dashboard compilata'

# --- comando instinctt ---
Step "Comando 'instinctt'"
New-Item -ItemType Directory -Force -Path $Bin | Out-Null
$Main = Join-Path $Src 'backend\desktop_main.py'
$Launcher = "@echo off`r`nrem Comando instinctt: start, stop, status, open, logs, upgrade, enable, disable`r`n`"$VPy`" `"$Main`" service %*`r`n"
[IO.File]::WriteAllText((Join-Path $Bin 'instinctt.cmd'), $Launcher, [Text.Encoding]::ASCII)
Ok "comando creato in $Bin"

$UserPath = [Environment]::GetEnvironmentVariable('Path', 'User')
if (-not $UserPath) { $UserPath = '' }
if (($UserPath -split ';') -notcontains $Bin) {
    [Environment]::SetEnvironmentVariable('Path', ($UserPath.TrimEnd(';') + ';' + $Bin).TrimStart(';'), 'User')
    $PathNote = "Ho aggiunto $Bin al PATH: apri una nuova finestra di PowerShell per usare 'instinctt'."
}
$env:Path = "$env:Path;$Bin"

Write-Host ''
Write-Host "  * Instinctt e' installato. Avvialo con:  instinctt open" -ForegroundColor Green
if ($PathNote) { Write-Host "    $PathNote" -ForegroundColor Yellow }
Write-Host '    Altri comandi: instinctt start | stop | status | logs | upgrade (si aggiorna da solo) | enable (parte al login) | disable' -ForegroundColor DarkGray
Write-Host "    Nota: su Windows e' provato solo dalla CI (runner Windows), non ancora su un PC vero." -ForegroundColor Yellow
Write-Host ''

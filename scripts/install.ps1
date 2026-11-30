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

function Die($msg) { Write-Host "instinctt: $msg" -ForegroundColor Red; throw "instinctt: $msg" }

# --- Python 3.12+ ---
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

New-Item -ItemType Directory -Force -Path $Root | Out-Null
$Src = Join-Path $Root 'src'

# --- codice ---
if ($env:INSTINCTT_SRC) {
    # Solo per i test: usa una copia locale invece di scaricare.
    Write-Host "==> Uso il codice locale ($env:INSTINCTT_SRC)"
    if (Test-Path $Src) { Remove-Item -Recurse -Force $Src }
    New-Item -ItemType Directory -Force -Path $Src | Out-Null
    Copy-Item -Recurse -Force (Join-Path $env:INSTINCTT_SRC '*') $Src
} else {
    Write-Host "==> Scarico il codice ($Repo, ramo $Branch)"
    $Zip = Join-Path $Root 'src.zip'
    $Tmp = Join-Path $Root 'src.new'
    if (Test-Path $Tmp) { Remove-Item -Recurse -Force $Tmp }
    Invoke-WebRequest -UseBasicParsing -Uri "https://github.com/$Repo/archive/refs/heads/$Branch.zip" -OutFile $Zip
    Expand-Archive -Path $Zip -DestinationPath $Tmp -Force
    Remove-Item -Force $Zip
    $Inner = Get-ChildItem $Tmp | Select-Object -First 1
    if (Test-Path $Src) { Remove-Item -Recurse -Force $Src }
    Move-Item $Inner.FullName $Src
    Remove-Item -Recurse -Force $Tmp
}

# --- ambiente Python ---
Write-Host '==> Ambiente Python e dipendenze'
$Venv = Join-Path $Root 'venv'
if (-not (Test-Path (Join-Path $Venv 'Scripts\python.exe'))) {
    & $PyExe @PyArgs -m venv $Venv
    if ($LASTEXITCODE -ne 0) { Die 'creazione del venv fallita.' }
}
$VPy = Join-Path $Venv 'Scripts\python.exe'
& $VPy -m pip install --quiet --upgrade pip
if ($LASTEXITCODE -ne 0) { Die 'aggiornamento di pip fallito.' }
& $VPy -m pip install --quiet (Join-Path $Src 'backend')
if ($LASTEXITCODE -ne 0) { Die 'installazione delle dipendenze fallita.' }

# --- dashboard ---
Write-Host "==> Dashboard (npm, ci' puo' richiedere qualche minuto)"
Push-Location (Join-Path $Src 'frontend')
try {
    & npm.cmd ci --no-audit --no-fund --loglevel=error
    if ($LASTEXITCODE -ne 0) { Die 'npm ci fallito.' }
    & npm.cmd run build --silent
    if ($LASTEXITCODE -ne 0) { Die 'build della dashboard fallita.' }
} finally { Pop-Location }

# --- comando instinctt ---
Write-Host "==> Comando 'instinctt'"
New-Item -ItemType Directory -Force -Path $Bin | Out-Null
$Main = Join-Path $Src 'backend\desktop_main.py'
$Launcher = "@echo off`r`nrem Comando instinctt: start, stop, status, open, logs, enable, disable`r`n`"$VPy`" `"$Main`" service %*`r`n"
[IO.File]::WriteAllText((Join-Path $Bin 'instinctt.cmd'), $Launcher, [Text.Encoding]::ASCII)

$UserPath = [Environment]::GetEnvironmentVariable('Path', 'User')
if (-not $UserPath) { $UserPath = '' }
if (($UserPath -split ';') -notcontains $Bin) {
    [Environment]::SetEnvironmentVariable('Path', ($UserPath.TrimEnd(';') + ';' + $Bin).TrimStart(';'), 'User')
    $PathNote = "Ho aggiunto $Bin al PATH: apri una nuova finestra di PowerShell per usare 'instinctt'."
}
$env:Path = "$env:Path;$Bin"

Write-Host ''
Write-Host "Instinctt e' installato. Avvialo con:  instinctt open" -ForegroundColor Green
if ($PathNote) { Write-Host $PathNote }
Write-Host 'Altri comandi: instinctt start | stop | status | logs | enable (parte al login) | disable'
Write-Host "Nota: su Windows e' provato solo dalla CI (runner Windows), non ancora su un PC vero."

# Instinctt installer (Windows 10/11) - installazione da sorgente
# Uso: irm https://raw.githubusercontent.com/federicotaar/instinctt/main/scripts/install.ps1 | iex
$ErrorActionPreference = "Stop"

function Step($msg) { Write-Host ""; Write-Host "==> $msg" -ForegroundColor Cyan }
function Ok($msg)   { Write-Host "  [ok] $msg" -ForegroundColor Green }
function Info($msg) { Write-Host "       $msg" -ForegroundColor DarkGray }
function Warn($msg) { Write-Host "  [!] $msg" -ForegroundColor Yellow }
function Die($msg)  { Write-Host ""; Write-Host "  ERRORE: $msg" -ForegroundColor Red; exit 1 }

Write-Host ""
Write-Host "  +------------------------------------------------------+" -ForegroundColor Magenta
Write-Host "  |   I N S T I N C T T                                  |" -ForegroundColor Magenta
Write-Host "  |   installazione da sorgente - tutto resta nel profilo |" -ForegroundColor Magenta
Write-Host "  +------------------------------------------------------+" -ForegroundColor Magenta
Write-Host ""

Step "Controllo prerequisiti (Python 3.11+, npm)"
$py = $null
foreach ($cand in @("python", "py")) {
  try {
    $v = & $cand --version 2>$null
    if ($LASTEXITCODE -eq 0 -and $v -match "3\.(1[1-9]|[2-9]\d)") { $py = $cand; break }
  } catch {}
}
if (-not $py) { Die "Python 3.11+ non trovato. Scaricalo da https://www.python.org/downloads/ (spunta 'Add to PATH') e rilancia." }
try { $npmv = (& npm --version) } catch { Die "npm non trovato. Installa Node.js LTS da https://nodejs.org/ e rilancia." }
Ok "Python: $(& $py --version), npm: $npmv"

$Home_ = Join-Path $env:USERPROFILE ".instinctt"
$Src = Join-Path $Home_ "src"
$Venv = Join-Path $Home_ "venv"
$Dist = Join-Path $Home_ "dist"
$Bin = Join-Path $Home_ "bin"
New-Item -ItemType Directory -Force -Path $Src, $Dist, $Bin | Out-Null

Step "Scarico il codice (federicotaar/instinctt, ramo main)"
if ($env:INSTINCTT_SRC) {
  Info "INSTINCTT_SRC impostato: copia locale da $env:INSTINCTT_SRC"
  Remove-Item -Recurse -Force $Src -ErrorAction SilentlyContinue
  Copy-Item -Recurse -Force $env:INSTINCTT_SRC $Src
} else {
  $zip = Join-Path $env:TEMP ("instinctt-" + [guid]::NewGuid().ToString() + ".zip")
  $url = "https://codeload.github.com/federicotaar/instinctt/zip/refs/heads/main"
  Info "scarico da $url"
  Invoke-WebRequest -Uri $url -OutFile $zip
  $tmp = Join-Path $env:TEMP ("instinctt-extract-" + [guid]::NewGuid().ToString())
  Expand-Archive -Path $zip -DestinationPath $tmp -Force
  Remove-Item -Recurse -Force $Src -ErrorAction SilentlyContinue
  Copy-Item -Recurse -Force (Join-Path $tmp "instinctt-main") $Src
  Remove-Item -Force $zip; Remove-Item -Recurse -Force $tmp
}
Ok "codice pronto"

Step "Ambiente Python e dipendenze"
if (-not (Test-Path (Join-Path $Venv "Scripts\python.exe"))) {
  Info "creo l'ambiente virtuale ..."
  & $py -m venv $Venv
}
$Pip = Join-Path $Venv "Scripts\pip.exe"
& $Pip install -q --upgrade pip
Info "installo il backend (ci puo' richiedere un minuto) ..."
& $Pip install -q (Join-Path $Src "backend")
Ok "backend installato"

Step "Dashboard (npm, ci puo' richiedere qualche minuto)"
Push-Location (Join-Path $Src "frontend")
Info "npm ci ..."
& npm ci --silent
Info "npm build ..."
& npm run build --silent
Pop-Location
Remove-Item -Recurse -Force $Dist -ErrorAction SilentlyContinue
Copy-Item -Recurse -Force (Join-Path $Src "frontend\dist") $Dist
Ok "dashboard compilata"

Step "Comando 'instinctt'"
$pyExe = (Join-Path $Venv "Scripts\python.exe").Replace("\", "\\")
$launcher = "@echo off`r`n`"$pyExe`" -m app.service %*`r`n"
Set-Content -Path (Join-Path $Bin "instinctt.cmd") -Value $launcher -NoNewline
Ok "comando creato in $Bin"

$uPath = [Environment]::GetEnvironmentVariable("Path", "User")
if ($uPath -notlike "*$Bin*") {
  [Environment]::SetEnvironmentVariable("Path", "$uPath;$Bin", "User")
  Warn "$Bin aggiunto al PATH utente: apri un NUOVO terminale per usare 'instinctt'."
}

Write-Host ""
Write-Host "  * Instinctt e' installato." -ForegroundColor Green
Write-Host "    Avvialo con:  instinctt open" -ForegroundColor Green
Write-Host "    Altri comandi: instinctt start | stop | status | logs | upgrade (si aggiorna da solo) | enable (parte all'avvio)" -ForegroundColor DarkGray
Write-Host "    Nota: l'installazione da sorgente e' stata provata su Ubuntu; su Windows e' la via supportata ma meno testata." -ForegroundColor Yellow
Write-Host ""

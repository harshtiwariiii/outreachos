<#
  OutreachOS – one-command local start (Windows PowerShell).

    .\start.ps1            # install what's missing, then run API + UI
    .\start.ps1 -Demo      # also load demo data into an empty database

  Opens two windows: the FastAPI backend (port 8000) and the Next.js UI (port 3000).
  Requires Python 3.10+ and Node.js 18+. Ollama is optional – without it every
  agent falls back to deterministic rules.
#>
param([switch]$Demo)
$ErrorActionPreference = "Stop"
$root = $PSScriptRoot
$venvPython = Join-Path $root ".venv\Scripts\python.exe"

function Find-Python {
  foreach ($cmd in @("py", "python")) {
    $c = Get-Command $cmd -ErrorAction SilentlyContinue
    if ($c -and $c.Source -notlike "*WindowsApps*") { return $c.Source }
  }
  $local = Get-ChildItem "$env:LOCALAPPDATA\Programs\Python\Python3*\python.exe" -ErrorAction SilentlyContinue |
    Sort-Object FullName -Descending | Select-Object -First 1
  if ($local) { return $local.FullName }
  throw "Python 3.10+ not found. Install it from https://www.python.org/downloads/"
}

if (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
  throw "Node.js not found. Install the LTS version from https://nodejs.org/"
}

if (-not (Test-Path $venvPython)) {
  Write-Host "Creating Python virtual environment..." -ForegroundColor Cyan
  & (Find-Python) -m venv (Join-Path $root ".venv")
}
Write-Host "Installing backend dependencies..." -ForegroundColor Cyan
& $venvPython -m pip install -q -r (Join-Path $root "backend\requirements.txt")

# Windows Smart App Control can block SQLAlchemy's compiled (.pyd) speedups.
# If so, switch to the pure-Python build, which behaves identically.
& $venvPython -c "import sqlalchemy.engine.row" 2>$null
if ($LASTEXITCODE -ne 0) {
  Write-Host "Windows blocked SQLAlchemy's compiled extension - installing the pure-Python build..." -ForegroundColor Yellow
  $env:DISABLE_SQLALCHEMY_CEXT = "1"
  & $venvPython -m pip install -q --force-reinstall --no-deps --no-binary sqlalchemy "sqlalchemy>=2.0.30,<3.0"
}

$envFile = Join-Path $root "backend\.env"
if (-not (Test-Path $envFile)) { Copy-Item (Join-Path $root "backend\.env.example") $envFile }

if (-not (Test-Path (Join-Path $root "frontend\node_modules"))) {
  Write-Host "Installing frontend dependencies..." -ForegroundColor Cyan
  Push-Location (Join-Path $root "frontend"); npm install; Pop-Location
}

if ($Demo) {
  Push-Location (Join-Path $root "backend"); & $venvPython -m app.seed; Pop-Location
}

$ollama = $false
try { Invoke-RestMethod "http://localhost:11434/api/tags" -TimeoutSec 2 | Out-Null; $ollama = $true } catch {}
if (-not $ollama) {
  Write-Host "Ollama is not running - agents will use rule-based fallbacks." -ForegroundColor Yellow
  Write-Host "  For AI: install https://ollama.com, then: ollama pull llama3.2:3b; ollama pull nomic-embed-text" -ForegroundColor Yellow
}

Start-Process powershell -WorkingDirectory (Join-Path $root "backend") -ArgumentList "-NoExit", "-Command", "& '$venvPython' -m uvicorn app.main:app --reload --port 8000"
Start-Process powershell -WorkingDirectory (Join-Path $root "frontend") -ArgumentList "-NoExit", "-Command", "npm run dev"

Write-Host ""
Write-Host "OutreachOS is starting:" -ForegroundColor Green
Write-Host "  App:      http://localhost:3000"
Write-Host "  API docs: http://localhost:8000/docs"
Start-Sleep -Seconds 6
Start-Process "http://localhost:3000"

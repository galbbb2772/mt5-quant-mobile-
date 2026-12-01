# Run under the Windows user that already has MT5 open and logged in.
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot
if (!(Test-Path ".venv\Scripts\python.exe")) {
  py -3.12 -m venv .venv
  if ($LASTEXITCODE -ne 0) { throw "Install 64-bit Python 3.12 first." }
}
$python = (Resolve-Path ".venv\Scripts\python.exe").Path
& $python -m pip install MetaTrader5
if ($LASTEXITCODE -ne 0) { throw "MT5 Python installation failed" }
$subscriptions = Read-Host "Exact symbol:period list (e.g. XAUUSD:M5,EURUSD:M15; include broker suffix)"
$broker = Read-Host "Exact MT5 server name"
$terminal = Read-Host "Optional exact terminal64.exe path (Enter for auto-detect)"
if (!$subscriptions -or !$broker) {throw "Invalid configuration"}
& $python -c 'import sys; from subscriptions import parse_list; parse_list(sys.argv[1])' $subscriptions
if ($LASTEXITCODE -ne 0) {throw "Invalid subscriptions"}
$preflightArgs=@("preflight.py","--subscriptions",$subscriptions)
if ($terminal) {$preflightArgs+=@("--terminal",$terminal)}
& $python @preflightArgs
if ($LASTEXITCODE -ne 0) {throw "Preflight failed"}
New-Item -ItemType Directory -Force data | Out-Null
$env:QUANT_MT5_FEED_DIR = Join-Path $PSScriptRoot "data\feeds"
$env:QUANT_STATE = Join-Path $PSScriptRoot "data\state.json"
$env:QUANT_GLOBAL_GATE = Join-Path $PSScriptRoot "data\global_risk.json"
$env:QUANT_EA_STAGING = Join-Path $PSScriptRoot "data\ea_staging"
$env:QUANT_DEMO_JOURNAL = Join-Path $PSScriptRoot "data\demo_orders.sqlite"
$env:QUANT_BIND="127.0.0.1"
$env:QUANT_PORT="8765"
$tokenPath=Join-Path $PSScriptRoot "data\token.txt"
if (!(Test-Path $tokenPath)) { & $python -c "import secrets; print(secrets.token_urlsafe(48))" | Set-Content -Encoding ascii $tokenPath }
$env:QUANT_TOKEN=(Get-Content $tokenPath -Raw).Trim()
# JSON configuration is not written; no broker password is requested.
$bridge = Start-Job -ScriptBlock { param($dir,$py,$subs,$srv,$term,$output)
 Set-Location $dir
 $argsList=@("mt5_bridge.py","--subscriptions",$subs,"--server",$srv,"--feed-dir",$output)
 if ($term) {$argsList+=@("--terminal",$term)}
 & $py @argsList
} -ArgumentList $PSScriptRoot,$python,$subscriptions,$broker,$terminal,$env:QUANT_MT5_FEED_DIR
Write-Host "Local API: 127.0.0.1:8765. Configure trusted HTTPS reverse proxy. Token is stored locally under data/token.txt."
try { & $python engine.py } finally { Stop-Job $bridge -ErrorAction SilentlyContinue; Remove-Job $bridge -Force -ErrorAction SilentlyContinue }

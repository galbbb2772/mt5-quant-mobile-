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
$symbol = Read-Host "Exact MT5 symbol (including suffix)"
$broker = Read-Host "Exact MT5 server name"
$period = Read-Host "Timeframe M1/M5/M15/H1/H4 (default M5)"
if (!$period) {$period="M5"}
$terminal = Read-Host "Optional exact terminal64.exe path (Enter for auto-detect)"
if ($symbol -notmatch '^[A-Za-z0-9_.#-]{1,32}$' -or $period -notmatch '^(M1|M5|M15|H1|H4)$' -or !$broker) {throw "Invalid configuration"}
New-Item -ItemType Directory -Force data | Out-Null
$env:QUANT_MT5_SNAPSHOT = Join-Path $PSScriptRoot "data\mt5_snapshot.json"
$env:QUANT_STATE = Join-Path $PSScriptRoot "data\state.json"
$env:QUANT_BIND="127.0.0.1"
$env:QUANT_PORT="8765"
$tokenPath=Join-Path $PSScriptRoot "data\token.txt"
if (!(Test-Path $tokenPath)) { & $python -c "import secrets; print(secrets.token_urlsafe(48))" | Set-Content -Encoding ascii $tokenPath }
$env:QUANT_TOKEN=(Get-Content $tokenPath -Raw).Trim()
# JSON configuration is not written; no broker password is requested.
$bridge = Start-Job -ScriptBlock { param($dir,$py,$sym,$tf,$srv,$term,$output)
 Set-Location $dir
 $argsList=@("mt5_bridge.py","--symbol",$sym,"--timeframe",$tf,"--server",$srv,"--output",$output)
 if ($term) {$argsList+=@("--terminal",$term)}
 & $py @argsList
} -ArgumentList $PSScriptRoot,$python,$symbol,$period,$broker,$terminal,$env:QUANT_MT5_SNAPSHOT
Write-Host "Local API: 127.0.0.1:8765. Configure trusted HTTPS reverse proxy. Token is stored locally under data/token.txt."
try { & $python engine.py } finally { Stop-Job $bridge -ErrorAction SilentlyContinue; Remove-Job $bridge -Force -ErrorAction SilentlyContinue }

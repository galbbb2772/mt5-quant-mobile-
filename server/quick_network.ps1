# V1.1 installer. Run as the same Windows user that will use MT5.
param([switch]$NoDownloads)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
function Step($s) { Write-Host ""; Write-Host $s -ForegroundColor Cyan }
function Native([string]$exe,[string[]]$arguments) {
  & $exe @arguments
  if ($LASTEXITCODE -ne 0) { throw "Command failed: $exe ($LASTEXITCODE)" }
}
function DownloadSigned([string]$url,[string]$file,[string]$publisher) {
  if ($NoDownloads) {throw "Downloads disabled; install the official dependency first."}
  $tmp=Join-Path (Split-Path $file -Parent) ("partial-"+[IO.Path]::GetFileName($file))
  Remove-Item $tmp -Force -ErrorAction SilentlyContinue
  try {
    Invoke-WebRequest -UseBasicParsing -Uri $url -OutFile $tmp -TimeoutSec 90
    $sig=Get-AuthenticodeSignature -FilePath $tmp
    if ($sig.Status -ne 'Valid' -or $sig.SignerCertificate.Subject -notmatch $publisher) {throw "Invalid or unexpected installer signature"}
    Move-Item $tmp $file -Force
  } finally {Remove-Item $tmp -Force -ErrorAction SilentlyContinue}
}
$dest=Join-Path $env:LOCALAPPDATA 'QuantMobile\server'
$data=Join-Path $dest 'data'
$cache=Join-Path $dest 'installers'
if (!(Test-Path (Join-Path $data 'token.txt'))) {throw 'Run INSTALL.cmd first'}
$local=Invoke-RestMethod -Uri 'http://127.0.0.1:8765/healthz' -TimeoutSec 5
if ($local.api_version -ne '1.0-rc1') {throw 'Local service not running'}
$SkipNetwork=$false
Step '[4/5] 私有安全连接（Tailscale）'
$address=''
if (!$SkipNetwork) {
  $ts=Join-Path $env:ProgramFiles 'Tailscale\tailscale.exe'
  if (!(Test-Path $ts)) {
    $msi=Join-Path $cache 'tailscale-amd64.msi'
    DownloadSigned 'https://pkgs.tailscale.com/stable/tailscale-setup-1.106.4-amd64.msi' $msi 'Tailscale'
    $p=Start-Process msiexec.exe -ArgumentList ('/i "'+$msi+'" /qn /norestart TS_WINUI=0') -Wait -PassThru
    if ($p.ExitCode -notin 0,3010) {throw "Tailscale installation failed ($($p.ExitCode))"}
    if (!(Test-Path $ts)) {throw "Tailscale not installed; restart if requested and rerun network setup"}
  }
  Write-Host '请按提示登录自己的 Tailscale 账号，并允许 MagicDNS 和 HTTPS 证书。'
  Native $ts @('up','--unattended')
  $status=(& $ts status --json | ConvertFrom-Json)
  if ($LASTEXITCODE -ne 0 -or $status.BackendState -ne 'Running' -or !$status.Self.DNSName) {throw 'Tailscale login not complete'}
  $dns=$status.Self.DNSName.TrimEnd('.')
  if ($dns -notmatch '^[a-zA-Z0-9.-]+\.ts\.net$') {throw 'Unexpected private DNS name'}
  $cfgText=& $ts serve status --json
  if ($LASTEXITCODE -ne 0) {throw 'Cannot inspect existing Serve configuration'}
  $existing=($cfgText -join '')
  if ($existing -and $existing.Trim() -notin '{}','null') {
    $serve=$existing | ConvertFrom-Json
    $site=if ($serve.Web) {$serve.Web.PSObject.Properties[$dns+':8443']} else {$null}
    $proxy=if ($site) {$site.Value.Handlers.PSObject.Properties['/']} else {$null}
    $funnel=$false
    if ($serve.AllowFunnel) {foreach ($v in $serve.AllowFunnel.PSObject.Properties) {if ($v.Value -eq $true) {$funnel=$true}}}
    if ($funnel -or !$proxy -or $proxy.Value.Proxy -ne 'http://127.0.0.1:8765') {throw 'Existing Serve/Funnel config requires manual review; not overwriting it'}
    Write-Host 'Reusing existing private proxy.'
  } else {
    Native $ts @('serve','--bg','--https=8443','http://127.0.0.1:8765')
  }
  $address='https://'+$dns+':8443'
  $remote=Invoke-RestMethod -Uri ($address+'/healthz') -TimeoutSec 20
  if ($remote.api_version -ne '1.0-rc1') {throw 'Private HTTPS health check failed'}
  $secret=(Get-Content (Join-Path $data 'token.txt') -Raw).Trim()
  $verified=Invoke-RestMethod -Uri ($address+'/api/state') -Headers @{Authorization=('Bearer '+$secret)} -TimeoutSec 20
  if ($verified.api_version -ne '1.0-rc1' -or $verified.slot -ne 'default') {throw 'Private API authentication check failed'}
  Set-Content -Encoding ascii (Join-Path $data 'endpoint.txt') $address
}
Step '[5/5] 手机连接资料'
Write-Host "Installed: $dest"
Write-Host "手机 HTTPS 地址: $address"
Write-Host "手机访问密钥: $((Get-Content (Join-Path $data 'token.txt') -Raw).Trim())"
Write-Host '保持 Windows 用户登录，远程桌面只断开不注销。重启后需要重新登录。不要分享密钥。'
Write-Host 'Phone: install Tailscale and sign in to same private network, then use existing Quant Mobile app HTTPS settings.'
Write-Host 'Paper only; unlock manually after checking positions and feed. MT5 connection not proven by API health check.'

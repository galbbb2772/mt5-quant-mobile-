# V1.1 installer. Run as the same Windows user that will use MT5.
param([switch]$SkipNetwork,[switch]$NoDownloads,[switch]$SyntheticOnly)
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
$who=[Security.Principal.WindowsIdentity]::GetCurrent()
$principal=New-Object Security.Principal.WindowsPrincipal($who)
if (!$principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
  $argsLine='-NoProfile -ExecutionPolicy Bypass -File "'+$PSCommandPath+'"'
  if ($SkipNetwork) {$argsLine+=' -SkipNetwork'};if ($NoDownloads) {$argsLine+=' -NoDownloads'};if ($SyntheticOnly) {$argsLine+=' -SyntheticOnly'}
  Start-Process powershell.exe -Verb RunAs -ArgumentList $argsLine -Wait
  return
}
if (![Environment]::Is64BitOperatingSystem) {throw "64-bit Windows required"}
$dest=Join-Path $env:LOCALAPPDATA 'QuantMobile\server'
$taskPrefix='QuantMobile-Paper-'+$who.User.Value
$engineTask=$taskPrefix+'-Engine'
$bridgeTask=$taskPrefix+'-Bridge'
$old=@(Get-ScheduledTask -TaskName $engineTask,$bridgeTask -ErrorAction SilentlyContinue)
if ($old | Where-Object {$_.State -eq 'Running'}) {
  throw "Existing QuantMobile tasks are running. Pause paper positions and use STOP.cmd in the installed directory before upgrading; then rerun."
}
if (Get-NetTCPConnection -LocalPort 8765 -State Listen -ErrorAction SilentlyContinue) {throw "Port 8765 in use. Stop the old QuantMobile service first; do not kill unrelated processes."}
New-Item -ItemType Directory -Force $dest | Out-Null
if ((Resolve-Path $PSScriptRoot).Path -ne (Resolve-Path $dest).Path) {
  Get-ChildItem $PSScriptRoot -File | Where-Object {$_.Extension -in '.py','.ps1','.cmd','.md','.windows'} | Copy-Item -Destination $dest -Force
  Copy-Item (Join-Path $PSScriptRoot 'examples') -Destination $dest -Recurse -Force
}
Set-Location $dest
$data=Join-Path $dest 'data'
New-Item -ItemType Directory -Force $data | Out-Null
# Preserve existing data; only the Windows user, SYSTEM and Administrators retain access.
$acl=Get-Acl $data
$acl.SetAccessRuleProtection($true,$false)
foreach ($sid in @($who.User.Value,'S-1-5-18','S-1-5-32-544')) {
  $rule=New-Object System.Security.AccessControl.FileSystemAccessRule((New-Object System.Security.Principal.SecurityIdentifier($sid)),'FullControl','ContainerInherit,ObjectInherit','None','Allow')
  $acl.SetAccessRule($rule)
}
Set-Acl -Path $data -AclObject $acl
$cache=Join-Path $dest 'installers'
New-Item -ItemType Directory -Force $cache | Out-Null
Step '[1/5] 安装 Python 和依赖'
$venv=Join-Path $dest '.venv\Scripts\python.exe'
if (!(Test-Path $venv)) {
  $base=$null
  if (Get-Command py.exe -ErrorAction SilentlyContinue) {
    try {
      $base= & py.exe -3.13 -c "import sys,struct; assert struct.calcsize('P')==8; print(sys.executable)" 2>$null
      if ($LASTEXITCODE -ne 0) {$base=$null}
    } catch {$base=$null}
  }
  if (!$base) {
    $base=Join-Path $env:LOCALAPPDATA 'Programs\Python\Python313\python.exe'
    if (!(Test-Path $base)) {
      $installer=Join-Path $cache 'python-3.13.17-amd64.exe'
      DownloadSigned 'https://www.python.org/ftp/python/3.13.17/python-3.13.17-amd64.exe' $installer 'Python Software Foundation'
      $proc=Start-Process $installer -ArgumentList '/quiet InstallAllUsers=0 Include_pip=1 Include_launcher=1 PrependPath=0 Include_test=0' -Wait -PassThru
      if ($proc.ExitCode -ne 0 -or !(Test-Path $base)) {throw "Python installation failed ($($proc.ExitCode))"}
    }
  }
  Native $base @('-m','venv','.venv')
}
Native $venv @('-c',"import sys,struct; assert sys.version_info[:2] in ((3,12),(3,13)) and struct.calcsize('P')==8")
if (!$SyntheticOnly) {
  # Keep a working environment; do not upgrade packages on every retry.
  $dependencyOK=$false
  try {& $venv -c 'import MetaTrader5,numpy' 2>$null; $dependencyOK=($LASTEXITCODE -eq 0)} catch {}
  if (!$dependencyOK) {
    if ($NoDownloads) {throw 'MT5 Python package missing; rerun with downloads enabled or use SyntheticOnly'}
    Native $venv @('-m','pip','install','--disable-pip-version-check','--timeout','30','--retries','2','--only-binary=:all:','MetaTrader5==5.0.6231')
  }
}
Step '[2/5] 检测 MT5 和账户连接'
function FindTerminals {
$terminals=@(Get-Process terminal64 -ErrorAction SilentlyContinue | ForEach-Object {$_.Path} | Where-Object {$_} | Select-Object -Unique)
if ($terminals.Count -eq 0) {
  $roots=@($env:ProgramFiles,(Join-Path $env:LOCALAPPDATA 'Programs'))
  foreach ($r in $roots) {
    if (Test-Path $r) {
      $terminals+=@(Get-ChildItem $r -Directory -ErrorAction SilentlyContinue | ForEach-Object {Join-Path $_.FullName 'terminal64.exe'} | Where-Object {Test-Path $_})
    }
  }
}
  $terminals | Select-Object -Unique
}
$terminals=@(FindTerminals)
$terminal=''
if (!$SyntheticOnly) {
if ($terminals.Count -eq 1) {$terminal=$terminals[0]}
elseif ($terminals.Count -gt 1) {
  $terminals | ForEach-Object {Write-Host $_}
  $terminal=Read-Host '检测到多个 MT5，请输入准确的程序路径（直接回车仅合成行情）'
} else {
  Write-Host '未检测到 MT5，可尝试官方签名安装器。' -ForegroundColor Yellow
  if ((Read-Host '尝试下载安装官方 MT5？输入 y 确认，回车跳过') -eq 'y') {
    try {
      $installer=Join-Path $cache 'mt5setup.exe'
      DownloadSigned 'https://download.mql5.com/cdn/web/metaquotes.software.corp/mt5/mt5setup.exe' $installer 'MetaQuotes'
      Start-Process $installer -Wait
      Write-Host 'Open MT5 and sign in to your demo account. The online installer may still fail with 403.'
    } catch {Write-Warning "MT5 download/install not confirmed: $($_.Exception.Message). Use a provider-preinstalled terminal or official support."}
  }
  $terminals=@(FindTerminals)
  if ($terminals.Count -eq 1) {$terminal=$terminals[0]}
  else {$terminal=Read-Host '请输入已安装的 terminal64.exe 路径，直接回车则仅测试合成行情'}
}
}
$subs='';$server=''
if ($terminal) {
  if (!(Test-Path $terminal -PathType Leaf) -or (Split-Path $terminal -Leaf) -notin 'terminal64.exe','terminal.exe') {throw "Invalid MT5 path"}
  $raw=& $venv quick_service.py probe --terminal $terminal
  if ($LASTEXITCODE -eq 0) {$probe=$raw | ConvertFrom-Json}
  else {$probe=$null}
  if (!$probe -or !$probe.connected) {
    Write-Host '请在 MT5 中自行登录 DEMO 模拟账户，确认右下角连接正常。' -ForegroundColor Yellow
    if ((Read-Host '登录后输入 y 重试，直接回车跳过') -eq 'y') {
      $raw=& $venv quick_service.py probe --terminal $terminal
      if ($LASTEXITCODE -eq 0) {$probe=$raw | ConvertFrom-Json}
    }
  }
  if ($probe -and $probe.connected) {
    Write-Host "Connected: $($probe.server) / $($probe.kind). Read-only feed, no broker orders."
    Write-Host "Visible instruments: $($probe.visible -join ', ')"
    $server=$probe.server
    $subs=Read-Host "品种:周期组合（直接回车使用建议值 $($probe.suggested)）"
    if (!$subs) {$subs=$probe.suggested}
    if (!$subs) {throw "Choose at least one visible symbol with a timeframe"}
  } else {Write-Warning 'MT5 not connected. Continuing synthetic mode; rerun after login.';$terminal=''}
}
if ($subs) {Native $venv @('quick_service.py','configure','--subscriptions',$subs,'--server',$server,'--terminal',$terminal)}
else {Native $venv @('quick_service.py','configure')}
Step '[3/5] 配置当前 Windows 用户的后台运行'
$pythonw=Join-Path $dest '.venv\Scripts\pythonw.exe'
$runner=Join-Path $dest 'quick_service.py'
$trigger=New-ScheduledTaskTrigger -AtLogOn -User $who.Name
$settings=New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries
$taskUser=New-ScheduledTaskPrincipal -UserId $who.Name -LogonType Interactive -RunLevel Limited
foreach ($role in @('engine','bridge')) {
  $name=if($role -eq 'engine'){$engineTask}else{$bridgeTask}
  if ($role -eq 'bridge' -and !$subs) {
    Unregister-ScheduledTask -TaskName $name -Confirm:$false -ErrorAction SilentlyContinue
    continue
  }
  $action=New-ScheduledTaskAction -Execute $pythonw -Argument ('"'+$runner+'" run '+$role) -WorkingDirectory $dest
  Register-ScheduledTask -TaskName $name -Action $action -Trigger $trigger -Settings $settings -Principal $taskUser -Force | Out-Null
  Start-ScheduledTask -TaskName $name
}
$ok=$false
for ($i=0;$i -lt 25;$i++) {
  try {$health=Invoke-RestMethod -Uri 'http://127.0.0.1:8765/healthz' -TimeoutSec 2;if ($health.api_version -eq '1.0-rc1') {$ok=$true;break}} catch {}
  Start-Sleep -Seconds 1
}
if (!$ok) {throw "Local health check failed; inspect $data\engine.log"}
Native $venv @('quick_service.py','check')
Write-Host '本地服务和密钥验证通过，默认全局锁定。'
if (!$SkipNetwork) {
  & (Join-Path $dest 'quick_network.ps1') -NoDownloads:$NoDownloads
} else {
  Write-Host "本地服务已就绪，之后可运行 NETWORK.cmd 配置私有 HTTPS。"
}

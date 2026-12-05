$ErrorActionPreference='Stop'
$dest=Join-Path $env:LOCALAPPDATA 'QuantMobile\server'
$prefix='QuantMobile-Paper-'+[Security.Principal.WindowsIdentity]::GetCurrent().User.Value
Get-ScheduledTask -TaskName ($prefix+'-*') -ErrorAction SilentlyContinue | Select-Object TaskName,State | Format-Table
$py=Join-Path $dest '.venv\Scripts\python.exe'
if (Test-Path $py) {& $py (Join-Path $dest 'quick_service.py') diagnose}
$os=Get-CimInstance Win32_OperatingSystem
Write-Host ('内存总量 MB: '+[math]::Round($os.TotalVisibleMemorySize/1024)+'; 可用 MB: '+[math]::Round($os.FreePhysicalMemory/1024))
Get-CimInstance Win32_Processor | Select-Object LoadPercentage | Format-Table
Write-Host '诊断仅供检查，不包含访问密钥、账户余额或券商登录号。'

$ErrorActionPreference='Stop'
$prefix='QuantMobile-Paper-'+[Security.Principal.WindowsIdentity]::GetCurrent().User.Value
Write-Host '停止纸面会话，不会关闭券商持仓或外部 EA。'
if ((Read-Host '输入 STOP 确认') -ne 'STOP') {return}
$dest=Join-Path $env:LOCALAPPDATA 'QuantMobile\server'
$py=Join-Path $dest '.venv\Scripts\python.exe'
try {
  & $py (Join-Path $dest 'quick_service.py') halt
  if ($LASTEXITCODE -ne 0) {Write-Warning 'API halt not confirmed; stopping tasks directly.'}
} catch {Write-Warning 'API unavailable; stopping tasks directly.'}
foreach ($role in @('Engine','Bridge')) {
  $name=$prefix+'-'+$role
  if (Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue) {
    Disable-ScheduledTask -TaskName $name | Out-Null
    Stop-ScheduledTask -TaskName $name
  }
}
Write-Host '任务已停止并禁用；运行 START.cmd 重新启动，启动默认锁定。'

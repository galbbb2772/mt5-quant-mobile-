$ErrorActionPreference='Stop'
$prefix='QuantMobile-Paper-'+[Security.Principal.WindowsIdentity]::GetCurrent().User.Value
foreach ($role in @('Engine','Bridge')) {
  $name=$prefix+'-'+$role
  $task=Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue
  if ($task) {
    Enable-ScheduledTask -TaskName $name | Out-Null
    if ($task.State -ne 'Running') {Start-ScheduledTask -TaskName $name}
  } elseif ($role -eq 'Engine') {throw 'Run INSTALL.cmd first'}
}
Write-Host '后台任务启动请求已提交。通过 STATUS.cmd 检查状态，不能自动解除全局锁。'

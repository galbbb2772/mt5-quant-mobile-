$ErrorActionPreference='Stop'
$prefix='QuantMobile-Paper-'+[Security.Principal.WindowsIdentity]::GetCurrent().User.Value
Write-Host 'Stops the two paper tasks. Does not close broker positions or external EA.'
if ((Read-Host 'Confirm by typing STOP') -ne 'STOP') {return}
foreach ($role in @('Engine','Bridge')) {
  $name=$prefix+'-'+$role
  if (Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue) {Stop-ScheduledTask -TaskName $name}
}
Write-Host 'Tasks stopped. The next launch starts globally locked. Tailscale may remain connected.'

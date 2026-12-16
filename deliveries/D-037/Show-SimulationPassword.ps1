$ErrorActionPreference='Stop'
$protected=Get-Content "$PSScriptRoot/../pg-full/local/simulation.dpapi" | ConvertTo-SecureString
[Net.NetworkCredential]::new('admin',$protected).Password

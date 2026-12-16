param([Parameter(Mandatory)][ValidateSet('operator','reviewer','sim37')][string]$Account)
$ErrorActionPreference='Stop'
$name=@{operator='sz-admin';reviewer='sz-review';sim37='simulation'}[$Account]
$secret=Get-Content "$PSScriptRoot/../pg-full/local/$name.dpapi" | ConvertTo-SecureString
[Net.NetworkCredential]::new('', $secret).Password

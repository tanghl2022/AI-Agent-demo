$ErrorActionPreference = 'Stop'
$protected = Get-Content -LiteralPath "$PSScriptRoot/local/admin.dpapi" | ConvertTo-SecureString
[System.Net.NetworkCredential]::new('admin', $protected).Password

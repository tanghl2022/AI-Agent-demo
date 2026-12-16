#requires -Version 7.4
param([ValidateSet('knowledge','simulation')][string]$Mode='simulation',[switch]$Retry)
$ErrorActionPreference='Stop'
$target="$PSScriptRoot/../pg-full/local/$Mode.dpapi"
if($Retry){$key=[Net.NetworkCredential]::new("",(Get-Content $target | ConvertTo-SecureString)).Password} else {
if(Test-Path $target){throw 'Credentials already exist. Check previous installation.'}
$random=[Security.Cryptography.RandomNumberGenerator]
$key=[Convert]::ToHexString($random::GetBytes(24))
ConvertTo-SecureString $key -AsPlainText -Force | ConvertFrom-SecureString | Set-Content $target
}
try {
    if($Mode -eq 'knowledge'){
        $env:PG37_KB=$key
    } else {
        $salt=$random::GetBytes(32)
        $env:SIM_SALT=[Convert]::ToHexString($salt).ToLowerInvariant()
        $env:SIM_VERIFIER=[Convert]::ToHexString([Security.Cryptography.Rfc2898DeriveBytes]::Pbkdf2($key,$salt,600000,[Security.Cryptography.HashAlgorithmName]::SHA256,32)).ToLowerInvariant()
    }
    & D:\software\postgresql\bin\psql.exe -X -h 127.0.0.1 -U postgres -d postgres -v VERBOSITY=terse -f "$PSScriptRoot/$Mode.psql"
    if($LASTEXITCODE){throw 'Inspect installation before retrying'}
} finally {
    $env:PG37_KB=$null
    $env:SIM_SALT=$null
    $env:SIM_VERIFIER=$null
}

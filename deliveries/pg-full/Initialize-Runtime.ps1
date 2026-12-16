#requires -Version 7.2
$ErrorActionPreference='Stop'
$target="$PSScriptRoot/local/runtime.xml"
if(Test-Path $target){throw 'Runtime credentials already exist'}
$keys=@{}
foreach($name in 'java','agent','jwt','mcp','service'){
    $keys[$name]=ConvertTo-SecureString ([Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(32))) -AsPlainText -Force
}
$keys | Export-Clixml $target
try {
    $env:PG37_JAVA=[Net.NetworkCredential]::new('', $keys.java).Password
    $env:PG37_AGENT=[Net.NetworkCredential]::new('', $keys.agent).Password
    & D:\software\postgresql\bin\psql.exe -X -h 127.0.0.1 -U postgres -d wms_agent -f "$PSScriptRoot/runtime.psql"
    if($LASTEXITCODE){throw 'Runtime role creation failed. Inspect before retrying.'}
} finally {
    $env:PG37_JAVA=$null
    $env:PG37_AGENT=$null
}

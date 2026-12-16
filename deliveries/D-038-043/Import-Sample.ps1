#requires -Version 7.4
$ErrorActionPreference='Stop'
$path="$PSScriptRoot/../pg-full/local"
$src=@"
START TRANSACTION READ ONLY;
SELECT m.MAT_SKU_ID,b.MAT_BOX_ID,c.CELL_ID,m.MAT_COUNT
FROM sz_vms.storage_matbox_mat m
JOIN sz_vms.storage_matbox_table b ON b.MAT_BOX_ID=m.MAT_BOX_ID
JOIN sz_vms.storage_cell_info c ON b.CELL_ID=c.CELL_ID AND b.CLR_CENTER_NO=c.CLR_CENTER_NO
WHERE m.MAT_COUNT>0 AND m.MAT_SKU_ID<>'' AND floor(m.MAT_COUNT)=m.MAT_COUNT
ORDER BY m.MAT_SKU_ID,b.MAT_BOX_ID LIMIT 100;
ROLLBACK;
"@
$lines=& 'C:\Program Files\MySQL\MySQL Server 5.7\bin\mysql.exe' --host=localhost -uroot -N -B -e $src
if($LASTEXITCODE -or !$lines){throw 'No eligible records'}
$maps=@(@{},@{},@{})
$rows=foreach($line in $lines){
    $cols=$line.Split("`t")
    if($cols.Count -ne 4){throw 'Unexpected record'}
    foreach($i in 0..2){
        if(!$maps[$i].ContainsKey($cols[$i])){$maps[$i][$cols[$i]]=$maps[$i].Count+1}
    }
    @{material=('SZ{0:000}' -f $maps[0][$cols[0]]);box=('B'+$maps[1][$cols[1]]);cell=('C'+$maps[2][$cols[2]]);qty=[int]$cols[3]}
}
$env:SZ_ROWS=ConvertTo-Json -InputObject @($rows) -Compress
foreach($role in 'admin','review'){
    $file="$path/sz-$role.dpapi"
    if(Test-Path $file){throw 'Existing credentials, stop'}
    $rng=[Security.Cryptography.RandomNumberGenerator]
    $secret=[Convert]::ToHexString($rng::GetBytes(20))
    ConvertTo-SecureString $secret -AsPlainText -Force | ConvertFrom-SecureString | Set-Content $file
    $salt=$rng::GetBytes(32)
    $hash=[Security.Cryptography.Rfc2898DeriveBytes]::Pbkdf2($secret,$salt,600000,[Security.Cryptography.HashAlgorithmName]::SHA256,32)
    [Environment]::SetEnvironmentVariable("SZ_${role}_SALT".ToUpper(),[Convert]::ToHexString($salt).ToLower())
    [Environment]::SetEnvironmentVariable("SZ_${role}_HASH".ToUpper(),[Convert]::ToHexString($hash).ToLower())
}
& D:\software\postgresql\bin\psql.exe -X -h 127.0.0.1 -U postgres -d std_wms_ai -v VERBOSITY=terse -f "$PSScriptRoot/sz-sample.psql"
if($LASTEXITCODE){throw 'Sample failed'}

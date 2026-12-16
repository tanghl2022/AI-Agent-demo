$ErrorActionPreference='Stop'
Set-Location (Join-Path $PSScriptRoot '..')
if (!$env:LAB_DB_PASSWORD) { throw 'Set a dedicated LAB_DB_PASSWORD for the synthetic volume.' }
docker compose -f compose.mysql-lab.yml up -d mysql
if ($LASTEXITCODE) { throw 'Synthetic MySQL startup failed' }
function Test-SyntheticDatabase {
    for ($attempt=0;$attempt -lt 60;$attempt++) {
        $result = docker compose -f compose.mysql-lab.yml exec -T mysql sh -c 'MYSQL_PWD="$MYSQL_PASSWORD" mysql -h127.0.0.1 -u"$MYSQL_USER" "$MYSQL_DATABASE" -N -e "SELECT COUNT(*) FROM wms_health_day WHERE tenant=0x73796e746865746963;"' 2>$null
        if (!$LASTEXITCODE -and $result -eq '30') { return }
        Start-Sleep -Seconds 2
    }
    throw 'Synthetic day count or database initialization failed'
}
Test-SyntheticDatabase
docker compose -f compose.mysql-lab.yml restart mysql
if ($LASTEXITCODE) { throw 'MySQL restart failed' }
Test-SyntheticDatabase
Write-Output 'Synthetic MySQL persistence passed'

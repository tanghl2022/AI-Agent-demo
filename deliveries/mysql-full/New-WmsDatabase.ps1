#requires -Version 7.2
# Windows only. Generate a single MySQL script without connecting to any server.
[CmdletBinding()]
param([string]$Release = "$PSScriptRoot/../../../wms-service/src/main/resources/db/release")
$ErrorActionPreference = 'Stop'
if (!$IsWindows) { throw 'Windows DPAPI is required for the local administrator secret.' }
$out = Join-Path $PSScriptRoot 'local'
if (Test-Path -LiteralPath $out) { throw 'Output already exists. Preserve the matching SQL and credential before generating another set.' }
$files = 'V6_fresh','V7_admin','V8_knowledge','V9_health','V10_history','V11_knowledge_access','V14_operations','V19_ai','V24_business'
$ddl = @()
$menus = @()
foreach ($version in $files) {
    $content = Get-Content -LiteralPath (Join-Path $Release "$version.sql") -Raw -Encoding utf8
    $content = $content -replace '(?m)^--[^\r\n]*',''
    foreach ($part in $content.Split(';')) {
        $statement = $part.Trim()
        if (!$statement) { continue }
        if ($statement -match '^CREATE (TABLE|INDEX) ') { $ddl += "$statement;" }
        elseif ($statement -match '^INSERT INTO sys_menu\(') { $menus += "$statement;" }
        elseif ($statement -notmatch '^INSERT INTO sys_(tenant|role)_menu SELECT ') {
            throw "Unexpected migration statement in $version"
        }
    }
}
# Existing-tenant backfills in the incremental scripts are replaced by fresh grants below.
$tables = @($ddl | Where-Object { $_ -match '^CREATE TABLE ' })
$codes = [regex]::Matches(($menus -join [Environment]::NewLine),"\('([a-z]+)','") | ForEach-Object { $_.Groups[1].Value }
if ($tables.Count -ne 36 -or ($codes | Sort-Object -Unique).Count -ne 34) {
    throw "Review migration inventory: $($tables.Count) tables, $($codes.Count) menus"
}
$random = [Security.Cryptography.RandomNumberGenerator]
$secret = [Convert]::ToBase64String($random::GetBytes(24))
$salt = $random::GetBytes(32)
$hash = [Security.Cryptography.Rfc2898DeriveBytes]::Pbkdf2($secret,$salt,600000,[Security.Cryptography.HashAlgorithmName]::SHA256,32)
$saltHex = [Convert]::ToHexString($salt).ToLowerInvariant()
$verifier = [Convert]::ToHexString($hash).ToLowerInvariant()
$sql = @"
-- MySQL 8.0.16+ ONLY. New database only. Stop at first error. Do not rerun.
SET NAMES utf8mb4;
CREATE DATABASE std_wms_ai CHARACTER SET utf8mb4 COLLATE utf8mb4_bin;
USE std_wms_ai;
SET SESSION default_storage_engine=InnoDB;

$($ddl -join [Environment]::NewLine)

START TRANSACTION;
$($menus -join [Environment]::NewLine)

INSERT INTO sys_tenant(id,label,enabled) VALUES ('default','企业管理',TRUE);
INSERT INTO sys_warehouse(tenant,id,label,enabled) VALUES ('default','WH001','一号仓',TRUE);
INSERT INTO sys_user(tenant,id,label,enabled) VALUES ('default','admin','平台管理员',TRUE);
INSERT INTO sys_role(tenant,id,label,enabled) VALUES
 ('default','platform','平台管理员',TRUE),
 ('default','reader','库存查询员',TRUE),
 ('default','requester','业务申请员',TRUE),
 ('default','reviewer','业务审批员',TRUE),
 ('default','monitor','运维查看员',TRUE);
INSERT INTO sys_user_role(tenant,warehouse,user_id,role_id) VALUES ('default','WH001','admin','platform');
INSERT INTO sys_tenant_menu(tenant,menu_code) SELECT 'default',code FROM sys_menu WHERE enabled;
-- Same platform grants as AdminService.provision. No implicit freeze or monitor privileges.
INSERT INTO sys_role_menu(tenant,role_id,menu_code)
 SELECT 'default','platform',code FROM sys_menu WHERE enabled AND
 (permission_code IN ('inventory:read','profile:read','transfer:request','transfer:approve')
 OR permission_code LIKE 'admin:%' OR permission_code LIKE 'platform:%');
INSERT INTO sys_role_menu(tenant,role_id,menu_code)
 SELECT r.tenant,r.id,m.code FROM sys_role r CROSS JOIN sys_menu m
 WHERE r.tenant='default' AND r.id IN ('reader','requester','reviewer','monitor') AND m.enabled AND
 (m.permission_code='profile:read'
 OR (r.id<>'monitor' AND m.permission_code='inventory:read')
 OR (r.id='requester' AND m.permission_code IN ('freeze:request','transfer:request'))
 OR (r.id='reviewer' AND m.permission_code IN ('freeze:approve','transfer:approve'))
 OR (r.id='monitor' AND m.permission_code='monitor:read'));
INSERT INTO sys_password(tenant,user_id,salt,verifier) VALUES ('default','admin','$saltHex','$verifier');
COMMIT;

SELECT COUNT(*) AS base_tables FROM information_schema.tables WHERE table_schema='std_wms_ai' AND table_type='BASE TABLE';
SELECT COUNT(*) AS registered_menus FROM sys_menu;
SELECT role_id,COUNT(*) AS granted_menus FROM sys_role_menu WHERE tenant='default' GROUP BY role_id;
"@
New-Item -ItemType Directory -Path $out | Out-Null
ConvertTo-SecureString -String $secret -AsPlainText -Force | ConvertFrom-SecureString |
    Set-Content -LiteralPath "$out/admin.dpapi" -Encoding ascii
Set-Content -LiteralPath "$out/std_wms_ai.sql" -Value $sql -Encoding utf8NoBOM
Write-Output "$out/std_wms_ai.sql"

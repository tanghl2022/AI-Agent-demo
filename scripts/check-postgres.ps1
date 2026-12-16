#requires -Version 7.4
$ErrorActionPreference='Stop'
$base='http://127.0.0.1:5173'
$common=@{NoProxy=$true; MaximumRedirection=0; TimeoutSec=45}
if((Invoke-WebRequest @common "$base/").StatusCode -ne 200){throw 'Vite unavailable'}
$login=@{tenant='default';user='admin';password=(& "$PSScriptRoot/../deliveries/pg-full/Show-InitialPassword.ps1")}
$account=Invoke-RestMethod @common "$base/api/system/login" -Method Post -ContentType application/json -Body ($login | ConvertTo-Json)
$headers=@{Authorization="Bearer $($account.token)"}
try {
    $profile=Invoke-RestMethod @common "$base/api/agent/access" -Headers $headers
    if($profile.user -ne 'admin' -or $profile.warehouse -ne 'WH001' -or $profile.tenant -ne 'default'){throw 'Scope mismatch'}
    "Session OK, menus=$($profile.menus.Count)"
    $body=@{conversationId='pg-acceptance';message='库存健康'} | ConvertTo-Json
    $report=Invoke-RestMethod @common "$base/api/agent/health" -Headers $headers -Method Post -ContentType 'application/json; charset=utf-8' -Body $body
    if(!$report.answer){throw 'No health response'}
    $report.answer
    $kb=Invoke-WebRequest @common "$base/api/agent/kb" -Method Post -Headers $headers -ContentType application/json -Body '{"conversationId":"knowledge","message":"bases","action":"bases","payload":{}}'
    if($kb.Content.TrimStart() -notlike '`[*'){throw 'Unexpected KB payload'}
    'Knowledge list OK'
    $stream=Invoke-WebRequest @common "$base/api/agent/chat/stream" -Method Post -Headers $headers -ContentType 'application/json; charset=utf-8' -Body $body
    if($stream.Content -notmatch '"DONE"' -or $stream.Content -match 'SYSTEM_FAILED'){throw 'Chat SSE failed'}
    'Chat SSE OK'
} finally {
    Invoke-RestMethod @common "$base/api/system/logout" -Method Post -Headers $headers -ContentType application/json -Body '{}' | Out-Null
}
$expired=Invoke-WebRequest @common "$base/api/agent/access" -Headers $headers -SkipHttpErrorCheck
if($expired.StatusCode -ne 401){throw 'Session still valid'}
'Logout OK'

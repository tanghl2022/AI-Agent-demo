#requires -Version 7.4
param([ValidateRange(0,30)][int]$KnowledgeSamples=0)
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
    if(($kb.Content | ConvertFrom-Json).base -contains '模拟立库规程'){throw 'Cross-tenant knowledge leak'}
    'Knowledge list OK'
    if($KnowledgeSamples){
        $handler=[Net.Http.HttpClientHandler]::new()
        $handler.UseProxy=$false
        $handler.AllowAutoRedirect=$false
        $client=[Net.Http.HttpClient]::new($handler)
        $client.DefaultRequestHeaders.Authorization=[Net.Http.Headers.AuthenticationHeaderValue]::new('Bearer',$account.token)
        try {
            $times=foreach($i in 1..$KnowledgeSamples){
                $watch=[Diagnostics.Stopwatch]::StartNew()
                $requests=foreach($action in 'bases','roles'){
                    $json=@{conversationId='knowledge';message=$action;action=$action;payload=@{base=''}} | ConvertTo-Json -Compress
                    $content=[Net.Http.StringContent]::new($json,[Text.Encoding]::UTF8,'application/json')
                    $client.PostAsync("$base/api/agent/kb",$content)
                }
                foreach($pending in $requests){
                    $response=$pending.GetAwaiter().GetResult()
                    try { $response.EnsureSuccessStatusCode() | Out-Null } finally { $response.Dispose() }
                }
                $watch.ElapsedMilliseconds
            }
            "Knowledge bases + roles (ms): $($times -join ', ')"
        } finally { $client.Dispose() }
    }
    $stream=Invoke-WebRequest @common "$base/api/agent/chat/stream" -Method Post -Headers $headers -ContentType 'application/json; charset=utf-8' -Body $body
    if($stream.Content -notmatch '"DONE"' -or $stream.Content -match 'SYSTEM_FAILED'){throw 'Chat SSE failed'}
    'Chat SSE OK'
} finally {
    Invoke-RestMethod @common "$base/api/system/logout" -Method Post -Headers $headers -ContentType application/json -Body '{}' | Out-Null
}
$expired=Invoke-WebRequest @common "$base/api/agent/access" -Headers $headers -SkipHttpErrorCheck
if($expired.StatusCode -ne 401){throw 'Session still valid'}
'Logout OK'

#requires -Version 7.4
param([switch]$SeedKnowledge)
$ErrorActionPreference='Stop'
$root='http://127.0.0.1:5173/api'
$options=@{NoProxy=$true;MaximumRedirection=0;TimeoutSec=45;ContentType='application/json; charset=utf-8'}
$secret=Get-Content "$PSScriptRoot/../pg-full/local/simulation.dpapi" | ConvertTo-SecureString
$body=@{tenant='sim37';user='admin';password=[Net.NetworkCredential]::new('', $secret).Password}
$account=Invoke-RestMethod @options "$root/system/login" -Method Post -Body ($body | ConvertTo-Json)
$options.Headers=@{Authorization="Bearer $($account.token)"}
function Invoke-SimKnowledge($action,$data){
    $b=@{conversationId='knowledge';message=$action;action=$action;payload=$data}
    Invoke-RestMethod @options "$root/agent/kb" -Method Post -Body ($b | ConvertTo-Json -Depth 6)
}
try {
    $profile=Invoke-RestMethod @options "$root/agent/access"
    if($profile.tenant -ne 'sim37' -or $profile.warehouse -ne 'WH001'){throw 'Unexpected scope'}
    $layout=Invoke-RestMethod @options "$root/system/storage/MAT002"
    if($layout.count -ne 2 -or $layout.total -ne 100 -or $layout.difference -ne 0){throw 'Slot mismatch'}
    'Storage OK'
    $base='模拟立库规程'
    $title='模拟缺货复核'
    if($SeedKnowledge){
        Invoke-SimKnowledge create @{base=$base} | Out-Null
        Invoke-SimKnowledge acl @{base=$base;roles=@('platform','reader')} | Out-Null
        $text='【模拟制度，仅用于测试】缺货复核时先核对库位、料箱和分格数量，再检查预占、冻结和采购到货承诺。跨仓调拨需要人工审批。'
        $v=Invoke-SimKnowledge upload @{base=$base;title=$title;filename='sample.txt';content=[Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($text))}
        Invoke-SimKnowledge publish @{base=$base;title=$title;rev=$v.rev} | Out-Null
    }
    $hits=Invoke-SimKnowledge search @{base=$base;query='缺货复核'}
    if(!$hits -or $hits[0].text -notlike '*模拟制度*'){throw 'Missing simulated policy'}
    'KB OK'
    $b=@{message='经营诊断';conversationId='sim37-acceptance'} | ConvertTo-Json
    $stream=Invoke-WebRequest @options "$root/agent/chat/stream" -Method Post -Body $b
    $events=$stream.Content -split "\n" | Where-Object {$_ -like 'data: *'} | ForEach-Object {$_.Substring(6) | ConvertFrom-Json}
    $answer=$events[-1].data
    $answer.answer | Select-Object -First 1 | ForEach-Object {$_.Substring(0,[Math]::Min(350,$_.Length))}
    $item=$answer.health.rows | Where-Object code -eq MAT002
    if($item.plan.remaining -ne 10 -or $item.plan.delayCurve[1].transferGap -ne 30){throw 'Transfer evidence mismatch'}
    if($answer.health.rows.Count -ne 6 -or $answer.answer -notmatch '延期临界点'){throw 'Diagnosis failed'}
} finally {
    Invoke-RestMethod @options "$root/system/logout" -Method Post -Body '{}' | Out-Null
}

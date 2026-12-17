#requires -Version 7.4
$ErrorActionPreference='Stop'
$root='http://127.0.0.1:5173/api'
$options=@{NoProxy=$true;MaximumRedirection=0;TimeoutSec=240;ContentType='application/json; charset=utf-8'}
$secret=Get-Content "$PSScriptRoot/../pg-full/local/simulation.dpapi" | ConvertTo-SecureString
$login=@{tenant='sim37';user='admin';password=[Net.NetworkCredential]::new('', $secret).Password}
$account=Invoke-RestMethod @options "$root/system/login" -Method Post -Body ($login | ConvertTo-Json)
$options.Headers=@{Authorization="Bearer $($account.token)"}
try {
    if($account.profile.tenant -ne 'sim37' -or $account.profile.warehouse -ne 'WH001'){throw 'Unexpected scope'}
    foreach($code in 'simulation','faq','vectors','evaluation','permissions','parameters'){
        if($code -notin $account.profile.menus.code){throw "menu $code"}
    }
    "6 menus verified"
    $thread='test56-'+[guid]::NewGuid()
    function Invoke-Check56($path,$message){
        $body=@{message=$message;conversationId=$thread}|ConvertTo-Json -Compress
        Invoke-RestMethod @options "$root/agent/$path" -Method Post -Body $body
    }
    $cfg=Invoke-Check56 ai-settings parameters
    if(!$cfg.'向量模型'){throw 'parameters'}
    $plan=Invoke-Check56 health 跨仓调拨建议
    if(!($plan.health.rows | Where-Object {$_.plan.scenarios})){Write-Warning 'No current health snapshot'}
    $summary=Invoke-RestMethod @options "$root/system/documents/holds?state=SIMULATE&material=MAT002"
    if($summary.summary -notmatch '未执行释放'){throw 'simulation'}
    $summary.summary
    $expect='MAT002','总账预占','早于今天','出库缺口','剩余缺口'
    $i=0
    "simulation rows $($plan.health.rows.Count)"
    $timer=[Diagnostics.Stopwatch]::StartNew()
    foreach($q in '查询 MAT002 的库存','为什么预占这么多？','哪些已经超期了？','MAT002 出库订单为什么库存不足？','如果释放这些超期预占今天出库缺口如何？'){
        $timer.Restart()
        $r=Invoke-Check56 chat/stream $q
        if($r -notmatch $expect[$i]){throw "Missing result $i"}
        "Check $i elapsed $($timer.ElapsedMilliseconds) ms"
        $i++
    }
}finally{
    Invoke-RestMethod @options "$root/system/logout" -Method Post -Body '{}' | Out-Null
}

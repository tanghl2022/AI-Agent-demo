#requires -Version 7.4
$ErrorActionPreference='Stop'
$root='http://127.0.0.1:5173/api'
$options=@{NoProxy=$true;MaximumRedirection=0;TimeoutSec=45;ContentType='application/json; charset=utf-8'}
$secret=Get-Content "$PSScriptRoot/../pg-full/local/simulation.dpapi" | ConvertTo-SecureString
$login=@{tenant='sim37';user='admin';password=[Net.NetworkCredential]::new('', $secret).Password}
$account=Invoke-RestMethod @options "$root/system/login" -Method Post -Body ($login | ConvertTo-Json)
$options.Headers=@{Authorization="Bearer $($account.token)"}
try {
    if($account.profile.tenant -ne 'sim37' -or $account.profile.warehouse -ne 'WH001'){throw 'Unexpected scope'}
    $cases=@(
        @('receipts','今天有哪些入库订单没有完成？为什么？','IN-4401','等待供应商确认'),
        @('shipments','哪些出库订单因为库存不足无法执行？','OUT-4503','缺口 13 件'),
        @('holds','MAT002 的 80 件预占库存分别被哪些订单占用？','OUT-4501','OUT-4502'),
        @('batches','这批库存从什么时候入库，经过哪些库位？','STAGE-01','A-002'),
        @('transferlog','调拨单为什么还没有执行完成？','等待独立审批','尚未生成执行单'),
        @('counts','哪些盘点差异可能是出入库操作导致的？','OUT-4901','仅为线索')
    )
    foreach($case in $cases){
        $kind=$case[0]
        $timer=[Diagnostics.Stopwatch]::StartNew()
        $page=Invoke-RestMethod @options "$root/system/documents/$kind"
        $ms=$timer.ElapsedMilliseconds
        if(!$page.rows -or $page.warehouse -ne 'WH001'){throw "$kind page"}
        $timer.Restart()
        $body=@{message=$case[1];conversationId='docs50'}|ConvertTo-Json
        $stream=Invoke-WebRequest @options "$root/agent/chat/stream" -Method Post -Body $body
        $events=$stream.Content -split "\n" | Where-Object {$_ -like 'data: *'} | ForEach-Object {$_.Substring(6)|ConvertFrom-Json}
        $answer=$events[-1].data.answer
        if(!$answer -or !$answer.Contains($case[2]) -or !$answer.Contains($case[3])){throw "$kind failed: $answer"}
        "$kind page=$ms ms SSE=$($timer.ElapsedMilliseconds) ms"
    }
    $test=Invoke-RestMethod @options "$root/system/documents/holds?material=MAT002&state=HELD"
    if($test.total -ne 2 -or $test.summary -notmatch '差额 0 件'){throw 'holds'}
    $exact=Invoke-RestMethod @options "$root/system/documents/shipments?doc=OUT-4503"
    if($exact.total -ne 1 -or $exact.rows[0].doc -ne 'OUT-4503'){throw 'exact document'}
    $body=@{conversationId='docs50';message='请批准调拨单'}|ConvertTo-Json
    $deny=Invoke-RestMethod @options "$root/agent/chat" -Method Post -Body $body
    if($deny.answer -notlike '*只读*'){throw 'not read-only'}
    foreach($path in 'agent/workbench/approve','workflow/freeze/resume'){
        $res=Invoke-WebRequest @options "$root/$path" -Method Post -Body '{}' -SkipHttpErrorCheck
        if($res.StatusCode -notin 404,405){throw "Unexpected write route $path"}
    }
    'Read-only boundary OK'
}finally{
    Invoke-RestMethod @options "$root/system/logout" -Method Post -Body '{}' | Out-Null
}

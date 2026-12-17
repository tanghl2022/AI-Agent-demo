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
    foreach($code in 'comparison','strategies'){
        if($code -notin $account.profile.menus.code){throw "menu $code"}
    }
    function Invoke-KnowledgeCheck($action,$payload){
        $body=@{message=$action;action=$action;conversationId='knowledge';payload=$payload}|ConvertTo-Json -Depth 10 -Compress
        Invoke-RestMethod @options "$root/agent/kb" -Method Post -Body $body
    }
    $base='入库订单规则'
    $info=Invoke-KnowledgeCheck vector-status @{base=$base}
    if(!$info.embedding -or $info.live -ne $info.ready -or !$info.live){throw 'Published embeddings incomplete'}
    foreach($query in '网点如何申请领取现金','银行分支机构需要提取现钞的步骤'){
        $timer=[Diagnostics.Stopwatch]::StartNew()
        $hits=Invoke-KnowledgeCheck search @{base=$base;query=$query}
        if(!$hits -or !($hits | Where-Object {$null -ne $_.cosine})){throw 'No dense recall'}
        if($hits.warning -join ''){throw 'Unexpected fallback'}
        "Results $($hits.Count) · $($timer.ElapsedMilliseconds) ms"
        $hits | Select-Object source,cosine,bm25,similarity
    }
}finally{
    Invoke-RestMethod @options "$root/system/logout" -Method Post -Body '{}' | Out-Null
}

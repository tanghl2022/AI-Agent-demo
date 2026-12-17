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
    $bases=Invoke-KnowledgeCheck bases @{}
    if(!$bases){throw 'Select a knowledge base first'}
    $seen=0
    foreach($b in $bases){
        $base=$b.base
        $info=Invoke-KnowledgeCheck vector-status @{base=$base}
        if($info.provider -ne 'local' -or $info.embedding -ne 'qwen3-embedding:4b'){throw 'Unexpected model'}
        while($info.indexed -lt $info.total){
            $previous=$info.indexed
            $batch=Invoke-KnowledgeCheck build-index @{base=$base}
            $info=Invoke-KnowledgeCheck vector-status @{base=$base}
            "$($info.indexed)/$($info.total)"
            if($info.indexed -le $previous){throw 'No indexing progress'}
        }
        $seen+=$info.indexed
        $hits=Invoke-KnowledgeCheck search @{base=$base;query='网点如何申请领取现金'}
        "hits $($hits.Count) dense $(($hits | Where-Object {$null -ne $_.cosine} | Measure-Object).Count)"
    }
    "Indexed $seen"
}finally{
    Invoke-RestMethod @options "$root/system/logout" -Method Post -Body '{}' | Out-Null
}

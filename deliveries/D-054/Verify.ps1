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
        $versions=Invoke-KnowledgeCheck versions @{base=$base}
        foreach($v in $versions){
            $chunks=Invoke-KnowledgeCheck chunks @{base=$base;title=$v.title;rev=$v.rev}
            if($chunks.Count -ne $v.count){throw 'version mismatch'}
            for($i=0;$i -lt $chunks.Count;$i++){
                if(!$chunks[$i].chunkId -or $chunks[$i].seq -ne $i+1){throw 'chunk mismatch'}
            }
            $seen+=$chunks.Count
        }
        $hits=Invoke-KnowledgeCheck search @{base=$base;query='入库'}
        "retrieval OK · hits $($hits.Count)"
    }
    "Validated $seen chunks"
}finally{
    Invoke-RestMethod @options "$root/system/logout" -Method Post -Body '{}' | Out-Null
}

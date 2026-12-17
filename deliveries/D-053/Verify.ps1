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
    $base=$bases[0].base
    $null=Invoke-KnowledgeCheck strategies @{base=$base}
    $file=Get-Item "$PSScriptRoot/../D-051/README.md"
    $inputData=@{base=$base;title='V51';filename=$file.Name;content=[Convert]::ToBase64String([IO.File]::ReadAllBytes($file.FullName))}
    foreach($mode in 'auto','heading','fixed','paragraph','semantic','qa'){
        $inputData.config=@{mode=$mode}
        $data=Invoke-KnowledgeCheck preview $inputData
        if(!$data.chunks.Count -or !$data.digest){throw $mode}
        "$mode $($data.chunks.Count)"
    }
    $versions=Invoke-KnowledgeCheck versions @{base=$base}
    if($versions.Count -ge 2){
        $result=Invoke-KnowledgeCheck compare @{base=$base;versions=@($versions[0],$versions[1]);query='入库'}
        if($result.Count -ne 2){throw 'comparison'}
        'Comparison OK'
    }
    'Preview OK'
}finally{
    Invoke-RestMethod @options "$root/system/logout" -Method Post -Body '{}' | Out-Null
}

#requires -Version 7.4
param([switch]$BuildIndex,[switch]$ReviewFixture)
$ErrorActionPreference='Stop'
$base='http://127.0.0.1:5173/api'
function Invoke-WorkbenchRequest($path,$data){
    $route=if($path.StartsWith("workbench/")){"system"}else{"agent"}
    Invoke-RestMethod @options "$base/$route/$path" -Method Post -Body ($data|ConvertTo-Json -Depth 6)
}
foreach($who in 'operator','reviewer','admin'){
    $options=@{NoProxy=$true;MaximumRedirection=0;TimeoutSec=45;ContentType='application/json; charset=utf-8'}
    $file=@{operator='sz-admin';reviewer='sz-review';admin='simulation'}[$who]
    $tenant=if($who -eq 'admin'){'sim37'}else{'sztrial'}
    $secret=Get-Content "$PSScriptRoot/../pg-full/local/$file.dpapi" | ConvertTo-SecureString
    $b=@{tenant=$tenant;user=$who;password=[Net.NetworkCredential]::new('', $secret).Password}
    $account=Invoke-RestMethod @options "$base/system/login" -Method Post -Body ($b|ConvertTo-Json)
    $options.Headers=@{Authorization="Bearer $($account.token)"}
    try {
        if($account.profile.tenant -ne $tenant){throw 'scope'}
        if($tenant -eq 'sztrial'){
            $catalog=Invoke-WorkbenchRequest workbench/catalog @{material='*'}
            if($catalog.Count -ne 10 -or $catalog[0].material -ne 'SZ001'){throw 'Catalog mismatch'}
            $book=Invoke-WorkbenchRequest workbench/ledger @{material='SZ001'}
            if($book.difference -ne 0 -or !$book.slots){throw 'SZ reconciliation'}
            $null=Invoke-WorkbenchRequest workbench/jobs @{}
            $null=Invoke-WorkbenchRequest workbench/tasks @{}
            "$who scope OK"
            continue
        }
        $kb=@{conversationId='knowledge';message='index';action='build-index';payload=@{base='模拟立库规程'}}
        if($BuildIndex){
            $index=Invoke-WorkbenchRequest kb $kb
            if($index.indexed -lt 1){throw 'index'}
            "Indexed $($index.indexed)"
        }
        $quote=Invoke-WorkbenchRequest workbench/compare @{material='MAT002';expedite=80;transfer=30;penalty=10;days=2}
        if($quote.options.Count -ne 3 -or $quote.options[0].cost -ne 80 -or $quote.options[1].cost -ne 330 -or $quote.options[2].cost -ne 350){throw 'cost'}
        'Scenario costs verified'
        $stream=Invoke-WebRequest @options "$base/agent/chat/stream" -Method Post -Body (@{message='异常调查 MAT002';conversationId='test43'}|ConvertTo-Json)
        $events=$stream.Content -split "\n" | Where-Object {$_ -like 'data: *'} | ForEach-Object {$_.Substring(6)|ConvertFrom-Json}
        $answer=$events[-1].data.answer
        if($answer -notmatch '预占80件' -or $answer -notmatch '制度依据' -or $answer -notmatch '延期临界点'){throw "Trace failed: $($answer.Substring(0,[Math]::Min(200,$answer.Length)))"}
        'Evidence, forecast and policy OK'
        $plan=Invoke-WorkbenchRequest investigate @{conversationId='ledger';message='MAT002'}
        if(!$plan.steps -or $plan.steps.Count -lt 2){throw 'Missing plan'}
        if($ReviewFixture){
            $id=[guid]::NewGuid().ToString()
            $due=Get-Date -Format 'yyyy-MM-dd'
            $null=Invoke-WorkbenchRequest workbench/track @{material='MAT002';id=$id;decision=($plan.steps -join '。');due=$due}
            $null=Invoke-WorkbenchRequest workbench/close @{material='MAT002';id=$id;outcome='模拟复盘，未进行实际库存操作'}
            $task=Invoke-WorkbenchRequest workbench/tasks @{} | ForEach-Object {$_} | Where-Object id -eq $id
            if(!$task.outcome -or $task.actual -ne 5){throw 'Missing review'}
            $text='模拟复盘，未进行实际库存操作。'+$task.decision
            $draft=Invoke-WorkbenchRequest kb @{message='upload';conversationId='ledger';action='upload';payload=@{
                base='模拟立库规程';title="复盘 MAT002 $id";filename='review.txt';content=[Convert]::ToBase64String([Text.Encoding]::UTF8.GetBytes($text))
            }}
            if(!$draft.rev){throw 'Draft failed'}
            'Simulation task and draft OK'
        }
    } finally {
        Invoke-RestMethod @options "$base/system/logout" -Method Post -Body '{}' | Out-Null
    }
}

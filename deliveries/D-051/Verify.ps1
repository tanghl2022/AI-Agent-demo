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
    if($account.profile.menus.label -notcontains '库存作业'){throw 'menu'}
    $base="$root/system/workbench"
    $body=@{material='MAT002'}|ConvertTo-Json
    $ledger=Invoke-RestMethod @options "$base/ledger" -Method Post -Body $body
    if($null -eq $ledger.stock.version){throw 'stock version'}
    $lines=Invoke-RestMethod @options "$base/lines" -Method Post -Body $body
    if($lines.order_no -notcontains 'OUT-4501'){throw 'order'}
    foreach($path in 'post','approve','propose'){
        $response=Invoke-WebRequest @options "$base/$path" -Method Post -Body $body -SkipHttpErrorCheck
        if($response.StatusCode -notin 400,403){throw "$path invalid submission"}
    }
    foreach($message in '已释放的预占明细','哪些调拨单已撤销？','帮我释放 MAT002 的预占'){
        $query=@{conversationId='life51';message=$message}|ConvertTo-Json
        $answer=Invoke-RestMethod @options "$root/agent/chat" -Method Post -Body $query
        if($answer.answer -notmatch '共 [0-9]+ 条|只读'){throw $answer.answer}
        $answer.answer.Split([char]10)[0]
    }
    'Lifecycle read checks OK'
}finally{
    Invoke-RestMethod @options "$root/system/logout" -Method Post -Body '{}' | Out-Null
}

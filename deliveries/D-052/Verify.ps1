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
    $groups=$account.profile.menus.section | Select-Object -Unique
    $groups -join ' / '
    foreach($kind in 'areas shelves cells boxes materials stocks cellstock lotstock boxstock movements receiptlines shipmentlines putaway picking countplan countorders'.Split(' ')){
        if($kind -notin $account.profile.menus.code){throw "Missing $kind"}
        $page=Invoke-RestMethod @options "$root/system/views/$kind"
        if($page.warehouse -ne 'WH001' -or $page.rows.Count -gt 20){throw $kind}
        "$kind $($page.rows.Count)"
    }
    $optionsBody=@{kind='IN';material='MAT002';orderNo='';qty=1;due=''} | ConvertTo-Json
    $invalid=Invoke-WebRequest @options "$root/system/workbench/order" -Method Post -Body $optionsBody -SkipHttpErrorCheck
    if($invalid.StatusCode -ne 400){throw 'empty order'}
    'Validation OK'
}finally{
    Invoke-RestMethod @options "$root/system/logout" -Method Post -Body '{}' | Out-Null
}

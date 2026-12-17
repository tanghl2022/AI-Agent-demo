#requires -Version 7.4
param([switch]$VcsDemo, [string]$Jar="$PSScriptRoot/../deliveries/pg-full/local/wms-service.jar",
      [string[]]$Services=@('java','mcp','agent','web'))
$ErrorActionPreference='Stop'
$root=(Resolve-Path "$PSScriptRoot/..").Path
$local="$root/deliveries/pg-full/local"
$keys=Import-Clixml "$local/runtime.xml"
function Read-LocalKey($name){ [Net.NetworkCredential]::new('', $keys[$name]).Password }
function Start-WmsProcess($name,$port,$dir,$exe,$arguments,$vars){
    if($name -notin $Services){return}
    if($port -in [Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners().Port){throw "Port $port in use"}
    $vars.PGPASSWORD=$null
    $vars.NO_PROXY='127.0.0.1,localhost'
    $proc=Start-Process -FilePath $exe -ArgumentList $arguments -WorkingDirectory "$root/$dir" -Environment $vars -WindowStyle Hidden -PassThru -RedirectStandardOutput "$local/$name.log" -RedirectStandardError "$local/$name.err"
    for($i=0;$i -lt 90;$i++){
        if($proc.HasExited){throw "$name exited, inspect local logs"}
        if($port -in [Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners().Port){
            Write-Output "$name PID $($proc.Id) port $port"
            return
        }
        Start-Sleep -Seconds 1
    }
    throw "$name startup timeout"
}
$py="$root/backend/.venv/Scripts/python.exe"
$demoEnv=@{}
$webEnv=@{}
if($VcsDemo){
    if('agent' -notin $Services){throw 'VcsDemo requires agent in Services'}
    foreach($port in 8000,8002,8082){
        if($port -in [Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners().Port){throw "Port $port in use"}
    }
    $Services += 'vcs-java','vcs-mcp'
    $simToken=[Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(32))
    $vcsToken=[Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(32))
    $sim=(Resolve-Path "$root/../wms-service/vcs-simulator/src/main/java/demo/vcs/Simulator.java").Path
    $jdk=$env:VCS_JAVA
    if(!$jdk){$jdk=Get-ChildItem "$env:ProgramFiles/Java/jdk-17*/bin/java.exe" | Select-Object -Last 1 -ExpandProperty FullName}
    if(!$jdk){throw 'Set VCS_JAVA to JDK 17 java.exe'}
    Start-WmsProcess vcs-java 8082 . $jdk ('"'+$sim+'"') @{VCS_SIM_TOKEN=$simToken;VCS_SIM_PORT='8082'}
    Start-WmsProcess vcs-mcp 8002 vcs-mcp-server $py '-m vcs_mcp.server' @{
        VCS_SIM_TOKEN=$simToken;VCS_MCP_TOKEN=$vcsToken;VCS_MCP_PORT='8002';VCS_SIM_PORT='8082'
    }
    $demoEnv=@{VCS_DEMO_ENABLED='true';VCS_MCP_TOKEN=$vcsToken;VCS_MCP_PORT='8002'}
    $webEnv=@{VITE_VCS_DEMO='true'}
}
if('java' -in $Services){
    $jarPath=(Resolve-Path $Jar).Path
    $javaExe=if($VcsDemo){$jdk}else{"java"}
    Start-WmsProcess java 8080 . $javaExe "-jar `"$jarPath`"" @{
        WMS_KB_URL='jdbc:postgresql://127.0.0.1:5432/wms_knowledge'; WMS_KB_USER='wms_kb_login'
        WMS_KB_PASSWORD=[Net.NetworkCredential]::new('',(Get-Content "$local/knowledge.dpapi" | ConvertTo-SecureString)).Password
        SERVER_ADDRESS='127.0.0.1'; SERVER_PORT='8080'; WMS_ADVICE_TOKEN=(Read-LocalKey service)
        SPRING_DATASOURCE_URL='jdbc:postgresql://127.0.0.1:5432/std_wms_ai'
        SPRING_DATASOURCE_USERNAME='wms_java_login'; SPRING_DATASOURCE_PASSWORD=(Read-LocalKey java)
        WMS_HEALTH_FILE=$null; SPRING_SQL_INIT_MODE='never'; WMS_BOOTSTRAP_ENABLED='false'
    }
}
Start-WmsProcess mcp 8001 mcp-server $py '-m wms_mcp.server' @{
    MCP_ACCESS_TOKEN=(Read-LocalKey mcp); WMS_SERVICE_TOKEN=(Read-LocalKey service)
    WMS_SERVICE_BASE_URL='http://127.0.0.1:8080'; MCP_HOST='127.0.0.1'; MCP_PORT='8001'; MCP_PROPOSALS='false'
}
$uri="postgresql://wms_agent_login:$(Read-LocalKey agent)@127.0.0.1:5432/wms_agent"
Start-WmsProcess agent 8000 backend $py '-m wms_agent.run' ($demoEnv + @{
    CHECKPOINT_DB_URI=$uri; AUDIT_DB_URI=$uri; WMS_FEATURE_INDEX='true'; WMS_CHECKPOINT_PREPROVISIONED='true'; WMS_AGENT_LOOPBACK='true'; APP_ENV='production'; DEV_AUTH_ENABLED='false'
    MCP_ACCESS_TOKEN=(Read-LocalKey mcp); MCP_SERVER_URL='http://127.0.0.1:8001/mcp'
    WMS_JWT_KEY=(Read-LocalKey jwt); INVENTORY_TOOL_SOURCE='mcp'
    ADVICE_TENANT_ID='default'; ADVICE_WAREHOUSE_ID='WH001'
})
Start-WmsProcess web 5173 frontend node 'node_modules/vite/bin/vite.js --strictPort' $webEnv

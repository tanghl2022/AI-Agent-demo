# Local lab with isolated management data. Requires JDK 17, npm, a ready virtualenv and the sibling Java repository.
param(
    [switch]$Verify,
    [string]$Jdk = 'C:\Program Files\Java\jdk-17.0.20',
    [string]$Repository = 'D:\Depend\apache-maven-3.6.3\repository',
    [string]$H2 = 'D:\Depend\apache-maven-3.6.3\repository\com\h2database\h2\2.1.214\h2-2.1.214.jar'
)
$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '..')
$root = (Get-Location).Path
if (!$Verify) {
    $probe = [Net.Sockets.TcpClient]::new()
    try {
        $probe.Connect('127.0.0.1',8010)
        Write-Warning 'Port 8010 is occupied. Check http://127.0.0.1:8010/ before starting another instance.'
        return
    } catch [Net.Sockets.SocketException] {
        # Port is available.
    } finally { $probe.Dispose() }
}
$service = (Resolve-Path '../wms-service').Path
$build = Join-Path $root $(if ($Verify) { '.venv/verify-v6' } else { '.venv/lab-v7' })
New-Item -ItemType Directory -Force "$build/classes" | Out-Null
if (!(Test-Path $H2)) { throw 'H2 test jar missing' }
$report = Get-ChildItem "$service/target/surefire-reports/TEST-*.xml" | Select-Object -First 1
if (!$report) { throw 'Run Maven tests in wms-service first' }
$xml = [xml](Get-Content $report.FullName -Raw)
$cp = ($xml.testsuite.properties.property | Where-Object name -eq 'java.class.path').value
$libs = ($cp -split ';' | Where-Object { $_.StartsWith("$Repository\", [StringComparison]::OrdinalIgnoreCase) -and $_.EndsWith('.jar') }) -join ';'
$classpath = "$build/classes;$service/src/main/resources;$libs;$H2".Replace('\','/')
$sources = (Get-ChildItem "$service/src" -Recurse -Filter '*.java' |
    ForEach-Object { '"' + $_.FullName.Replace('\','/') + '"' }) -join ' '
Set-Content "$build/compile.txt" "-parameters -encoding UTF-8 -d classes -cp `"$classpath`" $sources" -Encoding ascii
Set-Content "$build/provider.txt" "-ea -Dfile.encoding=UTF-8 -Dspring.sql.init.encoding=UTF-8 -cp `"$classpath`" org.example.ReleaseProvider" -Encoding ascii
Push-Location $build
try {
    & "$Jdk/bin/javac.exe" '@compile.txt'
    if ($LASTEXITCODE) { throw 'Java fixture compilation failed' }
} finally { Pop-Location }
npm.cmd --prefix frontend run build
if ($LASTEXITCODE) { throw 'Frontend build failed' }
$env:LAB_JAVA_DIR = $build
$env:LAB_JAVA = "$Jdk/bin/java.exe"
$env:PYTHONPATH = "$root/backend;$root/mcp-server"
$sample = Get-Content backend/evaluations/health-synthetic.json -Raw | ConvertFrom-Json
$env:WMS_HEALTH_FILE = "$build/{tenant}-{warehouse}.json"
$scopes = if ($Verify) { 'T-W' } else { 'lab-demo','sandbox-A','sandbox-B' }
foreach ($scope in $scopes) {
    $t,$w = $scope.Split('-')
    $items = $sample.items
    if ($w -eq 'B') {
        $items = @(@{code='MAT002';available=5;outbound30=0;outboundCost30=0;stockValueSum30=60000;demand30=0;
            lots=@(@{ageDays=100;quantity=100;unitCost=20});receipts=@()})
    }
    @{tenant=$t;warehouse=$w;day=(Get-Date -Format 'yyyy-MM-dd');version=$sample.version;items=$items} |
        ConvertTo-Json -Depth 10 | Set-Content "$build/$scope.json" -Encoding ascii
}
if ($Verify) {
    Set-Content "$build/run.txt" "-ea -Dfile.encoding=UTF-8 -Dspring.sql.init.encoding=UTF-8 -cp `"$classpath`" org.example.ReleaseTest" -Encoding ascii
    Push-Location $build
    try {
        & "$Jdk/bin/java.exe" '@run.txt'
        if ($LASTEXITCODE) { throw 'Release checks failed' }
    } finally { Pop-Location }
    & .\backend\.venv\Scripts\python.exe backend/tests/check_provider.py
    if ($LASTEXITCODE) { throw 'MCP provider integration failed' }
    & .\backend\.venv\Scripts\python.exe -m pytest -q --tb=short backend/tests/iteration_lab_check.py
    if ($LASTEXITCODE) { throw 'Workspace integration failed' }
} else {
    & .\backend\.venv\Scripts\python.exe -m wms_agent.lab
}

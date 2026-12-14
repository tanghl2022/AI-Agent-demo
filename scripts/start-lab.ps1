# Local read-only lab. Requires JDK 17, npm, a ready virtualenv and the sibling Java repository.
param(
    [switch]$Verify,
    [string]$Jdk = 'C:\Program Files\Java\jdk-17.0.20.1',
    [string]$Repository = 'D:\Depend\apache-maven-3.6.3\repository',
    [string]$H2 = 'D:\Depend\maven\repository\com\h2database\h2\2.1.214\h2-2.1.214.jar'
)
$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '..')
$root = (Get-Location).Path
$service = (Resolve-Path '../wms-service').Path
$build = Join-Path $root '.venv/lab-build'
New-Item -ItemType Directory -Force "$build/classes" | Out-Null
if (!(Test-Path $H2)) { throw 'H2 test jar missing' }
$libs = (Get-ChildItem $Repository -Recurse -Filter '*.jar' |
    Where-Object Name -NotMatch 'sources|javadoc|slf4j-api-1|logback-.*1\.2\.').FullName -join ';'
$classpath = "$build/classes;$service/src/main/resources;$libs;$H2".Replace('\','/')
$sources = (Get-ChildItem "$service/src" -Recurse -Filter '*.java' |
    ForEach-Object { '"' + $_.FullName.Replace('\','/') + '"' }) -join ' '
Set-Content "$build/compile.txt" "-parameters -encoding UTF-8 -d classes -cp `"$classpath`" $sources" -Encoding ascii
Set-Content "$build/provider.txt" "-ea -cp `"$classpath`" org.example.ReleaseProvider" -Encoding ascii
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
if ($Verify) {
    Set-Content "$build/run.txt" "-ea -cp `"$classpath`" org.example.ReleaseTest" -Encoding ascii
    Push-Location $build
    try {
        & "$Jdk/bin/java.exe" '@run.txt'
        if ($LASTEXITCODE) { throw 'Release checks failed' }
    } finally { Pop-Location }
    & .\.venv\Scripts\python.exe backend/tests/check_provider.py
    if ($LASTEXITCODE) { throw 'MCP provider integration failed' }
} else {
    & .\.venv\Scripts\python.exe -m wms_agent.lab
}

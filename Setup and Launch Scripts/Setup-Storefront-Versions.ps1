param([switch]$InitializeNewSynthetic)
$ErrorActionPreference='Stop'
$root=Split-Path -Parent $PSScriptRoot
$python=Join-Path $root 'backend/.venv/Scripts/python.exe'
$runtimePath=Join-Path $root '.iraseth-review/private/runtime.json'
function Run([string]$exe,[string[]]$argv) {
    & $exe @argv
    if($LASTEXITCODE -ne 0){throw "Command failed: $exe ($LASTEXITCODE)"}
}
if(-not $InitializeNewSynthetic){throw 'Use -InitializeNewSynthetic for local demo setup; existing fixtures are preserved.'}
if((Test-Path -LiteralPath (Join-Path $root 'backend/.env')) -or (Test-Path -LiteralPath (Join-Path $root '.env'))){throw 'Use a fresh Git clone without backend/.env. Existing private environment preserved.'}
if(-not (Test-Path -LiteralPath 'C:/Program Files/MongoDB/Server/9.0/bin/mongod.exe')){throw 'Install MongoDB Server 9.0 at its standard Windows path.'}
if((& node --version) -notmatch '^v24\.'){throw 'Install Node.js 24.'}
foreach($folder in @('frontend','storefront-next','Storefront 1.0','Storefront 2.0')){
    if(-not (Test-Path -LiteralPath (Join-Path $root "$folder/package-lock.json"))){throw "Missing package lockfile: $folder"}
    $dotenv=Get-ChildItem -LiteralPath (Join-Path $root $folder) -Force -File -Filter '.env*' | Where-Object {$_.Name -notlike '*.example'}
    if($dotenv){throw "Use a clean clone without private dotenv files in $folder."}
}
Push-Location -LiteralPath $root
try{
    if(-not (Test-Path -LiteralPath $python)){Run 'py' @('-3.12','-m','venv','backend/.venv')}
    if((& $python --version) -notmatch '^Python 3\.12\.'){throw 'Python 3.12 is required.'}
    Run $python @('-m','pip','install','-r','backend/requirements.txt')
    if(-not (Test-Path -LiteralPath $runtimePath)){
        Run $python @('-B',(Join-Path $PSScriptRoot 'prepare_synthetic.py'),'--source-root',$root,'--initialize-new-synthetic')
    }
    $runtime=Get-Content -LiteralPath $runtimePath -Raw | ConvertFrom-Json
    if([IO.Path]::GetFullPath($runtime.source_root) -ne [IO.Path]::GetFullPath($root)){throw 'Runtime belongs to a different checkout.'}
    if($runtime.environment.MONGO_URI -ne 'mongodb://127.0.0.1:27031/?replicaSet=rs0' -or $runtime.database -notlike 'iraseth_local_design_*' -or $runtime.environment.MONGO_DB_NAME -ne $runtime.database){throw 'Invalid isolated runtime.'}
    foreach($item in $runtime.environment.PSObject.Properties){[Environment]::SetEnvironmentVariable($item.Name,[string]$item.Value,'Process')}
    $env:IRASETH_REVIEW_TEST_MAIL='0'
    # Stop only recorded review applications before rebuilding; leave MongoDB intact.
    Run $python @('-B',(Join-Path $PSScriptRoot 'manage.py'),'stop-review')
    foreach($entry in @(@('frontend',5178),@('storefront-next',3117),@('Storefront 1.0',3108),@('Storefront 2.0',3109))){
        $env:NEXT_PUBLIC_REVIEW_ORIGIN='http://localhost:'+$entry[1]
        Push-Location -LiteralPath (Join-Path $root $entry[0])
        try{
            Run 'npm.cmd' @('ci','--no-audit','--no-fund')
            Run 'npm.cmd' @('run','build')
        }finally{Pop-Location}
    }
    Run $python @('-B',(Join-Path $PSScriptRoot 'manage.py'),'start')
}finally{Pop-Location}

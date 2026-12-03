$ErrorActionPreference='Stop'
$reviewRoot=Split-Path -Parent $PSScriptRoot
$runtimePath=Join-Path $reviewRoot '.iraseth-review/private/runtime.json'
if(-not (Test-Path -LiteralPath $runtimePath)){throw 'Run the documented first-time setup before opening the presentation. No database will be initialized by this launcher.'}
$runtime=Get-Content -LiteralPath $runtimePath -Raw | ConvertFrom-Json
$python=Join-Path $reviewRoot 'backend/.venv/Scripts/python.exe'
& $python -B (Join-Path $PSScriptRoot 'manage.py') start
if($LASTEXITCODE -ne 0){throw 'Presentation stopped safely. Inspect this review workspace reports and private logs.'}

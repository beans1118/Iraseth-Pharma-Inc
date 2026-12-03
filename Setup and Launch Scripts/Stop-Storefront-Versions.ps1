$ErrorActionPreference='Stop'
$reviewRoot=Split-Path -Parent $PSScriptRoot
$runtime=Get-Content -LiteralPath (Join-Path $reviewRoot '.iraseth-review/private/runtime.json') -Raw | ConvertFrom-Json
$python=Join-Path $reviewRoot 'backend/.venv/Scripts/python.exe'
& $python -B (Join-Path $PSScriptRoot 'manage.py') stop-review
if($LASTEXITCODE -ne 0){throw 'Ownership verification failed; inspect private task logs.'}

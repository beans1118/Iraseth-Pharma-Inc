# Dot-source in each manual service terminal. Values remain in process memory.
$localRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$localPython = Join-Path $localRoot 'backend/.venv/Scripts/python.exe'
if ($env:APP_ENV -eq 'production' -or $env:DEVELOPER_PROFILE -eq 'production' -or
    $env:DEPLOYMENT_ENVIRONMENT -in @('production', 'staging')) {
    throw 'Local environment refuses production/staging shells. Use a separate local terminal.'
}
if (-not (Test-Path -LiteralPath $localPython)) { throw 'Run scripts/local/Setup-System.cmd first.' }
$localCode = @'
import json, sys
sys.path.insert(0, sys.argv[1])
from scripts.local.local_system import load, environment
print(json.dumps(environment(load())))
'@
$localJson = & $localPython -B -c $localCode $localRoot
if ($LASTEXITCODE -ne 0) { throw 'Local configuration validation failed; environment was not imported.' }
$localEnvironment = $localJson | ConvertFrom-Json
# Remove stale production/legacy variables using the same filter as the launchers.
foreach ($localEntry in @(Get-ChildItem Env:)) {
    if ($null -eq $localEnvironment.PSObject.Properties[$localEntry.Name]) {
        [Environment]::SetEnvironmentVariable($localEntry.Name, $null, 'Process')
    }
}
foreach ($localProperty in $localEnvironment.PSObject.Properties) {
    [Environment]::SetEnvironmentVariable($localProperty.Name, [string]$localProperty.Value, 'Process')
}
Remove-Variable localJson, localEnvironment, localCode, localEntry, localProperty -ErrorAction SilentlyContinue

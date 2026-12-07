$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$python = Join-Path $root 'backend/.venv/Scripts/python.exe'
function Run([string]$exe, [string[]]$arguments) {
    & $exe @arguments
    if ($LASTEXITCODE -ne 0) { throw "Command failed: $exe ($LASTEXITCODE)" }
}
try {
    if ($env:APP_ENV -eq 'production' -or $env:DEVELOPER_PROFILE -eq 'production' -or
        $env:DEPLOYMENT_ENVIRONMENT -in @('production', 'staging')) {
        throw 'Local setup refuses production/staging shells. Use a separate local terminal.'
    }
    if (-not (Get-Command git.exe -ErrorAction SilentlyContinue)) { throw 'Install Git for Windows.' }
    if ((& node.exe --version) -notmatch '^v24\.') { throw 'Install Node.js 24 LTS.' }
    $mongo = Get-Command mongod.exe -ErrorAction SilentlyContinue
    $mongodPath = if ($mongo) { $mongo.Source } else {
        Get-ChildItem -Path "$env:ProgramFiles/MongoDB/Server/*/bin/mongod.exe" -ErrorAction SilentlyContinue |
            Sort-Object FullName -Descending | Select-Object -First 1 -ExpandProperty FullName
    }
    if (-not $mongodPath) { throw 'Install MongoDB Community Server 7 or newer (mongod.exe).' }
    $mongoVersion = & $mongodPath --version | Select-Object -First 1
    if ($mongoVersion -notmatch '^db version v([0-9]+)\.' -or [int]$Matches[1] -lt 7) {
        throw 'MongoDB Community Server 7 or newer is required.'
    }
    if (-not (Test-Path -LiteralPath $python)) {
        # The Python launcher is preferred; python.org installs may omit its registration.
        & py.exe -3.12 -c 'import sys' 2>$null
        if ($LASTEXITCODE -eq 0) { Run 'py.exe' @('-3.12', '-m', 'venv', (Join-Path $root 'backend/.venv')) }
        else {
            $candidate = Join-Path $env:LOCALAPPDATA 'Programs/Python/Python312/python.exe'
            if (-not (Test-Path -LiteralPath $candidate)) { throw 'Install Python 3.12 with pip and venv.' }
            Run $candidate @('-m', 'venv', (Join-Path $root 'backend/.venv'))
        }
    }
    if ((& $python --version) -notmatch '^Python 3\.12\.') { throw 'backend/.venv must use Python 3.12; preserve it and use a fresh checkout if it differs.' }
    Run $python @('-m', 'pip', 'install', '-r', (Join-Path $root 'backend/requirements.txt'))
    Run $python @('-B', (Join-Path $PSScriptRoot 'local_system.py'), 'setup', '--mongod', $mongodPath)
    # Builds receive only this checkout's isolated configuration, never private dotenv files.
    Run $python @('-B', (Join-Path $PSScriptRoot 'local_system.py'), 'build')
    Write-Host 'Setup complete. No developer or employee account was created. Run scripts/local/Start-System.cmd.'
    exit 0
} catch { Write-Host $_.Exception.Message; exit 2 }

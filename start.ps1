# Starts the API (port 8000) and the React UI (port 5173) in the background.
# Settings (ANTHROPIC_API_KEY, AAD_TENANT_ID, ...) are read from a .env file next to this script.
$root = $PSScriptRoot
$py = if ($env:WORKSHOP_PYTHON) { $env:WORKSHOP_PYTHON } else { "C:\venvs\workshop-agent\Scripts\python.exe" }
$run = Join-Path $root ".run"
New-Item -ItemType Directory -Force $run | Out-Null

if (Test-Path "$run\api.pid") { Write-Host "Already running? Run .\stop.ps1 first."; exit 1 }
if (-not (Test-Path $py)) { Write-Host "Python not found at $py (set WORKSHOP_PYTHON)"; exit 1 }

$envFile = Join-Path $root ".env"
if (Test-Path $envFile) {
    Get-Content $envFile | ForEach-Object {
        if ($_ -match '^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$' -and $_ -notmatch '^\s*#') {
            [Environment]::SetEnvironmentVariable($Matches[1], $Matches[2].Trim('"'), "Process")
        }
    }
}
# No API key needed: the app uses your Claude sign-in (shown on the first screen).
# ANTHROPIC_API_KEY in .env is optional and, if set, is used instead of the sign-in.

$api = Start-Process $py -ArgumentList "-m", "workshop_agent.server.app" -WorkingDirectory $root `
    -WindowStyle Hidden -PassThru -RedirectStandardOutput "$run\api.log" -RedirectStandardError "$run\api.err.log"
$api.Id | Set-Content "$run\api.pid"

$ui = Start-Process cmd.exe -ArgumentList "/c", "npm run dev" -WorkingDirectory (Join-Path $root "frontend") `
    -WindowStyle Hidden -PassThru -RedirectStandardOutput "$run\ui.log" -RedirectStandardError "$run\ui.err.log"
$ui.Id | Set-Content "$run\ui.pid"

function Wait-Url($url) {
    for ($i = 0; $i -lt 40; $i++) {
        try { $null = Invoke-WebRequest $url -UseBasicParsing; return $true } catch { Start-Sleep 2 }
    }
    return $false
}
$apiUp = Wait-Url "http://127.0.0.1:8000/api/workshops"
$uiUp = Wait-Url "http://localhost:5173/"
Write-Host ("API : http://127.0.0.1:8000  " + $(if ($apiUp) { "up" } else { "FAILED (see .run\api.err.log)" }))
Write-Host ("UI  : http://localhost:5173  " + $(if ($uiUp) { "up" } else { "FAILED (see .run\ui.err.log)" }))

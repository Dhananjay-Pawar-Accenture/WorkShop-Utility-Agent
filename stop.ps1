# Stops the API and the UI started by start.ps1.
$run = Join-Path $PSScriptRoot ".run"
foreach ($name in "api", "ui") {
    $pidFile = Join-Path $run "$name.pid"
    if (Test-Path $pidFile) {
        $p = [int](Get-Content $pidFile)
        taskkill /PID $p /T /F 2>$null | Out-Null   # /T also stops child processes (node, uvicorn workers)
        Remove-Item $pidFile -Force
        Write-Host "Stopped $name (pid $p)"
    } else {
        Write-Host "$name was not running"
    }
}

# Smoke test of the running stack (phase 12).
#
#   1. every container is running and healthy (docker compose ps)
#   2. every service answers over HTTP (scripts\smoke_check.py)
#   3. the worked example through the real API: STANDARD = 592.76 EUR. Prices depend on the
#      day, so the API runs for this check in test mode (database freight_test, clock
#      2026-11-02) and is switched back to normal mode afterwards - also after an error.
#
# Usage (project root):  powershell -File scripts\smoke_test.ps1 [-NoExample] [-NoAirflow]

param(
    [switch]$NoExample,
    [switch]$NoAirflow
)
# "Continue": docker and other tools write progress to stderr, which Windows PowerShell 5.1
# turns into errors when the output is redirected; every step is judged by its exit code.
$ErrorActionPreference = "Continue"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$python = Join-Path $root ".venv\Scripts\python.exe"
$problems = 0

Write-Host "== containers"
$containers = docker compose ps --all --format json | ForEach-Object { $_ | ConvertFrom-Json }
foreach ($c in $containers) {
    if ($c.Service -eq "airflow-init") {
        $ok = $c.State -eq "exited" -and $c.ExitCode -eq 0
    } else {
        $ok = $c.State -eq "running" -and ($c.Health -eq "" -or $c.Health -eq "healthy")
    }
    if ($NoAirflow -and $c.Service -like "airflow-*") { continue }
    if (-not $ok) { $problems++ }
    Write-Host ("{0} {1,-28} {2} {3}" -f ($(if ($ok) { "ok  " } else { "FAIL" })), $c.Name, $c.State, $c.Health)
}

Write-Host "== services"
$checkArgs = @("scripts\smoke_check.py")
if ($NoAirflow) { $checkArgs += "--no-airflow" }
& $python @checkArgs
if ($LASTEXITCODE -ne 0) { $problems++ }

if (-not $NoExample) {
    Write-Host "== worked example (API in test mode for a moment)"
    $exists = & $python -c "from common.db import connect; c = connect(); print(bool(c.execute('SELECT 1 FROM pg_database WHERE datname = %s', ('freight_test',)).fetchone()))"
    if ($exists -ne "True") { & $python scripts\create_test_db.py | Out-Null }
    try {
        $env:API_POSTGRES_DB = "freight_test"; $env:API_FIXED_TODAY = "2026-11-02"
        docker compose up -d --wait api 2>&1 | Out-Null
        & $python scripts\smoke_check.py --example --no-airflow
        if ($LASTEXITCODE -ne 0) { $problems++ }
    } finally {
        Remove-Item Env:API_POSTGRES_DB, Env:API_FIXED_TODAY -ErrorAction SilentlyContinue
        docker compose up -d --wait api 2>&1 | Out-Null
        Write-Host "API back in normal mode (database freight)"
    }
}

if ($problems -gt 0) {
    Write-Host "SMOKE TEST FAILED: $problems problem(s)" -ForegroundColor Red
    exit 1
}
Write-Host "SMOKE TEST PASSED" -ForegroundColor Green
exit 0

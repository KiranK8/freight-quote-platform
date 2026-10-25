# Prints the versions of the required tools and whether .env exists.
# Usage (from the project root):  .\scripts\check_env.ps1

$root = Split-Path -Parent $PSScriptRoot

function Show-Version {
    param([string]$Label, [string]$Command, [string[]]$Arguments)
    if (Get-Command $Command -ErrorAction SilentlyContinue) {
        $version = (& $Command @Arguments 2>&1 | Select-Object -First 1)
        Write-Host ("{0,-16} {1}" -f $Label, $version)
    } else {
        Write-Host ("{0,-16} NOT FOUND" -f $Label) -ForegroundColor Red
    }
}

Write-Host "Environment check: $root"
Write-Host ""
Show-Version "git" "git" @("--version")
Show-Version "python (venv)" (Join-Path $root ".venv\Scripts\python.exe") @("--version")
Show-Version "docker" "docker" @("--version")
Show-Version "docker compose" "docker" @("compose", "version")
Show-Version "node" "node" @("--version")
Show-Version "npm" "npm" @("--version")
Write-Host ""

if (Test-Path (Join-Path $root ".env")) {
    Write-Host ".env             exists" -ForegroundColor Green
} else {
    Write-Host ".env             MISSING - run: Copy-Item .env.example .env" -ForegroundColor Red
}

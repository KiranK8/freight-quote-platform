# Deletes the database container AND its data volume, then starts a fresh empty
# database, applies all migrations and creates the login users.
# ALL DATA IS LOST. A backup is made first unless -NoBackup is given.
# Nothing happens unless you type the word RESET (capital letters).
#
# Usage (from the project root):
#   .\scripts\reset_db.ps1             backup, then reset
#   .\scripts\reset_db.ps1 -NoBackup   reset without backup (e.g. when the database is broken)

param([switch]$NoBackup)

$ErrorActionPreference = "Stop"
. "$PSScriptRoot\db_common.ps1"

Write-Host "This deletes the container $Container and the volume freight_pgdata." -ForegroundColor Yellow
Write-Host "All tables, quotes, users and data in the database will be lost." -ForegroundColor Yellow
$answer = Read-Host "Type RESET to continue (anything else cancels)"
if ($answer -cne "RESET") {
    Write-Host "Cancelled. Nothing was changed."
    exit 1
}

if (-not $NoBackup) {
    Write-Host "`n--- 1/5 Backup"
    & "$PSScriptRoot\backup_db.ps1"
}

Push-Location $ProjectRoot
try {
    Write-Host "`n--- 2/5 Delete container and volume (docker compose down -v)"
    docker compose down -v
    Assert-ExitCode "docker compose down -v"

    Write-Host "`n--- 3/5 Start a fresh database (docker compose up -d)"
    docker compose up -d
    Assert-ExitCode "docker compose up -d"
    Wait-DatabaseHealthy

    Write-Host "`n--- 4/5 Apply migrations"
    & $Python scripts\migrate.py
    Assert-ExitCode "migrate.py"

    Write-Host "`n--- 5/5 Create login users"
    & $Python scripts\create_db_users.py
    Assert-ExitCode "create_db_users.py"

    Write-Host "`nReset complete: empty database with all migrations and users." -ForegroundColor Green
}
finally {
    Pop-Location
}

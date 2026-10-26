# Creates a backup of the project database in backups\freight_<date>_<time>.dump
# (pg_dump custom format: compressed, restorable with pg_restore).
# Roles and login users are not part of it; migrations and create_db_users.py recreate them.
#
# Usage (from the project root):  .\scripts\backup_db.ps1

$ErrorActionPreference = "Stop"
. "$PSScriptRoot\db_common.ps1"

Assert-DatabaseRunning
$database = Get-DatabaseName
New-Item -ItemType Directory -Force $BackupDir | Out-Null

$name = "{0}_{1}.dump" -f $database, (Get-Date -Format "yyyyMMdd_HHmmss")
$target = Join-Path $BackupDir $name

Write-Host "Backing up database $database ..."
# pg_dump writes the file inside the container; docker cp copies it out unchanged.
docker exec $Container sh -c "pg_dump -U `$POSTGRES_USER -d `$POSTGRES_DB --format=custom --file=/tmp/$name"
Assert-ExitCode "pg_dump"
docker cp "${Container}:/tmp/$name" $target | Out-Null
Assert-ExitCode "docker cp"
docker exec $Container rm -f "/tmp/$name"

$size = (Get-Item $target).Length / 1KB
Write-Host ("Backup written: {0} ({1:N0} KB)" -f $target, $size) -ForegroundColor Green

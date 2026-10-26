# Restore test: restores a backup into the separate database freight_restore_test,
# compares the row count of every table with the live database, then drops the test
# database again. The live database is never changed.
#
# Usage (from the project root):
#   .\scripts\restore_db.ps1                                   newest backup in backups\
#   .\scripts\restore_db.ps1 -BackupFile backups\freight_20261026_120000.dump
#   .\scripts\restore_db.ps1 -Keep                             keep the test database to inspect it

param(
    [string]$BackupFile,
    [switch]$Keep
)

$ErrorActionPreference = "Stop"
. "$PSScriptRoot\db_common.ps1"

$TestDb = "freight_restore_test"
Assert-DatabaseRunning
$liveDb = Get-DatabaseName

if (-not $BackupFile) {
    $newest = Get-ChildItem $BackupDir -Filter *.dump -ErrorAction SilentlyContinue |
        Sort-Object LastWriteTime -Descending | Select-Object -First 1
    if (-not $newest) { throw "No backup found in $BackupDir. Run .\scripts\backup_db.ps1 first." }
    $BackupFile = $newest.FullName
}
if (-not (Test-Path $BackupFile)) { throw "Backup file not found: $BackupFile" }
Write-Host "Backup:        $BackupFile"
Write-Host "Restore into:  $TestDb (live database $liveDb stays untouched)"

try {
    docker cp $BackupFile "${Container}:/tmp/restore_test.dump" | Out-Null
    Assert-ExitCode "docker cp"

    Invoke-Psql -Database postgres -Sql "DROP DATABASE IF EXISTS $TestDb;" | Out-Null
    Invoke-Psql -Database postgres -Sql "CREATE DATABASE $TestDb;" | Out-Null

    docker exec $Container sh -c "pg_restore -U `$POSTGRES_USER -d $TestDb --exit-on-error /tmp/restore_test.dump"
    Assert-ExitCode "pg_restore"
    Write-Host "Restore finished. Comparing row counts ..."

    $live = Get-TableCounts -Database $liveDb
    $restored = Get-TableCounts -Database $TestDb
    $liveMap = @{}; foreach ($line in $live) { $t, $n = $line -split '\|'; $liveMap[$t] = $n }
    $restMap = @{}; foreach ($line in $restored) { $t, $n = $line -split '\|'; $restMap[$t] = $n }

    $rows = foreach ($t in (@($liveMap.Keys) + @($restMap.Keys) | Sort-Object -Unique)) {
        [pscustomobject]@{
            Table    = $t
            Live     = $liveMap[$t]
            Restored = $restMap[$t]
            Result   = if ($liveMap[$t] -eq $restMap[$t]) { "OK" } else { "DIFFERENT" }
        }
    }
    $rows | Format-Table -AutoSize | Out-String | Write-Host

    $bad = @($rows | Where-Object { $_.Result -ne "OK" })
    if ($bad.Count -gt 0) {
        Write-Host "Restore test FAILED: $($bad.Count) table(s) differ." -ForegroundColor Red
        exit 1
    }
    Write-Host ("Restore test passed: {0} tables, all row counts identical." -f $rows.Count) -ForegroundColor Green
}
finally {
    docker exec $Container rm -f /tmp/restore_test.dump
    if ($Keep) {
        Write-Host "Test database $TestDb kept. It is dropped by the next run without -Keep."
    } else {
        Invoke-Psql -Database postgres -Sql "DROP DATABASE IF EXISTS $TestDb;" | Out-Null
        Write-Host "Test database $TestDb dropped."
    }
}

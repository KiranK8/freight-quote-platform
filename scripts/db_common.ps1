# Shared settings and helpers for the database scripts.
# Loaded by backup_db.ps1, restore_db.ps1 and reset_db.ps1 with: . "$PSScriptRoot\db_common.ps1"
#
# Database commands run inside the container, where the admin user and database name are
# available as $POSTGRES_USER / $POSTGRES_DB, so no password is needed here.

$ProjectRoot = Split-Path -Parent $PSScriptRoot
# the database container of this stack (STACK_NAME in .env, see docker-compose.yml)
$stack = (Get-Content (Join-Path $ProjectRoot ".env") -ErrorAction SilentlyContinue | Where-Object { $_ -match '^STACK_NAME=' } | Select-Object -First 1)
$Container = if ($stack) { "$($stack.Split('=')[1].Trim())-db" } else { "freight-db" }
$BackupDir = Join-Path $ProjectRoot "backups"
$Python = Join-Path $ProjectRoot ".venv\Scripts\python.exe"

function Assert-ExitCode {
    param([string]$What)
    if ($LASTEXITCODE -ne 0) { throw "$What failed (exit code $LASTEXITCODE)." }
}

function Assert-DatabaseRunning {
    $status = docker inspect --format "{{.State.Health.Status}}" $Container 2>$null
    if ($status -ne "healthy") {
        throw "Container $Container is not running or not healthy (status: '$status'). Start it with: docker compose up -d"
    }
}

function Wait-DatabaseHealthy {
    param([int]$TimeoutSeconds = 90)
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    while ((Get-Date) -lt $deadline) {
        $status = docker inspect --format "{{.State.Health.Status}}" $Container 2>$null
        if ($status -eq "healthy") { return }
        Start-Sleep -Seconds 2
    }
    throw "Container $Container did not become healthy within $TimeoutSeconds seconds. Check: docker compose logs db"
}

function Get-DatabaseName {
    $name = docker exec $Container printenv POSTGRES_DB
    Assert-ExitCode "Reading the database name"
    return $name.Trim()
}

# Runs SQL (from a string) with psql inside the container as the admin user.
# Returns the rows as plain text lines, columns separated by "|".
function Invoke-Psql {
    param([string]$Database, [string]$Sql)
    # Single quotes only: Windows PowerShell 5.1 mangles double quotes inside native arguments.
    $result = $Sql | docker exec -i $Container sh -c 'psql -U $POSTGRES_USER -d $1 -X -q -A -t -F ''|'' -v ON_ERROR_STOP=1' sh $Database
    Assert-ExitCode "psql on database $Database"
    return $result
}

# Exact row count of every table outside the system schemas, as "schema.table|rows" lines.
function Get-TableCounts {
    param([string]$Database)
    $sql = @"
SELECT string_agg(format('SELECT %L, count(*) FROM %I.%I', schemaname || '.' || tablename, schemaname, tablename), ' UNION ALL ' ORDER BY schemaname, tablename) || ' ORDER BY 1'
FROM pg_tables WHERE schemaname NOT IN ('pg_catalog', 'information_schema')
\gexec
"@
    return @(Invoke-Psql -Database $Database -Sql $sql | Where-Object { $_ })
}

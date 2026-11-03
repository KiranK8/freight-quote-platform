# One-command setup (phase 12): from a fresh clone to a running, tested platform.
#
#   powershell -ExecutionPolicy Bypass -File scripts\bootstrap.ps1
#
# Steps (each can run again; nothing that exists is overwritten):
#    1  tools: Docker running, Python 3.12, Git
#    2  .env from .env.example with random secrets - only if .env does not exist yet
#    3  Python virtual environment .venv with the pinned packages
#    4  database container; migrations; login users; databases of Keycloak and Airflow
#    5  business rules; GeoNames postcodes (downloaded once); reference build (dbt)
#    6  synthetic company data (generated once) and its check against the manifest
#    7  all containers (builds the API, website, Airflow images); Caddy's certificate;
#       Keycloak realm settings and development users; website users in the database
#    8  data pipeline: load, extract, dbt with tests, review queue, gold, freshness,
#       reconciliation
#    9  smoke test: every service healthy and the worked example = 592.76 EUR
#
# Options:
#   -Instance <name> -PortShift <n>   a second stack next to the first one (other container,
#                                     volume and project names; every host port + n). Only
#                                     used when .env is created.
#   -GeoNamesZip <path>               use this GeoNames DE.zip instead of downloading the newest
#                                     one (the synthetic data was made for one exact file,
#                                     see data_generator/expected_manifest.json)
#   -SkipSmokeTest                    stop after step 8
#   -NoAirflow                        only the core services (profile "core")

param(
    [string]$Instance = "freight",
    [int]$PortShift = 0,
    [string]$GeoNamesZip = "",
    [switch]$SkipSmokeTest,
    [switch]$NoAirflow
)
# "Continue": docker and other tools write progress to stderr, which Windows PowerShell 5.1
# turns into errors when the output is redirected; every step is judged by its exit code.
$ErrorActionPreference = "Continue"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
$started = Get-Date

function Step([string]$number, [string]$text) {
    Write-Host ""
    Write-Host "[$number] $text" -ForegroundColor Cyan
}

function Run([string]$what, [scriptblock]$command) {
    & $command
    if ($LASTEXITCODE -ne 0) {
        Write-Host "STOPPED: $what failed (exit code $LASTEXITCODE). Fix the error above and run bootstrap again." -ForegroundColor Red
        exit 1
    }
}

function New-Secret([int]$bytes = 24) {
    $buffer = New-Object byte[] $bytes
    [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($buffer)
    return [Convert]::ToBase64String($buffer).Replace("+", "-").Replace("/", "_").TrimEnd("=")
}

# --- 1 tools --------------------------------------------------------------------------
Step 1 "Tools"
docker info --format "{{.ServerVersion}}" *> $null
if ($LASTEXITCODE -ne 0) { Write-Host "STOPPED: Docker is not running. Start Docker Desktop and run again." -ForegroundColor Red; exit 1 }
$py = (py -3.12 -c "import sys; print(sys.version.split()[0])" 2>$null)
if ($LASTEXITCODE -ne 0) { Write-Host "STOPPED: Python 3.12 not found (py -3.12). Install it from python.org." -ForegroundColor Red; exit 1 }
Write-Host "Docker $(docker info --format '{{.ServerVersion}}'), Python $py"
if (-not (Get-Command git -ErrorAction SilentlyContinue)) { Write-Host "note: Git not found (only needed to update the code)" }

# --- 2 .env ---------------------------------------------------------------------------
Step 2 ".env"
if (Test-Path .env) {
    Write-Host ".env exists: kept as it is"
} else {
    $ports = @{ POSTGRES_PORT = 5432; WEB_HTTPS_PORT = 8443; WEB_HTTP_PORT = 8080; MAILPIT_UI_PORT = 8025; MAILPIT_SMTP_PORT = 1025; AIRFLOW_PORT = 8081 }
    $https = $ports.WEB_HTTPS_PORT + $PortShift
    $lines = foreach ($line in Get-Content .env.example -Encoding UTF8) {
        if ($line -notmatch '^([A-Z0-9_]+)=(.*)$') { $line; continue }
        $key, $value = $Matches[1], $Matches[2]
        if ($ports.ContainsKey($key)) { $value = $ports[$key] + $PortShift }
        elseif ($key -eq "POSTGRES_USER") { $value = "freight_admin" }
        elseif ($key -eq "AIRFLOW_FERNET_KEY") { $value = New-Secret 32; if ($value.Length -lt 44) { $value = $value + ("=" * (44 - $value.Length)) } }
        elseif ($key -eq "STACK_NAME") { $value = $Instance }
        elseif ($key -eq "KEYCLOAK_HOSTNAME") { $value = "https://localhost:$https/auth" }
        elseif ($key -eq "PUBLIC_BASE_URL") { $value = "https://localhost:$https" }
        elseif ($value -like "change_me*") {
            # Keycloak's password policy: 12+ characters, upper and lower case, digit, symbol
            $value = (New-Secret 18) + "Aa1!"
            if ($key -eq "AIRFLOW_DB_PASSWORD") { $value = New-Secret 24 }  # part of a URL
        }
        "$key=$value"
    }
    if ($Instance -ne "freight") { $lines += "COMPOSE_PROJECT_NAME=$Instance" }
    [System.IO.File]::WriteAllLines((Join-Path $root ".env"), $lines, (New-Object System.Text.UTF8Encoding $false))
    Write-Host ".env created with random secrets (instance $Instance, website https://localhost:$https)"
}
$profileArgs = if ($NoAirflow) { @("--profile", "core") } else { @("--profile", "core", "--profile", "ops") }

# --- 3 virtual environment -----------------------------------------------------------------
Step 3 "Python environment (.venv)"
if (-not (Test-Path .venv\Scripts\python.exe)) { Run "creating .venv" { py -3.12 -m venv .venv } }
$python = Join-Path $root ".venv\Scripts\python.exe"
Run "pip install" { & $python -m pip install --quiet --disable-pip-version-check -r requirements-dev.txt }
Write-Host "packages installed (requirements-dev.txt)"

# --- 4 database -------------------------------------------------------------------------
Step 4 "Database, migrations, users"
Run "starting the database" { docker compose @profileArgs up -d --wait db }
Run "migrations" { & $python scripts\migrate.py }
Run "database users" { & $python scripts\create_db_users.py }
Run "Keycloak database" { & $python scripts\create_keycloak_db.py }
Run "Airflow database" { & $python scripts\create_airflow_db.py }

# --- 5 rules, postcodes, reference build --------------------------------------------------
Step 5 "Business rules, postcodes, reference data"
Run "business rules" { & $python scripts\load_business_rules.py }
if ($GeoNamesZip) {
    $target = "data\raw\geonames\$((Get-Item $GeoNamesZip).LastWriteTime.ToString('yyyy-MM-dd'))"
    New-Item -ItemType Directory -Force $target | Out-Null
    Copy-Item $GeoNamesZip "$target\DE.zip" -Force
    Write-Host "GeoNames file taken from $GeoNamesZip"
}
if (-not (Get-ChildItem data\raw\geonames -Recurse -Filter DE.zip -ErrorAction SilentlyContinue)) {
    Run "GeoNames download" { & $python -m jobs.geonames_download }
}
# the synthetic data and its tests were made for one exact postcode file
$expected = (Get-Content data_generator\expected_manifest.json -Raw | ConvertFrom-Json).postcode_file_sha256
$files = @(Get-ChildItem data\raw\geonames -Recurse -Filter DE.zip | Sort-Object FullName)
$newest = (Get-FileHash $files[-1].FullName -Algorithm SHA256).Hash.ToLower()
if ($newest -ne $expected) {
    Write-Host "STOPPED: the GeoNames file $($files[-1].FullName) is not the one the synthetic data" -ForegroundColor Red
    Write-Host "was made for (SHA-256 $($expected.Substring(0, 12))...). Run again with -GeoNamesZip <the original DE.zip>," -ForegroundColor Red
    Write-Host "or adopt the new file deliberately: docs/runbook.md, 'Refresh GeoNames'." -ForegroundColor Red
    exit 1
}
Run "GeoNames load" { & $python -m ingestion.loaders.geonames }
Run "dbt build (postcodes and reference lists)" { powershell -NoProfile -File scripts\dbt.ps1 build --exclude path:models/gold --quiet }

# --- 6 synthetic data -----------------------------------------------------------------------
Step 6 "Synthetic company data"
if (-not (Get-ChildItem data\raw\synthetic -Recurse -File -ErrorAction SilentlyContinue)) {
    Run "generating" { & $python -m data_generator.cli generate }
} else { Write-Host "data\raw\synthetic exists: kept" }
Run "checking against the manifest" { & $python -m data_generator.cli verify }

# --- 7 containers, login ------------------------------------------------------------------
Step 7 "All services"
# a host port held by another program (not Docker) makes "up" fail halfway: check first
$busy = foreach ($line in Get-Content .env | Where-Object { $_ -match '^[A-Z_]+_PORT=\d+$' }) {
    $key, $port = $line.Split("=")
    $owners = Get-NetTCPConnection -LocalPort ([int]$port) -State Listen -ErrorAction SilentlyContinue |
        ForEach-Object { (Get-Process -Id $_.OwningProcess -ErrorAction SilentlyContinue).ProcessName } |
        Where-Object { $_ -and $_ -notmatch '^(com\.docker\..*|wslrelay|vpnkit.*|docker.*)$' }
    if ($owners) { "$key=$port is used by $(@($owners)[0])" }
}
if ($busy) {
    $busy | ForEach-Object { Write-Host "STOPPED: port $_" -ForegroundColor Red }
    Write-Host "Choose a free port for that key in .env and run bootstrap again." -ForegroundColor Red
    exit 1
}
Run "building the images" { docker compose @profileArgs build --quiet }
Run "starting the services" { docker compose @profileArgs up -d --wait }
Run "exporting Caddy's certificate" { powershell -NoProfile -File scripts\export_caddy_root.ps1 }
Run "Keycloak realm settings" { & $python scripts\keycloak_realm_settings.py }
Run "Keycloak development users" { & $python scripts\keycloak_dev_import.py }
Run "website users" { & $python scripts\seed_dev_users.py --acceptance }

# --- 8 pipeline ---------------------------------------------------------------------------------
Step 8 "Data pipeline (load, dbt with tests, gold, freshness, reconciliation)"
Run "pipeline" { & $python scripts\run_pipeline.py }

# --- 9 smoke test ----------------------------------------------------------------------------------
if ($SkipSmokeTest) {
    Write-Host "`nsmoke test skipped"
} else {
    Step 9 "Smoke test"
    $smokeArgs = @()
    if ($NoAirflow) { $smokeArgs += "-NoAirflow" }
    Run "smoke test" { powershell -NoProfile -File scripts\smoke_test.ps1 @smokeArgs }
}

$minutes = [math]::Round(((Get-Date) - $started).TotalMinutes, 1)
$env_ = Get-Content .env | Where-Object { $_ -match '^(PUBLIC_BASE_URL|MAILPIT_UI_PORT|AIRFLOW_PORT)=' }
Write-Host ""
Write-Host "READY after $minutes min." -ForegroundColor Green
Write-Host "  website  $(($env_ | Select-String 'PUBLIC_BASE_URL').ToString().Split('=')[1])   (trust the certificate: docs/runbook.md)"
Write-Host "  mailpit  http://127.0.0.1:$(($env_ | Select-String 'MAILPIT_UI_PORT').ToString().Split('=')[1])"
if (-not $NoAirflow) { Write-Host "  airflow  http://127.0.0.1:$(($env_ | Select-String 'AIRFLOW_PORT').ToString().Split('=')[1])   (login: AIRFLOW_ADMIN_USER / AIRFLOW_ADMIN_PASSWORD in .env)" }
Write-Host "  test users: kunde4711, analyst, admin (password KEYCLOAK_TEST_PASSWORD in .env)"

# Runs dbt for this project.
# dbt does not read .env by itself: this script loads .env into environment variables
# (python-dotenv) and starts dbt with the project and profile folder dbt_project.
#
# Usage (from the project root):
#   .\scripts\dbt.ps1 debug
#   .\scripts\dbt.ps1 seed
#   .\scripts\dbt.ps1 test
#   .\scripts\dbt.ps1 docs generate

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$envFile = Join-Path $root ".env"
$dotenv = Join-Path $root ".venv\Scripts\dotenv.exe"
$dbt = Join-Path $root ".venv\Scripts\dbt.exe"
$project = Join-Path $root "dbt_project"

if (-not (Test-Path $envFile)) { throw ".env not found. Copy .env.example to .env and fill in the values." }
if (-not (Test-Path $dbt)) { throw "dbt not installed in .venv. Run: pip install -r requirements-dev.txt" }

# dbt prints some characters (e.g. arrows in unit test diffs) that the Windows console
# code page cannot show; UTF-8 output avoids logging errors.
$env:PYTHONIOENCODING = "utf-8"
& $dotenv -f $envFile run -- $dbt @args --project-dir $project --profiles-dir $project
exit $LASTEXITCODE

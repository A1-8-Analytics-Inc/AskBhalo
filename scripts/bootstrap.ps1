# Bootstrap local Ask Bhalo (PostgreSQL, migrations, seed)
Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)

docker compose up -d
python -m alembic upgrade head
python -m data_platform.cli seed
Write-Host "Bootstrap complete. Ingest with:"
Write-Host "  python -m data_platform.cli ingest ieso-demand --year 2025"
Write-Host "  python -m data_platform.cli ingest ieso-demand --current"

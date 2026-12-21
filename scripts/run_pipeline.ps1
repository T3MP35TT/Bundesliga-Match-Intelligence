$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot\..
if (-not (Test-Path ".env")) { Copy-Item ".env.example" ".env"; Write-Host "Created .env. Edit the password and contact email before proceeding." }
docker compose up -d
python -m src.pipeline --mode full

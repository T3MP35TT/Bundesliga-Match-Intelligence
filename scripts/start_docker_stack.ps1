$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot\..
if (-not (Test-Path -LiteralPath '.env')) {
    throw 'Missing .env. Copy .env.example to .env, set POSTGRES_PASSWORD, and run this script again.'
}
$dockerType = (& docker info --format '{{.OSType}}' 2>&1 | Out-String).Trim()
if ($LASTEXITCODE -ne 0 -or $dockerType -ne 'linux') {
    throw 'Docker Desktop Linux engine is not running. Start Docker Desktop and retry.'
}
docker compose config | Out-Null
docker compose up -d --build
docker compose ps
Write-Host 'Dashboard: http://localhost:8501' -ForegroundColor Green

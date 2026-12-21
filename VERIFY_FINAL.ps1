$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

$Python = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $Python)) {
    $Python = (Get-Command python -ErrorAction Stop).Source
}

$env:PYTHONPATH = $PSScriptRoot

if (-not (Test-Path -LiteralPath (Join-Path $PSScriptRoot ".env"))) {
    throw "Missing .env. Copy .env.example to .env and configure the local PostgreSQL password first."
}

Write-Host "Starting PostgreSQL for integration verification" -ForegroundColor Cyan
& docker compose up -d db
if ($LASTEXITCODE -ne 0) {
    throw "Could not start the PostgreSQL service. Check Docker Desktop and docker compose."
}

$Deadline = (Get-Date).AddSeconds(90)
$DbHealth = "starting"
while ((Get-Date) -lt $Deadline) {
    $DbContainer = (& docker compose ps -q db | Out-String).Trim()
    if ($DbContainer) {
        $DbHealth = (& docker inspect --format '{{.State.Health.Status}}' $DbContainer | Out-String).Trim()
        if ($DbHealth -eq "healthy") { break }
        if ($DbHealth -eq "unhealthy") { throw "PostgreSQL container health check failed." }
    }
    Start-Sleep -Seconds 2
}
if ($DbHealth -ne "healthy") {
    throw "PostgreSQL did not become healthy within 90 seconds (last status: $DbHealth)."
}

$env:RUN_DB_INTEGRATION = '1'
Write-Host "Complete pytest suite including live PostgreSQL smoke test" -ForegroundColor Cyan
& $Python -m pytest -q
if ($LASTEXITCODE -ne 0) {
    throw "Pytest failed with exit code $LASTEXITCODE"
}

Write-Host "Compile application, analysis pages, helpers and scripts" -ForegroundColor Cyan
& $Python -m compileall -q src app_pages analysis_pages sections scripts app.py
if ($LASTEXITCODE -ne 0) {
    throw "Python compilation failed with exit code $LASTEXITCODE"
}

Write-Host "PASS: tests and Python compilation completed successfully." -ForegroundColor Green

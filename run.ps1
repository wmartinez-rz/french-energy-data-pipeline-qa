<#
.SYNOPSIS
    Windows PowerShell task runner for french-energy-data-pipeline-qa.
.EXAMPLE
    .\run.ps1 up
    .\run.ps1 ingest -Days 7
    .\run.ps1 dbt-run
    .\run.ps1 test
#>
param(
    [Parameter(Position = 0, Mandatory = $true)]
    [ValidateSet("up", "down", "ingest", "dbt-run", "dbt-test", "dbt-freshness", "dbt-docs", "powerbi-views", "dashboard", "test", "lint", "psql")]
    [string]$Task,

    [int]$Days = 7
)

$ErrorActionPreference = "Stop"

function Ensure-EnvFile {
    if (-not (Test-Path ".env")) {
        Copy-Item ".env.example" ".env"
        Write-Host "Created .env from .env.example" -ForegroundColor Cyan
    }
}

function Import-DotEnv {
    Ensure-EnvFile
    Get-Content ".env" | ForEach-Object {
        $line = $_.Trim()
        if ($line -and -not $line.StartsWith("#") -and $line.Contains("=")) {
            $parts = $line.Split("=", 2)
            $key = $parts[0].Trim()
            $val = $parts[1].Trim()
            [Environment]::SetEnvironmentVariable($key, $val, "Process")
        }
    }
}

function Ensure-DbtProfile {
    if (-not (Test-Path "dbt_energy\profiles.yml") -and (Test-Path "dbt_energy\profiles.yml.example")) {
        Copy-Item "dbt_energy\profiles.yml.example" "dbt_energy\profiles.yml"
        Write-Host "Created dbt_energy\profiles.yml from profiles.yml.example" -ForegroundColor Cyan
    }
}

function Get-PythonExe {
    $venvPy = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
    if (Test-Path $venvPy) {
        return $venvPy
    }
    return "python"
}

function Get-DbtExe {
    $venvDbt = Join-Path $PSScriptRoot ".venv\Scripts\dbt.exe"
    if (Test-Path $venvDbt) {
        return $venvDbt
    }
    return "dbt"
}

$py = Get-PythonExe
$dbt = Get-DbtExe

switch ($Task) {
    "up" {
        Ensure-EnvFile
        docker compose up -d
        docker compose ps
    }
    "down" {
        docker compose down
    }
    "ingest" {
        Ensure-EnvFile
        & $py -m ingest.main --days $Days
    }
    "dbt-run" {
        Import-DotEnv
        Ensure-DbtProfile
        Push-Location dbt_energy
        try { & $dbt run --profiles-dir . } finally { Pop-Location }
    }
    "dbt-test" {
        Import-DotEnv
        Ensure-DbtProfile
        Push-Location dbt_energy
        try { & $dbt test --profiles-dir . } finally { Pop-Location }
    }
    "dbt-freshness" {
        Import-DotEnv
        Ensure-DbtProfile
        Push-Location dbt_energy
        try { & $dbt source freshness --profiles-dir . } finally { Pop-Location }
    }
    "dbt-docs" {
        Import-DotEnv
        Ensure-DbtProfile
        Push-Location dbt_energy
        try {
            & $dbt docs generate --profiles-dir .
            & $dbt docs serve --profiles-dir .
        } finally { Pop-Location }
    }
    "powerbi-views" {
        Import-DotEnv
        Get-Content "sql\powerbi_views.sql" -Raw | docker compose exec -T postgis psql -U $env:POSTGRES_USER -d $env:POSTGRES_DB
    }
    "dashboard" {
        Import-DotEnv
        & $py -m streamlit run app\dashboard.py
    }
    "test" {
        & $py -m pytest
    }
    "lint" {
        & $py -m ruff check src tests app
    }
    "psql" {
        docker compose exec postgis psql -U energy_user -d energy_fr
    }
}

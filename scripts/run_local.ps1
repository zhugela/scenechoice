# Usage examples: run_local.ps1 -Port 8000; run_local.ps1 -BuildFrontend; run_local.ps1 -CheckOnly.
param(
    [int]$Port = 8000,
    [string]$BindHost = "127.0.0.1",
    [switch]$BuildFrontend,
    [switch]$CheckOnly
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$VenvRoot = Join-Path $Root ".venv"
$VenvPython = Join-Path $VenvRoot "Scripts\python.exe"
$OriginalPythonPath = $env:PYTHONPATH
$ProbeDatabase = Join-Path ([IO.Path]::GetTempPath()) ("scenechoice-run-local-{0}.sqlite3" -f $PID)
$PreviousDatabaseUrl = $env:SCENECHOICE_DATABASE_URL
$env:SCENECHOICE_DATABASE_URL = "sqlite:///" + ($ProbeDatabase -replace "\\", "/")

$ProbeCode = @'
import os
import sqlite3
import tempfile

fd, path = tempfile.mkstemp(prefix="scenechoice-probe-", suffix=".sqlite3")
os.close(fd)
try:
    connection = sqlite3.connect(path)
    connection.execute("create table probe (id integer)")
    connection.commit()
    connection.close()
finally:
    try:
        os.unlink(path)
    except FileNotFoundError:
        pass

import fastapi
import sqlalchemy
import uvicorn
import app.main
print("PROBE_OK")
'@

function Test-PythonCandidate([string]$Candidate) {
    if ([string]::IsNullOrWhiteSpace($Candidate) -or !(Test-Path -LiteralPath $Candidate)) {
        return $null
    }
    $previousErrorAction = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    try {
        $output = $ProbeCode | & $Candidate - 2>&1 | Out-String
        $exitCode = $LASTEXITCODE
    } finally {
        $ErrorActionPreference = $previousErrorAction
    }
    if ($exitCode -eq 0 -and $output -match "PROBE_OK") {
        return $Candidate
    }
    Write-Host ("Python probe failed for {0}: {1}" -f $Candidate, $output.Trim()) -ForegroundColor Yellow
    return $null
}

function Resolve-PyvenvFallback {
    $configPath = Join-Path $VenvRoot "pyvenv.cfg"
    if (!(Test-Path -LiteralPath $configPath)) {
        return $null
    }
    $executable = $null
    $home = $null
    foreach ($line in (Get-Content -LiteralPath $configPath)) {
        if ($line -match "^\s*executable\s*=\s*(.+?)\s*$") {
            $executable = $Matches[1]
        } elseif ($line -match "^\s*home\s*=\s*(.+?)\s*$") {
            $home = $Matches[1]
        }
    }
    if ($executable -and (Test-Path -LiteralPath $executable)) {
        return $executable
    }
    if ($home) {
        $homePython = Join-Path $home "python.exe"
        if (Test-Path -LiteralPath $homePython) {
            return $homePython
        }
    }
    return $null
}

function Restore-ProbeEnvironment {
    if ($PreviousDatabaseUrl) {
        $env:SCENECHOICE_DATABASE_URL = $PreviousDatabaseUrl
    } else {
        Remove-Item Env:SCENECHOICE_DATABASE_URL -ErrorAction SilentlyContinue
    }
    Remove-Item -LiteralPath $ProbeDatabase -Force -ErrorAction SilentlyContinue
    Remove-Item -LiteralPath ($ProbeDatabase + "-wal") -Force -ErrorAction SilentlyContinue
    Remove-Item -LiteralPath ($ProbeDatabase + "-shm") -Force -ErrorAction SilentlyContinue
}

$RootLocationPushed = $false
try {
    Push-Location $Root
    $RootLocationPushed = $true

    $SelectedPython = Test-PythonCandidate $VenvPython
    $PythonMode = "venv"

    if (!$SelectedPython) {
        $FallbackPython = Resolve-PyvenvFallback
        if ($FallbackPython) {
            $SitePackages = Join-Path $VenvRoot "Lib\site-packages"
            if (Test-Path -LiteralPath $SitePackages) {
                if ([string]::IsNullOrWhiteSpace($OriginalPythonPath)) {
                    $env:PYTHONPATH = $SitePackages
                } else {
                    $env:PYTHONPATH = $SitePackages + ";" + $OriginalPythonPath
                }
            }
            $SelectedPython = Test-PythonCandidate $FallbackPython
            $PythonMode = "pyvenv fallback"
        }
    }

    if (!$SelectedPython) {
        $PathPython = (Get-Command python -ErrorAction SilentlyContinue).Source
        $SelectedPython = Test-PythonCandidate $PathPython
        $PythonMode = "PATH python"
    }

    Restore-ProbeEnvironment

    if (!$SelectedPython) {
        throw "No usable Python interpreter found. The venv probe and pyvenv.cfg/PATH fallbacks failed."
    }

    Write-Host ("Python: {0} ({1})" -f $SelectedPython, $PythonMode)
    Write-Host ("New UI: http://{0}:{1}/app/" -f $BindHost, $Port)
    Write-Host ("Legacy UI: http://{0}:{1}/ui" -f $BindHost, $Port)

    if ($BuildFrontend) {
        Push-Location (Join-Path $Root "frontend")
        try {
            & npm run build
            if ($LASTEXITCODE -ne 0) {
                exit $LASTEXITCODE
            }
        } finally {
            Pop-Location
        }
    }

    if ($CheckOnly) {
        Write-Host "CHECK_ONLY_PASS"
        exit 0
    }

    & $SelectedPython -m alembic upgrade head
    if ($LASTEXITCODE -ne 0) {
        exit $LASTEXITCODE
    }
    & $SelectedPython -m uvicorn app.main:app --host $BindHost --port $Port
    exit $LASTEXITCODE
} catch {
    Write-Error $_.Exception.Message
    exit 1
} finally {
    Restore-ProbeEnvironment
    if ($OriginalPythonPath) {
        $env:PYTHONPATH = $OriginalPythonPath
    } else {
        Remove-Item Env:PYTHONPATH -ErrorAction SilentlyContinue
    }
    if ($RootLocationPushed) {
        Pop-Location
    }
}

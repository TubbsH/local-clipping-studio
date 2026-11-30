param([switch]$Setup)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
if ($Setup -or !(Test-Path '.venv/Scripts/python.exe')) {
    $pythonCommand = Get-Command python -ErrorAction SilentlyContinue
    if (!$pythonCommand) { throw 'Install Python 3.12 or 3.13 from python.org, enable "Add Python to PATH", then run again.' }
    & $pythonCommand.Source -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw 'Could not create Python environment.' }
    # Desktop requirements include the core app plus the native window and build tools.
    & .venv/Scripts/python.exe -m pip install -r requirements-desktop.txt
    if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed. Check internet access and Python version.' }
}
Write-Host 'Open http://127.0.0.1:8765 in your browser. Press Ctrl+C to stop.'
& .venv/Scripts/python.exe -m uvicorn app:app --host 127.0.0.1 --port 8765

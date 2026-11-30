param([switch]$Setup)
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
if ($Setup -or !(Test-Path '.venv/Scripts/python.exe')) {
    $pythonCommand = Get-Command python -ErrorAction SilentlyContinue
    if ($pythonCommand) { & $pythonCommand.Source -m venv .venv }
    else {
        $bundledPython = Join-Path $env:USERPROFILE '.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe'
        if (Test-Path $bundledPython) { & $bundledPython -m venv .venv }
        else { throw 'Install Python 3.11 or 3.12, enable Add Python to PATH, then run again.' }
    }
    if ($LASTEXITCODE -ne 0) { throw 'Could not create Python environment.' }
    & .venv/Scripts/python.exe -m pip install -r requirements.txt
    if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed. Check internet access and Python version.' }
}
Write-Host 'Open http://127.0.0.1:8765 in your browser. Press Ctrl+C to stop.'
& .venv/Scripts/python.exe -m uvicorn app:app --host 127.0.0.1 --port 8765

$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
if (!(Test-Path '.venv/Scripts/pythonw.exe')) {throw 'Run start.ps1 -Setup first.'}
Start-Process -FilePath (Join-Path $PSScriptRoot '.venv/Scripts/pythonw.exe') -ArgumentList ('"' + (Join-Path $PSScriptRoot 'desktop.py') + '"') -WorkingDirectory $PSScriptRoot -WindowStyle Hidden

param([ValidateSet('tiny','base','small','medium')][string]$Model = 'base')
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
if (!(Test-Path '.venv/Scripts/python.exe')) { throw 'Run start.ps1 -Setup first.' }
& .venv/Scripts/python.exe prepare_model.py $Model
if ($LASTEXITCODE -ne 0) { throw 'Model download failed. Check internet access and try again.' }

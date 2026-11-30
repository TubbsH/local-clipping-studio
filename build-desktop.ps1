param([string]$OutputDirectory='dist-editor-preview',[switch]$CustomerBuild,[string]$PythonExecutable='.venv/Scripts/python.exe',[string]$WorkDirectory='build')
$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
$outputRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot $OutputDirectory))
$workspaceRoot=[IO.Path]::GetFullPath($PSScriptRoot).TrimEnd('\')+'\'
if (!$outputRoot.StartsWith($workspaceRoot,[StringComparison]::OrdinalIgnoreCase)) {throw 'Build output must stay inside this workspace.'}
& $PythonExecutable tools/collect_notices.py
if ($LASTEXITCODE -ne 0) {throw 'Could not collect dependency notices.'}
& $PythonExecutable -m PyInstaller --noconfirm --workpath $WorkDirectory --distpath $outputRoot packaging/desktop.spec
if ($LASTEXITCODE -ne 0) {throw 'Desktop build failed.'}
$appDirectory=Join-Path $outputRoot 'Local Clipping Studio'
$configPath=Join-Path $appDirectory 'desktop-config.json'
if ($CustomerBuild) {
    # Public builds keep user data in LocalAppData, never in the download folder or this developer's library.
    if (Test-Path -LiteralPath $configPath) {Remove-Item -LiteralPath $configPath}
} else {
    @{data_directory=(Join-Path $PSScriptRoot 'data')} | ConvertTo-Json | Set-Content -Encoding utf8 $configPath
}
Copy-Item -LiteralPath README.md -Destination (Join-Path $appDirectory 'README.md')
Copy-Item -LiteralPath LICENSE -Destination (Join-Path $appDirectory 'LICENSE')
Write-Host (Join-Path $appDirectory 'Local Clipping Studio.exe')

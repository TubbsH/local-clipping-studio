param([string]$OutputDirectory='dist-editor-preview',[switch]$CustomerBuild,[string]$PythonExecutable='.venv/Scripts/python.exe',[string]$WorkDirectory='build')
$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
$outputRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot $OutputDirectory))
$workspaceRoot=[IO.Path]::GetFullPath($PSScriptRoot).TrimEnd('\')+'\'
if (!$outputRoot.StartsWith($workspaceRoot,[StringComparison]::OrdinalIgnoreCase)) {throw 'Build output must stay inside this workspace.'}
# Resolve DLLs from Windows first so other apps' bundled copies (Java, etc.) aren't collected.
$env:PATH="$env:SystemRoot\System32;$env:PATH"
& $PythonExecutable tools/collect_notices.py
if ($LASTEXITCODE -ne 0) {throw 'Could not collect dependency notices.'}
& $PythonExecutable -m PyInstaller --noconfirm --workpath $WorkDirectory --distpath $outputRoot packaging/desktop.spec
if ($LASTEXITCODE -ne 0) {throw 'Desktop build failed.'}
$appDirectory=Join-Path $outputRoot 'Local Clipping Studio'
# Speech models crash (access violation in msvcp140) on C++ runtimes older than 14.40.
foreach ($runtimeDll in 'msvcp140.dll','vcruntime140.dll','vcruntime140_1.dll') {
    $bundled=Join-Path $appDirectory "_internal\$runtimeDll"
    if (Test-Path -LiteralPath $bundled) {
        $info=(Get-Item -LiteralPath $bundled).VersionInfo
        if ([version]"$($info.FileMajorPart).$($info.FileMinorPart)" -lt [version]'14.40') {throw "Bundled $runtimeDll is $($info.FileVersion); need 14.40 or newer. Update the Microsoft Visual C++ Redistributable."}
    }
}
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

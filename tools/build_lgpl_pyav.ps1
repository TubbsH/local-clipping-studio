param(
    [Parameter(Mandatory=$true)][string]$FFmpegDirectory,
    [string]$PythonExecutable='.venv-release/Scripts/python.exe'
)
$ErrorActionPreference='Stop'
$workspace=(Resolve-Path (Join-Path $PSScriptRoot '..')).Path
Set-Location $workspace
$media=(Resolve-Path -LiteralPath $FFmpegDirectory).Path
$source=(Resolve-Path -LiteralPath 'tools/pyav-source').Path
$python=(Resolve-Path -LiteralPath $PythonExecutable).Path
$wheelhouse=Join-Path $workspace 'tools/runtime/decoder-wheels'
if (!(Test-Path -LiteralPath (Join-Path $media 'bin/ffmpeg.exe')) -or !(Test-Path -LiteralPath (Join-Path $media 'include/libavcodec/avcodec.h'))) {throw 'Use the verified LGPL shared FFmpeg package including headers.'}
$commit=& git -c "safe.directory=$source" -C $source rev-parse HEAD
if ($commit -ne 'bae50fa636afc1e5fd4ede2961c824aaa9a5a81d') {throw 'Unexpected PyAV source revision.'}
& $python tools/audit_media_runtime.py --ffmpeg (Join-Path $media 'bin/ffmpeg.exe') --output release/media-cli-audit.json --cli-only
if ($LASTEXITCODE -ne 0) {throw 'The media runtime did not pass the technical LGPL screen.'}
$vswhere=Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio/Installer/vswhere.exe'
if (!(Test-Path -LiteralPath $vswhere)) {throw 'Microsoft C++ Build Tools installation is not complete.'}
$vsRoot=& $vswhere -latest -products '*' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
if (!$vsRoot) {throw 'Microsoft x64 C++ compiler and Windows SDK are required.'}
$vcvars=Join-Path $vsRoot 'Common7/Tools/VsDevCmd.bat'
$compilerEnvironment=& cmd.exe /d /s /c "`"$vcvars`" -no_logo -arch=x64 -host_arch=x64 >nul && set"
foreach ($line in $compilerEnvironment) {
    if ($line -match '^(PATH|INCLUDE|LIB|LIBPATH|VCToolsInstallDir|WindowsSdkDir|WindowsSDKVersion|VCINSTALLDIR)=(.*)$') {
        [Environment]::SetEnvironmentVariable($matches[1],$matches[2],'Process')
    }
}
New-Item -ItemType Directory -Force $wheelhouse | Out-Null
& $python -m pip install 'setuptools>=77' wheel 'Cython>=3.1,<4' delvewheel --disable-pip-version-check
if ($LASTEXITCODE -ne 0) {throw 'Decoder build dependencies could not be prepared.'}
$libraries=@('avcodec','avdevice','avfilter','avformat','avutil','swresample','swscale')
foreach ($library in $libraries) {
    $importLibrary=Join-Path $media "lib/$library.lib"
    if (!(Test-Path -LiteralPath $importLibrary)) {
        $dll=Get-ChildItem -LiteralPath (Join-Path $media 'bin') -Filter "$library-*.dll" | Select-Object -First 1
        if (!$dll) {throw "Missing shared library: $library"}
        $exports=& dumpbin.exe /nologo /exports $dll.FullName
        $symbols=@($exports | ForEach-Object {if ($_ -match '^\s+\d+\s+[0-9A-F]+\s+[0-9A-F]+\s+(\w+)\s*$') {$matches[1]}})
        if ($symbols.Count -eq 0) {throw "Could not inspect exports for $library"}
        $definition=Join-Path $wheelhouse "$library.def"
        @("LIBRARY $($dll.Name)",'EXPORTS')+$symbols | Set-Content -LiteralPath $definition -Encoding ascii
        & lib.exe /nologo "/def:$definition" /machine:x64 "/out:$importLibrary"
        if ($LASTEXITCODE -ne 0) {throw "Could not create import library: $library"}
    }
}
Push-Location $source
try {& $python setup.py "--ffmpeg-dir=$media" bdist_wheel --dist-dir $wheelhouse; if ($LASTEXITCODE -ne 0) {throw 'PyAV compilation failed.'}} finally {Pop-Location}
$wheel=Get-ChildItem -LiteralPath $wheelhouse -Filter 'av-16.1.0-*.whl' | Sort-Object LastWriteTime -Descending | Select-Object -First 1
if (!$wheel) {throw 'No compiled decoder wheel found.'}
$repaired=Join-Path $wheelhouse 'repaired'
& $python -m delvewheel repair --add-path (Join-Path $media 'bin') --wheel-dir $repaired $wheel.FullName
if ($LASTEXITCODE -ne 0) {throw 'Decoder DLL vendoring failed.'}
$finalWheel=Get-ChildItem -LiteralPath $repaired -Filter 'av-16.1.0-*.whl' | Sort-Object LastWriteTime -Descending | Select-Object -First 1
& $python -m pip install --force-reinstall --no-deps $finalWheel.FullName
if ($LASTEXITCODE -ne 0) {throw 'Rebuilt decoder installation failed.'}
& $python (Join-Path $workspace 'tools/audit_media_runtime.py') --ffmpeg (Join-Path $media 'bin/ffmpeg.exe') --output (Join-Path $workspace 'release/media-runtime-audit.json')
if ($LASTEXITCODE -ne 0) {throw 'Rebuilt decoder failed the closed-source technical screen.'}
Write-Host 'LGPL-linked decoder built and technically screened. Distribution obligations remain under review.'

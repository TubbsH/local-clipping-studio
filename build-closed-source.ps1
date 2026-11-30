param([Parameter(Mandatory=$true)][string]$FFmpegDirectory,[string]$OutputDirectory='dist-closed-source-candidate')
$ErrorActionPreference='Stop'
Set-Location $PSScriptRoot
$python=(Resolve-Path '.venv-release/Scripts/python.exe').Path
$media=(Resolve-Path -LiteralPath $FFmpegDirectory).Path
& $python -c "import ssl,pathlib; assert 'codex-rejected' not in pathlib.Path(ssl.__file__).read_text(), 'Use the standard release Python environment'"
if ($LASTEXITCODE -ne 0) {throw 'Release runtime validation failed.'}
& $python -m pip check
if ($LASTEXITCODE -ne 0) {throw 'Release dependencies, including the rebuilt decoder, are incomplete.'}
& $python tools/audit_media_runtime.py --ffmpeg (Join-Path $media 'bin/ffmpeg.exe') --output assets/legal/media-runtime-audit.json
if ($LASTEXITCODE -ne 0) {throw 'Closed-source media technical screening failed. The stock decoder wheel is not an acceptable fallback.'}
@{profile='closed_source';provider='BtbN/FFmpeg-Builds';review='Technical screen only; distribution/source obligations require review'} | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $media 'runtime.json') -Encoding utf8
$previousMedia=$env:LOCAL_CLIP_RELEASE_MEDIA
try {
    $env:LOCAL_CLIP_RELEASE_MEDIA=$media
    & powershell -NoProfile -ExecutionPolicy Bypass -File build-desktop.ps1 -OutputDirectory $OutputDirectory -CustomerBuild -PythonExecutable $python -WorkDirectory build-closed-source
    if ($LASTEXITCODE -ne 0) {throw 'Closed-source candidate build failed.'}
} finally {$env:LOCAL_CLIP_RELEASE_MEDIA=$previousMedia}
Write-Host 'Candidate built. Finish source/notices review, codec acceptance tests and Steamworks submission gates before public release.'

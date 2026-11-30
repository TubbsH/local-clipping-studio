param([string]$AppDirectory='dist-editor-preview\Local Clipping Studio')
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$appRoot=[IO.Path]::GetFullPath((Join-Path $PSScriptRoot $AppDirectory))
$workspaceRoot=[IO.Path]::GetFullPath($PSScriptRoot).TrimEnd('\')+'\'
if (!$appRoot.StartsWith($workspaceRoot,[StringComparison]::OrdinalIgnoreCase)) {throw 'App directory must stay inside this workspace.'}
$executable = Join-Path $appRoot 'Local Clipping Studio.exe'
if (!(Test-Path -LiteralPath $executable -PathType Leaf)) {
    throw 'Build the desktop app first with build-desktop.ps1.'
}
$shell = New-Object -ComObject WScript.Shell
$folders = @(
    [Environment]::GetFolderPath('Desktop'),
    (Join-Path ([Environment]::GetFolderPath('StartMenu')) 'Programs')
)
foreach ($folder in $folders) {
    if (!(Test-Path -LiteralPath $folder -PathType Container)) {
        New-Item -ItemType Directory -Path $folder -Force | Out-Null
    }
    $shortcut = $shell.CreateShortcut((Join-Path $folder 'Local Clipping Studio.lnk'))
    $shortcut.TargetPath = $executable
    $shortcut.WorkingDirectory = Split-Path -Parent $executable
    $shortcut.IconLocation = "$executable,0"
    $shortcut.Description = 'Local video clipping, transcription, captions, and exports'
    $shortcut.Save()
    # Retire only the previous shortcut created for this workspace, not unrelated apps.
    $oldLink=Join-Path $folder 'Local Clip Studio.lnk'
    if (Test-Path -LiteralPath $oldLink -PathType Leaf) {
        $oldTarget=$shell.CreateShortcut($oldLink).TargetPath
        if ($oldTarget -and ([IO.Path]::GetFullPath($oldTarget)).StartsWith($workspaceRoot,[StringComparison]::OrdinalIgnoreCase)) {
            Remove-Item -LiteralPath $oldLink
        }
    }
}
Write-Host 'Local Clipping Studio shortcuts added to Desktop and Start menu.'

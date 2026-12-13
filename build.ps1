# Builds the portable exe and the Windows installer for Minecraft World Editor.
$ErrorActionPreference = "Stop"
Set-Location $PSScriptRoot

Write-Host "Building portable executable..."
python -m PyInstaller --noconfirm --clean --onefile --windowed `
    --name "Minecraft World Editor" `
    --icon "$PSScriptRoot\icon.ico" `
    --version-file "$PSScriptRoot\version_info.txt" `
    --distpath "$PSScriptRoot" `
    --workpath "$env:TEMP\mc_editor_build" `
    --specpath "$env:TEMP\mc_editor_build" `
    "$PSScriptRoot\editor.pyw"
if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller failed."
}

$candidates = @(
    (Join-Path $env:LOCALAPPDATA "Programs\Inno Setup 6\ISCC.exe"),
    (Join-Path ([Environment]::GetEnvironmentVariable("ProgramFiles(x86)")) "Inno Setup 6\ISCC.exe"),
    (Join-Path $env:ProgramFiles "Inno Setup 6\ISCC.exe")
)
$iscc = $candidates | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1
if (-not $iscc) {
    throw "Inno Setup 6 was not found. Install it from https://jrsoftware.org/isinfo.php"
}

Write-Host "Building installer with $iscc ..."
& $iscc "MinecraftWorldEditor.iss"
if ($LASTEXITCODE -ne 0) {
    throw "Inno Setup compilation failed."
}

Write-Host ""
Write-Host "Done:"
Write-Host "  Minecraft World Editor.exe"
Write-Host "  installer\MinecraftWorldEditor-Setup-1.2.0.exe"

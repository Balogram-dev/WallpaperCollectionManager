# Builds the frozen Python worker and stages it as the Tauri bundle resource.
# Run from anywhere:  powershell -File scripts\build_worker.ps1
$ErrorActionPreference = "Stop"
Set-Location (Split-Path $PSScriptRoot -Parent)

if (-not (Test-Path .\.venv\Scripts\python.exe)) {
  throw "python venv missing at .venv\Scripts\python.exe"
}
if (-not (Test-Path .\.venv\Scripts\pyinstaller.exe)) {
  .\.venv\Scripts\python.exe -m pip install pyinstaller
}

.\.venv\Scripts\python.exe -m PyInstaller worker.spec --clean --noconfirm

$exe = "dist\wallpaper-worker.exe"
if (-not (Test-Path $exe)) {
  throw "worker exe missing after PyInstaller run"
}

$bin = "app\src-tauri\binaries"
New-Item -ItemType Directory -Force -Path $bin | Out-Null
Copy-Item $exe "$bin\wallpaper-worker-x86_64-pc-windows-msvc.exe" -Force
Write-Host "staged $exe -> $bin"

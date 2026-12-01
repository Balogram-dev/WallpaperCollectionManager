# Phase 13 build script (PowerShell). Run from the project root.
$ErrorActionPreference = "Stop"

Write-Host "== 1/4 worker tests =="
.\.venv\Scripts\python.exe -m pytest worker/tests -q

Write-Host "== 2/4 frontend tests + build =="
Push-Location app
npm test --silent
npm run build
Pop-Location

Write-Host "== 3/4 python worker sidecar =="
& "$PSScriptRoot\build_worker.ps1"

Write-Host "== 4/4 Tauri installer =="
Push-Location app
npm run tauri build
Pop-Location

Write-Host "Installer under app\src-tauri\target\release\bundle\{nsis,msi}"
Write-Host "Note: see docs/release.md — the Rust sidecar path must point at dist\wallpaper-worker.exe for a portable install."

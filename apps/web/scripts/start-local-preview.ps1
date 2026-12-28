# GaitLogic V7.1 Web Local Preview Launcher
# Starts isolated FastAPI + temporary MySQL 8 backend (http://127.0.0.1:18732)
# and Vite Vue 3 frontend dev server (http://127.0.0.1:5174).
# Synthetic account: v71_preview / PreviewPass!2026 (isolated temp DB, never touches production).

$ErrorActionPreference = "Stop"
$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..\..\..")
$PythonExe = if (Test-Path (Join-Path $RepoRoot ".venv\Scripts\python.exe")) {
    Join-Path $RepoRoot ".venv\Scripts\python.exe"
} else {
    "python"
}
$BackendScript = Join-Path $PSScriptRoot "start_isolated_backend.py"
$AppWebDir = Resolve-Path (Join-Path $PSScriptRoot "..")

Write-Host "1/2 Starting isolated FastAPI + MySQL 8 backend on http://127.0.0.1:18732 ..." -ForegroundColor Cyan
$backend = Start-Process -FilePath $PythonExe -ArgumentList "`"$BackendScript`"" -PassThru -WindowStyle Minimized

Start-Sleep -Seconds 6
Write-Host "2/2 Starting Vite Vue 3 Web app on http://127.0.0.1:5174 ..." -ForegroundColor Cyan
Write-Host "Login credentials (isolated temp DB): v71_preview / PreviewPass!2026" -ForegroundColor Green

try {
    $env:VITE_DEV_API_PROXY_TARGET = "http://127.0.0.1:18732"
    npm --prefix "$AppWebDir" run dev
} finally {
    Write-Host "Stopping isolated backend..." -ForegroundColor Yellow
    New-Item -ItemType File -Force -Path (Join-Path $AppWebDir ".stop-backend") | Out-Null
    Start-Sleep -Seconds 2
    if ($backend -and -not $backend.HasExited) {
        Stop-Process -Id $backend.Id -Force -ErrorAction SilentlyContinue
    }
}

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

$npm = (Get-Command npm.cmd -ErrorAction Stop).Source
if (-not (Test-Path (Join-Path $AppWebDir 'node_modules/vite/bin/vite.js'))) {
    throw "Run npm --prefix apps/web ci from the repository root first."
}
& $PythonExe -c "import pymysql, uvicorn, fastapi, sqlalchemy"
if ($LASTEXITCODE -ne 0) { throw "Install the backend dependencies first." }
$mysql = if ($env:GAITLOGIC_MYSQLD) {
    (Get-Item -LiteralPath $env:GAITLOGIC_MYSQLD -ErrorAction Stop).FullName
} else {
    (Get-Command mysqld.exe -ErrorAction SilentlyContinue).Source
}
if (-not $mysql) { throw "Set GAITLOGIC_MYSQLD to mysqld.exe or add MySQL Server to PATH." }
foreach ($port in 33972,18732,5174) {
    $listener = [Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback, $port)
    try { $listener.Start() } catch { throw "Preview port $port is unavailable." }
    finally { $listener.Stop() }
}
$previousProxy = $env:VITE_DEV_API_PROXY_TARGET
$previousBase = $env:VITE_API_BASE_URL
Write-Host "1/2 Starting isolated FastAPI + MySQL 8 backend on http://127.0.0.1:18732 ..."
$backend = Start-Process -FilePath $PythonExe -ArgumentList "`"$BackendScript`" `"$mysql`"" -PassThru -WindowStyle Hidden

try {
    $deadline = (Get-Date).AddSeconds(180)
    while ($true) {
        if ($backend.HasExited) { throw "Isolated backend exited before startup. Check MySQL and Python dependencies." }
        if ((Get-Date) -gt $deadline) { throw "Isolated backend startup timed out." }
        try {
            $health = Invoke-RestMethod 'http://127.0.0.1:18732/api/health' -TimeoutSec 2
            if ($health.status -eq 'ok') { break }
        } catch { }
        Start-Sleep -Milliseconds 500
    }
    Write-Host "2/2 Local preview http://127.0.0.1:5174   v71_preview / PreviewPass!2026"
    $env:VITE_DEV_API_PROXY_TARGET = "http://127.0.0.1:18732"
    $env:VITE_API_BASE_URL = "/api"
    & $npm --prefix "$AppWebDir" run dev -- --host 127.0.0.1 --strictPort
} finally {
    $env:VITE_DEV_API_PROXY_TARGET = $previousProxy
    $env:VITE_API_BASE_URL = $previousBase
    if (-not $backend.HasExited) {
        New-Item -ItemType File -Force -Path (Join-Path $AppWebDir ".stop-backend") | Out-Null
        if (-not $backend.WaitForExit(30000)) {
            Write-Warning "Backend process $($backend.Id) is still cleaning up. Check its status before restarting."
        }
    }
}

# TradeKavach AI - Full Verification Script
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot

Write-Host "=== 1. Running Backend Pytest Suite ===" -ForegroundColor Cyan
Set-Location (Join-Path $Root "backend")
& .\.venv\Scripts\pytest.exe -v

Write-Host "=== 2. Running Frontend TypeScript & Production Build ===" -ForegroundColor Cyan
Set-Location (Join-Path $Root "frontend")
$env:PATH = "C:\Program Files\nodejs;" + $env:PATH
& "C:\Program Files\nodejs\npx.cmd" tsc --noEmit
& "C:\Program Files\nodejs\npx.cmd" next build --no-lint

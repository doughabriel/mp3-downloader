# scripts/build_nsis.ps1
# Release build of the NSIS installer + integrity/hash verification.
# - closes residual app.exe / python.exe
# - verifies the source copied into src-tauri matches the repo (stale-packaging guard)
# - builds via the project pipeline (npm run build:all = runtime + frontend + tauri/nsis)
# - prints SHA-256 of app.exe and the installer, and compares app.exe with an
#   installed copy (install_test\app.exe by default) when present.

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Definition)
Set-Location $ProjectRoot

function Get-Sha256([string]$Path) { (Get-FileHash -Path $Path -Algorithm SHA256).Hash.ToLower() }

Write-Host "=== [1/5] closing residual app.exe / python.exe ==="
Get-Process -Name app -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
Get-Process -Name python -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
Start-Sleep -Milliseconds 500

Write-Host "=== [2/5] verifying src-tauri sources match the repo ==="
$RepoMedia  = Join-Path $ProjectRoot "backend\app\media.py"
$BundleMedia = Join-Path $ProjectRoot "src-tauri\backend\app\media.py"
if (Test-Path $BundleMedia) {
    $a = Get-Sha256 $RepoMedia; $b = Get-Sha256 $BundleMedia
    if ($a -ne $b) {
        Write-Warning "stale packaging: src-tauri\backend\app\media.py does NOT match repo copy"
        Write-Warning "repo:   $a"
        Write-Warning "bundle: $b"
        # the runtime build step re-copies the backend; keep going, the build below fixes it
    } else {
        Write-Host "backend source in sync: $a"
    }
} else {
    Write-Host "no src-tauri\backend yet; the build step will populate it"
}

Write-Host "=== [3/5] building release (runtime + frontend + tauri/nsis) ==="
npm run build:all

$ExePath   = Join-Path $ProjectRoot "src-tauri\target\release\app.exe"
$NsisPath  = Join-Path $ProjectRoot "src-tauri\target\release\bundle\nsis\MP3 Downloader_0.1.0_x64-setup.exe"
if (-not (Test-Path $ExePath)) { throw "app.exe not found at $ExePath after build" }

Write-Host "=== [4/5] SHA-256 ==="
$exeHash  = Get-Sha256 $ExePath
$nsisHash = Get-Sha256 $NsisPath
Write-Host "app.exe  (built):   $exeHash"
Write-Host "nsis bundle:        $nsisHash"

Write-Host "=== [5/5] comparing with installed copy ==="
$Installed = Join-Path $ProjectRoot "install_test\app.exe"
if (Test-Path $Installed) {
    $instHash = Get-Sha256 $Installed
    Write-Host "installed (install_test): $instHash"
    if ($instHash -eq $exeHash) {
        Write-Host "OK: installed app.exe matches the freshly built one"
    } else {
        Write-Warning "MISMATCH: installed app.exe is from an older build - reinstall the NSIS"
    }
} else {
    Write-Host "no install_test\app.exe found; skipping comparison"
}

Write-Host "DONE"

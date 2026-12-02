# =============================================================================
# dfn–GEOS Workbench — material libraries on Windows (Task 2, Stage 1)
#
# TFEL/MFront + MGIS + the Hoek–Brown behaviour are installed inside WSL2
# with the Ubuntu script (the recommended route, like GEOS itself — see
# docs/INSTALL_windows.md). The panel then runs either natively on Windows
# or inside WSL2 and talks to the toolchain through the WSL binaries.
#
# Native MSVC builds are possible but heavier:
#   * TFEL 5.x requires Visual Studio 2022 (C++20),
#     https://thelfer.github.io/tfel/web/install-windows-VisualStudio.html
#   * Marmot builds as a DLL with MSVC (Release),
#     https://materialmodelingtoolbox.github.io/Marmot/ (installation page)
#   * MGIS builds with MSVC against those two.
#   See docs/MATERIAL_LIBRARIES.md for the full manual walk-through.
#
# Usage (PowerShell):
#   powershell -ExecutionPolicy Bypass -File setup_materials_windows.ps1
#   powershell -ExecutionPolicy Bypass -File setup_materials_windows.ps1 -WithMarmot
#   powershell -ExecutionPolicy Bypass -File setup_materials_windows.ps1 -Verify
#   powershell -ExecutionPolicy Bypass -File setup_materials_windows.ps1 -WslDistro Ubuntu-22.04
#
# By default the Ubuntu prerequisites (cmake, g++, pybind11, ...) are
# installed with apt inside WSL — this asks for your **Linux** password
# (the one you chose when Ubuntu was set up). Use -NoApt if they are
# already installed.
# =============================================================================
param(
    [string]$WslDistro = "Ubuntu",
    [string]$ExtraArgs = "",
    [switch]$WithMarmot,
    [switch]$NoApt,
    [switch]$Verify,
    # Build the dfn-materials:1.0 docker image instead of installing inside
    # WSL2 — this is the Windows route (Docker Desktop), like dfnWorks/GEOS.
    [switch]$WithMaterials
)

$ErrorActionPreference = "Stop"

function Info($msg)  { Write-Host "==> $msg" -ForegroundColor Cyan }
function Warn($msg)  { Write-Host "[warn] $msg" -ForegroundColor Yellow }
function Fail($msg)  { Write-Host "[fail] $msg" -ForegroundColor Red; exit 1 }

# --- locate the workbench -----------------------------------------------------
$repo = Split-Path -Parent $MyInvocation.MyCommand.Path
Info "workbench: $repo"

# --- docker route (the default way to run the toolchain on Windows) -----------
# Docker Desktop with Linux containers: no WSL distro, no C++ toolchain on
# the host.  The panel detects the image automatically.
if ($WithMaterials) {
    Info "building the dfn-materials:1.0 image (Docker Desktop)"
    $repoPath = (Resolve-Path $repo).Path
    $dockerfile = Join-Path $repoPath "docker\materials.Dockerfile"
    if (-not (Test-Path $dockerfile)) { Fail "docker\materials.Dockerfile not found in $repo" }

    Push-Location $repoPath
    try {
        & docker build -f $dockerfile -t dfn-materials:1.0 .
        if ($LASTEXITCODE -ne 0) {
            Warn "docker build failed — retrying with the legacy builder (BuildKit disabled)"
            $env:DOCKER_BUILDKIT = "0"
            & docker build -f $dockerfile -t dfn-materials:1.0 .
        }
        if ($LASTEXITCODE -ne 0) {
            Warn "if your environment cannot run 'docker build' (restricted/sandboxed Docker),"
            Warn "build the image from Linux/WSL instead:"
            Warn "    bash docker/build_materials_image.sh"
            Fail "could not build dfn-materials:1.0"
        }
    } finally { Pop-Location }

    Info "smoke-testing the image"
    & docker run --rm dfn-materials:1.0 mfront --version
    if ($LASTEXITCODE -ne 0) { Fail "the image built but did not run — check Docker Desktop" }

    Info "dfn-materials:1.0 is ready — the panel detects it automatically"
    Info "start the panel and open the Materials page (settings: backend 'auto' or 'docker')"
    return
}

if ($WithMarmot -or $Verify) {
    # those switches belong to the WSL/Ubuntu script; keep going below
}

# --- check WSL ----------------------------------------------------------------
$wslOk = $false
try {
    $list = & wsl.exe -l -q 2>$null | Out-String
    # wsl.exe emits UTF-16; strip null bytes so the -match works on PS 5.1
    $list = ($list -replace "\x00", "")
    $wslOk = ($list -split "\r?\n" | ForEach-Object { $_.Trim() }) -contains $WslDistro
} catch { $wslOk = $false }
if (-not $wslOk) {
    Warn "WSL distro '$WslDistro' not found."
    Info "install it once with:   wsl --install -d $WslDistro"
    Fail "no WSL2 distro — that is the recommended host for the material toolchain"
}

# --- translate the repo path into the WSL namespace ---------------------------
$wslPath = (& wsl.exe -d $WslDistro wslpath -a "$repo") | Out-String
$wslPath = ($wslPath -replace "\x00", "").Trim()
if (-not $wslPath) { Fail "could not translate '$repo' into a WSL path" }
Info "WSL path: $wslPath"

# --- run the Ubuntu script inside WSL -----------------------------------------
$flags = $ExtraArgs
if ($WithMarmot) { $flags = "$flags --with-marmot" }
if (-not $NoApt) { $flags = "$flags --apt" }

Info "running setup_materials_ubuntu.sh inside WSL ($WslDistro)"
if (-not $NoApt) {
    Info "apt will install the build prerequisites — enter your Linux password if asked"
}
& wsl.exe -d $WslDistro -- bash -lc "cd '$wslPath' && bash setup_materials_ubuntu.sh $flags"
if ($LASTEXITCODE -ne 0) { Fail "the Ubuntu setup script failed inside WSL (exit $LASTEXITCODE)" }

# --- optional verification pass ----------------------------------------------
if ($Verify) {
    Info "verifying every component (verify_materials.sh)"
    & wsl.exe -d $WslDistro -- bash -lc "cd '$wslPath' && bash verify_materials.sh"
    if ($LASTEXITCODE -ne 0) { Fail "verification failed inside WSL (exit $LASTEXITCODE)" }
    Info "all required checks passed"
}

Info "done. The toolchain lives inside the WSL filesystem:"
Write-Host "    wsl -d $WslDistro" 
Write-Host "    mfront --version"
Write-Host ""
Write-Host "Panel tip: run the panel inside the same WSL distro so the"
Write-Host "autodetected mfront/mtest binaries are on PATH:"
Write-Host "    wsl -d $WslDistro -- bash -lc 'cd $wslPath && python3 run_panel.py --port 8765'"
Write-Host ""
Write-Host "Native MSVC builds (TFEL needs VS2022): see docs/MATERIAL_LIBRARIES.md."

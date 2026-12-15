# =============================================================================
# dfn-GEOS Workbench - material libraries on Windows (Task 2, Stage 1)
#
# TFEL/MFront + MGIS + the Hoek-Brown behaviour are installed inside WSL2
# with the Ubuntu script (the recommended route, like GEOS itself - see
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
# One command for ALL the material features (Docker Desktop, no WSL needed):
#   powershell -ExecutionPolicy Bypass -File setup_materials_windows.ps1 -WithGeosMat
# builds dfn-materials:1.0 (Stage 1: TFEL/MFront + MGIS + MFrontGallery +
# Hoek-Brown), then dfn-geos-mat:1.0 (Stages 2/3: GEOS with the <MFront> and
# <Marmot> solid models), runs the Stage-2 acceptance suite inside the image
# and points the panel at it.  ~45-60 min once (the geosx compile).
#
# By default the Ubuntu prerequisites (cmake, g++, pybind11, ...) are
# installed with apt inside WSL - this asks for your **Linux** password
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
    # WSL2 - this is the Windows route (Docker Desktop), like dfnWorks/GEOS.
    [switch]$WithMaterials,
    # The full extension on Docker Desktop: dfn-materials:1.0 (Stage 1) +
    # dfn-geos-mat:1.0 (Stages 2/3: GEOS with <MFront>/<Marmot>) + the
    # Stage-2 acceptance suite + panel configuration.  Implies -WithMaterials.
    [switch]$WithGeosMat
)

$ErrorActionPreference = "Stop"

function Info($msg)  { Write-Host "==> $msg" -ForegroundColor Cyan }
function Warn($msg)  { Write-Host "[warn] $msg" -ForegroundColor Yellow }
function Fail($msg)  { Write-Host "[fail] $msg" -ForegroundColor Red; exit 1 }
function Ok($msg)    { Write-Host "    $msg" -ForegroundColor Green }
# PowerShell 5.1: redirected native stderr (2>$null / *>) becomes an
# ErrorRecord and aborts when $ErrorActionPreference = "Stop" - docker calls
# that *expect* stderr run with the preference lowered instead.
function Invoke-Silent([scriptblock] $Cmd) {
    $prev = $ErrorActionPreference
    $ErrorActionPreference = "SilentlyContinue"
    try { & $Cmd } finally { $ErrorActionPreference = $prev }
}
function Test-Image($img) {
    Invoke-Silent { docker image inspect $img *> $null }
    return ($LASTEXITCODE -eq 0)
}
function Test-ImageMarmot($img) {
    # Marmot lands in the TFEL prefix in dfn-materials, but under /opt/marmot
    # in the dfn-geos-mat image - accept either.
    Invoke-Silent { docker run --rm --entrypoint sh $img -c `
        "test -d /opt/materials/include/Marmot -o -d /opt/marmot/include/Marmot" *> $null }
    return ($LASTEXITCODE -eq 0)
}

# --- locate the workbench -----------------------------------------------------
$repo = Split-Path -Parent $MyInvocation.MyCommand.Path
Info "workbench: $repo"

if ($WithGeosMat) { $WithMaterials = $true }

# --- docker route (the default way to run the toolchain on Windows) -----------
# Docker Desktop with Linux containers: no WSL distro, no C++ toolchain on
# the host.  The panel detects the image automatically.
if ($WithMaterials) {
    # -WithMarmot has to reach the docker build too: Marmot is opt-in in
    # docker/materials.Dockerfile (ARG WITH_MARMOT=0), so without this the
    # image builds happily and the panel then reports "Marmot not found".
    $marmotArgs = @()
    if ($WithMarmot) { $marmotArgs = @("--build-arg", "WITH_MARMOT=1") }

    if (Test-Image "dfn-materials:1.0") {
        if ($WithMarmot -and -not (Test-ImageMarmot "dfn-materials:1.0")) {
            Warn "dfn-materials:1.0 exists but was built without Marmot - rebuild it with:"
            Warn "    docker build -f docker\materials.Dockerfile -t dfn-materials:1.0 --build-arg WITH_MARMOT=1 ."
        } else {
            Ok "dfn-materials:1.0 already exists - skipping the build"
        }
    } else {
        Info "building the dfn-materials:1.0 image (Docker Desktop)"
        $repoPath = (Resolve-Path $repo).Path
        $dockerfile = Join-Path $repoPath "docker\materials.Dockerfile"
        if (-not (Test-Path $dockerfile)) { Fail "docker\materials.Dockerfile not found in $repo" }

        Push-Location $repoPath
        try {
            & docker build -f $dockerfile -t dfn-materials:1.0 @marmotArgs .
            if ($LASTEXITCODE -ne 0) {
                Warn "docker build failed - retrying with the legacy builder (BuildKit disabled)"
                $env:DOCKER_BUILDKIT = "0"
                & docker build -f $dockerfile -t dfn-materials:1.0 @marmotArgs .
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
        if ($LASTEXITCODE -ne 0) { Fail "the image built but did not run - check Docker Desktop" }
    }
    if (-not $WithGeosMat) {
        Info "dfn-materials:1.0 is ready - the panel detects it automatically"
        Info "start the panel and open the Materials page (settings: backend 'auto' or 'docker')"
        return
    }
}

# --- full extension on Docker Desktop (Stage 1 + 2 + 3 + verification) --------
if ($WithGeosMat) {
    if (-not (Test-Image "dfn-materials:1.0")) {
        Fail "dfn-materials:1.0 is required but missing - run this script with -WithMaterials first"
    }

    $builder = Join-Path $repo "docker\build_geos_mat_image.ps1"
    if (-not (Test-Path $builder)) { Fail "docker\build_geos_mat_image.ps1 not found in $repo" }
    if (Test-Image "dfn-geos-mat:1.0") {
        Ok "dfn-geos-mat:1.0 already exists - skipping the build (delete the image to rebuild)"
    } else {
        Info "building dfn-geos-mat:1.0 - GEOS + MFront/MGIS + Marmot (the long step, 45-60 min)"
        & powershell -ExecutionPolicy Bypass -File $builder -Image dfn-geos-mat:1.0
        if ($LASTEXITCODE -ne 0) { Fail "could not build dfn-geos-mat:1.0" }
    }

    # --- Stage-2 acceptance suite (T1/T2/T2b/T6) inside the new image ---------
    Info "running the Stage-2 acceptance suite (T1/T2/T2b/T6) inside dfn-geos-mat:1.0"
    # A fresh directory per run, under the repo.  Deliberately NOT derived from
    # $env:TEMP: on some machines that variable carries an 8.3 short name
    # (C:\Users\BEHNAM~1\...) and `Remove-Item -Recurse -Force` then aborts with
    # "An object at the specified path C:\Users\BEHNAM~1 does not exist" before
    # the suite even starts.  A unique name means nothing has to be removed.
    $work = Join-Path $repo (".tmp\geos-mat-verify-" + [guid]::NewGuid().ToString("N").Substring(0, 8))
    [System.IO.Directory]::CreateDirectory($work) | Out-Null
    # Copy the *contents*: `Copy-Item -Recurse <src> <dst>` nests the source
    # directory when <dst> already exists, which would put the suite at
    # <dst>\stage2\run_stage2.sh instead of <dst>\run_stage2.sh.
    Copy-Item -Path (Join-Path $repo "geos-tests\stage2\*") -Destination $work -Recurse -Force
    New-Item -ItemType Directory -Force (Join-Path $work "hb") | Out-Null
    # the Hoek-Brown source: freshly built images carry it (the builder
    # compiles it into /opt/materials/hoek_brown); fall back to the repo copy
    $hbInImage = "/opt/materials/hoek_brown/HoekBrownC2.mfront"
    Invoke-Silent { docker run --rm dfn-geos-mat:1.0 test -f $hbInImage *> $null }
    if ($LASTEXITCODE -eq 0) {
        $hbSource = $hbInImage
    } else {
        $hbFile = Join-Path $repo "materials\hoek_brown\HoekBrownC2.mfront"
        if (-not (Test-Path $hbFile)) {
            Fail "Hoek-Brown source not found (neither in the image nor in materials\hoek_brown\)"
        }
        Copy-Item $hbFile (Join-Path $work "hb\HoekBrownC2.mfront")
        $hbSource = "/tests/hb/HoekBrownC2.mfront"
    }
    # a plain geosx shim: t2b_paths.py calls bare 'geosx'; images built by the
    # fixed builder have it on PATH already, older ones do not - harmless.
    # The shebang is required (Popen execve's it directly) and the payload must
    # stay LF-only - hence the explicit `n, no CRLF.  Written through .NET:
    # Set-Content aborted with "Illegal characters in path." on a Windows run
    # (it re-resolves the path arguments itself), whereas WriteAllText writes
    # exactly the bytes given.
    $shimDir = Join-Path $work "shims"
    [System.IO.Directory]::CreateDirectory($shimDir) | Out-Null
    $shimPath = Join-Path $shimDir "geosx"
    [System.IO.File]::WriteAllText($shimPath, "#!/bin/sh`nexec /opt/geos/bin/geosx `$@`n")
    if (-not (Test-Path $shimPath)) { Fail "could not write the geosx shim at $shimPath" }
    & docker run --rm -v "${work}:/tests" `
        -e "WORK=/tests/work" `
        -e "PATH=/tests/shims:/opt/materials/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin" `
        -e "GEOSX=/opt/geos/bin/geosx" `
        -e "MFRONT=/opt/materials/bin/mfront" `
        -e "HB_SOURCE=$hbSource" `
        -e "HOME=/tmp" `
        dfn-geos-mat:1.0 bash /tests/run_stage2.sh
    if ($LASTEXITCODE -ne 0) {
        Fail "the Stage-2 acceptance suite failed inside the image (see the output above)"
    }
    Ok "all Stage-2 acceptance checks passed (T1 adapter, T2/T2b Hoek-Brown, T6 Marmot)"
    # tidy up on success; on failure the directory is kept for inspection
    try { [System.IO.Directory]::Delete($work, $true) } catch { }

    # --- point the panel at the extension-enabled solver ------------------------
    $configPath = Join-Path $repo "config.json"
    if (Test-Path $configPath) {
        $cfg = [System.IO.File]::ReadAllText($configPath) | ConvertFrom-Json
    } else {
        $cfg = New-Object System.Object
        Info "config.json not found - writing a fresh one (the panel is at $repo)"
    }
    foreach ($pair in (@("geos_backend", "docker"),
                        @("geos_docker_image", "dfn-geos-mat:1.0"),
                        @("materials_backend", "docker"),
                        @("materials_docker_image", "dfn-materials:1.0"))) {
        if ($cfg.PSObject.Properties[$pair[0]]) {
            $cfg.($pair[0]) = $pair[1]
        } else {
            Add-Member -InputObject $cfg -MemberType NoteProperty `
                -Name $pair[0] -Value $pair[1]
        }
    }
    $json = $cfg | ConvertTo-Json
    [System.IO.File]::WriteAllText($configPath, $json,
                                   (New-Object System.Text.UTF8Encoding($false)))
    Ok "config.json: the panel now runs GEOS through dfn-geos-mat:1.0"

    Info "done - the full material extension is in place:"
    Write-Host "    dfn-materials:1.0   toolchain (Stage 1) + Hoek-Brown" -ForegroundColor White
    Write-Host "    dfn-geos-mat:1.0    GEOS with <MFront>/<Marmot> (Stages 2/3)" -ForegroundColor White
    Write-Host "  Start the panel (run_panel.py) and use:" -ForegroundColor White
    Write-Host "    * the Materials page - compile behaviours, verify, deck snippets" -ForegroundColor White
    Write-Host "    * the pipeline as before - GEOS runs are the extension-enabled solver" -ForegroundColor White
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
    Fail "no WSL2 distro - that is the recommended host for the material toolchain"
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
    Info "apt will install the build prerequisites - enter your Linux password if asked"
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

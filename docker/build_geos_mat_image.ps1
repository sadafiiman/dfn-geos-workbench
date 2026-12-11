# =============================================================================
# Build dfn-geos-mat:<tag> - GEOS with the MFront/MGIS external-model
# interface (+ Marmot).  Windows counterpart of build_geos_mat_image.sh:
# pure Docker CLI (run -> exec -> commit), so Docker Desktop alone is enough
# - no WSL, no Git Bash, no host toolchain.  All compilation happens inside
# the container; the host only issues docker commands.
#
# Usage (PowerShell, from the workbench root or anywhere):
#   powershell -ExecutionPolicy Bypass -File docker\build_geos_mat_image.ps1
#   powershell -ExecutionPolicy Bypass -File docker\build_geos_mat_image.ps1 -NoMarmot
#
# What goes into the image (pinned, verified in docs/STAGE1_VERIFICATION.md):
#   TFEL 5.1.0 + MGIS 3.1        -> /opt/materials
#   GEOS 2a2ebd174e + geos-mfront.patch (<MFront> solid model)
#   Marmot V0.6.4 (small-strain) -> /opt/marmot   (unless -NoMarmot)
#   OpenGeoSys Hoek-Brown        -> /opt/materials/hoek_brown
#
# Expect 45-60 minutes (the geosx compile dominates) and ~8 GB of disk.
# The build container is removed on success AND on failure.
#
# NOTE: the payloads below are bash commands executed INSIDE the container.
# .gitattributes keeps this file at LF line endings; the .Replace("`r","")
# guard additionally survives a CRLF checkout.
# =============================================================================
param(
    [string]$Image = "dfn-geos-mat:1.0",
    [string]$BaseImage = "geosx/ubuntu24.04-gcc13:364-1112",
    # skip the Marmot library (GEOS gets only the <MFront> interface)
    [switch]$NoMarmot
)

# native stderr is expected throughout (cmake writes there constantly), so
# the preference stays "Continue"; every step's exit code is checked instead.
$ErrorActionPreference = "Continue"

function Info($msg) { Write-Host "==> $msg" -ForegroundColor Cyan }
function Ok($msg)   { Write-Host "    $msg" -ForegroundColor Green }
function Fail($msg) { Write-Host "[fail] $msg" -ForegroundColor Red; exit 1 }

# --- locate the workbench -----------------------------------------------------
$dockerDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$repo = Split-Path -Parent $dockerDir
# the patch lives with its documentation in geos-extension/ (same source as
# build_geos_mat_image.sh); that directory is what gets mounted at /host-patch
$extDir = Join-Path $repo "geos-extension"
$patch = Join-Path $extDir "geos-mfront.patch"
if (-not (Test-Path $patch)) { Fail "missing geos-extension patch: $patch" }
Info "workbench: $repo"

# pinned versions (the pair verified in docs/STAGE1_VERIFICATION.md)
$tfelTag    = "TFEL-5.1.0"
$mgisTag    = "MFrontGenericInterfaceSupport-3.1"
$geosCommit = "2a2ebd174efc1048f5617b5087a5ad008dfce719"
$name       = "dfn-geos-mat-build"

# bash payload for `docker exec ... bash -lc`: strip CRs (a CRLF checkout
# would break the backslash line continuations), run, propagate failure.
function Bash-Step([string]$Payload, [string]$Title) {
    Info $Title
    & docker exec $name bash -lc ($Payload.Replace("`r", ""))
    if ($LASTEXITCODE -ne 0) { Fail "$Title - failed (exit $LASTEXITCODE)" }
    Ok "done"
}

# --- start the build container -------------------------------------------------
docker rm -f $name 2>$null | Out-Null
Info "starting the build container ($BaseImage)"
& docker run -d --name $name -v "${extDir}:/host-patch:ro" $BaseImage sleep infinity
if ($LASTEXITCODE -ne 0) { Fail "could not start the build container - check that Docker Desktop is running" }

try {
    # --- 1. TFEL/MFront + MGIS -------------------------------------------------
    $p1 = @'
set -e
mkdir -p /src /work
git clone --depth 1 --branch TFEL_TAG https://github.com/thelfer/tfel.git /src/tfel
git clone --depth 1 --branch MGIS_TAG https://github.com/thelfer/MFrontGenericInterfaceSupport.git /src/mgis
cmake -S /src/tfel -B /work/tfel-build -DCMAKE_BUILD_TYPE=Release \
      -DCMAKE_INSTALL_PREFIX=/opt/materials -DTFEL_APPEND_VERSION=OFF \
      -Denable-python-bindings=OFF -Denable-aster=OFF -Denable-castem=OFF \
      -Denable-cyrano=OFF -Denable-zmat=OFF -Denable-fortran=OFF
cmake --build /work/tfel-build --parallel 4
cmake --install /work/tfel-build
export PATH=/opt/materials/bin:$PATH LD_LIBRARY_PATH=/opt/materials/lib
cmake -S /src/mgis -B /work/mgis-build -DCMAKE_BUILD_TYPE=Release \
      -DCMAKE_INSTALL_PREFIX=/opt/materials \
      -Denable-python-bindings=OFF -Denable-c-bindings=OFF \
      -Denable-parallel-stl-algorithms=OFF -Denable-mgis-function=OFF
cmake --build /work/mgis-build --parallel 4
cmake --install /work/mgis-build
'@
$p1 = $p1.Replace("TFEL_TAG", $tfelTag).Replace("MGIS_TAG", $mgisTag)
    Bash-Step $p1 "TFEL/MFront $tfelTag + MGIS $mgisTag -> /opt/materials"

    # --- 2. GEOS + the extension patch -----------------------------------------
    $p2 = @'
set -e
mkdir -p /work
git clone https://github.com/GEOS-DEV/GEOS.git /work/GEOS
cd /work/GEOS && git checkout GEOS_COMMIT && git submodule update --init --recursive
# strip CRs defensively: a CRLF checkout of the host copy must not break context matching
tr -d '\r' < /host-patch/geos-mfront.patch > /work/geos-mfront.patch
git apply --whitespace=nowarn /work/geos-mfront.patch
'@
$p2 = $p2.Replace("GEOS_COMMIT", $geosCommit)
    Bash-Step $p2 "GEOS + geos-mfront.patch"

    # --- 3. Marmot (small-strain family) ---------------------------------------
    $marmotFlags = ""
    if (-not $NoMarmot) {
        $p3 = @'
set -e
export PATH=/opt/materials/bin:$PATH LD_LIBRARY_PATH=/opt/materials/lib
mkdir -p /opt/marmot
cd /work
git clone --depth 1 https://github.com/eigen-mirror/eigen.git /work/eigen
git clone --depth 1 --branch V0.6.4 https://github.com/romeric/Fastor.git /work/Fastor
git clone --depth 1 https://github.com/MAteRialMOdelingToolbox/Marmot.git /work/Marmot
cmake -S /work/eigen -B /work/eigen-build -DCMAKE_BUILD_TYPE=Release \
      -DCMAKE_INSTALL_PREFIX=/opt/marmot -DBUILD_TESTING=OFF \
      -DEIGEN_BUILD_TESTING=OFF -DEIGEN_BUILD_BLAS=OFF \
      -DEIGEN_BUILD_LAPACK=OFF -DEIGEN_BUILD_DOC=OFF
cmake --install /work/eigen-build
cmake -S /work/Fastor -B /work/fastor-build -DCMAKE_INSTALL_PREFIX=/opt/marmot
cmake --install /work/fastor-build
cmake -S /work/Marmot -B /work/marmot-build -DCMAKE_BUILD_TYPE=Release \
      -DCMAKE_INSTALL_PREFIX=/opt/marmot -DCMAKE_PREFIX_PATH=/opt/marmot
cmake --build /work/marmot-build --parallel 4
cmake --install /work/marmot-build
'@
        Bash-Step $p3 "building Marmot (Eigen + Fastor + Marmot -> /opt/marmot)"
        $marmotFlags = " -DENABLE_MARMOT=ON -DMARMOT_PREFIX=/opt/marmot"
    } else {
        Info "Marmot skipped (-NoMarmot)"
    }

    # --- 4. geosx with the extension -------------------------------------------
    if ($NoMarmot) {
        $p4 = @'
set -e
export PATH=/opt/materials/bin:$PATH LD_LIBRARY_PATH=/opt/materials/lib
cd /work/GEOS
python3 scripts/config-build.py -hc /spack-generated.cmake -bt Release \
      -bp /work/geos-build -ip /opt/geos \
      -DENABLE_MFRONT=ON -DMFRONT_PREFIX=/opt/materials \
      -DENABLE_TESTS=OFF -DENABLE_EXAMPLES=OFF -DENABLE_BENCHMARKS=OFF \
      -DDISABLE_UNIT_TESTS=ON -DENABLE_TRILINOS=OFF -DGEOS_LA_INTERFACE=Hypre
cmake --build /work/geos-build --target geosx --parallel 4
cmake --install /work/geos-build
'@
        Bash-Step $p4 "configuring and building geosx (ENABLE_MFRONT) - the long step, expect 45-60 minutes"
    } else {
        $p4 = @'
set -e
export PATH=/opt/materials/bin:$PATH LD_LIBRARY_PATH=/opt/materials/lib
cd /work/GEOS
python3 scripts/config-build.py -hc /spack-generated.cmake -bt Release \
      -bp /work/geos-build -ip /opt/geos \
      -DENABLE_MFRONT=ON -DMFRONT_PREFIX=/opt/materials -DENABLE_MARMOT=ON -DMARMOT_PREFIX=/opt/marmot \
      -DENABLE_TESTS=OFF -DENABLE_EXAMPLES=OFF -DENABLE_BENCHMARKS=OFF \
      -DDISABLE_UNIT_TESTS=ON -DENABLE_TRILINOS=OFF -DGEOS_LA_INTERFACE=Hypre
cmake --build /work/geos-build --target geosx --parallel 4
cmake --install /work/geos-build
'@
        Bash-Step $p4 "configuring and building geosx (ENABLE_MFRONT + Marmot) - the long step, expect 45-60 minutes"
    }
    Ok "geosx installed to /opt/geos"

    # --- 5. the OpenGeoSys Hoek-Brown behaviour --------------------------------
    $p5 = @'
set -e
export PATH=/opt/materials/bin:$PATH LD_LIBRARY_PATH=/opt/materials/lib
mkdir -p /opt/materials/hoek_brown && cd /opt/materials/hoek_brown
curl -fsSL -o HoekBrownC2.mfront https://raw.githubusercontent.com/ufz/ogs/master/MaterialLib/SolidModels/MFront/HoekBrownC2.mfront
mfront --obuild --interface=generic HoekBrownC2.mfront
cp src/libBehaviour.so libHoekBrownC2.so
rm -rf src
'@
    Bash-Step $p5 "compiling the OpenGeoSys Hoek-Brown behaviour"

    # --- 6. smoke test, then commit ---------------------------------------------
    $p6 = @'
set -e
export PATH=/opt/materials/bin:/opt/geos/bin:$PATH LD_LIBRARY_PATH=/opt/materials/lib:/opt/geos/lib
mfront --version
geosx --help > /dev/null
test -f /opt/materials/hoek_brown/libHoekBrownC2.so
echo dfn-geos-mat-image-OK
'@
    Bash-Step $p6 "smoke-testing the image before committing"

    Info "committing $Image"
    & docker commit -c 'WORKDIR /work' `
        -c 'ENV PATH=/opt/materials/bin:/opt/geos/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin' `
        -c 'ENV LD_LIBRARY_PATH=/opt/materials/lib:/opt/geos/lib' `
        $name $Image | Out-Null
    if ($LASTEXITCODE -ne 0) { Fail "docker commit failed" }
} finally {
    & docker rm -f $name 2>$null | Out-Null
}

Ok "created $Image (solver at /opt/geos/bin/geosx, MFront at /opt/materials/bin/mfront)"
Write-Host ""
Write-Host "  setup_materials_windows.ps1 -WithGeosMat runs the acceptance" -ForegroundColor White
Write-Host "  tests (T1/T2/T2b/T6) inside this image and points the panel at it." -ForegroundColor White

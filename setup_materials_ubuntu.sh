#!/usr/bin/env bash
# =============================================================================
# dfn–GEOS Workbench — external constitutive material libraries (Task 2, Stage 1)
#
# Installs and compiles, from source:
#   1. TFEL / MFront        https://github.com/thelfer/tfel
#   2. MGIS                 https://github.com/thelfer/MFrontGenericInterfaceSupport
#   3. MFrontGallery        https://github.com/thelfer/MFrontGallery
#   4. the OpenGeoSys Hoek–Brown behaviour (BSD-3-Clause), compiled
#      standalone and verified with MTest
#   5. (optional, --with-marmot) Marmot
#                           https://github.com/MAteRialMOdelingToolbox/Marmot
#
# MGIS is the interface GEOS will use to load MFront behaviours (Stage 2);
# this script is Stage 1 of report/constitutive_libraries_report.md.
# A machine-readable verification log is written to
# <workdir>/STAGE1_REPORT.txt (used by docs/STAGE1_VERIFICATION.md).
#
# Usage:
#   bash setup_materials_ubuntu.sh [options]
#
#   --prefix DIR      install prefix               (default: ~/.local)
#   --workdir DIR     sources + build trees        (default: <workbench>/external)
#   --jobs N          parallel build jobs          (default: all cores)
#   --tfel-jobs N     parallel jobs for TFEL only  (default: min(jobs,3) — TFEL
#                     is template-heavy and can exhaust 8 GB machines)
#   --marmot-jobs N   parallel jobs for Marmot     (default: min(jobs,2) — its
#                     translation units are even heavier; 1 = safest)
#   --python PATH     python for the MGIS bindings (default: /usr/bin/python3)
#   --apt             install apt prerequisites first (needs sudo)
#   --with-marmot     also build Marmot (Eigen >= 5 + Fastor)
#   --docker          build the portable dfn-materials image instead of
#                     installing on this host (the Windows route; needs docker)
#   --skip-gallery    do not build MFrontGallery
#   --skip-hoekbrown  do not fetch/compile/verify Hoek–Brown
#   -h, --help        this help
#
# Full documentation: docs/MATERIAL_LIBRARIES.md
# =============================================================================
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PREFIX="${HOME}/.local"
WORK="${HERE}/external"
JOBS="$(nproc 2>/dev/null || echo 4)"
TFEL_JOBS=""
if [ "${JOBS}" -gt 3 ] 2>/dev/null; then TFEL_JOBS=3; else TFEL_JOBS="${JOBS}"; fi
# Marmot's template-heavy translation units peak at several GB each; the
# full core count gets cc1plus OOM-killed on 8 GB machines.
MARMOT_JOBS=""
if [ "${JOBS}" -gt 2 ] 2>/dev/null; then MARMOT_JOBS=2; else MARMOT_JOBS="${JOBS}"; fi
if [ -x /usr/bin/python3 ]; then PYTHON="/usr/bin/python3"; else PYTHON="$(command -v python3 || true)"; fi
TFEL_TAG="TFEL-5.1.0"          # pairs with MGIS 3.1 (MGIS README pairing table)
MGIS_TAG="MFrontGenericInterfaceSupport-3.1"
WITH_MARMOT=0
WITH_APT=0
WITH_GALLERY=1
WITH_HOEKBROWN=1
WITH_DOCKER=0
# CMake >= 4 removed compatibility with < 3.5 minimums; harmless on 3.x.
POLICY="-DCMAKE_POLICY_VERSION_MINIMUM=3.5"

usage() { sed -n '2,32p' "${BASH_SOURCE[0]}"; exit 0; }
while [ $# -gt 0 ]; do
  case "$1" in
    --prefix)         PREFIX="$2"; shift 2 ;;
    --workdir)        WORK="$2"; shift 2 ;;
    --jobs)           JOBS="$2"; shift 2 ;;
    --tfel-jobs)      TFEL_JOBS="$2"; shift 2 ;;
    --marmot-jobs)    MARMOT_JOBS="$2"; shift 2 ;;
    --python)         PYTHON="$2"; shift 2 ;;
    --with-marmot)    WITH_MARMOT=1; shift ;;
    --apt)            WITH_APT=1; shift ;;
    --docker)         WITH_DOCKER=1; shift ;;
    --skip-gallery)   WITH_GALLERY=0; shift ;;
    --skip-hoekbrown) WITH_HOEKBROWN=0; shift ;;
    -h|--help)        usage ;;
    *) echo "unknown option: $1 (see --help)"; exit 2 ;;
  esac
done
[ -n "${TFEL_JOBS}" ] || TFEL_JOBS=3
[ -n "${PYTHON}" ] || { echo "no python3 found — pass --python PATH"; exit 2; }

# --docker builds the portable image instead of touching this host — the
# route Windows always uses (Docker Desktop), and the recommended one when
# you would rather not install the C++ toolchain locally.
if [ "${WITH_DOCKER}" = "1" ]; then
  BASH_BIN="$(command -v bash)"
  printf '\033[1;34m==> building the dfn-materials image (docker)\033[0m\n'
  exec "${BASH_BIN}" "${HERE}/docker/build_materials_image.sh" \
      "${DOCKER_TAG:-dfn-materials:1.0}"
fi

say()  { printf '\n\033[1;34m==> %s\033[0m\n' "$*"; }
warn() { printf '\033[1;33m[warn]\033[0m %s\n' "$*"; }
fail() { printf '\033[1;31m[fail]\033[0m %s\n' "$*"; exit 1; }

mkdir -p "${WORK}" "${PREFIX}"
REPORT="${WORK}/STAGE1_REPORT.txt"
: > "${REPORT}"
record() { printf '%s\n' "$*" | tee -a "${REPORT}"; }
{
  echo "dfn–GEOS Workbench — Stage-1 material toolchain verification"
  echo "date:      $(date -u '+%Y-%m-%d %H:%M:%S UTC')"
  echo "host:      $(uname -srm) · $(nproc) cores"
  echo "compiler:  $(g++ --version | head -1)"
  echo "cmake:     $(cmake --version | head -1)"
  echo "python:    ${PYTHON} ($(${PYTHON} --version 2>&1))"
  echo "prefix:    ${PREFIX}"
  echo "workdir:   ${WORK}"
  echo "versions:  TFEL ${TFEL_TAG} · MGIS ${MGIS_TAG}"
  echo "----------------------------------------------------------------"
} >> "${REPORT}"

fetch() { # fetch <url> <dest>
  if command -v curl >/dev/null 2>&1; then curl -fsSL "$1" -o "$2"
  else wget -qO "$2" "$1"; fi
}

# ----------------------------------------------------------------- step 0 --
say "Step 0 — prerequisites"
command -v git   >/dev/null 2>&1 || fail "git is required"
command -v cmake >/dev/null 2>&1 || fail "cmake >= 3.20 is required"
command -v g++   >/dev/null 2>&1 || fail "g++ (C++20) is required"
[ -n "${PYTHON}" ] || fail "python3 is required"

if [ "${WITH_APT}" = "1" ]; then
  say "installing apt prerequisites (sudo)"
  sudo apt-get update -qq
  sudo apt-get install -y cmake g++ gfortran python3 python3-numpy \
      python3-pybind11 pybind11-dev libtbb-dev
fi
if ! "${PYTHON}" -c 'import numpy' >/dev/null 2>&1; then
  warn "numpy missing for ${PYTHON} — trying pip --user"
  "${PYTHON}" -m pip install --user numpy \
    || warn "could not install numpy — MGIS python bindings may fail"
fi
PYBINDINGS=OFF
if "${PYTHON}" -c 'import pybind11' >/dev/null 2>&1 \
   || ls /usr/include/pybind11/pybind11.h >/dev/null 2>&1; then
  PYBINDINGS=ON
else
  warn "pybind11 missing — building MGIS WITHOUT python bindings"
fi
record "prereqs:  $(cmake --version | head -1) · $(g++ --version | head -1)"
record "pybind11: ${PYBINDINGS}"
if ls /usr/include/tbb/parallel_for.h >/dev/null 2>&1 \
   || ldconfig -p 2>/dev/null | grep -q 'libtbb\.so'; then
  record "tbb:       present (MGIS parallel STL algorithms enabled)"
else
  record "tbb:       absent (MGIS configured with parallel STL algorithms OFF)"
fi

# ----------------------------------------------------------------- step 1 --
say "Step 1 — TFEL / MFront (${TFEL_TAG})"
TFEL_SRC="${WORK}/tfel"
[ -d "${TFEL_SRC}" ] || git clone --depth 1 --branch "${TFEL_TAG}" \
    https://github.com/thelfer/tfel.git "${TFEL_SRC}"
TFEL_BUILD="${WORK}/tfel-build"
cmake -S "${TFEL_SRC}" -B "${TFEL_BUILD}" \
  ${POLICY} \
  -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_INSTALL_PREFIX="${PREFIX}" \
  -DTFEL_APPEND_VERSION=OFF \
  -Denable-python-bindings=OFF \
  -Denable-aster=OFF -Denable-castem=OFF -Denable-cyrano=OFF \
  -Denable-zmat=OFF -Denable-fortran=OFF
cmake --build "${TFEL_BUILD}" --parallel "${TFEL_JOBS}"
cmake --install "${TFEL_BUILD}"
export PATH="${PREFIX}/bin:${PATH}"
# TFEL libraries carry no RPATH — LD_LIBRARY_PATH must point at the prefix.
export LD_LIBRARY_PATH="${PREFIX}/lib:${PREFIX}/lib64:${LD_LIBRARY_PATH:-}"
# Canonical location is share/tfel/env/env.sh; the glob also covers
# version-suffixed installs (share/tfel-<ver>/env/env.sh).
TFEL_ENVSH="$(ls "${PREFIX}"/share/tfel*/env/env.sh 2>/dev/null | head -1 || true)"
if [ -n "${TFEL_ENVSH}" ]; then
  # env.sh refers to unset variables (PYTHONPATH) — relax `set -u` while
  # sourcing it, then restore the strict mode this script relies on.
  set +u
  # shellcheck disable=SC1090
  . "${TFEL_ENVSH}"
  set -u
fi
MFRONT="$(command -v mfront || ls "${PREFIX}"/bin/mfront-* 2>/dev/null | head -1)"
[ -n "${MFRONT}" ] || fail "mfront not found after the TFEL install"
MTEST="$(command -v mtest || ls "${PREFIX}"/bin/mtest-* 2>/dev/null | head -1 || true)"
TFEL_VER="$("${MFRONT}" --version 2>&1 | grep -oE '[0-9]+\.[0-9]+\.[0-9]+' | head -1 || true)"
record "TFEL:      ${MFRONT} — version ${TFEL_VER:-unknown}"
# Note: TFEL is built with -DTFEL_APPEND_VERSION=OFF (the canonical layout:
# plain `mfront`/`tfel-config` names, headers in include/, cmake configs in
# share/tfel/cmake/).  MGIS and MFrontGallery locate TFEL through
# find_program + those unversioned paths; a version-suffixed install makes
# both fail (see docs/STAGE1_VERIFICATION.md §3, gotcha 5).

# ----------------------------------------------------------------- step 2 --
say "Step 2 — MGIS (${MGIS_TAG})"
MGIS_SRC="${WORK}/mgis"
[ -d "${MGIS_SRC}" ] || git clone --depth 1 --branch "${MGIS_TAG}" \
    https://github.com/thelfer/MFrontGenericInterfaceSupport.git "${MGIS_SRC}"
# MGIS defaults to parallel STL algorithms, which need Intel TBB with
# libstdc++ (documented in MGIS' INSTALL-cmake.md) — detect and degrade.
if ls /usr/include/tbb/parallel_for.h >/dev/null 2>&1 \
   || ldconfig -p 2>/dev/null | grep -q 'libtbb\.so'; then
  PSTM=ON
else
  PSTM=OFF
  warn "TBB not found — configuring MGIS with -Denable-parallel-stl-algorithms=OFF"
fi
MGIS_BUILD="${WORK}/mgis-build"
# TFELHOME in the environment makes MGIS skip `tfel-config --include-path`
# and its own TFEL_DIR derivation; unset it for configure so the tools on
# PATH are queried (the canonical layout then resolves everything).
env -u TFELHOME cmake -S "${MGIS_SRC}" -B "${MGIS_BUILD}" \
  ${POLICY} \
  -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_INSTALL_PREFIX="${PREFIX}" \
  -Denable-python-bindings=${PYBINDINGS} \
  -Denable-c-bindings=OFF \
  -Denable-parallel-stl-algorithms=${PSTM} \
  -DPython_EXECUTABLE="${PYTHON}"
cmake --build "${MGIS_BUILD}" --parallel "${JOBS}"
cmake --install "${MGIS_BUILD}"
export LD_LIBRARY_PATH="${PREFIX}/lib:${LD_LIBRARY_PATH:-}"
if [ "${PYBINDINGS}" = "ON" ]; then
  if PYTHONPATH="${PREFIX}/lib/python$("${PYTHON}" -c 'import sys;print("%d.%d"%sys.version_info[:2])')/site-packages:${PYTHONPATH:-}" \
       "${PYTHON}" -c 'import mgis' >/dev/null 2>&1; then
    record "MGIS:      python bindings OK (${PYTHON})"
  else
    warn "mgis could not be imported after install — check PYTHONPATH"
    record "MGIS:      python bindings NOT importable"
  fi
fi

# ----------------------------------------------------------------- step 3 --
if [ "${WITH_GALLERY}" = "1" ]; then
  say "Step 3 — MFrontGallery (generic interface)"
  GAL_SRC="${WORK}/MFrontGallery"
  [ -d "${GAL_SRC}" ] || git clone --depth 1 \
      https://github.com/thelfer/MFrontGallery.git "${GAL_SRC}"
  # Gap between MFrontGallery master and the TFEL 5.1 series: the
  # homogenization behaviours use TFEL/Material/HomogenizationSecondMoments.hxx
  # (a TFEL master addition). Skip that group when the header is absent so
  # the rest of the gallery builds; the gap is recorded in the report.
  if [ ! -e "${PREFIX}/include/TFEL/Material/HomogenizationSecondMoments.hxx" ]; then
    warn "TFEL ${TFEL_VER} lacks HomogenizationSecondMoments.hxx — skipping the Gallery homogenization group (needs TFEL master)"
    sed -i 's|^add_subdirectory(homogenization)$|# add_subdirectory(homogenization)  # skipped: needs TFEL master (see docs/STAGE1_VERIFICATION.md)|' \
        "${GAL_SRC}/generic-behaviours/CMakeLists.txt"
    record "Gallery:   homogenization group skipped (TFEL ${TFEL_VER} lacks its header)"
  fi
  GAL_BUILD="${WORK}/gallery-build"
  env -u TFELHOME cmake -S "${GAL_SRC}" -B "${GAL_BUILD}" \
    ${POLICY} \
    -DCMAKE_BUILD_TYPE=Release \
    -DCMAKE_INSTALL_PREFIX="${PREFIX}" \
    -DTFEL_APPEND_VERSION=OFF \
    -Denable-generic-behaviours=ON \
    -Denable-generic-material-properties=ON \
    -Denable-website=OFF
  if cmake --build "${GAL_BUILD}" --parallel "${JOBS}" \
     && cmake --install "${GAL_BUILD}"; then
    GAL_REV="$(cd "${GAL_SRC}" && git rev-parse --short HEAD)"
    GAL_LIBS="$(find "${PREFIX}/lib" -maxdepth 1 -name 'lib*.so' 2>/dev/null | wc -l)"
    record "Gallery:   built (rev ${GAL_REV}) — ${GAL_LIBS} shared libraries in ${PREFIX}/lib"
  else
    warn "MFrontGallery build failed (optional) — see the log above"
    record "Gallery:   FAILED (optional)"
  fi
fi

# ----------------------------------------------------------------- step 4 --
HB_DIR="${HERE}/materials/hoek_brown"
if [ "${WITH_HOEKBROWN}" = "1" ]; then
  say "Step 4 — Hoek–Brown behaviour (OpenGeoSys, BSD-3-Clause)"
  mkdir -p "${HB_DIR}"
  HB_URL="https://raw.githubusercontent.com/ufz/ogs/master/MaterialLib/SolidModels/MFront/HoekBrownC2.mfront"
  fetch "${HB_URL}" "${HB_DIR}/HoekBrownC2.mfront"
  cat > "${HB_DIR}/README.txt" <<EOF
source:    ${HB_URL}
license:   BSD-3-Clause (OpenGeoSys Community)
reference: https://www.opengeosys.org/docs/benchmarks/small-deformations/hoekbrownyieldcriterion/
EOF
  ( cd "${HB_DIR}" && "${MFRONT}" --obuild --interface=generic HoekBrownC2.mfront )
  # `mfront --obuild` names the library after MFront's default (@Library not
  # set by the OGS source), i.e. src/libBehaviour.so — give it a stable,
  # behaviour-named copy the panel and the MTest deck can rely on.
  HB_BUILT="$(find "${HB_DIR}" \( -name 'libBehaviour.so' -o -name 'libHoekBrownC2*.so' -o -name 'libHoekBrownC2*.dylib' \) 2>/dev/null | head -1 || true)"
  [ -n "${HB_BUILT}" ] || fail "the Hoek–Brown behaviour library was not produced"
  cp -f "${HB_BUILT}" "${HB_DIR}/libHoekBrownC2.so"
  HB_LIB="${HB_DIR}/libHoekBrownC2.so"
  record "HoekBrown: ${HB_LIB} (from $(basename "${HB_BUILT}"))"

  if [ -n "${MTEST}" ] && [ -x "${MTEST}" ]; then
    # Reproduction of the OGS benchmark test
    # Tests/Data/Mechanics/HoekBrown/HoekBrown_hydrostatic.mtest: all three
    # normal strains ramp to 5e-3 over 100 steps, OGS material set (MPa),
    # with the sub-stepping this model needs.
    cat > "${HB_DIR}/verify_hydrostatic.mtest" <<EOF
@MaximumNumberOfSubSteps 10;
@Behaviour<generic> '${HB_LIB}' 'HoekBrownC2';

@Real 'Ec' 10e3;
@Real 'nu' 0.2;
@Real 'sc' 30.;
@Real 'mb' 4.3;
@Real 'sb' 2e-2;
@Real 'em' 5e-3;
@Real 'tmax' 1.;

@MaterialProperty<constant> 'YoungModulus' 'Ec';
@MaterialProperty<constant> 'PoissonRatio' 'nu';
@MaterialProperty<constant> 'UniaxialCompressiveStrengthF' 'sc';
@MaterialProperty<constant> 'CurveFittingParameterF' 'mb';
@MaterialProperty<constant> 'ExponentF' 0.502;
@MaterialProperty<constant> 'EstimatedParameterF' 'sb';
@MaterialProperty<constant> 'InitialJ2' 1e-8;
@MaterialProperty<constant> 'J2TOL' 1e-6;
@MaterialProperty<constant> 'TransitionAngle' 28;

@MaterialProperty<constant> 'UniaxialCompressiveStrengthG' 'sc';
@MaterialProperty<constant> 'CurveFittingParameterG' 0.05;
@MaterialProperty<constant> 'ExponentG' 0.5;
@MaterialProperty<constant> 'EstimatedParameterG' 1.;

@ExternalStateVariable 'Temperature' 293.15;

@ImposedStrain 'EXX' {0 : 0, 'tmax' : 'em'};
@ImposedStrain 'EYY' {0 : 0, 'tmax' : 'em'};
@ImposedStrain 'EZZ' {0 : 0, 'tmax' : 'em'};

@NonLinearConstraint<Stress> 'SXY';
@NonLinearConstraint<Stress> 'SXZ';
@NonLinearConstraint<Stress> 'SYZ';

@Times{0., 'tmax' in 100};
EOF
    say "verifying HoekBrownC2 with MTest (OGS hydrostatic benchmark test)"
    if ( cd "${HB_DIR}" && "${MTEST}" verify_hydrostatic.mtest ) \
         | tee "${HB_DIR}/verify_hydrostatic.log" | tail -6; then
      record "MTest:     HoekBrownC2 hydrostatic verification PASSED"
    else
      record "MTest:     HoekBrownC2 verification FAILED"
    fi
  else
    warn "mtest not found — skipping the MTest verification run"
    record "MTest:     skipped (mtest not found)"
  fi
fi

# ----------------------------------------------------------------- step 5 --
if [ "${WITH_MARMOT}" = "1" ]; then
  say "Step 5 — Marmot (Eigen >= 5 + Fastor, source build)"
  EIGEN_SRC="${WORK}/eigen"
  FAST_SRC="${WORK}/Fastor"
  MARMOT_SRC="${WORK}/Marmot"
  [ -d "${EIGEN_SRC}" ] || git clone --depth 1 \
      https://github.com/eigen-mirror/eigen.git "${EIGEN_SRC}" \
      || warn "Eigen clone failed (gitlab.com is unreachable from here)"
  [ -d "${FAST_SRC}" ] || git clone --depth 1 --branch V0.6.4 \
      https://github.com/romeric/Fastor.git "${FAST_SRC}"
  [ -d "${MARMOT_SRC}" ] || git clone --depth 1 \
      https://github.com/MAteRialMOdelingToolbox/Marmot.git "${MARMOT_SRC}"
  if [ -f "${EIGEN_SRC}/CMakeLists.txt" ]; then
    # Eigen is header-only for our use; skip its test/benchmark/BLAS/LAPACK
    # targets (their install rules otherwise fail for libs never built)
    cmake -S "${EIGEN_SRC}" -B "${WORK}/eigen-build" ${POLICY} \
      -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX="${PREFIX}" \
      -DBUILD_TESTING=OFF -DEIGEN_BUILD_TESTING=OFF \
      -DEIGEN_BUILD_BLAS=OFF -DEIGEN_BUILD_LAPACK=OFF \
      -DEIGEN_BUILD_DOC=OFF \
      && cmake --install "${WORK}/eigen-build"
    cmake -S "${FAST_SRC}" -B "${WORK}/fastor-build" ${POLICY} \
      -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX="${PREFIX}" \
      && cmake --install "${WORK}/fastor-build"
    if cmake -S "${MARMOT_SRC}" -B "${WORK}/marmot-build" ${POLICY} \
        -DCMAKE_BUILD_TYPE=Release -DCMAKE_INSTALL_PREFIX="${PREFIX}" \
        -DCMAKE_PREFIX_PATH="${PREFIX}" \
        && cmake --build "${WORK}/marmot-build" --parallel "${MARMOT_JOBS}"; then
      cmake --install "${WORK}/marmot-build" || true
      record "Marmot:    built — $(cd "${MARMOT_SRC}" && git rev-parse --short HEAD)"
    else
      warn "Marmot source build failed. If the log shows"
      warn "  'c++: fatal error: Killed signal terminated program cc1plus'"
      warn "that is the compiler running out of memory — retry with fewer"
      warn "jobs (the script already defaults to --marmot-jobs ${MARMOT_JOBS}):"
      echo "    bash setup_materials_ubuntu.sh --with-marmot --skip-gallery --marmot-jobs 1"
      warn "or use the conda package:"
      echo "    conda create -n marmot -c https://repo.prefix.dev/matthiasneuner/edelweiss -c conda-forge marmot"
      record "Marmot:    FAILED (see the log; retry with --marmot-jobs 1 or use conda)"
    fi
  else
    warn "skipping Marmot (Eigen unavailable)"
    record "Marmot:    skipped (Eigen unavailable on this network)"
  fi
fi

# ----------------------------------------------------------------- summary --
{
  echo "----------------------------------------------------------------"
  echo "PATH exports for the panel:"
  echo "  export PATH=${PREFIX}/bin:\$PATH"
  echo "  export LD_LIBRARY_PATH=${PREFIX}/lib:\${LD_LIBRARY_PATH:-}"
  echo "  source ${PREFIX}/share/tfel/env/env.sh     # TFEL environment"
  echo "  (the panel detects all of this on its own — see Materials page)"
} >> "${REPORT}"

say "done — verification log:"
cat "${REPORT}"

#!/usr/bin/env bash
# =============================================================================
# dfn–GEOS Workbench — external constitutive material libraries (Task 2)
#
# Installs and compiles, from source:
#   1. TFEL / MFront        https://github.com/thelfer/tfel
#   2. MGIS                 https://github.com/thelfer/MFrontGenericInterfaceSupport
#   3. the OpenGeoSys Hoek–Brown behaviour (BSD-3-Clause), compiled
#      standalone and verified with MTest
#   4. (optional, --with-marmot) Marmot
#                           https://github.com/MAteRialMOdelingToolbox/Marmot
#
# MGIS is the interface GEOS will use to load MFront behaviours (Stage 2);
# this script is Stage 1 of report/constitutive_libraries_report.md.
#
# Usage:
#   bash setup_materials_ubuntu.sh [--prefix DIR] [--workdir DIR]
#        [--jobs N] [--with-marmot] [--apt] [--skip-hoekbrown]
#
# Defaults: prefix ~/.local, build tree <workbench>/external, all cores.
# Full documentation: docs/MATERIAL_LIBRARIES.md
# =============================================================================
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PREFIX="${HOME}/.local"
WORK="${HERE}/external"
JOBS="$(nproc 2>/dev/null || echo 4)"
TFEL_TAG="TFEL-5.1.0"          # pairs with MGIS 3.1 (MGIS README pairing table)
MGIS_TAG="MFrontGenericInterfaceSupport-3.1"
WITH_MARMOT=0
WITH_APT=0
WITH_HOEKBROWN=1

usage() { sed -n '2,20p' "${BASH_SOURCE[0]}"; exit 0; }
while [ $# -gt 0 ]; do
  case "$1" in
    --prefix)        PREFIX="$2"; shift 2 ;;
    --workdir)       WORK="$2"; shift 2 ;;
    --jobs)          JOBS="$2"; shift 2 ;;
    --with-marmot)   WITH_MARMOT=1; shift ;;
    --apt)           WITH_APT=1; shift ;;
    --skip-hoekbrown) WITH_HOEKBROWN=0; shift ;;
    -h|--help)       usage ;;
    *) echo "unknown option: $1 (see --help)"; exit 2 ;;
  esac
done

say()  { printf '\n\033[1;34m==> %s\033[0m\n' "$*"; }
warn() { printf '\033[1;33m[warn]\033[0m %s\n' "$*"; }
fail() { printf '\033[1;31m[fail]\033[0m %s\n' "$*"; exit 1; }

mkdir -p "${WORK}"
mkdir -p "${PREFIX}"

# ----------------------------------------------------------------- step 0 --
say "Step 0 — checking prerequisites"
need_cmd() { command -v "$1" >/dev/null 2>&1 || fail "$1 is required (apt install $2)"; }
need_cmd git git
need_cmd cmake cmake
need_cmd g++ g++
if [ "${WITH_APT}" = "1" ]; then
  say "installing apt prerequisites (sudo required)"
  sudo apt-get update -qq
  sudo apt-get install -y cmake g++ gfortran python3 python3-numpy \
      python3-pip pybind11-dev
fi
# numpy + pybind11 for the MGIS python bindings
if ! python3 -c 'import numpy' >/dev/null 2>&1; then
  warn "numpy missing for $(command -v python3) — trying pip --user"
  python3 -m pip install --user numpy
fi
if ! python3 -c 'import pybind11' >/dev/null 2>&1 \
   && ! pkg-config --exists pybind11 2>/dev/null \
   && ! ls /usr/include/pybind11/pybind11.h >/dev/null 2>&1; then
  warn "pybind11 missing — trying pip --user (needed for MGIS python bindings)"
  python3 -m pip install --user pybind11 || \
    warn "pybind11 unavailable — MGIS will be built WITHOUT python bindings"
fi

fetch() { # fetch <url> <dest>
  if command -v curl >/dev/null 2>&1; then curl -fsSL "$1" -o "$2"
  else wget -qO "$2" "$1"; fi
}

# ----------------------------------------------------------------- step 1 --
say "Step 1 — TFEL / MFront (${TFEL_TAG})"
TFEL_SRC="${WORK}/tfel"
if [ ! -d "${TFEL_SRC}" ]; then
  git clone --depth 1 --branch "${TFEL_TAG}" \
      https://github.com/thelfer/tfel.git "${TFEL_SRC}"
fi
TFEL_BUILD="${WORK}/tfel-build"
cmake -S "${TFEL_SRC}" -B "${TFEL_BUILD}" \
  -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_INSTALL_PREFIX="${PREFIX}" \
  -DTFEL_APPEND_VERSION=ON \
  -Denable-python-bindings=OFF \
  -Denable-aster=OFF -Denable-castem=OFF -Denable-cyrano=OFF \
  -Denable-zmat=OFF -Denable-fortran=OFF
cmake --build "${TFEL_BUILD}" --parallel "${JOBS}"
cmake --install "${TFEL_BUILD}"
# make the versioned binaries visible for the rest of this script
export PATH="${PREFIX}/bin:${PATH}"
if [ -f "${PREFIX}/share/tfel/env/env.sh" ]; then
  # shellcheck disable=SC1091
  . "${PREFIX}/share/tfel/env/env.sh"
fi
MFRONT="$(command -v mfront || ls "${PREFIX}"/bin/mfront-* | head -1)"
[ -n "${MFRONT}" ] || fail "mfront not found after the TFEL install"
say "mfront: $("$MFRONT" --version 2>&1 | head -1)"

# ----------------------------------------------------------------- step 2 --
say "Step 2 — MGIS (${MGIS_TAG})"
MGIS_SRC="${WORK}/mgis"
if [ ! -d "${MGIS_SRC}" ]; then
  git clone --depth 1 --branch "${MGIS_TAG}" \
      https://github.com/thelfer/MFrontGenericInterfaceSupport.git "${MGIS_SRC}"
fi
PYBINDINGS=OFF
if python3 -c 'import pybind11' >/dev/null 2>&1 \
   || ls /usr/include/pybind11/pybind11.h >/dev/null 2>&1; then
  PYBINDINGS=ON
else
  warn "building MGIS without python bindings (behaviour compilation still works)"
fi
MGIS_BUILD="${WORK}/mgis-build"
cmake -S "${MGIS_SRC}" -B "${MGIS_BUILD}" \
  -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_INSTALL_PREFIX="${PREFIX}" \
  -Denable-python-bindings=${PYBINDINGS} \
  -Denable-c-bindings=OFF \
  -DPython_EXECUTABLE="$(command -v python3)"
cmake --build "${MGIS_BUILD}" --parallel "${JOBS}"
cmake --install "${MGIS_BUILD}"

say "verifying the toolchain"
export LD_LIBRARY_PATH="${PREFIX}/lib:${LD_LIBRARY_PATH:-}"
"$MFRONT" --version
if [ "${PYBINDINGS}" = "ON" ]; then
  python3 -c 'import mgis; print("mgis python bindings OK:", mgis.__file__)'
fi

# ----------------------------------------------------------------- step 3 --
HB_DIR="${HERE}/materials/hoek_brown"
if [ "${WITH_HOEKBROWN}" = "1" ]; then
  say "Step 3 — Hoek–Brown behaviour (OpenGeoSys, BSD-3-Clause)"
  mkdir -p "${HB_DIR}"
  HB_URL="https://raw.githubusercontent.com/ufz/ogs/master/MaterialLib/SolidModels/MFront/HoekBrownC2.mfront"
  fetch "${HB_URL}" "${HB_DIR}/HoekBrownC2.mfront"
  cat > "${HB_DIR}/README.txt" <<EOF
source:   ${HB_URL}
license:  BSD-3-Clause (OpenGeoSys Community)
reference: https://www.opengeosys.org/docs/benchmarks/small-deformations/hoekbrownyieldcriterion/
EOF
  ( cd "${HB_DIR}" && "$MFRONT" --obuild --interface=generic HoekBrownC2.mfront )
  HB_LIB="$(ls "${HB_DIR}"/libHoekBrownC2*.so "${HB_DIR}"/libHoekBrownC2*.dylib 2>/dev/null | head -1 || true)"
  [ -n "${HB_LIB}" ] || fail "HoekBrownC2 library was not produced"
  say "Hoek–Brown library: ${HB_LIB}"

  MTEST="$(command -v mtest || ls "${PREFIX}"/bin/mtest-* | head -1)"
  if [ -n "${MTEST}" ] && [ -x "${MTEST}" ]; then
    cat > "${HB_DIR}/verify_uniaxial.mtest" <<EOF
@Behaviour<generic> '${HB_LIB}' 'HoekBrownC2';

@MaterialProperty<constant> 'YoungModulus' 10000.;
@MaterialProperty<constant> 'PoissonRatio' 0.2;
@MaterialProperty<constant> 'UniaxialCompressiveStrengthF' 30.;
@MaterialProperty<constant> 'CurveFittingParameterF' 4.3;
@MaterialProperty<constant> 'ExponentF' 0.502;
@MaterialProperty<constant> 'EstimatedParameterF' 0.02;
@MaterialProperty<constant> 'InitialJ2' 1e-8;
@MaterialProperty<constant> 'J2TOL' 1e-6;
@MaterialProperty<constant> 'TransitionAngle' 28;
@MaterialProperty<constant> 'UniaxialCompressiveStrengthG' 30.;
@MaterialProperty<constant> 'CurveFittingParameterG' 0.05;
@MaterialProperty<constant> 'ExponentG' 0.5;
@MaterialProperty<constant> 'EstimatedParameterG' 1.;

@ExternalStateVariable 'Temperature' 293.15;

@Real 'tmax' 1.;
@Real 'em' 5e-3;
@ImposedStrain 'EXX' {0 : 0, 'tmax' : 'em'};
@ImposedStrain 'EYY' {0 : 0, 'tmax' : 0};
@ImposedStrain 'EZZ' {0 : 0, 'tmax' : 0};

@NonLinearConstraint<Stress> 'SXY';
@NonLinearConstraint<Stress> 'SXZ';
@NonLinearConstraint<Stress> 'SYZ';

@Times{0., 'tmax' in 100};
EOF
    say "verifying HoekBrownC2 with MTest (uniaxial loading, OGS material set)"
    ( cd "${HB_DIR}" && "$MTEST" verify_uniaxial.mtest ) \
      | tail -5
    say "Hoek–Brown compiled and verified ✔"
  else
    warn "mtest not found — skipping the MTest verification run"
  fi
fi

# ----------------------------------------------------------------- step 4 --
if [ "${WITH_MARMOT}" = "1" ]; then
  say "Step 4 — Marmot (source build; Eigen + Fastor required)"
  warn "the comfortable route is conda:"
  echo "    conda create -n marmot -c https://repo.prefix.dev/matthiasneuner/edelweiss -c conda-forge marmot"
  if ! python3 -c 'import sys; assert sys.version_info >= (3,8)' >/dev/null 2>&1; then
    warn "skipping the source build (python 3.8+ recommended for the conda tooling)"
  else
    MARMOT_SRC="${WORK}/Marmot"
    if [ ! -d "${MARMOT_SRC}" ]; then
      git clone --depth 1 https://github.com/MAteRialMOdelingToolbox/Marmot.git "${MARMOT_SRC}"
    fi
    # dependencies (Eigen >= 5, Fastor >= 0.6.4)
    if [ ! -d "${WORK}/eigen" ]; then
      git clone --depth 1 https://gitlab.com/libeigen/eigen.git "${WORK}/eigen"
    fi
    if [ ! -d "${WORK}/Fastor" ]; then
      git clone --depth 1 https://github.com/romeric/Fastor.git "${WORK}/Fastor"
    fi
    MARMOT_BUILD="${WORK}/marmot-build"
    cmake -S "${MARMOT_SRC}" -B "${MARMOT_BUILD}" \
      -DCMAKE_BUILD_TYPE=Release \
      -DCMAKE_INSTALL_PREFIX="${PREFIX}" \
      -DEigen3_DIR="${WORK}/eigen" \
      -DFastor_DIR="${WORK}/Fastor"
    cmake --build "${MARMOT_BUILD}" --parallel "${JOBS}" || \
      warn "Marmot source build failed — use the conda package (see above)"
    cmake --install "${MARMOT_BUILD}" || true
  fi
fi

# ----------------------------------------------------------------- summary --
cat <<EOF

=============================================================
 Material toolchain ready (or partial — see warnings above)

   mfront : ${MFRONT}
   prefix : ${PREFIX}

 Add to your ~/.bashrc (idempotent):
   export PATH="${PREFIX}/bin:\$PATH"
   export LD_LIBRARY_PATH="${PREFIX}/lib:\${LD_LIBRARY_PATH:-}"
   [ -f "${PREFIX}/share/tfel/env/env.sh" ] && \\
     . "${PREFIX}/share/tfel/env/env.sh"

 Then:  python3 run_panel.py --port 8765   # Materials page
        bash tests/test_materials.py       # panel-side tests
 (On Windows: run this script inside WSL2 — setup_materials_windows.ps1
  does exactly that; native MSVC notes in docs/MATERIAL_LIBRARIES.md.)
=============================================================
EOF

#!/usr/bin/env bash
# =============================================================================
# Build dfn-geos-mat:<tag> — GEOS with the MFront/MGIS external-model interface.
#
# This is Task-2 Stage 2/3 deployment artefact: a GEOS that can load MFront
# behaviours at runtime, with the toolchain (TFEL/MFront + MGIS) baked in.
#
#   bash docker/build_geos_mat_image.sh [IMAGE]     # default dfn-geos-mat:1.0
#
# Base image: geosx/ubuntu24.04-gcc13:364-1112 (GEOS' own toolchain image, with
# the third-party libraries pre-built at /opt/GEOS).  The build is performed
# with run → exec → commit rather than `docker build`, for the same reason as
# the materials image: restricted/nested Docker environments cannot unpack
# apt packages inside a build layer.  On a normal Docker either works.
#
# Sources: cloned inside the container by default; override with the
# environment variables below to use existing checkouts (read-only mounts):
#   TFEL_SRC=<tfel checkout>  MGIS_SRC=<mgis checkout>  GEOS_SRC=<GEOS checkout>
#
# Pinned versions (the pair verified in docs/STAGE1_VERIFICATION.md):
#   TFEL 5.1.0 · MGIS 3.1 · GEOS 2a2ebd174e (the geos-extension patch is
#   generated against that commit; see geos-extension/README.md).
# =============================================================================
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "${HERE}/.." && pwd)"
IMAGE="${1:-dfn-geos-mat:1.0}"
BASE="${BASE_IMAGE:-geosx/ubuntu24.04-gcc13:364-1112}"
NAME="dfn-geos-mat-build"

TFEL_TAG="${TFEL_TAG:-TFEL-5.1.0}"
MGIS_TAG="${MGIS_TAG:-MFrontGenericInterfaceSupport-3.1}"
GEOS_COMMIT="${GEOS_COMMIT:-2a2ebd174efc1048f5617b5087a5ad008dfce719}"
PATCH="${ROOT}/geos-extension/geos-mfront.patch"
# WITH_MARMOT=1 also builds the Marmot C++ material library (small-strain
# family; the AD materials need a different Eigen — see the README).
WITH_MARMOT="${WITH_MARMOT:-0}"
MARMOT_FLAGS=""
MARMOT_INSTALL=""
if [ "${WITH_MARMOT}" = "1" ]; then
  MARMOT_FLAGS="-DENABLE_MARMOT=ON -DMARMOT_PREFIX=/opt/marmot"
  MARMOT_INSTALL="
  git clone --depth 1 https://github.com/eigen-mirror/eigen.git /work/eigen
  git clone --depth 1 --branch V0.6.4 https://github.com/romeric/Fastor.git /work/Fastor
  git clone --depth 1 https://github.com/MAteRialMOdelingToolbox/Marmot.git /work/Marmot
  cmake -S /work/eigen -B /work/eigen-build -DCMAKE_BUILD_TYPE=Release \
        -DCMAKE_INSTALL_PREFIX=/opt/marmot -DBUILD_TESTING=OFF \
        -DEIGEN_BUILD_TESTING=OFF -DEIGEN_BUILD_BLAS=OFF -DEIGEN_BUILD_LAPACK=OFF \
        -DEIGEN_BUILD_DOC=OFF && cmake --install /work/eigen-build
  cmake -S /work/Fastor -B /work/fastor-build -DCMAKE_INSTALL_PREFIX=/opt/marmot \
        && cmake --install /work/fastor-build
  cmake -S /work/Marmot -B /work/marmot-build -DCMAKE_BUILD_TYPE=Release \
        -DCMAKE_INSTALL_PREFIX=/opt/marmot -DCMAKE_PREFIX_PATH=/opt/marmot \
        && cmake --build /work/marmot-build --parallel 4 \
        && cmake --install /work/marmot-build"
fi

say() { printf '\n\033[1;34m==> %s\033[0m\n' "$*"; }
command -v docker >/dev/null 2>&1 || { echo "docker is required"; exit 1; }
[ -f "${PATCH}" ] || { echo "missing ${PATCH}"; exit 1; }

# The patch lives on the host; existing checkouts (TFEL_SRC/MGIS_SRC/
# GEOS_SRC) are optional read-only mounts that skip the in-container clones.
MOUNTS=(-v "${ROOT}/geos-extension:/host-patch:ro")
if [ -n "${TFEL_SRC:-}" ]; then MOUNTS+=(-v "${TFEL_SRC}:/host-tfel:ro"); fi
if [ -n "${MGIS_SRC:-}" ]; then MOUNTS+=(-v "${MGIS_SRC}:/host-mgis:ro"); fi
if [ -n "${GEOS_SRC:-}" ]; then MOUNTS+=(-v "${GEOS_SRC}:/host-geos:ro"); fi

say "starting the build container (${BASE})"
docker rm -f "${NAME}" >/dev/null 2>&1 || true
docker run -d --name "${NAME}" "${MOUNTS[@]}" "${BASE}" sleep infinity >/dev/null
trap 'docker rm -f "${NAME}" >/dev/null 2>&1 || true' EXIT

# ---------------------------------------------------------------------------
say "TFEL/MFront ${TFEL_TAG} + MGIS ${MGIS_TAG} → /opt/materials"
docker exec "${NAME}" bash -lc "set -e
  mkdir -p /src /work
  if [ -d /host-tfel ]; then cp -a /host-tfel /src/tfel; else git clone --depth 1 --branch '${TFEL_TAG}' https://github.com/thelfer/tfel.git /src/tfel; fi
  if [ -d /host-mgis ]; then cp -a /host-mgis /src/mgis; else git clone --depth 1 --branch '${MGIS_TAG}' https://github.com/thelfer/MFrontGenericInterfaceSupport.git /src/mgis; fi
  cmake -S /src/tfel -B /work/tfel-build -DCMAKE_BUILD_TYPE=Release \
        -DCMAKE_INSTALL_PREFIX=/opt/materials -DTFEL_APPEND_VERSION=OFF \
        -Denable-python-bindings=OFF -Denable-aster=OFF -Denable-castem=OFF \
        -Denable-cyrano=OFF -Denable-zmat=OFF -Denable-fortran=OFF
  cmake --build /work/tfel-build --parallel 4
  cmake --install /work/tfel-build
  export PATH=/opt/materials/bin:\$PATH LD_LIBRARY_PATH=/opt/materials/lib
  cmake -S /src/mgis -B /work/mgis-build -DCMAKE_BUILD_TYPE=Release \
        -DCMAKE_INSTALL_PREFIX=/opt/materials \
        -Denable-python-bindings=OFF -Denable-c-bindings=OFF \
        -Denable-parallel-stl-algorithms=OFF -Denable-mgis-function=OFF
  cmake --build /work/mgis-build --parallel 4
  cmake --install /work/mgis-build"

# ---------------------------------------------------------------------------
say "GEOS ${GEOS_COMMIT} + geos-extension/geos-mfront.patch"
docker exec "${NAME}" bash -lc "set -e
  mkdir -p /work
  if [ -d /host-geos ]; then cp -a /host-geos /work/GEOS; else
    git clone https://github.com/GEOS-DEV/GEOS.git /work/GEOS
    cd /work/GEOS && git checkout ${GEOS_COMMIT} && git submodule update --init --recursive
  fi
  cd /work/GEOS && tr -d '\r' < /host-patch/geos-mfront.patch > /work/geos-mfront.patch
  cd /work/GEOS && git apply --whitespace=nowarn /work/geos-mfront.patch"

if [ -n "${MARMOT_INSTALL}" ]; then
  say "building Marmot (Eigen + Fastor + Marmot → /opt/marmot)"
  docker exec "${NAME}" bash -lc "set -e
    export PATH=/opt/materials/bin:\$PATH LD_LIBRARY_PATH=/opt/materials/lib
    mkdir -p /opt/marmot
    cd /work
    ${MARMOT_INSTALL}"
fi

if [ "${WITH_MARMOT}" = "1" ]; then _MAT_LABEL=", Marmot"; else _MAT_LABEL=""; fi
say "configuring and building geosx (ENABLE_MFRONT${_MAT_LABEL}) — the long step"
docker exec "${NAME}" bash -lc "set -e
  export PATH=/opt/materials/bin:\$PATH LD_LIBRARY_PATH=/opt/materials/lib
  cd /work/GEOS
  python3 scripts/config-build.py -hc /spack-generated.cmake -bt Release \
      -bp /work/geos-build -ip /opt/geos \
      -DENABLE_MFRONT=ON -DMFRONT_PREFIX=/opt/materials ${MARMOT_FLAGS} \
      -DENABLE_TESTS=OFF -DENABLE_EXAMPLES=OFF -DENABLE_BENCHMARKS=OFF \
      -DDISABLE_UNIT_TESTS=ON -DENABLE_TRILINOS=OFF -DGEOS_LA_INTERFACE=Hypre
  cmake --build /work/geos-build --target geosx --parallel 4
  cmake --install /work/geos-build"

# ---------------------------------------------------------------------------
say "compiling the OpenGeoSys Hoek-Brown behaviour into /opt/materials/hoek_brown"
docker exec "${NAME}" bash -lc "set -e
  export PATH=/opt/materials/bin:\$PATH LD_LIBRARY_PATH=/opt/materials/lib
  mkdir -p /opt/materials/hoek_brown && cd /opt/materials/hoek_brown
  curl -fsSL -o HoekBrownC2.mfront https://raw.githubusercontent.com/ufz/ogs/master/MaterialLib/SolidModels/MFront/HoekBrownC2.mfront
  mfront --obuild --interface=generic HoekBrownC2.mfront
  cp src/libBehaviour.so libHoekBrownC2.so
  rm -rf src"

# ---------------------------------------------------------------------------
say "smoke-testing the image before committing"
docker exec "${NAME}" bash -lc "set -e
  export PATH=/opt/materials/bin:/opt/geos/bin:\$PATH LD_LIBRARY_PATH=/opt/materials/lib:/opt/geos/lib
  mfront --version
  geosx --help >/dev/null
  test -f /opt/materials/hoek_brown/libHoekBrownC2.so
  echo 'dfn-geos-mat image OK'"

say "committing ${IMAGE}"
docker commit \
  -c 'WORKDIR /work' \
  -c 'ENV PATH=/opt/materials/bin:/opt/geos/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin' \
  -c 'ENV LD_LIBRARY_PATH=/opt/materials/lib:/opt/geos/lib' \
  "${NAME}" "${IMAGE}" >/dev/null
docker rm -f "${NAME}" >/dev/null 2>&1 || true
trap - EXIT

say "done — run the Stage-2 acceptance tests with:"
echo "    docker run --rm -v \"\$PWD/geos-tests/stage2:/tests\" ${IMAGE} \\"
echo "        bash /tests/run_stage2.sh"
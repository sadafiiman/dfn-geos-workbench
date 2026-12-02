#!/usr/bin/env bash
# =============================================================================
# Build the material-toolchain image *without* `docker build`.
#
#   bash docker/build_materials_image.sh [IMAGE]        # default dfn-materials:1.0
#   WITH_MARMOT=1 bash docker/build_materials_image.sh  # + Marmot (~2 jobs)
#
# Why not `docker build`?
#   docker/materials.Dockerfile is the canonical recipe (used in CI and on
#   normal Docker installs).  In restricted/sandboxed Docker environments
#   `apt` cannot unpack its packages inside a build layer
#   ("unable to install new version of './etc/python3.12': Invalid
#   cross-device link" / "dpkg-deb: paste subprocess was killed"), so this
#   script uses the same container lifecycle the project already uses for the
#   GEOS image (setup_windows.ps1 -WithGeos): run a base container, exec the
#   install inside it, smoke-test it, then commit it as the image.
#
# The resulting image is identical in content to the Dockerfile build:
#   /opt/materials/{bin,lib,include,share}   TFEL/MFront + MGIS + MFrontGallery
#   /opt/materials/hoek_brown/               OGS Hoek–Brown + verify deck
#   /work                                    the panel mounts materials/ here
# =============================================================================
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT="$(cd "${HERE}/.." && pwd)"
IMAGE="${1:-dfn-materials:1.0}"
BASE="${BASE_IMAGE:-ubuntu:24.04}"
NAME="dfn-materials-build"
WITH_MARMOT="${WITH_MARMOT:-0}"

say() { printf '\n\033[1;34m==> %s\033[0m\n' "$*"; }
command -v docker >/dev/null 2>&1 || { echo "docker is required"; exit 1; }

say "starting a build container (${BASE})"
docker rm -f "${NAME}" >/dev/null 2>&1 || true
docker run -d --name "${NAME}" "${BASE}" sleep infinity >/dev/null

say "installing the build prerequisites"
docker cp "${ROOT}/setup_materials_ubuntu.sh" "${NAME}:/opt/setup_materials_ubuntu.sh"
docker exec "${NAME}" bash -lc \
  'apt-get update -qq && apt-get install -y --no-install-recommends \
     ca-certificates curl git cmake make g++ gfortran \
     python3 python3-numpy python3-pybind11 pybind11-dev libtbb-dev \
   && rm -rf /var/lib/apt/lists/*'

say "building TFEL/MFront + MGIS + MFrontGallery + Hoek–Brown (this is the long step)"
FLAGS=""
[ "${WITH_MARMOT}" = "1" ] && FLAGS="--with-marmot --marmot-jobs 2"
# shellcheck disable=SC2086
docker exec "${NAME}" bash -lc \
  "mkdir -p /work && bash /opt/setup_materials_ubuntu.sh \
     --prefix /opt/materials --workdir /opt/materials-src ${FLAGS} \
   && rm -rf /opt/materials-src /opt/materials/sources"

say "writing the shell environment (PATH / LD_LIBRARY_PATH / PYTHONPATH)"
docker exec "${NAME}" bash -lc 'set -e
  PYSP="$(ls -d /opt/materials/lib/python*/site-packages | head -1)"
  install -d /etc/profile.d
  { echo "export PATH=/opt/materials/bin:\$PATH"
    echo "export LD_LIBRARY_PATH=/opt/materials/lib\${LD_LIBRARY_PATH:+:\$LD_LIBRARY_PATH}"
    echo "export PYTHONPATH=${PYSP}\${PYTHONPATH:+:\$PYTHONPATH}"
    echo "export TFELHOME=/opt/materials"
  } > /etc/profile.d/materials.sh
  chmod 0644 /etc/profile.d/materials.sh'

say "smoke-testing the toolchain before committing"
docker exec "${NAME}" bash -lc \
  "mfront --version \
   && mtest --version >/dev/null \
   && python3 -c 'import mgis' \
   && test -f /opt/materials/hoek_brown/libHoekBrownC2.so \
   && echo 'dfn-materials image OK'"

say "committing ${IMAGE}"
docker commit \
  -c 'WORKDIR /work' \
  -c 'ENV PATH=/opt/materials/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin' \
  -c 'ENV LD_LIBRARY_PATH=/opt/materials/lib' \
  "${NAME}" "${IMAGE}" >/dev/null
docker rm -f "${NAME}" >/dev/null

say "done — verify with:"
echo "    docker run --rm ${IMAGE} mfront --version"
echo "    docker run --rm -v \"\$PWD/materials:/work\" -w /work ${IMAGE} \\"
echo "        bash -lc \"mtest hoek_brown/verify_hydrostatic.mtest\""

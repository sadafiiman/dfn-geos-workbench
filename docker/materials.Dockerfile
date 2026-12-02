# ---------------------------------------------------------------------------
# dfn-materials — the external constitutive material toolchain as a container
#
#   TFEL/MFront 5.1.0 · MGIS 3.1 (python bindings) · MFrontGallery ·
#   OpenGeoSys Hoek–Brown behaviour (BSD-3-Clause)
#   plus Marmot with:  --build-arg WITH_MARMOT=1
#
# This is the Windows route, matching how dfnWorks (ees16/dfnworks) and GEOS
# (dfn-geos:1.1) already run on Windows via Docker Desktop — no WSL distro
# and no C++ toolchain on the host.
#
# Build (from the workbench root):
#   docker build -f docker/materials.Dockerfile -t dfn-materials:1.0 .
#   docker build -f docker/materials.Dockerfile -t dfn-materials:1.0 \
#       --build-arg WITH_MARMOT=1 .          # + Marmot (slower: ~2 jobs)
#
# Use:
#   docker run --rm dfn-materials:1.0 mfront --version
#   docker run --rm -v "$PWD/materials:/work" -w /work dfn-materials:1.0 \
#       bash -lc "mfront --obuild --interface=generic sources/My.mfront"
#   docker run --rm -it dfn-materials:1.0 bash -l        # interactive shell
#
# The panel detects the image automatically (Settings → Material libraries,
# backend `auto`|`docker`) and runs compile / verify / introspect through it.
# ---------------------------------------------------------------------------
FROM ubuntu:24.04

ARG DEBIAN_FRONTEND=noninteractive
ARG WITH_MARMOT=0

# Build prerequisites: the same set setup_materials_ubuntu.sh --apt installs,
# plus libtbb-dev so MGIS' parallel STL algorithms stay enabled.
RUN apt-get update && apt-get install -y --no-install-recommends \
        ca-certificates curl git cmake make g++ gfortran \
        python3 python3-numpy python3-pybind11 pybind11-dev libtbb-dev \
    && rm -rf /var/lib/apt/lists/*

# One script builds the whole stack (TFEL → MGIS → MFrontGallery →
# Hoek–Brown fetch + MTest verification).  Copied to /opt so the script's
# HERE is /opt and everything lands under /opt/materials:
#   /opt/materials/{bin,lib,include,share}   — the TFEL/MGIS/gallery prefix
#   /opt/materials/hoek_brown/               — the OGS model + verify deck
COPY setup_materials_ubuntu.sh /opt/setup_materials_ubuntu.sh
RUN set -eux; \
    mkdir -p /work; \
    if [ "${WITH_MARMOT}" = "1" ]; then \
        bash /opt/setup_materials_ubuntu.sh \
            --prefix /opt/materials --workdir /opt/materials-src \
            --with-marmot --marmot-jobs 2; \
    else \
        bash /opt/setup_materials_ubuntu.sh \
            --prefix /opt/materials --workdir /opt/materials-src; \
    fi; \
    rm -rf /opt/materials-src /opt/materials/sources

# Environment for login shells (PATH/LD_LIBRARY_PATH/PYTHONPATH), computed
# with the image's python version so `bash -lc "python3 -c 'import mgis'"`
# just works.
RUN set -eux; \
    PYSP="$(ls -d /opt/materials/lib/python*/site-packages | head -1)"; \
    install -d /etc/profile.d; \
    { echo 'export PATH=/opt/materials/bin:$PATH'; \
      echo 'export LD_LIBRARY_PATH=/opt/materials/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}'; \
      echo "export PYTHONPATH=${PYSP}\${PYTHONPATH:+:\$PYTHONPATH}"; \
      echo 'export TFELHOME=/opt/materials'; \
    } > /etc/profile.d/materials.sh; \
    chmod 0644 /etc/profile.d/materials.sh

# LD_LIBRARY_PATH/PATH also outside a login shell, so
# `docker run --rm dfn-materials:1.0 mfront --version` works directly
# (that is how the panel probes the image).
ENV PATH=/opt/materials/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
ENV LD_LIBRARY_PATH=/opt/materials/lib

WORKDIR /work

# Build-time smoke test — the image is only produced if the toolchain works.
RUN bash -lc "mfront --version \
      && mtest --version >/dev/null \
      && python3 -c 'import mgis' \
      && test -f /opt/materials/hoek_brown/libHoekBrownC2.so \
      && echo 'dfn-materials image OK'"

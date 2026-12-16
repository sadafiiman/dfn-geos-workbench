#!/usr/bin/env bash
# =============================================================================
# dfn–GEOS Workbench — one-command reproducible local setup
#
#   bash scripts/setup.sh            # check + configure (writes config.json)
#   bash scripts/setup.sh --check    # check only, change nothing
#   bash scripts/setup.sh --config   # (re)write config.json, then check
#
# What it does
#   1. Detects the host architecture and the local toolchain (native TFEL/MFront,
#      Marmot, docker images dfn-geos-mat / dfn-materials / dfn-geos).
#   2. Locates the GEOS sample corpus (``GEOS/inputFiles``) next to the repo.
#   3. Writes ``config.json`` so the panel runs every stage with the proven
#      backend on THIS machine (docker GEOS + docker materials on arm64; native
#      is fine on x86-64 with a matching build).
#   4. Prints a PASS/FAIL checklist and exits non-zero if a required piece is
#      missing.
#
# Everything runs locally — there is no CI and nothing is downloaded unless a
# docker image is explicitly missing (see docs/BUILD.md).
# =============================================================================
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"     # repo root
ARCH="$(uname -m)"
MODE="all"

for arg in "$@"; do
  case "${arg}" in
    --check)  MODE="check" ;;
    --config) MODE="config" ;;
    -h|--help) sed -n '2,26p' "${BASH_SOURCE[0]}"; exit 0 ;;
    *) echo "unknown option: ${arg}"; exit 2 ;;
  esac
done

FAILED=0
pass() { printf '  \033[1;32mPASS\033[0m  %s\n' "$*"; }
fail() { printf '  \033[1;31mFAIL\033[0m  %s\n' "$*"; FAILED=1; }
warn() { printf '  \033[1;33mWARN\033[0m  %s\n' "$*"; }
skip() { printf '  \033[1;33mSKIP\033[0m  %s\n' "$*"; }
head2() { printf '\n\033[1;34m%s\033[0m\n' "$*"; }

# ----------------------------------------------------------------- 0. layout --
head2 "0. Layout"
echo "  repo:       ${HERE}"
echo "  arch:       ${ARCH}"
WORKSPACE="$(cd "${HERE}/.." && pwd)"
INPUTS="${WORKSPACE}/GEOS/inputFiles"
if [ -d "${INPUTS}" ]; then
  N_DECK=$(find "${INPUTS}" -name '*.xml' 2>/dev/null | wc -l | tr -d ' ')
  pass "GEOS sample corpus: ${INPUTS} (${N_DECK} XML files)"
else
  fail "GEOS sample corpus not found at ${INPUTS}"
  echo "        expected workspace layout: ../GEOS/inputFiles next to this repo"
fi
if [ -d "${WORKSPACE}/geos-build/bin" ]; then
  pass "geos-build/ present (${ARCH} binary may not run natively — see below)"
else
  warn "no ../geos-build — GEOS must come from a docker image"
fi

# -------------------------------------------------------------- 1. docker ----
head2 "1. Docker (the portable GEOS + materials runtime)"
if command -v docker >/dev/null 2>&1; then
  if docker info >/dev/null 2>&1; then
    pass "docker works ($(docker info --format '{{.OperatingSystem}}' 2>/dev/null))"
  else
    fail "docker present but not usable (daemon down?)"
  fi
else
  fail "docker not found — install Docker Desktop / OrbStack, or build GEOS+TFEL natively"
fi

img_present() { docker image ls --format '{{.Repository}}:{{.Tag}}' 2>/dev/null | grep -qx "$1"; }
GEOS_MAT_IMAGE=""
for want in dfn-geos-mat:1.0 dfn-geos-mat:1.1 dfn-geos-mat:latest; do
  if img_present "${want}"; then GEOS_MAT_IMAGE="${want}"; break; fi
done
[ -z "${GEOS_MAT_IMAGE}" ] && GEOS_MAT_IMAGE="$(docker image ls --format '{{.Repository}}:{{.Tag}}' 2>/dev/null | grep '^dfn-geos-mat:' | head -1)"
if [ -n "${GEOS_MAT_IMAGE}" ]; then
  pass "GEOS + Marmot/MFront image: ${GEOS_MAT_IMAGE}"
else
  warn "no dfn-geos-mat image — run: bash docker/build_geos_mat_image.sh WITH_MARMOT=1"
fi

GEOS_IMAGE=""
for want in dfn-geos:1.1 dfn-geos:latest; do
  if img_present "${want}"; then GEOS_IMAGE="${want}"; break; fi
done
[ -n "${GEOS_IMAGE}" ] && pass "plain GEOS image: ${GEOS_IMAGE}" || skip "no plain dfn-geos image (fine if dfn-geos-mat is present)"

MAT_IMAGE=""
for want in dfn-materials:1.0 dfn-materials:latest; do
  if img_present "${want}"; then MAT_IMAGE="${want}"; break; fi
done
[ -n "${MAT_IMAGE}" ] && pass "materials image: ${MAT_IMAGE}" || warn "no dfn-materials image — MFront behaviours cannot be compiled"

# --------------------------------------------------------------- 2. native ---
head2 "2. Native TFEL / MFront / Marmot (optional; used for host-side tests)"
TFEL_PREFIX="${TFELHOME:-${HOME}/.local}"
export PATH="${TFEL_PREFIX}/bin:${PATH}"
export LD_LIBRARY_PATH="${TFEL_PREFIX}/lib:${TFEL_PREFIX}/lib64:${LD_LIBRARY_PATH:-}"
MFRONT="$(command -v mfront || ls "${TFEL_PREFIX}"/bin/mfront-* 2>/dev/null | head -1)"
if [ -n "${MFRONT}" ]; then
  V="$("${MFRONT}" --version 2>&1 | grep -oE '[0-9]+\.[0-9]+\.[0-9]+' | head -1)"
  if [ -n "${V}" ]; then pass "mfront ${V} at ${MFRONT}"; else warn "mfront found but '--version' failed (LD_LIBRARY_PATH?)"; fi
else
  skip "no native mfront (docker materials image is enough)"
fi
MARMOT_LIB="$(find "${TFEL_PREFIX}/lib" -maxdepth 1 -name 'libMarmot*.so*' 2>/dev/null | head -1)"
if [ -n "${MARMOT_LIB}" ]; then pass "Marmot: ${MARMOT_LIB}"; else skip "no native Marmot (the image carries it)"; fi
PY="$(command -v python3 || true)"
PY_SITE="$(ls -d "${TFEL_PREFIX}"/lib/python*/site-packages 2>/dev/null | head -1 || true)"
if [ -n "${PY}" ] && PYTHONPATH="${PY_SITE:-}" LD_LIBRARY_PATH="${LD_LIBRARY_PATH}" "${PY}" -c 'import mgis' >/dev/null 2>&1; then
  pass "mgis importable (${PY_SITE:-system})"
else
  skip "mgis python bindings not importable natively (introspection runs in the material image)"
fi

# --------------------------------------------------------------- 3. config ---
head2 "3. Panel configuration"
if [ "${MODE}" != "check" ]; then
  CFG="${HERE}/config.json"
  python3 - "$CFG" "$GEOS_IMAGE" "$GEOS_MAT_IMAGE" "$MAT_IMAGE" <<'PY'
import json, os, sys
path, geos, geos_mat, mat = sys.argv[1:5]
try:
    data = json.load(open(path))
except Exception:
    data = {}
data.setdefault("geos_backend", "auto")
data["geos_docker_image"] = geos
data["geos_mat_docker_image"] = geos_mat
data["materials_backend"] = "docker" if mat else "auto"
data["materials_docker_image"] = mat
data.setdefault("dfnworks_backend", "auto")
data.setdefault("dfnworks_docker_image", "ees16/dfnworks:latest")
data.setdefault("use_compat_pythonpath", True)
data.setdefault("panel_port", 8765)
json.dump(data, open(path, "w"), indent=2, sort_keys=True)
print(f"  wrote {path}")
print(f"    geos_docker_image     = {geos or '(auto)'}")
print(f"    geos_mat_docker_image = {geos_mat or '(auto)'}")
print(f"    materials_docker_image= {mat or '(auto)'}")
PY
  pass "config.json written for this machine"
else
  skip "config.json not changed (--check)"
fi

# --------------------------------------------------------------- 4. images ---
head2 "4. GEOS-in-docker smoke test"
if [ -n "${GEOS_MAT_IMAGE}" ]; then
  if docker run --rm "${GEOS_MAT_IMAGE}" bash -lc 'test -x /opt/geos/bin/geosx' >/dev/null 2>&1; then
    pass "geosx present inside ${GEOS_MAT_IMAGE}"
    if [ "${ARCH}" = "aarch64" ] || [ "${ARCH}" = "arm64" ]; then
      warn "host is ${ARCH}; the amd64 image runs under emulation (OrbStack/Rosetta) — expect ~2-4x slowdown"
    fi
  else
    fail "geosx not found inside ${GEOS_MAT_IMAGE}"
  fi
else
  skip "no GEOS image to test"
fi

# --------------------------------------------------------------- 5. tests ----
head2 "5. Panel unit tests"
if [ -n "${PY}" ]; then
  if "${PY}" "${HERE}/tests/run_all.py" >/tmp/dfn_tests.log 2>&1; then
    pass "python tests/run_all.py — all modules passed"
  else
    warn "python tests/run_all.py reported failures (see /tmp/dfn_tests.log)"
  fi
else
  fail "no python3 found"
fi

echo
if [ "${FAILED}" = "0" ]; then
  printf '\033[1;32mEnvironment OK.\033[0m  Next: python3 run_panel.py  (or bash scripts/setup.sh --check)\n'
else
  printf '\033[1;31mEnvironment has FAILURES — fix the items above (see docs/BUILD.md).\033[0m\n'
fi
exit "${FAILED}"

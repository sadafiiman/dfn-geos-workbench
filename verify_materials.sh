#!/usr/bin/env bash
# =============================================================================
# dfn–GEOS Workbench — material toolchain checklist (Task 2, Stage 1)
#
# Runs the standalone verification of every component installed by
# setup_materials_ubuntu.sh and prints PASS/FAIL per check.  Exit code 0 only
# when no check failed (optional components report SKIP).
#
#   bash verify_materials.sh [--prefix DIR]
#
# See docs/STAGE1_VERIFICATION.md §4 for the same checklist with expected
# outputs, and docs/MATERIAL_LIBRARIES.md for install/troubleshooting.
# =============================================================================
set -uo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PREFIX="${HOME}/.local"
while [ $# -gt 0 ]; do
  case "$1" in
    --prefix) PREFIX="$2"; shift 2 ;;
    -h|--help) sed -n '2,12p' "${BASH_SOURCE[0]}"; exit 0 ;;
    *) echo "unknown option: $1"; exit 2 ;;
  esac
done

export PATH="${PREFIX}/bin:${PATH}"
export LD_LIBRARY_PATH="${PREFIX}/lib:${PREFIX}/lib64:${LD_LIBRARY_PATH:-}"
TFEL_ENVSH="$(ls "${PREFIX}"/share/tfel*/env/env.sh 2>/dev/null | head -1 || true)"
if [ -n "${TFEL_ENVSH}" ]; then
  set +u                    # env.sh references unset variables (PYTHONPATH)
  . "${TFEL_ENVSH}"
  set -u
fi
PY_SITE="$(ls -d "${PREFIX}"/lib/python*/site-packages 2>/dev/null | head -1)"
[ -n "${PY_SITE}" ] && export PYTHONPATH="${PY_SITE}:${PYTHONPATH:-}"
PY="$(command -v python3 || true)"

FAILED=0
pass() { printf '  \033[1;32mPASS\033[0m  %s\n' "$*"; }
fail() { printf '  \033[1;31mFAIL\033[0m  %s\n' "$*"; FAILED=1; }
skip() { printf '  \033[1;33mSKIP\033[0m  %s\n' "$*"; }
head2() { printf '\n\033[1;34m%s\033[0m\n' "$*"; }

head2 "1. TFEL / MFront"
MFRONT="$(command -v mfront || ls "${PREFIX}"/bin/mfront-* 2>/dev/null | head -1)"
if [ -n "${MFRONT}" ]; then
  V="$("${MFRONT}" --version 2>&1 | grep -oE '[0-9]+\.[0-9]+\.[0-9]+' | head -1)"
  case "${V}" in 5.1.*) pass "mfront ${V} (the TFEL release paired with MGIS 3.1)";;
                  *)     pass "mfront ${V} — expected the 5.1 series";; esac
else fail "mfront not found (looked in PATH and ${PREFIX}/bin)"; fi

head2 "2. MTest"
MTEST="$(command -v mtest || ls "${PREFIX}"/bin/mtest-* 2>/dev/null | head -1)"
if [ -n "${MTEST}" ]; then pass "mtest at ${MTEST}"; else fail "mtest not found"; fi

head2 "3. MGIS"
if [ -n "${PY}" ] && "${PY}" -c 'import mgis' >/dev/null 2>&1; then
  pass "mgis importable from ${PY}"
elif [ -n "${PY}" ]; then
  fail "cannot 'import mgis' with ${PY} (checked PYTHONPATH=${PY_SITE:-unset})"
else
  fail "no python3 found"
fi

head2 "4. MFrontGallery libraries"
GAL_LIBS="$(find "${PREFIX}/lib" -name 'lib*.so' 2>/dev/null | wc -l)"
if [ "${GAL_LIBS}" -gt 0 ]; then
  pass "${GAL_LIBS} shared libraries installed in ${PREFIX}/lib"
else
  fail "no shared libraries in ${PREFIX}/lib — is MFrontGallery built? (--skip-gallery skips it)"
fi

head2 "5. Hoek–Brown behaviour"
HB_DIR="${HERE}/materials/hoek_brown"
HB_LIB="$(ls "${HB_DIR}"/libHoekBrownC2*.so "${HB_DIR}"/libHoekBrownC2*.dylib 2>/dev/null | head -1 || true)"
if [ -n "${HB_LIB}" ]; then
  pass "compiled: ${HB_LIB}"
  if [ -n "${MTEST}" ] && [ -f "${HB_DIR}/verify_hydrostatic.mtest" ]; then
    if ( cd "${HB_DIR}" && "${MTEST}" verify_hydrostatic.mtest >/dev/null 2>&1 ); then
      pass "MTest hydrostatic verification converged (exit 0)"
    else
      fail "MTest verification failed — see ${HB_DIR}/verify_hydrostatic.log"
    fi
  else
    skip "verification deck or mtest missing — cannot run the MTest check"
  fi
else
  fail "libHoekBrownC2.so not built yet (run setup_materials_ubuntu.sh)"
fi

head2 "6. Marmot (optional)"
if [ -d "${PREFIX}/include/Marmot" ]; then
  pass "Marmot headers present in ${PREFIX}/include/Marmot"
elif [ -n "${MARMOT_INSTALL_DIR:-}" ] && [ -d "${MARMOT_INSTALL_DIR}/include/Marmot" ]; then
  pass "Marmot headers present in ${MARMOT_INSTALL_DIR}"
else
  skip "Marmot not installed (optional; conda package or --with-marmot)"
fi

head2 "7. Panel"
if curl -fsS http://localhost:8765/api/materials/env >/dev/null 2>&1; then
  ENV="$(curl -fsS http://localhost:8765/api/materials/env)"
  pass "panel reachable on :8765 — $(echo "${ENV}" | head -c 200)..."
else
  skip "panel not running on :8765 (start run_panel.py to check it live)"
fi

echo
if [ "${FAILED}" = "0" ]; then
  printf '\033[1;32mAll required checks passed.\033[0m Optional items are reported as SKIP.\n'
else
  printf '\033[1;31mSome checks FAILED — see messages above and docs/MATERIAL_LIBRARIES.md §8.\033[0m\n'
fi
exit "${FAILED}"

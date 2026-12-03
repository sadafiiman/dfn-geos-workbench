#!/usr/bin/env bash
# =============================================================================
# Stage-2 acceptance tests T1 and T2 — MFront/MGIS adapter inside GEOS
#
# Run this *where geosx and mfront are available*:
#   * inside the dfn-geos-mat image (see docker/build_geos_mat_image.sh):
#         docker run --rm -v "$PWD/geos-tests/stage2:/tests" \
#             dfn-geos-mat:1.0 bash /tests/run_stage2.sh
#   * or in CI (.github/workflows/geos-mfront.yml)
#   * or on a machine with a GEOS build that has ENABLE_MFRONT=ON and MFront
#     on the PATH:  bash run_stage2.sh
#
# T1: the adapter reproduces the built-in ElasticIsotropic model exactly.
# T2: the OpenGeoSys Hoek-Brown behaviour matches its MTest result.
# =============================================================================
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORK="${WORK:-$(mktemp -d /tmp/geos-stage2.XXXXXX)}"
GEOSX="${GEOSX:-geosx}"
MFRONT="${MFRONT:-mfront}"
HB_SOURCE="${HB_SOURCE:-/opt/materials/hoek_brown/HoekBrownC2.mfront}"

say() { printf '\n\033[1;34m==> %s\033[0m\n' "$*"; }
fail() { printf '\033[1;31m[fail]\033[0m %s\n' "$*"; exit 1; }

say "work directory: $WORK"
mkdir -p "$WORK"
cp -r "${HERE}/decks" "${HERE}/behaviours" "${HERE}/compare_results.py" \
      "${HERE}/t2b_paths.py" "$WORK"/
[ -f "${HB_SOURCE}" ] || fail "Hoek-Brown source not found (HB_SOURCE=${HB_SOURCE})"
cp "${HB_SOURCE}" "$WORK/behaviours/HoekBrownC2.mfront"
cd "$WORK"

# ---------------------------------------------------------------------------
# 1. compile the two behaviours for the MFront generic interface
# ---------------------------------------------------------------------------
say "T1: compiling the LinearElastic behaviour (MFront generic interface)"
rm -rf src; "$MFRONT" --obuild --interface=generic behaviours/LinearElastic.mfront \
    > mfront-linear.log 2>&1 || { cat mfront-linear.log; fail "mfront failed"; }
cp src/libBehaviour.so libLinearElastic.so

say "T2: compiling the Hoek-Brown behaviour"
rm -rf src; "$MFRONT" --obuild --interface=generic behaviours/HoekBrownC2.mfront \
    > mfront-hoekbrown.log 2>&1 || { cat mfront-hoekbrown.log; fail "mfront failed"; }
cp src/libBehaviour.so libHoekBrownC2.so
rm -rf src

# ---------------------------------------------------------------------------
# 2. run the constitutive driver (strain control, tables written to files)
# ---------------------------------------------------------------------------
run_deck() {  # run_deck <deck-in-decks/> <log>
  say "geosx -i decks/$1"
  if ! "$GEOSX" -i "decks/$1" > "$2" 2>&1; then
    tail -40 "$2"
    fail "geosx failed on $1"
  fi
  grep -q "Launching Triaxial Driver" "$2" || { tail -40 "$2"; fail "driver did not run"; }
}

run_deck t1_elastic_iso.xml t1_iso.log
run_deck t1_elastic_mfront.xml t1_mfront.log
run_deck t2_hoekbrown.xml t2_hoekbrown.log

[ -f t1_iso.txt ] && [ -f t1_mfront.txt ] && [ -f t2_hoekbrown.txt ] \
  || fail "driver tables were not produced"

# T6 (Marmot) needs a build with ENABLE_MARMOT; skip cleanly otherwise.
say "T6: Marmot LinearElastic (skipped when the build lacks ENABLE_MARMOT)"
if "$GEOSX" -i decks/t6_marmot_elastic.xml > t6_marmot.log 2>&1 && [ -f t6_marmot.txt ]; then
  grep -q "Launching Triaxial Driver" t6_marmot.log \
    || { tail -20 t6_marmot.log; fail "T6 driver did not run"; }
else
  echo "  (Marmot model not available in this build — see t6_marmot.log)"
fi

# ---------------------------------------------------------------------------
# 3. acceptance checks
# ---------------------------------------------------------------------------
say "checking the acceptance criteria T1/T2 (compare_results.py)"
python3 compare_results.py | tee compare.log

# ---------------------------------------------------------------------------
# 4. T2b: the same behaviour across three stress paths, compared with MTest
#    (each path is run through MTest and through GEOS on identical loading)
# ---------------------------------------------------------------------------
say "T2b: Hoek-Brown across stress paths vs MTest (t2b_paths.py)"
python3 t2b_paths.py | tee t2b.log

say "done — tables and logs kept in $WORK"
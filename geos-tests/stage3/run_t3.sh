#!/usr/bin/env bash
# =============================================================================
# T3 — Hoek-Brown (MFront/MGIS) in a *full* GEOS solid-mechanics simulation on
# the OGS-style circular-hole geometry (GEOS InternalWellbore mesh).
#
#   * t3_elastic_smoke.xml  — built-in ElasticIsotropic control (same mesh+BCs)
#   * t3_kirsch_smoke.xml   — the same problem with the <MFront> Hoek-Brown model
#
# Requires a GEOS build with ENABLE_MFRONT (the dfn-geos-mat image) and
# libHoekBrownC2.so in this directory.
#
# Usage:
#   GEOSX=/opt/geos/bin/geosx bash run_t3.sh        # inside the image / a build
# =============================================================================
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORK="${WORK:-$(mktemp -d /tmp/geos-t3.XXXXXX)}"
GEOSX="${GEOSX:-geosx}"
HB_LIB="${HB_LIB:-${HERE}/libHoekBrownC2.so}"

say()  { printf '\n\033[1;34m==> %s\033[0m\n' "$*"; }
fail() { printf '\033[1;31m[fail]\033[0m %s\n' "$*"; exit 1; }

say "work directory: $WORK"
mkdir -p "$WORK"
cp "${HERE}"/t3_*.xml "${HERE}"/check_t3.py "$WORK"/
[ -f "${HB_LIB}" ] || fail "Hoek-Brown library not found (HB_LIB=${HB_LIB})"
cp "${HB_LIB}" "$WORK/libHoekBrownC2.so"
cd "$WORK"

run() {  # run <deck> <log>
  say "geosx -i $1"
  if ! "$GEOSX" -i "$1" > "$2" 2>&1; then
    tail -30 "$2"
    fail "geosx failed on $1"
  fi
}

# 1. elastic control (validates mesh + BCs without the adapter)
run t3_elastic_smoke.xml t3_elastic.log

# 2. Hoek-Brown through the <MFront> adapter
run t3_kirsch_smoke.xml t3_hoekbrown.log

# 3. acceptance check (parses the ASCII VTK element fields)
say "checking T3 (check_t3.py)"
python3 check_t3.py "$WORK" | tee t3_check.log

say "done — logs, tables and VTK kept in $WORK"

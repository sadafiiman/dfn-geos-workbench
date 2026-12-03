#!/usr/bin/env python3
"""Stage-2 acceptance checks T1 and T2 (MFront/MGIS adapter in GEOS).

Reads the TriaxialDriver tables written by run_stage2.sh and checks:

  T1  the MFront/MGIS adapter reproduces the built-in ElasticIsotropic model
      (and the analytic uniaxial-strain solution) exactly for the same E, nu;
  T2  the OpenGeoSys Hoek-Brown behaviour driven through the adapter gives
      the same hydrostatic stress as MTest for the identical load path.

Exit code 0 only when every check passes.  Stdlib only.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

# TriaxialDriver columns: time, e_ax, e_r1, e_r2, s_ax, s_r1, s_r2, iter, norm
COL_TIME, COL_EAX, COL_ER1, COL_SIG_AX, COL_SIG_R1 = 0, 1, 2, 4, 5

E_ISO = 1.0e10
NU_ISO = 0.2
# The OGS Hoek-Brown behaviour is defined in MPa (matching the OGS benchmark and
# verify_hydrostatic.mtest): its absolute solver tolerance (@Epsilon 1e-14) and
# the J2 regularisation (InitialJ2/J2TOL) are not scale invariant, so a Pa-scaled
# problem cannot converge.  MTest reference: 0.139535 MPa.
HB_REFERENCE_MPA = 0.139535
TOL_ADAPTER = 1.0e-9                # MFront vs built-in: should be machine precision
TOL_MTEST = 1.0e-4                  # GEOS solver vs MTest: same engine, different loop


def read_table(path: str) -> list[list[float]]:
    rows: list[list[float]] = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        rows.append([float(token) for token in line.split()])
    if not rows:
        raise SystemExit(f"no data rows in {path}")
    return rows


def rel(a: float, b: float) -> float:
    return abs(a - b) / max(abs(a), abs(b), 1e-30)


class Checker:
    def __init__(self) -> None:
        self.failures = 0

    def check(self, condition: bool, message: str) -> None:
        print(("  PASS  " if condition else "  FAIL  ") + message)
        if not condition:
            self.failures += 1


def main() -> int:
    checks = Checker()

    # ---- T1: adapter vs built-in elasticity ------------------------------
    iso = read_table("t1_iso.txt")[-1]
    mfront = read_table("t1_mfront.txt")[-1]

    lam = E_ISO * NU_ISO / ((1.0 + NU_ISO) * (1.0 - 2.0 * NU_ISO))
    shear = E_ISO / (2.0 * (1.0 + NU_ISO))
    eps_ax = 1.0e-3
    sigma_ax_analytic = (lam + 2.0 * shear) * eps_ax
    sigma_rad_analytic = lam * eps_ax

    checks.check(
        rel(iso[COL_SIG_AX], sigma_ax_analytic) < 1e-9
        and rel(iso[COL_SIG_R1], sigma_rad_analytic) < 1e-9,
        "T1 built-in ElasticIsotropic matches the analytic solution "
        f"(sigma_ax={iso[COL_SIG_AX]:.6e}, sigma_rad={iso[COL_SIG_R1]:.6e})")

    d_ax = rel(mfront[COL_SIG_AX], iso[COL_SIG_AX])
    d_rad = rel(mfront[COL_SIG_R1], iso[COL_SIG_R1])
    checks.check(
        d_ax < TOL_ADAPTER and d_rad < TOL_ADAPTER,
        "T1 MFront/MGIS adapter == built-in model "
        f"(rel. diff axial={d_ax:.2e}, radial={d_rad:.2e})")

    checks.check(
        abs(mfront[COL_EAX] - eps_ax) < 1e-12
        and abs(iso[COL_EAX] - eps_ax) < 1e-12,
        "T1 both runs applied the same loading (axial strain 1e-3)")

    # ---- T2: Hoek-Brown hydrostatic, adapter vs MTest --------------------
    hb = read_table("t2_hoekbrown.txt")[-1]
    checks.check(
        abs(hb[COL_EAX] - 5.0e-3) < 1e-12 and abs(hb[COL_ER1] - 5.0e-3) < 1e-12,
        "T2 hydrostatic load path reached 5e-3 (axial and radial)")
    d_ax = rel(hb[COL_SIG_AX], HB_REFERENCE_MPA)
    d_rad = rel(hb[COL_SIG_R1], HB_REFERENCE_MPA)
    checks.check(
        d_ax < TOL_MTEST and d_rad < TOL_MTEST,
        "T2 Hoek-Brown stress == MTest reference "
        f"(sigma_ax={hb[COL_SIG_AX]:.6e} MPa, ref={HB_REFERENCE_MPA:.6e} MPa, "
        f"rel. diff={d_ax:.2e})")
    checks.check(
        rel(hb[COL_SIG_AX], hb[COL_SIG_R1]) < 1e-9,
        "T2 hydrostatic state is isotropic (axial == radial stress)")

    # ---- T6: Marmot adapter vs built-in elasticity (optional) ------------
    t6 = Path("t6_marmot.txt")
    if t6.exists():
        marmot = read_table(str(t6))[-1]
        d6_ax = rel(marmot[COL_SIG_AX], iso[COL_SIG_AX])
        d6_rad = rel(marmot[COL_SIG_R1], iso[COL_SIG_R1])
        checks.check(
            d6_ax < TOL_ADAPTER and d6_rad < TOL_ADAPTER,
            "T6 Marmot LinearElastic == built-in model "
            f"(rel. diff axial={d6_ax:.2e}, radial={d6_rad:.2e})")
    else:
        print("  SKIP  T6 Marmot (ENABLE_MARMOT not present in this build)")

    print()
    if checks.failures:
        print(f"FAILED: {checks.failures} check(s)")
        return 1
    print("All Stage-2 acceptance checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
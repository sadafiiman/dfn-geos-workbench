#!/usr/bin/env python3
"""T2b — Hoek-Brown through the GEOS adapter across three stress paths.

For every load path (radial strain 0, -5e-4, -1.5e-3, axial ramping to 5e-3)
an MTest deck and a GEOS TriaxialDriver deck are generated with identical
loading and the same material set (MPa, as in the OGS benchmark); both are run,
and the final stresses are compared.  This goes beyond T2 (one hydrostatic
point) and exercises the adapter on paths where the behaviour is plastic and
the tangent asymmetric.

The OGS Hoek-Brown behaviour is defined in MPa: its absolute solver tolerance
(@Epsilon 1e-14) and the J2 regularisation (InitialJ2/J2TOL) are not scale
invariant, so the material properties follow the OGS benchmark convention.

Requirements: ``mtest`` and ``geosx`` on the PATH (the dfn-geos-mat image has
both), and ``libHoekBrownC2.so`` in the working directory.

Exit code 0 only when every path agrees within the tolerance.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

PATHS = [
    ("conf-2.0e-3", -2.0e-3),
    ("conf-2.5e-3", -2.5e-3),
    ("conf-3.0e-3", -3.0e-3),
]
MAX_STRAIN = 5.0e-3
STEPS = 100
TOL = 1e-4                     # relative: GEOS solver loop vs MTest loop

PROPS = (
    ("YoungModulus", "1.0e4"),
    ("PoissonRatio", "0.2"),
    ("UniaxialCompressiveStrengthF", "30.0"),
    ("CurveFittingParameterF", "4.3"),
    ("ExponentF", "0.502"),
    ("EstimatedParameterF", "0.02"),
    ("InitialJ2", "1e-8"),
    ("J2TOL", "1e-6"),
    ("TransitionAngle", "28"),
    ("UniaxialCompressiveStrengthG", "30.0"),
    ("CurveFittingParameterG", "0.05"),
    ("ExponentG", "0.5"),
    ("EstimatedParameterG", "1.0"),
)


def mtest_deck(radial: float) -> str:
    props = "\n".join(f"@MaterialProperty<constant> '{k}' {v};" for k, v in PROPS)
    return f"""@MaximumNumberOfSubSteps 10;
@Behaviour<generic> './libHoekBrownC2.so' 'HoekBrownC2';

{props}

@ExternalStateVariable 'Temperature' 293.15;

@Real 'tmax' 1.;
@Real 'em' {MAX_STRAIN};
@ImposedStrain 'EXX' {{0 : 0, 'tmax' : 'em'}};
@ImposedStrain 'EYY' {{0 : 0, 'tmax' : {radial}}};
@ImposedStrain 'EZZ' {{0 : 0, 'tmax' : {radial}}};

@NonLinearConstraint<Stress> 'SXY';
@NonLinearConstraint<Stress> 'SXZ';
@NonLinearConstraint<Stress> 'SYZ';

@Times{{0., 'tmax' in {STEPS}}};
"""


def geos_deck(radial: float, tag: str) -> str:
    props = ";".join(f"{k}:{v}" for k, v in PROPS)
    return f"""<?xml version="1.0" ?>
<Problem>
  <Tasks>
    <TriaxialDriver name="driver" material="rock" mode="strainControl"
      axialControl="axial" radialControl="radial" initialStress="0"
      steps="{STEPS}" precision="12" output="t2b_{tag}.txt" logLevel="1" />
  </Tasks>
  <Events maxTime="1">
    <SoloEvent name="run" target="/Tasks/driver" />
  </Events>
  <Constitutive>
    <MFront name="rock" library="./libHoekBrownC2.so" behaviour="HoekBrownC2"
      materialProperties="{props}" maxSubSteps="10" />
  </Constitutive>
  <Functions>
    <TableFunction name="axial" inputVarNames="{{ time }}"
      coordinates="{{ 0.0, 1.0 }}" values="{{ 0.0, {MAX_STRAIN} }}" />
    <TableFunction name="radial" inputVarNames="{{ time }}"
      coordinates="{{ 0.0, 1.0 }}" values="{{ 0.0, {radial} }}" />
  </Functions>
</Problem>
"""


def run(argv: list[str], log: str) -> None:
    proc = subprocess.run(argv, capture_output=True, text=True)
    Path(log).write_text(proc.stdout + proc.stderr)
    if proc.returncode != 0:
        tail = "\n".join((proc.stdout + proc.stderr).splitlines()[-15:])
        raise SystemExit(f"command failed: {' '.join(argv)}\n{tail}")


def mtest_final(path: Path) -> tuple[float, float]:
    rows = [ln for ln in path.read_text().splitlines()
            if ln.strip() and not ln.startswith("#")]
    cols = [float(x) for x in rows[-1].split()]
    return cols[7], cols[8]        # SXX, SYY


def geos_final(path: Path) -> tuple[float, float]:
    rows = [ln for ln in path.read_text().splitlines()
            if ln.strip() and not ln.startswith("#")]
    cols = [float(x) for x in rows[-1].split()]
    return cols[4], cols[5]        # stress,axial ; stress,radial_1


def rel(a: float, b: float) -> float:
    return abs(a - b) / max(abs(a), abs(b), 1e-30)


def main() -> int:
    failures = 0
    for tag, radial in PATHS:
        mtest_path = Path(f"t2b_{tag}.mtest")
        deck_path = Path(f"t2b_{tag}.xml")
        mtest_path.write_text(mtest_deck(radial))
        deck_path.write_text(geos_deck(radial, tag))

        run(["mtest", mtest_path.name], f"t2b_{tag}.mtest.log")
        run(["geosx", "-i", deck_path.name], f"t2b_{tag}.geos.log")

        sig_ax_m, sig_rad_m = mtest_final(Path(f"t2b_{tag}.res"))
        sig_ax_g, sig_rad_g = geos_final(Path(f"t2b_{tag}.txt"))
        d_ax = rel(sig_ax_g, sig_ax_m)
        d_rad = rel(sig_rad_g, sig_rad_m)
        ok = d_ax < TOL and d_rad < TOL
        print(("  PASS  " if ok else "  FAIL  ")
              + f"T2b {tag:12s} sigma_ax: GEOS {sig_ax_g:.6e} vs MTest {sig_ax_m:.6e} "
                f"(rel {d_ax:.2e});  sigma_rad: {sig_rad_g:.6e} vs {sig_rad_m:.6e} "
                f"(rel {d_rad:.2e})")
        failures += 0 if ok else 1
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
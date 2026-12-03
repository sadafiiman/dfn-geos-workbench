#!/usr/bin/env python3
"""T3 acceptance check — Hoek-Brown in a *full* GEOS FEM simulation on the
circular-hole (InternalWellbore) geometry.

Compares the ASCII-VTK element fields of the elastic control and the
Hoek-Brown run (written by t3_elastic_smoke.xml / t3_kirsch_smoke.xml):

  T3a  the elastic control shows the Kirsch stress concentration at the hole
       (near-hole von Mises / far-field von Mises > 1.5);
  T3b  the far field is the same in both runs (the plastic zone is localised);
  T3c  Hoek-Brown yields at the hole: its near-hole von Mises stress and strain
       are relieved relative to the elastic control.

Stdlib only.  Exit 0 = pass.
"""

from __future__ import annotations

import glob
import math
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

WANT = ("averageStress", "averageStrain", "elementCenter")


def load(path: Path) -> dict[str, list[float]]:
    root = ET.parse(path).getroot()
    data: dict[str, list[float]] = {}
    for da in root.iter("DataArray"):
        name = da.get("Name")
        if name in WANT:
            data[name] = [float(x) for x in (da.text or "").split()]
    missing = set(WANT) - set(data)
    if missing:
        raise SystemExit(f"{path}: missing VTK fields {sorted(missing)}")
    return data


def latest_vtu(root: Path) -> Path:
    hits = sorted(glob.glob(str(root / "*" / "*" / "*" / "*" / "rank_0.vtu")))
    if not hits:
        hits = sorted(glob.glob(str(root / "**" / "rank_0.vtu"), recursive=True))
    if not hits:
        raise SystemExit(f"no .vtu found under {root}")
    return Path(hits[-1])


def von_mises(s: list[float], i: int) -> float:
    v = s[i * 6:i * 6 + 6]
    return math.sqrt(0.5 * ((v[0] - v[1]) ** 2 + (v[1] - v[2]) ** 2
                            + (v[2] - v[0]) ** 2)
                     + 3.0 * (v[3] ** 2 + v[4] ** 2 + v[5] ** 2))


def strain_norm(s: list[float], i: int) -> float:
    v = s[i * 6:i * 6 + 6]
    return math.sqrt(sum(x * x for x in v))


class Check:
    def __init__(self) -> None:
        self.fail = 0

    def ok(self, cond: bool, msg: str) -> None:
        print(("  PASS  " if cond else "  FAIL  ") + msg)
        self.fail += 0 if cond else 1


def main(argv: list[str]) -> int:
    work = Path(argv[1]) if len(argv) > 1 else Path(".")
    elastic = load(latest_vtu(work / "plot_elastic"))
    hb = load(latest_vtu(work / "plot"))

    ec = elastic["elementCenter"]
    n = len(ec) // 3
    r = [math.hypot(ec[i * 3], ec[i * 3 + 1]) for i in range(n)]
    i_near = min(range(n), key=lambda i: r[i])
    i_far = max(range(n), key=lambda i: r[i])

    c = Check()

    vm_e_near = von_mises(elastic["averageStress"], i_near)
    vm_e_far = von_mises(elastic["averageStress"], i_far)
    vm_h_near = von_mises(hb["averageStress"], i_near)
    vm_h_far = von_mises(hb["averageStress"], i_far)

    c.ok(vm_e_near > 1.5 * vm_e_far,
         f"T3a elastic stress concentration at the hole: "
         f"vonMises {vm_e_near:.3f} (r={r[i_near]:.2f}) vs {vm_e_far:.3f} "
         f"(r={r[i_far]:.2f}) MPa -> ratio {vm_e_near / vm_e_far:.2f}")

    c.ok(abs(vm_h_far - vm_e_far) < 1e-3 * max(vm_e_far, 1.0),
         f"T3b far field unchanged (elastic): HB {vm_h_far:.4f} vs elastic "
         f"{vm_e_far:.4f} MPa")

    c.ok(vm_h_near < vm_e_near - 1e-3 * vm_e_near,
         f"T3c Hoek-Brown relieves the hole: vonMises {vm_h_near:.3f} < "
         f"elastic {vm_e_near:.3f} MPa")

    sn_e = strain_norm(elastic["averageStrain"], i_near)
    sn_h = strain_norm(hb["averageStrain"], i_near)
    far_h = strain_norm(hb["averageStrain"], i_far)
    c.ok(sn_h < sn_e, f"T3c Hoek-Brown hole strain {sn_h:.5e} < elastic "
                      f"{sn_e:.5e}")
    c.ok(far_h < 1e-2 * sn_h, f"T3c far field stays essentially elastic "
                               f"(strain {far_h:.2e} << hole {sn_h:.2e})")

    print()
    if c.fail:
        print(f"FAILED: {c.fail} check(s)")
        return 1
    print("All T3 acceptance checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))

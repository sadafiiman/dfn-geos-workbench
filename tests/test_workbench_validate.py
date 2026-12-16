#!/usr/bin/env python3
"""Unit tests for workbench.validator and workbench.postprocess.

Run from the workbench root:  python3 tests/test_workbench_validate.py
"""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from workbench import (validator, postprocess, descriptors as D,  # noqa: E402
                       catalog as C, loader)

SOLID = """<?xml version="1.0" ?>
<Problem>
  <Solvers><SolidMechanicsLagrangianFEM name="mech" targetRegions="{ R }"/></Solvers>
  <ElementRegions><CellElementRegion name="R" cellBlocks="{ cb }"
    materialList="{ rock }"/></ElementRegions>
  <Constitutive>
    <ElasticIsotropic name="rock" defaultYoungModulus="1.0e10"
      defaultPoissonRatio="0.25" defaultDensity="2700"/>
  </Constitutive>
</Problem>
"""


def _catalog(text, tmp, name="d.xml"):
    p = Path(tmp) / name
    p.write_text(text)
    return C.build(loader.load(p), sample=name, base=Path(tmp))


class TestValidator(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="wb-val-")

    def test_builtin_ok(self):
        rep = validator.validate(_catalog(SOLID, self.tmp), "builtin")
        self.assertTrue(rep.ok)

    def test_incompatible_is_error(self):
        fluid = ("<Problem><Solvers><CompositionalMultiphaseFVM name='f'/>"
                 "</Solvers></Problem>")
        rep = validator.validate(_catalog(fluid, self.tmp), "marmot")
        self.assertFalse(rep.ok)
        self.assertTrue(any(i.code.startswith("compat.") for i in rep.issues))

    def test_unknown_model_is_error(self):
        reg = [D.ModelDescriptor(id="LinearElastic", family="marmot")]
        rep = validator.validate(_catalog(SOLID, self.tmp), "marmot",
                                 registry=reg, model="NoSuchModel")
        self.assertFalse(rep.ok)
        self.assertTrue(any(i.code == "model.unknown" for i in rep.issues))

    def test_out_of_range_param(self):
        reg = [D.ModelDescriptor(
            id="M", family="marmot",
            parameters=[D.Param(name="yieldStress", min=0, max=100)])]
        rep = validator.validate(_catalog(SOLID, self.tmp), "marmot",
                                 registry=reg,
                                 assignments={"rock": {"backend": "marmot",
                                                       "model": "M",
                                                       "properties": "yieldStress:500"}})
        self.assertFalse(rep.ok)
        self.assertTrue(any(i.code == "param.above-max" for i in rep.issues))

    def test_non_numeric_param(self):
        reg = [D.ModelDescriptor(id="M", family="marmot",
                                 parameters=[D.Param(name="E")])]
        rep = validator.validate(_catalog(SOLID, self.tmp), "marmot",
                                 registry=reg,
                                 assignments={"rock": {"backend": "marmot",
                                                       "model": "M",
                                                       "properties": "E:abc"}})
        self.assertFalse(rep.ok)


PVD = """<?xml version="1.0"?>
<VTKFile type="Collection" version="0.1">
 <Collection>
  <DataSet timestep="0" file="step0.vtu"/>
  <DataSet timestep="1" file="step1.vtu"/>
 </Collection>
</VTKFile>
"""

VTU = """<?xml version="1.0"?>
<VTKFile type="UnstructuredGrid" version="0.1">
 <UnstructuredGrid><Piece NumberOfPoints="2" NumberOfCells="1">
  <PointData>
   <DataArray Name="totalDisplacement" format="ascii">0 0 0 1 1 1</DataArray>
  </PointData>
  <CellData>
   <DataArray Name="cauchyStress" format="ascii">1 2 3 4 5 6</DataArray>
   <DataArray Name="elasticStrain" format="ascii">0 0 0 0 0 0</DataArray>
  </CellData>
 </Piece></UnstructuredGrid>
</VTKFile>
"""


class TestPostprocess(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="wb-pp-"))

    def _write_run(self, vtu_text=VTU):
        (self.tmp / "run.pvd").write_text(PVD)
        (self.tmp / "step0.vtu").write_text(vtu_text)
        (self.tmp / "step1.vtu").write_text(vtu_text)

    def test_inspect_fields(self):
        self._write_run()
        info = postprocess.inspect(self.tmp)
        self.assertEqual(info.timesteps, 2)
        self.assertIn("cauchyStress", info.fields)
        self.assertTrue(info.has("displacement"))
        self.assertTrue(info.has("stress"))
        self.assertTrue(info.has("strain"))
        self.assertFalse(info.nan_or_inf)

    def test_validate_ok(self):
        self._write_run()
        res = postprocess.validate(self.tmp, required=["displacement", "stress"])
        self.assertTrue(res["ok"], res["reasons"])

    def test_nan_detected(self):
        self._write_run(VTU.replace("1 2 3 4 5 6", "1 nan 3 4 5 6"))
        info = postprocess.inspect(self.tmp)
        self.assertTrue(info.nan_or_inf)
        res = postprocess.validate(self.tmp)
        self.assertFalse(res["ok"])

    def test_missing_output(self):
        res = postprocess.validate(self.tmp / "nope")
        self.assertFalse(res["ok"])
        self.assertIn("no VTK/PVD output written", res["reasons"])

    def test_appended_data_is_tolerated(self):
        vtu = VTU.replace('format="ascii"', 'format="appended"')
        self._write_run(vtu)
        info = postprocess.inspect(self.tmp)
        self.assertIn("cauchyStress", info.fields)


if __name__ == "__main__":
    unittest.main(verbosity=2)

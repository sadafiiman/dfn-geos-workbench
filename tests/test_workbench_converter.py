#!/usr/bin/env python3
"""Unit tests for workbench.converter (solid rewrite, output wiring, repair).

Run from the workbench root:  python3 tests/test_workbench_converter.py
"""
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from workbench import converter as CV  # noqa: E402

SOLID = """<?xml version="1.0" ?>
<Problem>
  <Solvers><SolidMechanicsLagrangianFEM name="mech" targetRegions="{ R }"/></Solvers>
  <ElementRegions><CellElementRegion name="R" cellBlocks="{ cb }"
    materialList="{ rock }"/></ElementRegions>
  <Constitutive>
    <ElasticIsotropic name="rock" defaultDensity="2700"
      defaultYoungModulus="1.0e10" defaultPoissonRatio="0.25"/>
  </Constitutive>
</Problem>
"""

PORO = """<?xml version="1.0" ?>
<Problem>
  <Constitutive>
    <PorousElasticIsotropic name="rockPorosity"
      solidModelName="rock" porosityModelName="rockPorosity"
      permeabilityModelName="rockPerm"/>
    <ElasticIsotropic name="rock" defaultDensity="2700"
      defaultYoungModulus="1.0e10" defaultPoissonRatio="0.25"/>
    <ConstantPermeability name="rockPerm" permeabilityComponents="{ 1e-15 }"/>
    <BiotPorosity name="rockPorosity"/>
  </Constitutive>
</Problem>
"""

UNWIRED = """<?xml version="1.0" ?>
<Problem>
  <Events maxTime="1.0"/>
  <Outputs><Restart name="restart"/></Outputs>
</Problem>
"""

WIRED = """<?xml version="1.0" ?>
<Problem>
  <Events maxTime="1.0">
    <PeriodicEvent name="o" timeFrequency="1.0" target="/Outputs/vtkOutput"/>
  </Events>
  <Outputs><VTK name="vtkOutput"/></Outputs>
</Problem>
"""

VTKMESH = """<?xml version="1.0" ?>
<Problem>
  <Mesh><VTKMesh name="m" file="mesh.vtm" useGlobalIds="1"/></Mesh>
</Problem>
"""


def _tags(text):
    return {e.tag for e in ET.fromstring(text).iter()}


class TestRewrite(unittest.TestCase):
    def test_marmot_replaces_solid(self):
        r = CV.rewrite_deck(SOLID, "marmot", marmot_model="LinearElastic")
        self.assertTrue(r.changed)
        self.assertEqual(r.replaced, ["rock"])
        self.assertIn("Marmot", _tags(r.text))
        el = next(ET.fromstring(r.text).iter("Marmot"))
        self.assertEqual(el.get("name"), "rock")
        self.assertEqual(el.get("model"), "LinearElastic")
        self.assertIn("10000000000", el.get("materialProperties"))

    def test_mfront_replaces_solid(self):
        r = CV.rewrite_deck(SOLID, "mfront",
                            mfront_library="./libIso.so",
                            mfront_behaviour="IsotropicLinearElasticity")
        self.assertIn("MFront", _tags(r.text))
        el = next(ET.fromstring(r.text).iter("MFront"))
        self.assertEqual(el.get("behaviour"), "IsotropicLinearElasticity")
        self.assertIn("YoungModulus:", el.get("materialProperties"))

    def test_porous_wrapper_follows_solid(self):
        r = CV.rewrite_deck(PORO, "marmot")
        tags = _tags(r.text)
        self.assertIn("PorousMarmot", tags)
        self.assertIn("Marmot", tags)
        self.assertEqual(r.wrappers, ["rockPorosity"])

    def test_builtin_is_noop(self):
        r = CV.rewrite_deck(SOLID, "builtin")
        self.assertFalse(r.changed)

    def test_mixed_assignment(self):
        r = CV.rewrite_deck_mixed(SOLID, {
            "rock": {"backend": "marmot", "model": "LinearElastic"}})
        self.assertIn("Marmot", _tags(r.text))

    def test_non_elastic_solid_without_props_needs_inputs(self):
        text = SOLID.replace("ElasticIsotropic", "DruckerPrager") \
                   .replace('defaultYoungModulus="1.0e10" ', "")
        r = CV.rewrite_deck(text, "marmot", marmot_model="VONMISES")
        self.assertTrue(r.needs_inputs)

    def test_builtin_parameter_override(self):
        r = CV.rewrite_deck_mixed(SOLID, {"rock": {"params": {
            "defaultYoungModulus": "2.0e10", "bogusAttr": "9"}}})
        self.assertTrue(r.changed)
        el = next(ET.fromstring(r.text).iter("ElasticIsotropic"))
        self.assertEqual(el.get("defaultYoungModulus"), "2.0e10")
        self.assertIsNone(el.get("bogusAttr"))      # never invent an attribute
        self.assertEqual(el.get("defaultPoissonRatio"), "0.25")

    def test_builtin_parameter_no_change_is_a_noop(self):
        r = CV.rewrite_deck_mixed(SOLID, {"rock": {"params": {
            "defaultYoungModulus": "1.0e10"}}})
        self.assertFalse(r.changed)

    def test_non_elastic_marmot_fills_registry_defaults(self):
        r = CV.rewrite_deck(SOLID, "marmot", marmot_model="VONMISES")
        self.assertTrue(r.changed)
        el = next(ET.fromstring(r.text).iter("Marmot"))
        self.assertEqual(el.get("model"), "VONMISES")
        # 7 values in model order: young;poisson;yieldStress;HLin;
        # deltaYieldStress;delta;density
        vals = el.get("materialProperties").split(";")
        self.assertEqual(len(vals), 7)
        self.assertIn("10000000000", vals[0])          # young from the deck
        self.assertEqual(vals[2], "10000000")          # yieldStress = E*1e-3
        self.assertIn("defaults used", "; ".join(r.notes))


class TestOutputWiring(unittest.TestCase):
    def test_adds_vtk_and_event(self):
        text, added, note = CV.inject_output(UNWIRED)
        self.assertTrue(added)
        tags = _tags(text)
        self.assertIn("VTK", tags)
        els = list(ET.fromstring(text).iter("PeriodicEvent"))
        self.assertTrue(any("/Outputs/vtkOutput" in (e.get("target") or "")
                            for e in els))
        self.assertIn("wired", note)

    def test_noop_when_already_wired(self):
        text, added, note = CV.inject_output(WIRED)
        self.assertFalse(added)
        self.assertEqual(text, WIRED)

    def test_keeps_existing_vtk_name(self):
        text = WIRED.replace("vtkOutput", "myVtk")
        text, added, _ = CV.inject_output(text)
        self.assertFalse(added)


class TestGlobalIdsRepair(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="wb-gid-"))

    def test_repairs_when_missing(self):
        (self.tmp / "mesh.vtm").write_text(
            '<?xml version="1.0"?><VTKFile type="vtkMultiBlockDataSet">'
            '<vtkMultiBlockDataSet><Block><DataSet file="p.vtu"/></Block>'
            '</vtkMultiBlockDataSet></VTKFile>')
        (self.tmp / "p.vtu").write_text(
            '<?xml version="1.0"?><VTKFile type="UnstructuredGrid">'
            '<UnstructuredGrid><PointData><DataArray Name="coords"/></PointData>'
            '</UnstructuredGrid></VTKFile>')
        text, repaired = CV.repair_global_ids(VTKMESH, self.tmp)
        self.assertEqual(repaired, ["mesh.vtm"])
        self.assertIn('useGlobalIds="0"', text)

    def test_leaves_when_present(self):
        (self.tmp / "mesh.vtm").write_text(
            '<?xml version="1.0"?><VTKFile><DataSet file="p.vtu"/></VTKFile>')
        (self.tmp / "p.vtu").write_text(
            '<?xml version="1.0"?><VTKFile><PointData>'
            '<DataArray Name="GlobalIds"/></PointData></VTKFile>')
        text, repaired = CV.repair_global_ids(VTKMESH, self.tmp)
        self.assertEqual(repaired, [])
        self.assertIn('useGlobalIds="1"', text)


class TestParamMap(unittest.TestCase):
    def test_maps_e_nu_density(self):
        props, unmapped = CV.map_properties(
            {"defaultYoungModulus": "1e10", "defaultPoissonRatio": "0.25",
             "defaultDensity": "2700"},
            ["young", "poisson", "density", "yieldStress"])
        self.assertIn("young:10000000000", props)
        self.assertIn("density:2700", props)
        self.assertEqual(unmapped, ["yieldStress"])

    def test_bulk_shear_conversion(self):
        props, _ = CV.map_properties(
            {"defaultBulkModulus": "1e10", "defaultShearModulus": "1e10"},
            ["young", "poisson"])
        self.assertIn("young:", props)
        self.assertIn("poisson:", props)

    def test_shear_only_approximation(self):
        m = CV.elastic_moduli({"defaultShearModulus": "4.302e6"})
        self.assertIsNotNone(m)
        self.assertAlmostEqual(m[1], 0.25)


class TestConvertCase(unittest.TestCase):
    def test_wires_output_on_builtin_case(self):
        tmp = Path(tempfile.mkdtemp(prefix="wb-case-"))
        (tmp / "deck.xml").write_text(UNWIRED)
        res = CV.convert_case(tmp, tmp / "deck.xml", "builtin")
        self.assertTrue(res.output_added)
        self.assertIn("VTK", _tags((tmp / "deck.xml").read_text()))

    def test_rewrites_include_chain(self):
        tmp = Path(tempfile.mkdtemp(prefix="wb-case2-"))
        (tmp / "base.xml").write_text(SOLID)
        (tmp / "main.xml").write_text(
            '<?xml version="1.0" ?><Problem>'
            '<Included><File name="./base.xml"/></Included></Problem>')
        res = CV.convert_case(tmp, tmp / "main.xml", "marmot")
        self.assertTrue(res.changed)
        self.assertTrue((tmp / "base__marmot.xml").is_file())
        self.assertTrue((tmp / "main__marmot.xml").is_file())
        self.assertIn("Marmot", _tags((tmp / "base__marmot.xml").read_text()))


class TestOutputTagging(unittest.TestCase):
    VTK = ('<?xml version="1.0"?><Problem><Outputs>'
           '<VTK name="vtkOutput" plotFileRoot="root"/></Outputs></Problem>')

    def test_appends_tag_to_root(self):
        text, changed, note = CV.tag_output_root(self.VTK, "marmot")
        self.assertTrue(changed)
        self.assertIn('plotFileRoot="root__marmot"', text)

    def test_uses_output_name_without_root(self):
        deck = ('<?xml version="1.0"?><Problem><Outputs>'
                '<VTK name="vtkOutput"/></Outputs></Problem>')
        text, changed, _ = CV.tag_output_root(deck, "builtin")
        self.assertTrue(changed)
        self.assertIn('plotFileRoot="vtkOutput__builtin"', text)

    def test_idempotent_and_empty_tag(self):
        text, changed, _ = CV.tag_output_root(self.VTK, "mfront")
        text2, changed2, _ = CV.tag_output_root(text, "mfront")
        self.assertFalse(changed2)
        self.assertEqual(text, text2)
        _, changed3, _ = CV.tag_output_root(self.VTK, "")
        self.assertFalse(changed3)

    def test_convert_case_builtin_keeps_the_deck_root(self):
        tmp = Path(tempfile.mkdtemp(prefix="wb-tag-"))
        (tmp / "deck.xml").write_text(self.VTK)
        CV.convert_case(tmp, tmp / "deck.xml", "builtin")
        text = (tmp / "deck.xml").read_text()
        self.assertIn('plotFileRoot="root"', text)
        self.assertNotIn("__builtin", text)

    def test_tag_strips_a_previous_suffix(self):
        deck = ('<?xml version="1.0"?><Problem><Outputs>'
                '<VTK plotFileRoot="root__builtin"/></Outputs></Problem>')
        text, changed, _ = CV.tag_output_root(deck, "regions")
        self.assertTrue(changed)
        self.assertIn('plotFileRoot="root__regions"', text)
        self.assertNotIn("__builtin", text)

    def test_convert_case_regions_tags_regions(self):
        tmp = Path(tempfile.mkdtemp(prefix="wb-tag2-"))
        (tmp / "deck.xml").write_text(
            '<?xml version="1.0"?><Problem><Constitutive>'
            '<ElasticIsotropic name="rock" defaultYoungModulus="1e10" '
            'defaultPoissonRatio="0.25"/></Constitutive>'
            '<Outputs><VTK plotFileRoot="root"/></Outputs></Problem>')
        res = CV.convert_case(tmp, tmp / "deck.xml", "builtin",
                              assignments={"rock": {"backend": "marmot",
                                                    "model": "LinearElastic"}})
        self.assertEqual(res.deck.name, "deck__regions.xml")
        text = res.deck.read_text()
        self.assertIn('plotFileRoot="root__regions-', text)
        self.assertIn("Marmot", text)

    def test_output_tag_is_per_model(self):
        a = CV.output_tag("marmot", marmot_model="LinearElastic")
        b = CV.output_tag("marmot", marmot_model="VONMISES")
        self.assertEqual(a, "marmot-LinearElastic")
        self.assertEqual(b, "marmot-VONMISES")
        self.assertNotEqual(a, b)
        self.assertEqual(CV.output_tag("builtin"), "")
        self.assertEqual(CV.output_tag("mfront", mfront_behaviour="HoekBrownC2"),
                         "mfront-HoekBrownC2")
        self.assertTrue(CV.output_tag("builtin", assignments={
            "rock": {"backend": "marmot"}}).startswith("regions-"))


class TestSolverRelax(unittest.TestCase):
    DECK = ('<?xml version="1.0"?><Problem><Solvers><S name="s">'
            '<NonlinearSolverParameters newtonTol="1.0e-6" '
            'newtonMaxIter="2" maxTimeStepCuts="1"/>'
            '</S></Solvers></Problem>')

    def test_raises_iter_and_cuts(self):
        text, changed, note = CV.relax_solver(self.DECK)
        self.assertTrue(changed)
        self.assertIn('newtonMaxIter="25"', text)
        self.assertIn('maxTimeStepCuts="10"', text)
        self.assertIn("solver relaxed", note)

    def test_never_lowers_a_generous_solver(self):
        big = self.DECK.replace('"2"', '"50"').replace('"1"', '"20"')
        _, changed, _ = CV.relax_solver(big)
        self.assertFalse(changed)

    def test_convert_case_relaxes_only_for_external(self):
        tmp = Path(tempfile.mkdtemp(prefix="wb-rlx-"))
        deck = ('<?xml version="1.0"?><Problem>'
                '<Solvers><SolidMechanicsLagrangianFEM name="s">'
                '<NonlinearSolverParameters newtonMaxIter="2" '
                'maxTimeStepCuts="1"/></SolidMechanicsLagrangianFEM></Solvers>'
                '<Constitutive><ElasticIsotropic name="rock" '
                'defaultYoungModulus="1e10" defaultPoissonRatio="0.25"/>'
                '</Constitutive></Problem>')
        (tmp / "deck.xml").write_text(deck)
        # built-in: untouched
        CV.convert_case(tmp, tmp / "deck.xml", "builtin")
        self.assertIn('newtonMaxIter="2"', (tmp / "deck.xml").read_text())
        # external: relaxed in the variant
        res = CV.convert_case(tmp, tmp / "deck.xml", "marmot",
                              marmot_model="VONMISES")
        text = res.deck.read_text()
        self.assertIn('newtonMaxIter="25"', text)
        self.assertIn('maxTimeStepCuts="10"', text)


if __name__ == "__main__":
    unittest.main(verbosity=2)

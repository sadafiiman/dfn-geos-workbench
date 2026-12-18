#!/usr/bin/env python3
"""Unit tests for the workbench core: loader, catalog, registries, compat.

Run from the workbench root:  python3 tests/test_workbench_core.py
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from workbench import (loader, catalog as C, compat,  # noqa: E402
                       registries as R, descriptors as D)

XSD = ROOT.parent / "GEOS" / "src" / "coreComponents" / "schema" / "schema.xsd"

BASE = """<?xml version="1.0" ?>
<Problem>
  <Mesh>
    <InternalMesh name="mesh" elementTypes="{ C3D8 }"
      xCoords="{ 0, 1 }" yCoords="{ 0, 1 }" zCoords="{ 0, 1 }"
      nx="{ 2 }" ny="{ 2 }" nz="{ 2 }" cellBlockNames="{ cb0 }"/>
  </Mesh>
  <Solvers>
    <SolidMechanicsLagrangianFEM name="mech" targetRegions="{ Region }"/>
  </Solvers>
  <ElementRegions>
    <CellElementRegion name="Region" cellBlocks="{ cb0 }"
      materialList="{ rock }"/>
  </ElementRegions>
  <Constitutive>
    <ElasticIsotropic name="rock" defaultDensity="2700"
      defaultYoungModulus="1.0e10" defaultPoissonRatio="0.25"/>
  </Constitutive>
</Problem>
"""

MAIN = """<?xml version="1.0" ?>
<Problem>
  <Included><File name="./base.xml"/></Included>
  <Events maxTime="1.0">
    <PeriodicEvent name="out" timeFrequency="1.0" target="/Outputs/vtkOutput"/>
  </Events>
  <Outputs><VTK name="vtkOutput"/></Outputs>
</Problem>
"""

FLUID = """<?xml version="1.0" ?>
<Problem>
  <Solvers><CompositionalMultiphaseFVM name="flow"/></Solvers>
  <Constitutive>
    <CompositionalMultiphaseFluid name="fluid"/>
  </Constitutive>
</Problem>
"""

PARAMS = """<?xml version="1.0" ?>
<Problem>
  <Parameters><Parameter name="E" value="7.5e9"/></Parameters>
  <Constitutive>
    <ElasticIsotropic name="rock" defaultYoungModulus="$E$"
      defaultPoissonRatio="0.2" defaultDensity="2500"/>
  </Constitutive>
</Problem>
"""


class TestLoader(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="wb-core-"))

    def _write(self, name, text):
        p = self.tmp / name
        p.write_text(text)
        return p

    def test_includes_merge(self):
        self._write("base.xml", BASE)
        deck = self._write("main.xml", MAIN)
        ld = loader.load(deck)
        self.assertEqual([f.name for f in ld.files], ["main.xml", "base.xml"])
        self.assertIn("ElasticIsotropic", {e.tag for e in ld.iter("ElasticIsotropic")})
        self.assertIn("VTK", {e.tag for e in ld.iter("VTK")})

    def test_parameter_substitution(self):
        deck = self._write("p.xml", PARAMS)
        ld = loader.load(deck)
        el = next(ld.iter("ElasticIsotropic"))
        self.assertEqual(el.get("defaultYoungModulus"), "7.5e9")
        self.assertEqual(ld.params, {"E": "7.5e9"})
        self.assertEqual(ld.unresolved, [])

    def test_unresolved_parameter_is_reported(self):
        deck = self._write("p.xml", PARAMS.replace(
            '<Parameter name="E" value="7.5e9"/>', ""))
        ld = loader.load(deck)
        self.assertIn("E", ld.unresolved)

    def test_parse_error_recorded_not_raised(self):
        deck = self._write("bad.xml", "<Problem><Mesh></Problem>")
        ld = loader.load(deck)
        self.assertTrue(ld.errors)
        self.assertIsNotNone(ld.tree)


class TestCatalog(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="wb-cat-"))

    def _cat(self, name, text):
        p = self.tmp / name
        p.write_text(text)
        ld = loader.load(p)
        return C.build(ld, sample=name, base=self.tmp)

    def test_solid_deck(self):
        c = self._cat("solid.xml", BASE)
        self.assertIn("SolidMechanicsLagrangianFEM", c.solvers)
        self.assertEqual(c.physics, ["solid-mechanics"])
        self.assertTrue(c.has_solid_physics)
        self.assertEqual(c.solid_models, ["ElasticIsotropic"])
        self.assertEqual([r.name for r in c.regions], ["Region"])
        self.assertEqual(c.mesh["cell_blocks"], ["cb0"])

    def test_fluid_deck(self):
        c = self._cat("fluid.xml", FLUID)
        self.assertFalse(c.has_solid_physics)
        self.assertEqual(c.solid_models, [])

    def test_output_wiring(self):
        self._write_base = (self.tmp / "base.xml").write_text(BASE)
        c = self._cat("main.xml", MAIN)
        self.assertTrue(c.vtk_wired)
        self.assertIn("VTK", c.outputs)

    def test_includes_contribute_constitutive(self):
        (self.tmp / "base.xml").write_text(BASE)
        c = self._cat("main.xml", MAIN)
        self.assertEqual(c.solid_models, ["ElasticIsotropic"])


class TestRegistries(unittest.TestCase):
    def test_builtin_from_schema(self):
        if not XSD.is_file():
            self.skipTest("schema.xsd not available")
        reg = R.builtin_registry(XSD)
        ids = {d.id for d in reg}
        self.assertIn("ElasticIsotropic", ids)
        self.assertIn("DruckerPrager", ids)
        ei = next(d for d in reg if d.id == "ElasticIsotropic")
        self.assertIn("defaultYoungModulus", ei.param_names())
        for d in reg:
            self.assertEqual(D.validate_descriptor(d.to_dict()), [])

    def test_marmot_registry(self):
        reg = R.marmot_registry()
        self.assertIn("LinearElastic", {d.id for d in reg})
        self.assertIn("LinearElastic", R.marmot_elastic_models())

    def test_marmot_registry_only_offers_registered_models(self):
        ids = {d.id for d in R.marmot_registry()}
        # auto-mapped + registered-without-spec, and nothing else
        self.assertIn("VONMISES", ids)
        self.assertIn("B4", ids)
        for absent in ("GM7", "HUGHESWINGET", "DUVAUTLIONSVISCOSITY",
                       "ADAPTIVESUBSTEPPER", "MARMOTUTILS"):
            self.assertNotIn(absent, ids, f"{absent} is not registered")
        self.assertTrue(R.marmot_is_registered("B4"))
        self.assertFalse(R.marmot_is_registered("GM7"))
        self.assertIsNone(R.marmot_property_spec("B4"))   # needs its own list

    def test_mfront_registry_catalog(self):
        class B:
            name = "IsotropicLinearElasticity"
            properties = ("YoungModulus", "PoissonRatio")
            elastic = True
        reg = R.mfront_registry(behaviours={"IsotropicLinearElasticity": B})
        d = next(x for x in reg if x.id == "IsotropicLinearElasticity")
        self.assertEqual(d.param_names(), ["YoungModulus", "PoissonRatio"])
        self.assertEqual(D.validate_descriptor(d.to_dict()), [])
        self.assertFalse(d.inelastic)          # the catalog's elastic entry

    def test_inelastic_is_a_model_property_not_a_rule_special_case(self):
        xsd = ROOT.parent / "GEOS" / "src" / "coreComponents" / "schema" / \
            "schema.xsd"
        builtin = {d.id: d.inelastic for d in R.builtin_registry(xsd)}
        self.assertFalse(builtin["ElasticIsotropic"])
        self.assertTrue(builtin["ModifiedCamClay"])
        self.assertTrue(builtin["PerfectlyPlastic"])
        marmot = {d.id: d.inelastic for d in R.marmot_registry()}
        self.assertFalse(marmot["LinearElastic"])
        self.assertTrue(marmot["VONMISES"])
        self.assertTrue(marmot["B4"])          # creep, needs its own list too


class TestCompat(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="wb-compat-"))
        # the runtime-derived rules are tested separately; assert the *static*
        # engine here so a learned rule cannot make a static expectation drift
        self._obs_file = compat._OBSERVED_FILE
        self._obs_cache = dict(compat._observed_cache)
        compat._OBSERVED_FILE = self.tmp / "no-observed.json"
        compat._observed_cache.clear()
        self.addCleanup(self._restore_observed)

    def _restore_observed(self):
        compat._OBSERVED_FILE = self._obs_file
        compat._observed_cache.clear()
        compat._observed_cache.update(self._obs_cache)

    def _cat(self, name, text):
        p = self.tmp / name
        p.write_text(text)
        return C.build(loader.load(p), sample=name, base=self.tmp)

    def test_builtin_compatible(self):
        c = self._cat("solid.xml", BASE)
        self.assertEqual(compat.evaluate(c, "builtin").verdict, "compatible")

    def test_external_on_fluid_is_incompatible(self):
        c = self._cat("fluid.xml", FLUID)
        r = compat.evaluate(c, "marmot")
        self.assertEqual(r.verdict, "incompatible")
        self.assertEqual(r.reason, "incompatible.fluid-only")

    def test_external_on_solid_is_compatible(self):
        c = self._cat("solid.xml", BASE)
        self.assertEqual(compat.evaluate(c, "marmot").verdict, "compatible")
        self.assertEqual(compat.evaluate(c, "mfront").verdict, "compatible")

    def test_virtual_elements_are_detected(self):
        # (a) an explicit `useVirtualElements="1"` on the FE space
        text = BASE.replace(
            '<InternalMesh name="mesh" elementTypes="{ C3D8 }"',
            '<InternalMesh name="mesh" elementTypes="{ C3D8 }" '
            'useVirtualElements="1"')
        c = self._cat("vem-flag.xml", text)
        self.assertTrue(c.virtual_elements)
        # (b) an internal mesh naming a VEM-only element type
        c = self._cat("vem-mesh.xml",
                      BASE.replace('elementTypes="{ C3D8 }"',
                                   'elementTypes="{ Prism6 }"'))
        self.assertTrue(c.virtual_elements)
        # (c) a VTK mesh whose cells are prisms (VTK_HEXAGONAL_PRISM = 16):
        # GEOS maps them to Prism6, which always uses VEM.
        (self.tmp / "prisms.vtk").write_text(
            "# vtk DataFile Version 2.0\nprism mesh\nASCII\n"
            "DATASET UNSTRUCTURED_GRID\nPOINTS 12 float\n"
            "CELL_TYPES 2\n16\n16\n")
        text = BASE.replace(
            '<InternalMesh name="mesh" elementTypes="{ C3D8 }"\n'
            '      xCoords="{ 0, 1 }" yCoords="{ 0, 1 }" zCoords="{ 0, 1 }"\n'
            '      nx="{ 2 }" ny="{ 2 }" nz="{ 2 }" cellBlockNames="{ cb0 }"/>',
            '<VTKMesh name="mesh" file="prisms.vtk"/>')
        c = self._cat("vem-file.xml", text)
        self.assertTrue(c.virtual_elements)
        # a plain hexahedron mesh is not VEM
        self.assertFalse(self._cat("solid2.xml", BASE).virtual_elements)

    def test_external_on_virtual_elements_is_incompatible(self):
        # VEM region + external solid model: the image registers Marmot/MFront
        # for H1 elements only, so GEOS dies in the kernel dispatch.  Refused
        # up front, for both families, and stays built-in-compatible.
        text = BASE.replace('elementTypes="{ C3D8 }"',
                            'elementTypes="{ Prism6 }"')
        c = self._cat("vem.xml", text)
        for family in ("marmot", "mfront"):
            r = compat.evaluate(c, family)
            self.assertEqual(r.verdict, "incompatible", family)
            self.assertEqual(r.reason, f"incompatible.{family}-vem")
            self.assertIn(r.reason, compat.GUARDED_REASONS)
            self.assertIn("virtual element", r.message)
        self.assertEqual(compat.evaluate(c, "builtin").verdict, "compatible")

    def test_missing_data_is_incompatible(self):
        text = BASE.replace(
            "<Constitutive>",
            "<Mesh><VTKMesh name=\"m\" file=\"missing.vtm\"/></Mesh>"
            "<Constitutive>")
        c = self._cat("m.xml", text)
        r = compat.evaluate(c, "builtin")
        self.assertEqual(r.verdict, "incompatible")
        self.assertEqual(r.reason, "inputs.missing-data")

    def test_unsafe_solver_is_limited(self):
        text = BASE.replace("SolidMechanicsLagrangianFEM",
                            "SolidMechanicsLagrangeContact")
        c = self._cat("c.xml", text)
        r = compat.evaluate(c, "marmot")
        self.assertEqual(r.verdict, "limited")
        self.assertTrue(r.reason.startswith("limited."))

    def test_mfront_on_the_embedded_fracture_solver_is_incompatible(self):
        text = BASE.replace("SolidMechanicsLagrangianFEM",
                            "SolidMechanicsEmbeddedFractures")
        c = self._cat("ef.xml", text)
        r = compat.evaluate(c, "mfront")
        self.assertEqual(r.verdict, "incompatible")
        self.assertEqual(r.reason, "incompatible.mfront-embedded-fracture")
        self.assertIn("Nonconverged", r.message)
        self.assertIn(r.reason, compat.GUARDED_REASONS)

    def test_builtin_and_marmot_on_the_embedded_fracture_solver_are_ok(self):
        text = BASE.replace("SolidMechanicsLagrangianFEM",
                            "SolidMechanicsEmbeddedFractures")
        c = self._cat("ef.xml", text)
        self.assertEqual(compat.evaluate(c, "builtin").verdict, "compatible")
        self.assertEqual(compat.evaluate(c, "marmot").verdict, "compatible")

    def test_plastic_marmot_on_the_embedded_fracture_solver_is_incompatible(self):
        text = BASE.replace("SolidMechanicsLagrangianFEM",
                            "SolidMechanicsEmbeddedFractures")
        c = self._cat("ef.xml", text)
        reg = {d.id: d for d in R.marmot_registry()}
        self.assertTrue(compat.solver_requires_elastic(c))
        # elastic model: fine
        self.assertEqual(compat.evaluate(c, "marmot",
                                         reg["LinearElastic"]).verdict,
                         "compatible")
        # plastic models: refused (they only fail once they yield)
        for mid in ("VONMISES", "RANKINESOFTENINGPLASTICITY"):
            r = compat.evaluate(c, "marmot", reg[mid])
            self.assertEqual(r.verdict, "incompatible", mid)
            self.assertEqual(r.reason, "incompatible.marmot-embedded-fracture")
            self.assertIn(r.reason, compat.GUARDED_REASONS)

    def test_a_deck_already_declaring_mfront_is_still_refused(self):
        """The pass-through for an existing <MFront> must not hide the block."""
        text = BASE.replace("SolidMechanicsLagrangianFEM",
                            "SolidMechanicsEmbeddedFractures").replace(
            "<ElasticIsotropic", "<MFront").replace(
            'defaultYoungModulus="1.0e10" defaultPoissonRatio="0.25"',
            'library="./lib.so" behaviour="B"')
        c = self._cat("efm.xml", text)
        self.assertEqual(compat.evaluate(c, "mfront").reason,
                         "incompatible.mfront-embedded-fracture")

    def test_plastic_marmot_on_a_plain_solid_solver_is_fine(self):
        c = self._cat("solid.xml", BASE)
        reg = {d.id: d for d in R.marmot_registry()}
        self.assertFalse(compat.solver_requires_elastic(c))
        # on an ordinary solid solver a plastic Marmot model is only "limited"
        # (needs its full property list) -- never "incompatible"
        v = compat.evaluate(c, "marmot", reg["VONMISES"])
        self.assertNotEqual(v.verdict, "incompatible")
        self.assertNotEqual(v.reason, "incompatible.marmot-embedded-fracture")


class TestObservedRules(unittest.TestCase):
    """Rules learned from the runtime matrix (scripts/learn_compat.py)."""

    def setUp(self):
        self._file = compat._OBSERVED_FILE
        self._cache = dict(compat._observed_cache)
        self.tmp = Path(tempfile.mkdtemp(prefix="wb-observed-"))
        compat._OBSERVED_FILE = self.tmp / "compat_observed.json"
        compat._observed_cache.clear()
        self.addCleanup(self._restore)

    def _restore(self):
        compat._OBSERVED_FILE = self._file
        compat._observed_cache.clear()
        compat._observed_cache.update(self._cache)

    def _write(self, signatures):
        compat._OBSERVED_FILE.write_text(json.dumps(
            {"version": 1, "signatures": signatures}))

    def test_no_learned_file_is_a_no_op(self):
        cat = self._cat_of(BASE)
        self.assertEqual(compat.observed_rules(), {})
        self.assertIsNone(compat.observed_verdict(cat, "mfront"))
        self.assertEqual(compat.evaluate(cat, "mfront").verdict, "compatible")

    def test_a_never_worked_signature_is_refused(self):
        self._write([{"family": "mfront", "solver": "SolidMechanicsLagrangianFEM",
                      "physics": ["solid-mechanics"], "runs": 4, "pass": 0,
                      "fail": 4, "timeout": 0, "blocked": 0, "stage": "solver",
                      "samples": ["a.xml"],
                      "verdict": "incompatible",
                      "reason": "incompatible.runtime.solver",
                      "message": "4 of 4 runs failed."}])
        cat = self._cat_of(BASE)
        v = compat.evaluate(cat, "mfront")
        self.assertEqual(v.verdict, "incompatible")
        self.assertEqual(v.reason, "incompatible.runtime.solver")
        self.assertIn("4 of 4", v.message)
        self.assertTrue(compat.is_guarded(v.reason))

    def test_a_sometimes_works_signature_is_limited(self):
        self._write([{"family": "mfront", "solver": "SolidMechanicsLagrangianFEM",
                      "physics": ["solid-mechanics"], "runs": 5, "pass": 1,
                      "fail": 4, "timeout": 0, "blocked": 0, "stage": "solver",
                      "samples": [],
                      "verdict": "limited", "reason": "limited.runtime.solver",
                      "message": "1 of 5 passed."}])
        v = compat.evaluate(self._cat_of(BASE), "mfront")
        self.assertEqual((v.verdict, v.reason),
                         ("limited", "limited.runtime.solver"))
        self.assertFalse(compat.is_guarded(v.reason))

    def test_other_family_and_builtin_are_not_affected(self):
        self._write([{"family": "mfront", "solver": "SolidMechanicsLagrangianFEM",
                      "physics": ["solid-mechanics"], "runs": 4, "pass": 0,
                      "fail": 4, "timeout": 0, "blocked": 0, "stage": "solver",
                      "samples": [], "verdict": "incompatible",
                      "reason": "incompatible.runtime.solver",
                      "message": ""}])
        cat = self._cat_of(BASE)
        self.assertEqual(compat.evaluate(cat, "builtin").verdict, "compatible")
        # marmot has no learned signature for this solver/physics
        self.assertEqual(compat.evaluate(cat, "marmot").verdict, "compatible")

    def test_a_different_physics_does_not_match(self):
        self._write([{"family": "mfront", "solver": "SolidMechanicsLagrangianFEM",
                      "physics": ["single-phase-flow"], "runs": 4, "pass": 0,
                      "fail": 4, "timeout": 0, "blocked": 0, "stage": "solver",
                      "samples": [], "verdict": "incompatible",
                      "reason": "incompatible.runtime.solver",
                      "message": ""}])
        self.assertEqual(compat.evaluate(self._cat_of(BASE),
                                         "mfront").verdict, "compatible")

    def test_is_guarded_covers_static_and_runtime_tokens(self):
        for r in ("incompatible.solver", "incompatible.marmot-params",
                  "incompatible.mfront-embedded-fracture",
                  "incompatible.marmot-embedded-fracture",
                  "incompatible.runtime.solver", "incompatible.runtime.timeout"):
            self.assertTrue(compat.is_guarded(r), r)
        for r in ("limited.properties", "limited.runtime.solver", "ok", ""):
            self.assertFalse(compat.is_guarded(r), r)

    def _cat_of(self, text):
        p = self.tmp / "obs.xml"
        p.write_text(text)
        return C.build(loader.load(p), sample=p.name, base=p.parent)


def _cat_of_base(tmp, name="obs.xml"):
    p = Path(tmp) / name
    p.write_text(BASE)
    return C.build(loader.load(p), sample=name, base=p.parent)


class TestLearnCompat(unittest.TestCase):
    """scripts/learn_compat.py: matrix → signature rules."""

    def test_learns_refusal_and_limit_from_a_matrix(self):
        import json as _json
        import subprocess
        from scripts import learn_compat as _lc
        self.assertTrue(_lc.LEARNED_FAMILIES == ("marmot", "mfront"))
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            inputs = root / "inputFiles"
            inputs.mkdir()
            (inputs / "a.xml").write_text(BASE)
            matrix = root / "matrix.jsonl"
            rows = ([{"sample": "a.xml", "model_family": "mfront",
                      "status": "fail", "stage": "solver"}] * 4
                    + [{"sample": "a.xml", "model_family": "mfront",
                        "status": "pass"}]
                    + [{"sample": "a.xml", "model_family": "builtin",
                        "status": "fail", "stage": "solver"}] * 4)
            matrix.write_text("".join(_json.dumps(r) + "\n" for r in rows))
            out = root / "compat_observed.json"
            rc = subprocess.call([sys.executable, str(ROOT / "scripts" /
                                  "learn_compat.py"), "--inputs", str(inputs),
                                  "--matrix", str(matrix), "--out", str(out),
                                  "--min-clean", "2", "--min-mixed", "2"],
                                 cwd=str(ROOT))
            self.assertEqual(rc, 0)
            data = _json.loads(out.read_text())
            sigs = {(s["family"], s["verdict"]) for s in data["signatures"]}
            self.assertIn(("mfront", "limited"), sigs)      # 1 pass of 5
            self.assertNotIn(("builtin", "incompatible"), sigs)
            # the engine picks the learned file up
            compat._OBSERVED_FILE = out
            compat._observed_cache.clear()
            try:
                cat = C.build(loader.load(inputs / "a.xml"), sample="a.xml",
                              base=inputs)
                v = compat.evaluate(cat, "mfront")
                self.assertEqual(v.verdict, "limited")
            finally:
                compat._observed_cache.clear()


if __name__ == "__main__":
    unittest.main(verbosity=2)

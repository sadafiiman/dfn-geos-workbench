#!/usr/bin/env python3
"""Extra unit tests closing the workbench coverage gaps.

Run from the workbench root:  python3 tests/test_workbench_extra.py
"""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from workbench import (loader, catalog as C, compat, registries as R,  # noqa: E402
                       descriptors as D, validator, postprocess)

XSD = ROOT.parent / "GEOS" / "src" / "coreComponents" / "schema" / "schema.xsd"


def cat(text, tmp, name="d.xml"):
    p = Path(tmp) / name
    p.write_text(text)
    return C.build(loader.load(p), sample=name, base=Path(tmp))


class TestLoaderExtra(unittest.TestCase):
    def test_params_reversed_attribute_order(self):
        p = Path(tempfile.mkdtemp()) / "d.xml"
        p.write_text('<Problem><Parameters>'
                     '<Parameter value="3.0" name="k"/></Parameters>'
                     '<Constitutive><ElasticIsotropic name="r" '
                     'defaultYoungModulus="$k$"/></Constitutive></Problem>')
        ld = loader.load(p)
        self.assertEqual(ld.params.get("k"), "3.0")

    def test_substitute_variants(self):
        for tok in ("$E$", "$(E)", "${E}"):
            text, unresolved = loader.substitute(f"x={tok}", {"E": "1"})
            self.assertEqual(text, "x=1")
            self.assertEqual(unresolved, [])

    def test_fragment_without_problem(self):
        p = Path(tempfile.mkdtemp()) / "f.xml"
        p.write_text("<Constitutive><ElasticIsotropic name='r'/></Constitutive>")
        ld = loader.load(p)
        self.assertIn("ElasticIsotropic", {e.tag for e in ld.iter("ElasticIsotropic")})

    def test_missing_include_is_non_fatal(self):
        p = Path(tempfile.mkdtemp()) / "d.xml"
        p.write_text('<Problem><Included><File name="./nope.xml"/></Included>'
                     '<Solvers><LaplaceFEM name="x"/></Solvers></Problem>')
        ld = loader.load(p)
        self.assertEqual([f.name for f in ld.files], ["d.xml"])


class TestCatalogExtra(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def test_to_dict_and_cost(self):
        c = cat("<Problem><Mesh><InternalMesh name='m' elementTypes='{ C3D8 }' "
                "xCoords='{0,1}' yCoords='{0,1}' zCoords='{0,1}' nx='{2}' "
                "ny='{2}' nz='{2}' cellBlockNames='{ cb }'/></Mesh>"
                "<Events maxTime='1.0'><PeriodicEvent forceDt='0.5' "
                "target='/Outputs/o'/></Events></Problem>", self.tmp)
        d = c.to_dict()
        self.assertIn("solid_models", d)
        est = C.cost_estimate(c)
        self.assertIn("steps", est)

    def test_external_models_view(self):
        c = cat("<Problem><Constitutive>"
                "<Marmot name='m' model='LinearElastic' "
                "materialProperties='1;0.2'/>"
                "<MFront name='f' library='l.so' behaviour='B'/></Constitutive>"
                "</Problem>", self.tmp)
        self.assertEqual(c.external_models, ["marmot", "mfront"])

    def test_write_catalog(self):
        c = cat("<Problem><Solvers><LaplaceFEM name='x'/></Solvers></Problem>",
                self.tmp)
        out = self.tmp / "c.json"
        C.write_catalog(c, out)
        self.assertTrue(out.is_file())

    def test_load_catalog_helper(self):
        p = self.tmp / "sub" / "d.xml"
        p.parent.mkdir()
        p.write_text("<Problem><Solvers><LaplaceFEM name='x'/></Solvers></Problem>")
        c = C.load_catalog(p, self.tmp)
        self.assertIn("LaplaceFEM", c.solvers)


class TestCompatExtra(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self._isolate_observed()

    def _isolate_observed(self):
        """Assert the static engine here; the learned rules are tested apart."""
        self._obs_file = compat._OBSERVED_FILE
        self._obs_cache = dict(compat._observed_cache)
        compat._OBSERVED_FILE = self.tmp / "no-observed.json"
        compat._observed_cache.clear()
        self.addCleanup(self._restore_observed)

    def _restore_observed(self):
        compat._OBSERVED_FILE = self._obs_file
        compat._observed_cache.clear()
        compat._observed_cache.update(self._obs_cache)

    def test_unknown_family(self):
        c = cat("<Problem/>", self.tmp)
        self.assertEqual(compat.evaluate(c, "nope").verdict, "incompatible")

    def test_wrapper_limited(self):
        text = ("<Problem><Solvers><SolidMechanicsLagrangianFEM name='s'/>"
                "</Solvers><Constitutive>"
                "<PorousElasticIsotropicCarmanKozenyPermeability name='p' "
                "solidModelName='rock'/>"
                "<ElasticIsotropic name='rock' defaultYoungModulus='1e9' "
                "defaultPoissonRatio='0.2'/></Constitutive></Problem>")
        r = compat.evaluate(cat(text, self.tmp), "marmot")
        self.assertEqual(r.verdict, "limited")

    def test_physics_limited(self):
        text = ("<Problem><Solvers><SolidMechanicsLagrangianFEM name='s'/>"
                "</Solvers><Constitutive>"
                "<ElasticIsotropic name='rock' defaultYoungModulus='1e9' "
                "defaultPoissonRatio='0.2'/></Constitutive></Problem>")
        c = cat(text, self.tmp)
        m = D.ModelDescriptor(id="X", family="marmot",
                              required_physics=["poromechanics"])
        r = compat.evaluate(c, "marmot", m)
        self.assertEqual(r.verdict, "limited")

    def test_properties_limited(self):
        text = ("<Problem><Solvers><SolidMechanicsLagrangianFEM name='s'/>"
                "</Solvers><Constitutive>"
                "<ElasticIsotropic name='rock' defaultYoungModulus='1e9' "
                "defaultPoissonRatio='0.2'/></Constitutive></Problem>")
        m = D.ModelDescriptor(id="VONMISES", family="marmot")
        r = compat.evaluate(cat(text, self.tmp), "marmot", m)
        self.assertEqual(r.reason, "limited.properties")

    def test_allow_reason(self):
        self.assertTrue(compat.is_allowed_reason(
            "incompatible.fluid-only", {"incompatible.fluid-only"}))
        self.assertFalse(compat.is_allowed_reason("x", set()))

    def test_parse_error_incompatible(self):
        c = cat("<Problem><Mesh></Problem>", self.tmp)
        r = compat.evaluate(c, "builtin")
        self.assertEqual(r.verdict, "incompatible")


class TestRegistriesExtra(unittest.TestCase):
    def test_parse_schema(self):
        if not XSD.is_file():
            self.skipTest("no schema")
        elements, types = R.parse_schema(XSD)
        self.assertIn("ElasticIsotropic", elements)
        self.assertTrue(any("defaultYoungModulus" == a[0]
                            for a in types.get(elements["ElasticIsotropic"], [])))

    def test_marmot_from_prefix(self):
        tmp = Path(tempfile.mkdtemp()) / "include" / "Marmot"
        tmp.mkdir(parents=True)
        (tmp / "B4.h").write_text("// header")
        (tmp / "MarmotUtils.h").write_text("// util")   # filtered out
        reg = R.marmot_registry(tmp.parent.parent)
        ids = {d.id for d in reg}
        self.assertIn("B4", ids)
        self.assertNotIn("MARMOTUTILS", ids)

    def test_mfront_from_libs(self):
        tmp = Path(tempfile.mkdtemp())
        (tmp / "libHoekBrownC2.so").write_bytes(b"\x7fELF")
        (tmp / "libTFELMath.so").write_bytes(b"\x7fELF")   # filtered
        reg = R.mfront_registry([tmp])
        ids = {d.id for d in reg}
        self.assertIn("HoekBrownC2", ids)
        self.assertNotIn("TFELMath", ids)

    def test_unified_and_index(self):
        reg = R.unified_registry(marmot_prefix=None)
        self.assertTrue(reg)
        idx = R.index_by_id(reg)
        self.assertIn("LinearElastic", idx)

    def test_validate_descriptor_errors(self):
        self.assertTrue(D.validate_descriptor({"family": "builtin"}))
        self.assertTrue(D.validate_descriptor(
            {"id": "x", "family": "bad", "parameters": []}))


class TestValidatorExtra(unittest.TestCase):
    SOLID = ("<Problem><Solvers><SolidMechanicsLagrangianFEM name='s'/>"
             "</Solvers><Constitutive><ElasticIsotropic name='rock' "
             "defaultYoungModulus='1e9' defaultPoissonRatio='0.2'/>"
             "</Constitutive></Problem>")

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def test_missing_param_warning(self):
        reg = [D.ModelDescriptor(id="M", family="marmot",
                                 parameters=[D.Param(name="E", required=True,
                                                     default="")])]
        rep = validator.validate(cat(self.SOLID, self.tmp), "marmot",
                                 registry=reg,
                                 assignments={"r": {"backend": "marmot",
                                                    "model": "M",
                                                    "properties": ""}})
        self.assertTrue(any(i.code == "param.missing" for i in rep.issues))

    def test_no_model_warning(self):
        rep = validator.validate(cat(self.SOLID, self.tmp), "marmot",
                                 assignments={"r": {"backend": "marmot"}})
        self.assertTrue(any(i.code == "model.none" for i in rep.issues))

    def test_report_to_dict(self):
        rep = validator.validate(cat(self.SOLID, self.tmp), "builtin")
        self.assertIn("ok", rep.to_dict())


class TestPostprocessExtra(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def test_unparseable(self):
        (self.tmp / "bad.vtu").write_text("<VTKFile><nope>")
        info = postprocess.inspect(self.tmp)
        self.assertTrue(info.errors)

    def test_required_field_missing(self):
        (self.tmp / "a.vtu").write_text(
            '<?xml version="1.0"?><VTKFile><UnstructuredGrid><Piece>'
            '<PointData><DataArray Name="pressure"/></PointData>'
            '</Piece></UnstructuredGrid></VTKFile>')
        res = postprocess.validate(self.tmp, required=["displacement"])
        self.assertFalse(res["ok"])

    def test_appended_raw_is_stripped(self):
        (self.tmp / "a.vtu").write_text(
            '<?xml version="1.0"?><VTKFile><Piece>'
            '<PointData><DataArray Name="u"/></PointData>'
            '<AppendedData encoding="raw">\x00\x01\x02binary</AppendedData>'
            '</Piece></VTKFile>')
        info = postprocess.inspect(self.tmp)
        self.assertIn("u", info.fields)


class TestMisc(unittest.TestCase):
    def test_builtin_registry_missing_path(self):
        self.assertEqual(R.builtin_registry("/no/such/schema.xsd"), [])

    def test_loader_unreadable_file(self):
        tmp = Path(tempfile.mkdtemp())
        p = tmp / "d.xml"
        p.write_text("<Problem><Included><File name='./b.xml'/></Included></Problem>")
        b = tmp / "b.xml"
        b.write_text("<Problem/>")
        b.chmod(0o000)
        try:
            ld = loader.load(p)
            self.assertIsNotNone(ld.tree)
        finally:
            b.chmod(0o644)

    def test_compat_wrapper_without_solid_ref(self):
        text = ("<Problem><Solvers><SolidMechanicsLagrangianFEM name='s'/>"
                "</Solvers><Constitutive>"
                "<ElasticIsotropic name='rock' defaultYoungModulus='1e9' "
                "defaultPoissonRatio='0.2'/>"
                "<PorousElasticIsotropic name='p'/></Constitutive></Problem>")
        tmp = Path(tempfile.mkdtemp())
        r = compat.evaluate(cat(text, tmp), "marmot")
        self.assertIn(r.verdict, ("compatible", "limited"))

    def test_validator_mfront_with_library(self):
        text = ("<Problem><Solvers><SolidMechanicsLagrangianFEM name='s'/>"
                "</Solvers><Constitutive>"
                "<ElasticIsotropic name='rock' defaultYoungModulus='1e9' "
                "defaultPoissonRatio='0.2'/></Constitutive></Problem>")
        tmp = Path(tempfile.mkdtemp())
        reg = [D.ModelDescriptor(id="B", family="mfront",
                                 parameters=[D.Param(name="YoungModulus")])]
        rep = validator.validate(cat(text, tmp), "mfront", registry=reg,
                                 assignments={"rock": {
                                     "backend": "mfront", "library": "l.so",
                                     "behaviour": "B",
                                     "properties": "YoungModulus:1"}})
        self.assertTrue(rep.ok)

    def test_cost_estimate_bad_numbers(self):
        tmp = Path(tempfile.mkdtemp())
        c = cat("<Problem><Events maxTime='abc'><PeriodicEvent forceDt='x'/>"
                "</Events></Problem>", tmp)
        est = C.cost_estimate(c)
        self.assertEqual(est["steps"], 0)


class TestCompatBranches(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self._isolate_observed()

    _isolate_observed = TestCompatExtra._isolate_observed
    _restore_observed = TestCompatExtra._restore_observed

    def test_external_missing_data(self):
        text = ('<Problem><Solvers><SolidMechanicsLagrangianFEM name="s"/>'
                '</Solvers><Mesh><VTKMesh name="m" file="gone.vtm"/></Mesh>'
                '<Constitutive><ElasticIsotropic name="r" '
                'defaultYoungModulus="1e9" defaultPoissonRatio="0.2"/>'
                '</Constitutive></Problem>')
        r = compat.evaluate(cat(text, self.tmp), "marmot")
        self.assertEqual(r.reason, "inputs.missing-data")

    def test_external_no_replaceable_solid(self):
        text = ("<Problem><Solvers><SolidMechanicsLagrangianFEM name='s'/>"
                "</Solvers><Constitutive>"
                "<DamageElasticIsotropic name='r'/></Constitutive></Problem>")
        r = compat.evaluate(cat(text, self.tmp), "marmot")
        self.assertEqual(r.reason, "incompatible.solid")

    def test_hydrofracture_is_limited(self):
        text = ("<Problem><Solvers><Hydrofracture name='h'/></Solvers>"
                "<Constitutive><ElasticIsotropic name='r' "
                "defaultYoungModulus='1e9' defaultPoissonRatio='0.2'/>"
                "</Constitutive></Problem>")
        r = compat.evaluate(cat(text, self.tmp), "marmot")
        self.assertEqual(r.verdict, "limited")

    def test_registered_marmot_without_spec_is_incompatible(self):
        text = ("<Problem><Solvers><SolidMechanicsLagrangianFEM name='s'/>"
                "</Solvers><Constitutive><ElasticIsotropic name='rock' "
                "defaultYoungModulus='1e9' defaultPoissonRatio='0.2'/>"
                "</Constitutive></Problem>")
        model = D.ModelDescriptor(id="B4", family="marmot",
                                  source="marmot/registered")
        r = compat.evaluate(cat(text, self.tmp), "marmot", model)
        self.assertEqual(r.verdict, "incompatible")
        self.assertEqual(r.reason, "incompatible.marmot-params")


class TestValidatorBranches(unittest.TestCase):
    SOLID = ("<Problem><Solvers><SolidMechanicsLagrangianFEM name='s'/>"
             "</Solvers><Constitutive><ElasticIsotropic name='rock' "
             "defaultYoungModulus='1e9' defaultPoissonRatio='0.2'/>"
             "</Constitutive></Problem>")

    def test_single_model_range(self):
        tmp = Path(tempfile.mkdtemp())
        reg = [D.ModelDescriptor(id="M", family="marmot",
                                 parameters=[D.Param(name="E", min=0, max=10)])]
        rep = validator.validate(cat(self.SOLID, tmp), "marmot", registry=reg,
                                 model="M", properties={"E": "99"})
        self.assertFalse(rep.ok)

    def test_single_model_unknown(self):
        tmp = Path(tempfile.mkdtemp())
        rep = validator.validate(cat(self.SOLID, tmp), "marmot",
                                 registry=[], model="Nope")
        self.assertFalse(rep.ok)


class TestRegistryBranches(unittest.TestCase):
    def test_mfront_non_elastic_catalog(self):
        class B:
            name = "HoekBrownC2"
            properties = ("YoungModulus",)
            elastic = False
        reg = R.mfront_registry(behaviours={"HoekBrownC2": B})
        d = next(x for x in reg if x.id == "HoekBrownC2")
        self.assertEqual(d.strain, "")
        self.assertNotIn("elastic", d.notes)

    def test_builtin_guess_units(self):
        if not XSD.is_file():
            self.skipTest("no schema")
        reg = R.builtin_registry(XSD)
        ei = next(d for d in reg if d.id == "ElasticIsotropic")
        dens = next(p for p in ei.parameters if p.name == "defaultDensity")
        self.assertEqual(dens.unit, "kg/m^3")


if __name__ == "__main__":
    unittest.main(verbosity=2)

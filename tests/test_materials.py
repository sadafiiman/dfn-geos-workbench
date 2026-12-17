#!/usr/bin/env python3
"""Material-library module tests (panel.materials).

Covers the MFront/MGIS + Marmot support added in the Task-2 extension:
behaviour-source parsing and pre-flight checks, MTest deck generation
(OpenGeoSys Hoek–Brown skeleton), the GEOS external-model XML section and
deck injection (comments preserved, idempotent placement), MGIS↔TFEL
version pairing, toolchain detection against a fake PATH, and the
compilation command the panel builds.

Run from the workbench root:  python3 tests/test_materials.py
"""
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from panel import materials as MAT  # noqa: E402

# Stub executables below are POSIX shell scripts; skip those tests on
# Windows (the CI runs this module on windows-latest too) — the Windows
# naming/layout cases are covered by the platform-neutral tests instead.
_POSIX = os.name != "nt"

_HB_SOURCE = """// SPDX-License-Identifier: BSD-3-Clause
@Author test;
@DSL Implicit;
@Behaviour HoekBrownC2;
@Algorithm NewtonRaphson;
@Brick StandardElasticity;
@MaterialProperty stress sigma_ci;
@StateVariable real lam;
"""


class BehaviourNameTests(unittest.TestCase):
    def test_name_from_source(self):
        self.assertEqual(MAT.behaviour_name(_HB_SOURCE), "HoekBrownC2")

    def test_missing_declaration_raises(self):
        with self.assertRaises(ValueError):
            MAT.behaviour_name("// not an mfront file\nint main(){}")

    def test_check_source_flags_empty_file(self):
        issues = MAT.check_source("")
        self.assertTrue(any("Behaviour" in i for i in issues))
        self.assertTrue(any("MFront" in i for i in issues))

    def test_check_source_passes_real_source(self):
        self.assertEqual(MAT.check_source(_HB_SOURCE), [])


class BehaviourPropertyTests(unittest.TestCase):
    """A behaviour describes itself: which properties it needs, and their kind."""

    SOURCE = """@DSL Implicit;
@Behaviour MyModel;
@Brick StandardElasticity;
@RequireStiffnessTensor<UnAltered>;
@MaterialProperty stress sigma_ci;
sigma_ci.setEntryName("UniaxialCompressiveStrengthF");
@MaterialProperty real a;
@MaterialProperty real lodeT;
lodeT.setGlossaryName("TransitionAngle");
"""

    def test_declared_properties_use_the_deck_names(self):
        props = MAT.behaviour_properties(self.SOURCE)
        self.assertEqual(props, [("UniaxialCompressiveStrengthF", "stress"),
                                 ("a", "real"),
                                 ("TransitionAngle", "real"),
                                 ("YoungModulus", "stress"),
                                 ("PoissonRatio", "real")])

    def test_stress_kind_comes_from_the_declaration(self):
        kinds = {n: k for n, k in MAT.behaviour_properties(self.SOURCE)}
        self.assertEqual(kinds["UniaxialCompressiveStrengthF"], "stress")
        self.assertEqual(kinds["a"], "real")

    def test_no_stiffness_requirement_means_no_e_nu(self):
        src = self.SOURCE.replace("@RequireStiffnessTensor<UnAltered>;\n", "")
        self.assertEqual([n for n, _k in MAT.behaviour_properties(src)],
                         ["UniaxialCompressiveStrengthF", "a",
                          "TransitionAngle"])

    def test_the_real_behaviours_describe_themselves(self):
        src = Path(MAT.__file__).parent.parent / "materials" / "hoek_brown" / \
            "HoekBrownC2.mfront"
        if not src.is_file():
            self.skipTest("Hoek-Brown source not fetched")
        props = dict(MAT.behaviour_properties(src.read_text(errors="ignore")))
        self.assertEqual(props["UniaxialCompressiveStrengthF"], "stress")
        self.assertEqual(props["TransitionAngle"], "real")

    def test_required_properties_lookup(self):
        with tempfile.TemporaryDirectory() as tmp:
            # built-in catalog entry
            self.assertEqual(
                [n for n, _k in MAT.behaviour_required_properties(
                    "IsotropicLinearElasticity", Path(tmp))],
                ["YoungModulus", "PoissonRatio"])
            # unknown: the panel must not invent a requirement
            self.assertIsNone(
                MAT.behaviour_required_properties("NoSuchBehaviour", Path(tmp)))


class MTestDeckTests(unittest.TestCase):
    def test_deck_contains_behaviour_and_properties(self):
        deck = MAT.mtest_deck("MyBehaviour", "/tmp/libMyBehaviour.so",
                              {"YoungModulus": "1e10"})
        self.assertIn("@Behaviour<generic> '/tmp/libMyBehaviour.so' "
                      "'MyBehaviour';", deck)
        self.assertIn("@MaterialProperty<constant> 'YoungModulus' 1e10;",
                      deck)
        self.assertIn("@ExternalStateVariable 'Temperature'", deck)
        self.assertIn("@Times{0., 'tmax' in 100};", deck)

    def test_tmax_declared_before_use(self):
        deck = MAT.mtest_deck("B", "lib.so", {})
        self.assertLess(deck.index("@Real 'tmax'"),
                        deck.index("@ImposedStrain 'EXX'"))

    def test_imposed_strain_uses_a_declared_variable(self):
        # MTest imposed-strain values are numbers or declared @Real
        # variables (the OpenGeoSys benchmark decks use @Real 'em') — a
        # quoted float literal would be parsed as an unknown variable name.
        deck = MAT.mtest_deck("B", "lib.so", {}, strain="5e-3")
        self.assertIn("@Real 'em' 5e-3;", deck)
        self.assertIn("'tmax' : 'em'", deck)

    def test_hoek_brown_deck_matches_ogs_benchmark(self):
        deck = MAT.hoek_brown_mtest("lib/libHoekBrownC2.so")
        self.assertIn("'HoekBrownC2'", deck)
        self.assertIn("'UniaxialCompressiveStrengthF' 30.;", deck)
        self.assertIn("'CurveFittingParameterF' 4.3;", deck)
        self.assertIn("'TransitionAngle' 28;", deck)

    def test_hoek_brown_deck_is_hydrostatic_with_substeps(self):
        # the load path OGS validates (all three strains ramp) and the
        # sub-stepping the model needs
        deck = MAT.hoek_brown_mtest("lib/libHoekBrownC2.so")
        self.assertIn("@MaximumNumberOfSubSteps 10;", deck)
        for comp in ("EXX", "EYY", "EZZ"):
            self.assertIn(f"@ImposedStrain '{comp}' {{0 : 0, 'tmax' : 'em'}};",
                          deck)

    def test_mtest_deck_imposed_selection(self):
        deck = MAT.mtest_deck("B", "libB.so", {}, imposed=("EXX",))
        self.assertIn("@ImposedStrain 'EXX' {0 : 0, 'tmax' : 'em'};", deck)
        self.assertIn("@ImposedStrain 'EYY' {0 : 0, 'tmax' : 0};", deck)
        self.assertNotIn("@MaximumNumberOfSubSteps", deck)


class BehaviourLibraryLocatorTests(unittest.TestCase):
    def test_prefers_name_match_then_falls_back_to_src_library(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # MFront --obuild default name inside src/
            srcdir = root / "src"
            srcdir.mkdir()
            (srcdir / "libBehaviour.so").write_text("x")
            self.assertEqual(MAT.find_behaviour_library([root], "HoekBrownC2"),
                             str(srcdir / "libBehaviour.so"))
            # a name match wins when both are present
            (root / "libHoekBrownC2.so").write_text("x")
            self.assertEqual(MAT.find_behaviour_library([root], "HoekBrownC2"),
                             str(root / "libHoekBrownC2.so"))

    def test_returns_empty_when_absent(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(MAT.find_behaviour_library([tmp], "Nope"), "")


class GeosSnippetTests(unittest.TestCase):
    def test_snippet_is_valid_xml_and_carries_attributes(self):
        xml = MAT.geos_solid_snippet("HoekBrownC2", "lib/libHoekBrownC2.so",
                                     {"YoungModulus": "1e10",
                                      "PoissonRatio": "0.2"},
                                     material_name="rock_hb")
        frag = ET.fromstring(xml)
        self.assertEqual(frag.tag, "MFront")
        self.assertEqual(frag.get("behaviour"), "HoekBrownC2")
        self.assertEqual(frag.get("library"), "lib/libHoekBrownC2.so")
        self.assertEqual(frag.get("name"), "rock_hb")
        # GEOS-idiomatic attributes, semicolon-separated property list
        self.assertEqual(frag.get("materialProperties"),
                         "YoungModulus:1e10;PoissonRatio:0.2")

    def test_snippet_matches_the_geos_adapter_contract(self):
        """The XML the panel generates must be what MFrontSolidModel.cpp reads:
        <MFront name library behaviour materialProperties="Name:value;..."/>"""
        xml = MAT.geos_solid_snippet("B", "/opt/lib/libB.so", {})
        self.assertIn("<MFront", xml)
        self.assertNotIn("<MaterialProperties>", xml)
        self.assertIn('name="mfront_B"', xml)

    def test_default_material_name_derived_from_behaviour(self):
        frag = ET.fromstring(
            MAT.geos_solid_snippet("MyModel", "libMyModel.so"))
        self.assertEqual(frag.get("name"), "mfront_MyModel")

    def test_marmot_snippet_contract(self):
        xml = MAT.marmot_solid_snippet("LinearElastic", [1.0e10, 0.2],
                                       material_name="rock")
        frag = ET.fromstring(xml)
        self.assertEqual(frag.tag, "Marmot")
        self.assertEqual(frag.get("name"), "rock")
        self.assertEqual(frag.get("model"), "LinearElastic")
        self.assertEqual(frag.get("materialProperties"), "10000000000.0;0.2")


class InjectTests(unittest.TestCase):
    _DECK = """<?xml version="1.0"?>
<Problem>
  <!-- existing deck comment -->
  <Constitutive>
    <ElasticIsotropic name="matrix" youngsModulus="1e9"/>
  </Constitutive>
</Problem>"""

    def test_injection_appends_to_constitutive(self):
        out = MAT.inject_solid_model(
            self._DECK, MAT.geos_solid_snippet("B", "libB.so"))
        root = ET.fromstring(out)
        constitutive = root.find("Constitutive")
        names = [child.tag for child in constitutive]
        self.assertEqual(names, ["ElasticIsotropic", "MFront"])

    def test_injection_preserves_comments(self):
        out = MAT.inject_solid_model(
            self._DECK, MAT.geos_solid_snippet("B", "libB.so"))
        self.assertIn("existing deck comment", out)

    def test_injection_creates_missing_constitutive_block(self):
        deck = "<Problem><NumericalMethods/></Problem>"
        out = MAT.inject_solid_model(deck,
                                     MAT.geos_solid_snippet("B", "l.so"))
        root = ET.fromstring(out)
        self.assertIsNotNone(root.find("Constitutive/MFront"))


class PrefixLibraryTests(unittest.TestCase):
    def test_lists_behaviour_libraries_and_filters_support_libs(self):
        with tempfile.TemporaryDirectory() as tmp:
            libdir = Path(tmp) / "lib"
            libdir.mkdir(parents=True)
            for name in ("libTFELMath.so", "libMGISBehaviour.so",
                         "libMarmotCore.so", "libmfront.so",
                         "libIsotropicHardening.so",
                         "libHoekBrownC2.so"):
                (libdir / name).write_text("x")
            with mock.patch.object(MAT, "_candidate_prefixes",
                                   lambda: [Path(tmp)]):
                found = dict(MAT.list_prefix_libraries())
            self.assertIn("IsotropicHardening", found)
            self.assertIn("HoekBrownC2", found)
            self.assertNotIn("TFELMath", found)
            self.assertNotIn("MGISBehaviour", found)
            self.assertNotIn("MarmotCore", found)

    def test_empty_prefix(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(MAT, "_candidate_prefixes",
                                   lambda: [Path(tmp)]):
                self.assertEqual(MAT.list_prefix_libraries(), [])

    def test_lists_windows_dll_behaviours(self):
        with tempfile.TemporaryDirectory() as tmp:
            libdir = Path(tmp) / "lib"
            libdir.mkdir(parents=True)
            for name in ("TFELMath.dll", "MGISBehaviour.dll", "MarmotCore.dll",
                         "Plasticity.dll", "libHoekBrownC2.dylib"):
                (libdir / name).write_text("x")
            with mock.patch.object(MAT, "_candidate_prefixes",
                                   lambda: [Path(tmp)]):
                found = dict(MAT.list_prefix_libraries())
            self.assertIn("Plasticity", found)
            self.assertIn("HoekBrownC2", found)
            self.assertNotIn("TFELMath", found)
            self.assertNotIn("MGISBehaviour", found)
            self.assertNotIn("MarmotCore", found)


class PairingTests(unittest.TestCase):
    def test_known_pairs(self):
        self.assertEqual(MAT.TFEL_MGIS_PAIRING["5.1"], "3.1")
        self.assertEqual(MAT.TFEL_MGIS_PAIRING["4.2"], "2.2")

    def test_environment_reports_expected_mgis(self):
        env = MAT.detect_environment(ttl=0)
        self.assertEqual(env["expected_mgis"],
                         MAT.TFEL_MGIS_PAIRING.get(
                             ".".join(env["mfront_version"].split(".")[:2]),
                             ""))


class DetectionTests(unittest.TestCase):
    """The prefix scan is isolated with mock.patch so the tests do not pick
    up a real TFEL install in ~/.local or /usr/local."""

    def _fake_tool(self, bindir: Path, name: str) -> Path:
        exe = bindir / name
        exe.write_text("#!/bin/sh\nexit 0\n")
        exe.chmod(exe.stat().st_mode | stat.S_IEXEC)
        return exe

    def test_find_mfront_empty_when_absent(self):
        with tempfile.TemporaryDirectory() as tmp:
            empty = Path(tmp) / "empty"
            empty.mkdir()
            old = os.environ.get("PATH", "")
            try:
                os.environ["PATH"] = str(empty)
                with mock.patch.object(MAT, "_candidate_prefixes",
                                       lambda: [Path(tmp) / "nope"]):
                    self.assertEqual(MAT.find_mfront(""), "")
                    self.assertEqual(MAT.find_mtest(""), "")
            finally:
                os.environ["PATH"] = old

    def test_find_mfront_accepts_windows_exe_suffix(self):
        """Windows installs use `mfront-5.1.0.exe`; the glob must match it."""
        with tempfile.TemporaryDirectory() as tmp:
            bindir = Path(tmp) / "bin"
            bindir.mkdir()
            (bindir / "mfront-5.1.0.exe").write_text("")
            (bindir / "mtest-5.1.0.exe").write_text("")
            old = os.environ.get("PATH", "")
            try:
                os.environ["PATH"] = str(bindir)
                with mock.patch.object(MAT, "_candidate_prefixes",
                                       lambda: [Path(tmp) / "missing"]), \
                        mock.patch("panel.materials.os.access",
                                   lambda *a, **k: True):
                    found = MAT.find_mfront("")
                    self.assertEqual(Path(found).name, "mfront-5.1.0.exe")
                    self.assertEqual(Path(MAT.find_mtest(found)).name,
                                     "mtest-5.1.0.exe")
            finally:
                os.environ["PATH"] = old

    @unittest.skipUnless(_POSIX, "POSIX shell stub executable")
    def test_find_mfront_sees_versioned_sibling(self):
        with tempfile.TemporaryDirectory() as tmp:
            bindir = Path(tmp) / "bin"
            bindir.mkdir()
            self._fake_tool(bindir, "mtest-5.1.0")
            self._fake_tool(bindir, "mfront-5.1.0")
            old = os.environ.get("PATH", "")
            try:
                os.environ["PATH"] = str(bindir)
                found = MAT.find_mfront("")
                # mtest is found through the same versioned sibling logic
                # (assert while the temporary PATH is still in effect)
                self.assertEqual(Path(found).name, "mfront-5.1.0")
                self.assertEqual(Path(MAT.find_mtest(found)).name,
                                 "mtest-5.1.0")
            finally:
                os.environ["PATH"] = old

    @unittest.skipUnless(_POSIX, "POSIX shell stub executable")
    def test_find_mfront_scans_install_prefix_without_env(self):
        """The panel may not have sourced env.sh — the prefix still counts."""
        with tempfile.TemporaryDirectory() as tmp:
            prefix = Path(tmp) / "prefix"
            (prefix / "bin").mkdir(parents=True)
            self._fake_tool(prefix / "bin", "mfront-5.1.0")
            self._fake_tool(prefix / "bin", "mtest-5.1.0")
            old = os.environ.get("PATH", "")
            try:
                os.environ["PATH"] = str(Path(tmp) / "nowhere")
                with mock.patch.object(MAT, "_candidate_prefixes",
                                       lambda: [prefix]):
                    found = MAT.find_mfront("")
                    self.assertEqual(Path(found).name, "mfront-5.1.0")
                    self.assertEqual(Path(MAT.find_mtest(found)).name,
                                     "mtest-5.1.0")
            finally:
                os.environ["PATH"] = old

    def test_detect_marmot_env_and_prefix(self):
        with tempfile.TemporaryDirectory() as tmp:
            inc = Path(tmp) / "include" / "Marmot"
            inc.mkdir(parents=True)
            self.assertEqual(MAT.detect_marmot(tmp), tmp)
            old = os.environ.get("MARMOT_INSTALL_DIR")
            try:
                os.environ["MARMOT_INSTALL_DIR"] = tmp
                self.assertEqual(MAT.detect_marmot(""), tmp)
            finally:
                if old is None:
                    os.environ.pop("MARMOT_INSTALL_DIR", None)
                else:
                    os.environ["MARMOT_INSTALL_DIR"] = old

    def test_detect_marmot_missing(self):
        """A missing explicit dir stays missing — with the standard-prefix
        fallbacks isolated, so a real install on the test machine (e.g.
        ~/.local) cannot make this pass for the wrong reason."""
        with tempfile.TemporaryDirectory() as tmp:
            old = os.environ.pop("MARMOT_INSTALL_DIR", None)
            try:
                with mock.patch("panel.materials.Path.home",
                                staticmethod(lambda: Path(tmp))):
                    self.assertEqual(MAT.detect_marmot("/nonexistent-xyz"), "")
            finally:
                if old is not None:
                    os.environ["MARMOT_INSTALL_DIR"] = old

    def test_detect_marmot_windows_dll(self):
        with tempfile.TemporaryDirectory() as tmp:
            bindir = Path(tmp) / "bin"
            bindir.mkdir(parents=True)
            (bindir / "MarmotCore.dll").write_text("x")
            self.assertEqual(MAT.detect_marmot(tmp), tmp)

    def test_site_packages_hint_windows_layout(self):
        with tempfile.TemporaryDirectory() as tmp:
            ver = MAT._python_version(sys.executable)
            sp = Path(tmp) / "Lib" / f"python{ver}" / "site-packages"
            sp.mkdir(parents=True)
            old = os.environ.get("TFELHOME")
            try:
                os.environ["TFELHOME"] = tmp
                self.assertIn(str(sp), MAT._site_packages_hints(sys.executable))
            finally:
                if old is None:
                    os.environ.pop("TFELHOME", None)
                else:
                    os.environ["TFELHOME"] = old

    def test_tfel_env_prepends_prefix_bin_to_path(self):
        """Windows resolves DLLs via PATH; the prefix bin must be first."""
        with tempfile.TemporaryDirectory() as tmp:
            prefix = Path(tmp)
            (prefix / "bin").mkdir()
            (prefix / "lib").mkdir()
            with mock.patch.object(MAT, "_candidate_prefixes",
                                   lambda: [prefix]):
                env = MAT._tfel_env()
            self.assertTrue(env["PATH"].startswith(str(prefix / "bin")))
            self.assertTrue(env["LD_LIBRARY_PATH"].startswith(
                str(prefix / "lib")))

    def test_site_packages_hint_from_tfelhome(self):
        with tempfile.TemporaryDirectory() as tmp:
            ver = MAT._python_version(sys.executable)
            sp = Path(tmp) / "lib" / f"python{ver}" / "site-packages"
            sp.mkdir(parents=True)
            old = os.environ.get("TFELHOME")
            try:
                os.environ["TFELHOME"] = tmp
                self.assertIn(str(sp), MAT._site_packages_hints(sys.executable))
                env = MAT._mgis_env(sys.executable)
                self.assertTrue(env["PYTHONPATH"].startswith(str(sp)))
            finally:
                if old is None:
                    os.environ.pop("TFELHOME", None)
                else:
                    os.environ["TFELHOME"] = old

    def test_python_version_of_current_interpreter(self):
        self.assertRegex(MAT._python_version(sys.executable), r"^\d+\.\d+$")

    def test_tfel_env_injects_library_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            prefix = Path(tmp)
            (prefix / "lib").mkdir()
            with mock.patch.object(MAT, "_candidate_prefixes",
                                   lambda: [prefix]):
                env = MAT._tfel_env()
            self.assertTrue(env["LD_LIBRARY_PATH"].startswith(
                str(prefix / "lib")))

    @unittest.skipUnless(_POSIX, "POSIX shell stub executable")
    def test_run_mtest_passes_and_reports(self):
        with tempfile.TemporaryDirectory() as tmp:
            mtest = Path(tmp) / "mtest"
            mtest.write_text("#!/bin/sh\necho converged\nexit 0\n")
            mtest.chmod(mtest.stat().st_mode | stat.S_IEXEC)
            deck = Path(tmp) / "d.mtest"
            deck.write_text("@Behaviour<generic> 'lib.so' 'B';")
            res = MAT.run_mtest(str(mtest), deck)
            self.assertTrue(res["ok"])
            self.assertIn("converged", res["log"])
            self.assertIn("d.mtest", res["cmd"])

    @unittest.skipUnless(_POSIX, "POSIX shell stub executable")
    def test_run_mtest_reports_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            mtest = Path(tmp) / "mtest"
            mtest.write_text("#!/bin/sh\necho boom >&2\nexit 3\n")
            mtest.chmod(mtest.stat().st_mode | stat.S_IEXEC)
            deck = Path(tmp) / "d.mtest"
            deck.write_text("x")
            res = MAT.run_mtest(str(mtest), deck)
            self.assertFalse(res["ok"])
            self.assertIn("boom", res["log"])


class CompileCommandTests(unittest.TestCase):
    @unittest.skipUnless(_POSIX, "POSIX shell stub executable")
    def test_compile_runs_generic_interface_and_finds_library(self):
        """Full round trip against a stub mfront that 'compiles' a file."""
        with tempfile.TemporaryDirectory() as tmp:
            bindir = Path(tmp) / "bin"
            bindir.mkdir()
            fake = bindir / "mfront"
            fake.write_text(
                "#!/bin/sh\n"
                "for a in \"$@\"; do :; done\n"
                "mkdir -p src\n"
                "printf 'lib' > libHoekBrownC2.so\n"
                "exit 0\n")
            fake.chmod(fake.stat().st_mode | stat.S_IEXEC)
            src = Path(tmp) / "HoekBrownC2.mfront"
            src.write_text(_HB_SOURCE)
            out = Path(tmp) / "out"
            res = MAT.compile_behaviour(str(fake), src, out)
            self.assertTrue(res["ok"], res["log"])
            self.assertEqual(res["behaviour"], "HoekBrownC2")
            self.assertEqual([Path(p).name for p in res["libraries"]],
                             ["libHoekBrownC2.so"])

    def test_compile_reports_missing_behaviour_declaration(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "bad.mfront"
            src.write_text("nothing here")
            res = MAT.compile_behaviour("/bin/true", src, Path(tmp) / "o")
            self.assertFalse(res["ok"])
            self.assertIn("@Behaviour", res["log"])


class HoekBrownTests(unittest.TestCase):
    def test_constants_point_at_the_ogs_model(self):
        self.assertEqual(MAT.HOEK_BROWN["behaviour"], "HoekBrownC2")
        self.assertTrue(MAT.HOEK_BROWN["source_url"].endswith(
            "MaterialLib/SolidModels/MFront/HoekBrownC2.mfront"))
        self.assertIn("BSD-3-Clause", MAT.HOEK_BROWN["license"])

    def test_geos_property_string_converts_mpa_to_pa(self):
        s = MAT.hoek_brown_properties_string()
        # the OGS benchmark is MPa-based; a GEOS deck is SI (Pa)
        self.assertIn("UniaxialCompressiveStrengthF:30000000", s)
        self.assertIn("UniaxialCompressiveStrengthG:30000000", s)
        self.assertIn("YoungModulus:10000000000", s)
        self.assertIn("TransitionAngle:28", s)      # dimensionless, unchanged

    def test_geos_property_string_can_drop_the_stiffness(self):
        s = MAT.hoek_brown_properties_string(exclude_elastic=True)
        self.assertNotIn("YoungModulus", s)
        self.assertNotIn("PoissonRatio", s)
        self.assertIn("UniaxialCompressiveStrengthF:30000000", s)

    def test_mtest_keeps_the_raw_ogs_values(self):
        # the MTest deck reproduces the OGS benchmark verbatim (MPa)
        deck = MAT.hoek_brown_mtest("lib/libHoekBrownC2.so")
        self.assertIn("'UniaxialCompressiveStrengthF' 30.;", deck)

    def test_presence_and_root_layout(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            self.assertIsNone(MAT.hoek_brown_present(home))
            d = MAT.hoek_brown_source_dir(home)
            d.mkdir(parents=True)
            src = d / MAT.HOEK_BROWN["source_name"]
            src.write_text(_HB_SOURCE)
            self.assertEqual(MAT.hoek_brown_present(home), src)
            self.assertEqual(MAT.materials_root(home), home / "materials")


class BackendResolutionTests(unittest.TestCase):
    """auto | native | docker resolution (the Windows route is docker)."""

    def _patch(self, mfront, image):
        return (mock.patch.object(MAT, "find_mfront", lambda exe="": mfront),
                mock.patch.object(MAT, "detect_materials_image",
                                  lambda **kw: image))

    def test_auto_prefers_native_when_installed(self):
        p1, p2 = self._patch("/usr/local/bin/mfront", "dfn-materials:1.0")
        with p1, p2:
            b = MAT.resolve_backend("auto")
        self.assertEqual(b.kind, "native")
        self.assertTrue(b.available)

    def test_auto_falls_back_to_the_image(self):
        p1, p2 = self._patch("", "dfn-materials:1.0")
        with p1, p2:
            b = MAT.resolve_backend("auto")
        self.assertEqual((b.kind, b.image), ("docker", "dfn-materials:1.0"))
        self.assertTrue(b.available)
        self.assertIn("dfn-materials:1.0", b.describe())

    def test_auto_with_nothing_installed(self):
        p1, p2 = self._patch("", "")
        with p1, p2:
            b = MAT.resolve_backend("auto")
        self.assertEqual(b.kind, "native")
        self.assertFalse(b.available)

    def test_explicit_setting_wins(self):
        p1, p2 = self._patch("/usr/local/bin/mfront", "")
        with p1, p2:
            b = MAT.resolve_backend("docker", image="dfn-materials:1.0")
        self.assertEqual((b.kind, b.image), ("docker", "dfn-materials:1.0"))


class ContainerPathTests(unittest.TestCase):
    """host <-> container path mapping (works with Windows paths too)."""

    def test_roundtrip_under_the_mount(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "sources" / "M.mfront"
            src.parent.mkdir(parents=True)
            src.write_text("x")
            self.assertEqual(MAT.to_container(src, root), "/work/sources/M.mfront")
            self.assertEqual(MAT.to_host("/work/sources/M.mfront", root), src)
            self.assertEqual(MAT.to_container(root, root), "/work")

    def test_docker_shell_shape(self):
        b = MAT.Backend("docker", image="dfn-materials:1.0")
        argv = MAT.docker_shell(b, [("/host/materials", "/work")],
                                "mfront --version", workdir="/work")
        self.assertEqual(argv[:3], ["docker", "run", "--rm"])
        self.assertIn("/host/materials:/work", argv)
        self.assertIn("dfn-materials:1.0", argv)
        self.assertEqual(argv[-3:], ["bash", "-lc", "mfront --version"])
        self.assertEqual(argv[argv.index("-w") + 1], "/work")

    def test_user_flag_on_unix(self):
        b = MAT.Backend("docker", image="img")
        argv = MAT.docker_argv(b, [], "/work", ["mfront"])
        if os.name != "nt" and getattr(os, "getuid", lambda: 0)() != 0:
            self.assertIn("--user", argv)
            self.assertEqual(argv[argv.index("-e") + 1], "HOME=/tmp")


class DockerOperationTests(unittest.TestCase):
    """The docker route must build the same commands the docs describe."""

    @staticmethod
    def _fake_run(calls, stdout="", returncode=0):
        def run(argv, **kwargs):
            calls.append(argv)
            return subprocess.CompletedProcess(argv, returncode, stdout, "")
        return run

    def test_compile_in_docker_mounts_root_and_maps_library(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "sources" / "HoekBrownC2.mfront"
            src.parent.mkdir(parents=True)
            src.write_text(_HB_SOURCE)
            out = root / "compiled" / "HoekBrownC2"
            (out / "src").mkdir(parents=True)
            (out / "src" / "libBehaviour.so").write_text("x")
            calls = []
            b = MAT.Backend("docker", image="dfn-materials:1.0")
            with mock.patch("panel.materials.subprocess.run",
                            self._fake_run(calls)):
                res = MAT.compile_behaviour_in(b, src, out, root)
            self.assertTrue(res["ok"], res["log"])
            argv = calls[0]
            self.assertIn(f"{root}:/work", argv)
            self.assertEqual(argv[argv.index("-w") + 1],
                             "/work/compiled/HoekBrownC2")
            self.assertIn("/work/sources/HoekBrownC2.mfront", argv[-1])
            self.assertEqual(res["container_library"],
                             "/work/compiled/HoekBrownC2/src/libBehaviour.so")

    def test_compile_in_docker_without_image_fails_cleanly(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "sources" / "HoekBrownC2.mfront"
            src.parent.mkdir(parents=True)
            src.write_text(_HB_SOURCE)
            b = MAT.Backend("docker", image="")
            res = MAT.compile_behaviour_in(b, src, root / "out", root)
            self.assertFalse(res["ok"])
            self.assertIn("docker/materials.Dockerfile", res["log"])

    def test_run_mtest_in_docker(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            hb = root / "hoek_brown"
            hb.mkdir(parents=True)
            deck = hb / "verify_hydrostatic.mtest"
            deck.write_text("x")
            calls = []
            b = MAT.Backend("docker", image="dfn-materials:1.0")
            with mock.patch("panel.materials.subprocess.run",
                            self._fake_run(calls, stdout="SUCCESS")):
                res = MAT.run_mtest_in(b, deck, cwd=hb, root=root)
            self.assertTrue(res["ok"])
            argv = calls[0]
            self.assertEqual(argv[argv.index("-w") + 1], "/work/hoek_brown")
            self.assertIn("mtest verify_hydrostatic.mtest", argv[-1])

    def test_introspect_in_docker_uses_container_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            lib = root / "compiled" / "B" / "src" / "libBehaviour.so"
            lib.parent.mkdir(parents=True)
            lib.write_text("x")
            calls = []
            payload = '{"behaviour": "B", "gradients": ["Strain"]}'
            b = MAT.Backend("docker", image="dfn-materials:1.0")
            with mock.patch("panel.materials.subprocess.run",
                            self._fake_run(calls, stdout=payload)):
                res = MAT.mgis_introspect_in(b, str(lib), "B", root)
            self.assertEqual(res["gradients"], ["Strain"])
            self.assertTrue((root / "mgis_probe.py").is_file())
            joined = " ".join(calls[0])
            self.assertIn("mgis_probe.py", joined)
            self.assertIn("/work/compiled/B/src/libBehaviour.so", joined)

    def test_list_prefix_libraries_in_docker_filters_support_libs(self):
        out = ("/opt/materials/lib/libTFELMath.so\n"
               "/opt/materials/lib/libPlasticityBehaviours-generic.so\n")
        b = MAT.Backend("docker", image="dfn-materials:1.0")
        MAT.invalidate_cache()
        with mock.patch("panel.materials.subprocess.run",
                        self._fake_run([], stdout=out)):
            found = dict(MAT.list_prefix_libraries_in(b))
        self.assertIn("PlasticityBehaviours-generic", found)
        self.assertNotIn("TFELMath", found)
        self.assertTrue(found["PlasticityBehaviours-generic"].startswith(
            "/opt/materials/lib/"))

    def test_hoek_brown_library_in_prefers_work_then_image(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            b = MAT.Backend("docker", image="dfn-materials:1.0")
            lib, ok = MAT.hoek_brown_library_in(b, root)
            self.assertEqual(lib, "/opt/materials/hoek_brown/libHoekBrownC2.so")
            self.assertTrue(ok)
            hb = root / "hoek_brown"
            hb.mkdir(parents=True)
            (hb / "libHoekBrownC2.so").write_text("x")
            lib2, ok2 = MAT.hoek_brown_library_in(b, root)
            self.assertEqual(lib2, "/work/hoek_brown/libHoekBrownC2.so")
            self.assertTrue(ok2)
        # no image and nothing compiled anywhere -> not available
        with tempfile.TemporaryDirectory() as tmp:
            lib3, ok3 = MAT.hoek_brown_library_in(
                MAT.Backend("docker", image=""), Path(tmp))
            self.assertFalse(ok3)

    def test_detect_environment_in_docker_parses_probe(self):
        out = ("mfront_version=5.1.0\nmgis=present\n"
               "hoekbrown=present\nmarmot=present\n")
        b = MAT.Backend("docker", image="dfn-materials:1.0")
        MAT.invalidate_cache()
        with mock.patch("panel.materials.subprocess.run",
                        self._fake_run([], stdout=out)):
            env = MAT.detect_environment_in(b, ttl=0)
        self.assertEqual(env["backend"], "docker")
        self.assertEqual(env["mfront_version"], "5.1.0")
        self.assertEqual(env["mgis_version"], "present")
        self.assertEqual(env["expected_mgis"], "3.1")
        self.assertTrue(env["marmot_dir"])
        self.assertIn("dfn-materials:1.0", env["mfront_exe"])


class ToolchainIntegrationTests(unittest.TestCase):
    """End-to-end checks against a *real* install (skipped when absent).

    These run the actual mfront/MGIS/MTest chain on the Hoek–Brown library
    produced by setup_materials_ubuntu.sh — the Stage-1 acceptance test.
    """

    HB_SRC = ROOT / "materials" / "hoek_brown" / "src" / "libBehaviour.so"
    HB_LIB = ROOT / "materials" / "hoek_brown" / "libHoekBrownC2.so"

    def _library(self) -> str:
        for cand in (self.HB_LIB, self.HB_SRC):
            if cand.is_file():
                return str(cand)
        self.skipTest("Hoek–Brown library not compiled (run setup_materials_ubuntu.sh)")

    def test_mfront_and_mtest_are_detected(self):
        env = MAT.detect_environment(ttl=0)
        if not env["mfront_exe"]:
            self.skipTest("TFEL/MFront not installed")
        self.assertTrue(env["mfront_version"])
        self.assertTrue(env["mtest_exe"], "mtest should ship with TFEL")

    def test_mgis_loads_the_hoek_brown_behaviour(self):
        if not MAT.detect_python_mgis():
            self.skipTest("MGIS python bindings not installed")
        res = MAT.mgis_introspect("", self._library(), "HoekBrownC2")
        self.assertNotIn("error", res)
        self.assertIn("Strain", res["gradients"])
        self.assertIn("YoungModulus", res["material_properties"])
        self.assertIn("UniaxialCompressiveStrengthF", res["material_properties"])
        self.assertIn("EquivalentPlasticStrain", res["internal_state_variables"])

    def test_mtest_verifies_the_hoek_brown_behaviour(self):
        env = MAT.detect_environment(ttl=0)
        if not env["mtest_exe"]:
            self.skipTest("MTest not installed")
        library = self._library()
        with tempfile.TemporaryDirectory() as tmp:
            deck = Path(tmp) / "verify_hydrostatic.mtest"
            deck.write_text(MAT.hoek_brown_mtest(library), encoding="utf-8")
            res = MAT.run_mtest(env["mtest_exe"], deck, cwd=Path(tmp),
                                timeout=300)
        self.assertTrue(res["ok"], res["log"][-2000:])


class DockerProbeTests(unittest.TestCase):
    """The toolchain probe the panel runs inside the materials image."""

    def test_probe_accepts_marmot_in_either_prefix(self):
        # dfn-materials installs Marmot into the TFEL prefix; dfn-geos-mat
        # installs it into /opt/marmot.  Both must count, or the Materials
        # page reports "not found" for an image that has Marmot.
        self.assertEqual(MAT.MARMOT_PREFIXES,
                         (MAT.CONTAINER_PREFIX, "/opt/marmot"))
        for prefix in MAT.MARMOT_PREFIXES:
            self.assertIn(prefix, MAT._DOCKER_PROBE)

    def test_marmot_probe_logic(self):
        """The probe expression, evaluated with the prefixes redirected."""
        sh = shutil.which("sh")
        if not sh:
            self.skipTest("no POSIX sh to evaluate the probe with")
        first, second = MAT.MARMOT_PREFIXES
        with tempfile.TemporaryDirectory() as tmp:
            a, b = Path(tmp) / "a", Path(tmp) / "b"
            expr = MAT._MARMOT_PROBE.replace(first, str(a)).replace(
                second, str(b))
            cmd = f"( {expr} ) && echo marmot=present || echo marmot=absent"

            def probe() -> str:
                return subprocess.run([sh, "-c", cmd], capture_output=True,
                                      text=True).stdout.strip()

            self.assertEqual(probe(), "marmot=absent")      # nothing installed
            (a / "include" / "Marmot").mkdir(parents=True)
            self.assertEqual(probe(), "marmot=present")     # headers, prefix A
            shutil.rmtree(a)
            (b / "lib").mkdir(parents=True)
            (b / "lib" / "libMarmotCore.so").write_bytes(b"")
            self.assertEqual(probe(), "marmot=present")     # library, prefix B


if __name__ == "__main__":
    unittest.main(verbosity=2)

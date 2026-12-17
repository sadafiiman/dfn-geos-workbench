#!/usr/bin/env python3
"""Per-region constitutive analysis: deck -> region/model/parameter review.

Run from the workbench root:  python3 tests/test_regions.py
"""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from panel import regions as RG  # noqa: E402

# A layered deck: five 4 m layers, mixed backends (mfront, builtin, marmot).
LAYERED = """<?xml version="1.0" ?>
<Problem>
  <Mesh>
    <InternalMesh name="mesh"
      elementTypes="{ C3D8 }"
      xCoords="{ 0, 1 }" yCoords="{ 0, 1 }"
      zCoords="{ 0, 4, 8, 12, 16, 20 }"
      nx="{ 1 }" ny="{ 1 }" nz="{ 5 }"
      cellBlockNames="{ cb0, cb1, cb2, cb3, cb4 }"/>
  </Mesh>
  <ElementRegions>
    <CellElementRegion name="Layer1" cellBlocks="{ cb0 }" materialList="{ rock1 }"/>
    <CellElementRegion name="Layer2" cellBlocks="{ cb1 }" materialList="{ rock2 }"/>
    <CellElementRegion name="Layer3" cellBlocks="{ cb2 }" materialList="{ rock3 }"/>
    <CellElementRegion name="Layer4" cellBlocks="{ cb3, cb4 }" materialList="{ rock45 }"/>
  </ElementRegions>
  <Constitutive>
    <MFront name="rock1" library="libIso.so" behaviour="IsotropicLinearElasticity"
            materialProperties="YoungModulus:5.0e9;PoissonRatio:0.25"/>
    <ElasticIsotropic name="rock2" defaultDensity="2700"
            defaultYoungModulus="1.0e10" defaultPoissonRatio="0.2"/>
    <MFront name="rock3" library="libHB.so" behaviour="HoekBrownC2"
            materialProperties="UniaxialCompressiveStrengthF:30"/>
    <Marmot name="rock45" model="LinearElastic" materialProperties="8.0e9;0.3"/>
  </Constitutive>
</Problem>
"""

FRAGMENT_BASE = """<?xml version="1.0" ?>
<Problem>
  <Constitutive>
    <ElasticIsotropic name="rock" defaultYoungModulus="1.0e9"
      defaultPoissonRatio="0.25"/>
  </Constitutive>
</Problem>
"""

FRAGMENT_MAIN = """<?xml version="1.0" ?>
<Problem>
  <Included><File name="base.xml"/></Included>
  <ElementRegions>
    <CellElementRegion name="Omega" cellBlocks="{ * }" materialList="{ rock }"/>
  </ElementRegions>
</Problem>
"""


class BackendTests(unittest.TestCase):
    def test_backend_of_tag(self):
        self.assertEqual(RG.backend_for_tag("ElasticIsotropic"), RG.BUILTIN)
        self.assertEqual(RG.backend_for_tag("Marmot"), RG.MARMOT)
        self.assertEqual(RG.backend_for_tag("PorousMarmot"), RG.MARMOT)
        self.assertEqual(RG.backend_for_tag("MFront"), RG.MFRONT)
        self.assertEqual(RG.backend_for_tag("PorousMFront"), RG.MFRONT)

    def test_brace_list(self):
        self.assertEqual(RG._brace_list("{ a, b }"), ["a", "b"])
        self.assertEqual(RG._brace_list("{a}"), ["a"])
        self.assertEqual(RG._brace_list("{ * }"), ["*"])
        self.assertEqual(RG._brace_list("a, b"), ["a", "b"])
        self.assertEqual(RG._brace_list(None), [])


class AnalyzeTests(unittest.TestCase):
    def setUp(self):
        self.model = RG.analyze_text(LAYERED, "deck.xml")

    def test_regions_and_cell_blocks(self):
        names = [r.name for r in self.model.regions]
        self.assertEqual(names, ["Layer1", "Layer2", "Layer3", "Layer4"])
        self.assertEqual(self.model.regions[3].cell_blocks, ["cb3", "cb4"])

    def test_mesh_cell_blocks(self):
        self.assertEqual(self.model.mesh_type, "InternalMesh")
        self.assertEqual(self.model.mesh_cell_blocks,
                         ["cb0", "cb1", "cb2", "cb3", "cb4"])
        self.assertEqual(self.model.unassigned_cell_blocks(), [])

    def test_per_region_backends(self):
        rows = RG.region_rows(self.model)
        self.assertEqual(rows[0]["backends"], [RG.MFRONT])
        self.assertEqual(rows[1]["backends"], [RG.BUILTIN])
        self.assertEqual(rows[3]["backends"], [RG.MARMOT])

    def test_parameters_are_reported(self):
        rows = RG.region_rows(self.model)
        layer1 = rows[0]["materials"][0]
        self.assertEqual(layer1["backend"], RG.MFRONT)
        self.assertEqual(dict(layer1["params"]),
                         {"library": "libIso.so",
                          "behaviour": "IsotropicLinearElasticity",
                          "materialProperties":
                              "YoungModulus:5.0e9;PoissonRatio:0.25"})
        # 'name' is bookkeeping, not a parameter
        self.assertNotIn("name", dict(layer1["params"]))

    def test_model_resolution(self):
        self.assertEqual(self.model.constitutive["rock1"].model,
                         "IsotropicLinearElasticity")
        self.assertEqual(self.model.constitutive["rock45"].model,
                         "LinearElastic")
        self.assertEqual(self.model.constitutive["rock2"].model,
                         "ElasticIsotropic")

    def test_ready_when_everything_resolves(self):
        self.assertTrue(self.model.ready())
        self.assertEqual(RG.summary(self.model)["issues"], 0)

    def test_missing_material_is_an_issue(self):
        deck = """<Problem><ElementRegions>
        <CellElementRegion name="R" cellBlocks="{ * }" materialList="{ ghost }"/>
        </ElementRegions></Problem>"""
        model = RG.analyze_text(deck, "d.xml")
        self.assertFalse(model.ready())
        self.assertEqual(model.regions[0].missing, ["ghost"])
        self.assertIn("unknown material 'ghost'", model.regions[0].issues()[0])

    def test_mfront_without_library_is_an_issue(self):
        deck = """<Problem>
        <Constitutive><MFront name="rock" behaviour="B"/></Constitutive>
        <ElementRegions>
        <CellElementRegion name="R" cellBlocks="{ * }" materialList="{ rock }"/>
        </ElementRegions></Problem>"""
        model = RG.analyze_text(deck, "d.xml")
        self.assertFalse(model.ready())
        self.assertTrue(any("library" in i
                            for i in model.regions[0].issues()))

    def test_unassigned_cell_block_is_flagged(self):
        deck = """<Problem>
        <Mesh><InternalMesh name="m" cellBlockNames="{ cb0, cb1 }"/></Mesh>
        <ElementRegions>
        <CellElementRegion name="R" cellBlocks="{ cb0 }" materialList="{ rock }"/>
        </ElementRegions>
        <Constitutive><ElasticIsotropic name="rock"/></Constitutive>
        </Problem>"""
        model = RG.analyze_text(deck, "d.xml")
        self.assertEqual(model.unassigned_cell_blocks(), ["cb1"])
        self.assertFalse(RG.summary(model)["ready"])

    def test_malformed_xml_is_not_fatal(self):
        model = RG.analyze_text("<Problem><Constitutive>", "bad.xml")
        self.assertEqual(model.regions, [])
        self.assertTrue(any("not valid XML" in n for n in model.notes))


class IncludeChainTests(unittest.TestCase):
    def test_analyze_deck_follows_includes(self):
        tmp = Path(tempfile.mkdtemp(prefix="regions-"))
        (tmp / "base.xml").write_text(FRAGMENT_BASE, encoding="utf-8")
        (tmp / "main.xml").write_text(FRAGMENT_MAIN, encoding="utf-8")
        model = RG.analyze_deck(tmp / "main.xml")
        self.assertEqual([r.name for r in model.regions], ["Omega"])
        self.assertIn("rock", model.constitutive)
        self.assertEqual(model.regions[0].materials[0].tag, "ElasticIsotropic")
        self.assertTrue(model.ready())
        self.assertIn("base.xml", model.files)
        self.assertIn("main.xml", model.files)

    def test_include_cycle_terminates(self):
        tmp = Path(tempfile.mkdtemp(prefix="regions-"))
        (tmp / "a.xml").write_text(
            '<Problem><Included><File name="b.xml"/></Included></Problem>',
            encoding="utf-8")
        (tmp / "b.xml").write_text(
            '<Problem><Included><File name="a.xml"/></Included></Problem>',
            encoding="utf-8")
        model = RG.analyze_deck(tmp / "a.xml")   # must return, not loop
        self.assertIn("a.xml", model.files)


class ReportTests(unittest.TestCase):
    def test_markdown_lists_each_region_and_parameters(self):
        model = RG.analyze_text(LAYERED, "deck.xml")
        md = RG.review_markdown(model)
        self.assertIn("## Layer1", md)
        self.assertIn("## Layer4", md)
        self.assertIn("YoungModulus:5.0e9", md)
        self.assertIn("Ready for a GEOS run: yes", md)
        self.assertIn("OK for run", md)

    def test_markdown_flags_needs_changes(self):
        deck = """<Problem>
        <Constitutive><MFront name="rock" behaviour="B"/></Constitutive>
        <ElementRegions>
        <CellElementRegion name="R" cellBlocks="{ * }" materialList="{ rock }"/>
        </ElementRegions></Problem>"""
        md = RG.review_markdown(RG.analyze_text(deck, "d.xml"))
        self.assertIn("needs changes", md)
        self.assertIn("Ready for a GEOS run: no", md)

    def test_html_table_has_regions_and_backends(self):
        model = RG.analyze_text(LAYERED, "deck.xml")
        html = RG.review_html(model)
        self.assertIn("Constitutive review", html)
        self.assertIn("Layer1", html)
        self.assertIn("mfront", html)
        self.assertIn("marmot", html)
        self.assertIn("OK for run", html)

    def test_html_without_regions(self):
        html = RG.review_html(RG.analyze_text("<Problem/>", "d.xml"))
        self.assertIn("No <code>ElementRegion</code>", html)


class AssignmentTests(unittest.TestCase):
    """The per-region assignment data behind the editable form."""

    def setUp(self):
        self.model = RG.analyze_text(LAYERED, "deck.xml")

    def test_solid_entries_are_the_assignable_models(self):
        names = [e.name for e in RG.solid_entries(self.model)]
        self.assertEqual(sorted(names), ["rock1", "rock2", "rock3", "rock45"])

    def test_solid_entries_skip_non_solids(self):
        deck = """<Problem><Constitutive>
        <ElasticIsotropic name="rock" defaultYoungModulus="1e9"
          defaultPoissonRatio="0.2"/>
        <CompressibleSinglePhaseFluid name="water" defaultDensity="1000"/>
        <ConstantPermeability name="perm"
          permeabilityComponents="{1e-15,1e-15,1e-15}"/>
        </Constitutive></Problem>"""
        names = [e.name for e in RG.solid_entries(RG.analyze_text(deck, "d.xml"))]
        self.assertEqual(names, ["rock"])

    def test_default_assignments_reflect_the_deck(self):
        a = RG.default_assignments(self.model)
        self.assertEqual(a["rock1"]["backend"], RG.MFRONT)
        self.assertEqual(a["rock1"]["behaviour"], "IsotropicLinearElasticity")
        self.assertEqual(a["rock2"]["backend"], RG.BUILTIN)
        self.assertEqual(a["rock45"]["backend"], RG.MARMOT)
        self.assertEqual(a["rock45"]["model"], "LinearElastic")

    def test_regions_using_a_solid(self):
        self.assertEqual(RG.regions_using(self.model, "rock1"), ["Layer1"])
        self.assertEqual(RG.regions_using(self.model, "rock45"),
                         ["Layer4"])

    def test_regions_using_follows_a_wrapper(self):
        deck = """<Problem>
        <Constitutive>
        <PorousElasticIsotropic name="porousRock" solidModelName="rock"
          porosityModelName="p" permeabilityModelName="k"/>
        <ElasticIsotropic name="rock" defaultYoungModulus="1e9"
          defaultPoissonRatio="0.2"/>
        </Constitutive>
        <ElementRegions>
        <CellElementRegion name="Domain" cellBlocks="{ * }"
          materialList="{ porousRock }"/>
        </ElementRegions></Problem>"""
        model = RG.analyze_text(deck, "d.xml")
        self.assertEqual(RG.regions_using(model, "rock"), ["Domain"])

    def test_assignments_from_form(self):
        form = {
            "backend__rock1": "marmot", "model__rock1": "LinearElastic",
            "properties__rock1": "9e9;0.3",
            "backend__rock2": "mfront", "library__rock2": "libHB.so",
            "behaviour__rock2": "HB", "properties__rock2": "UCS:30",
            "backend__rock3": "builtin",
        }
        a = RG.assignments_from_form(form, self.model)
        self.assertEqual(a["rock1"], {"backend": "marmot",
                                      "model": "LinearElastic",
                                      "properties": "9e9;0.3"})
        self.assertEqual(a["rock2"]["library"], "libHB.so")
        self.assertEqual(a["rock3"], {"backend": "builtin"})

    def test_assignments_from_form_ignores_unknown_solids(self):
        form = {"backend__ghost": "marmot"}
        self.assertEqual(RG.assignments_from_form(form, self.model), {})

    def test_assignments_from_form_rejects_a_bad_backend(self):
        form = {"backend__rock2": "quantum"}
        self.assertEqual(RG.assignments_from_form(form, self.model)["rock2"],
                         {"backend": "builtin"})

    def test_assignments_from_form_reads_builtin_parameters(self):
        a = RG.assignments_from_form({
            "backend__rock3": "builtin",
            "bparam__rock3__defaultYoungModulus": "2e10",
            "bparam__rock3__defaultPoissonRatio": "0.3"}, self.model)
        self.assertEqual(a["rock3"]["params"],
                         {"defaultYoungModulus": "2e10",
                          "defaultPoissonRatio": "0.3"})

    def test_default_assignment_carries_parameters(self):
        entry = next(e for e in RG.all_entries(self.model) if e.name == "rock3")
        spec = RG.default_assignment(entry)
        self.assertIn("params", spec)


if __name__ == "__main__":
    unittest.main(verbosity=2)

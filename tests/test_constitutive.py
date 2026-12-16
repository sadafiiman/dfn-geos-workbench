#!/usr/bin/env python3
"""The constitutive rewriter: deck -> <Marmot> / <MFront> (panel/constitutive.py).

Run from the workbench root:  python3 tests/test_constitutive.py
"""
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from panel import constitutive as C  # noqa: E402

KIRSCH_BASE = """<?xml version="1.0" ?>
<?xml-model href="schema.xsd" type="application/xml"?>


<Problem>
  <Constitutive>
    <ElasticIsotropic
      name="rock"
      defaultDensity="2700"
      defaultBulkModulus="5.0e8"
      defaultShearModulus="3.0e8"
    />
  </Constitutive>
  <ElementRegions>
    <CellElementRegion name="Omega" cellBlocks="{ * }" materialList="{ rock }"/>
  </ElementRegions>
</Problem>
"""

KIRSCH_DECK = """<?xml version="1.0" ?>
<Problem>
  <Included>
     <File name="base.xml"/>
  </Included>
  <Solvers>
    <SolidMechanicsLagrangianFEM name="solidMech" solidMaterialName="{ rock }"/>
  </Solvers>
</Problem>
"""

PORO_DECK = """<?xml version="1.0" ?>
<Problem>
  <Constitutive>
    <PorousElasticIsotropic
      name="porousRock"
      solidModelName="rock"
      porosityModelName="rockPorosity"
      permeabilityModelName="rockPerm"/>

    <ElasticIsotropic
      name="rock"
      defaultDensity="2700"
      defaultYoungModulus="14.95e9"
      defaultPoissonRatio="0.15"/>

    <CompressibleSinglePhaseFluid name="water" defaultDensity="1000"/>

    <BiotPorosity name="rockPorosity" defaultReferencePorosity="0.3"/>

    <ConstantPermeability name="rockPerm"
      permeabilityComponents="{1.0e-18, 1.0e-18, 1.0e-18}"/>

    <NullModel name="nullSolid"/>
  </Constitutive>
  <ElementRegions>
    <CellElementRegion name="Domain" cellBlocks="{ 1_hexahedra }"
      materialList="{ water, porousRock }"/>
  </ElementRegions>
</Problem>
"""


class ElasticModuliTests(unittest.TestCase):
    def test_young_and_poisson(self):
        self.assertEqual(C.elastic_moduli({"defaultYoungModulus": "14.95e9",
                                           "defaultPoissonRatio": "0.15"}),
                         (14.95e9, 0.15))

    def test_bulk_and_shear_are_converted(self):
        # K=5e8, G=3e8  ->  E=7.5e8, nu=0.25 (the kirsch benchmark)
        young, poisson = C.elastic_moduli({"defaultBulkModulus": "5.0e8",
                                           "defaultShearModulus": "3.0e8"})
        self.assertAlmostEqual(young, 7.5e8)
        self.assertAlmostEqual(poisson, 0.25)

    def test_missing_moduli(self):
        self.assertIsNone(C.elastic_moduli({"name": "rock"}))


class RewriteDeckTests(unittest.TestCase):
    def _props(self, text: str, tag: str) -> str:
        """The materialProperties attribute of the first <tag> element."""
        import re
        m = re.search(rf'<{tag}\b[^>]*materialProperties="([^"]*)"', text)
        self.assertIsNotNone(m, f"no <{tag}> with materialProperties in {text}")
        return m.group(1)

    def test_builtin_is_untouched(self):
        res = C.rewrite_deck(PORO_DECK, C.BUILTIN)
        self.assertFalse(res.changed)
        self.assertEqual(res.text, PORO_DECK)

    def test_marmot_replaces_solid_and_porous_wrapper(self):
        res = C.rewrite_deck(PORO_DECK, C.MARMOT)
        self.assertTrue(res.changed)
        self.assertEqual(res.replaced, ["rock"])
        self.assertEqual(res.wrappers, ["porousRock"])
        self.assertIn("<Marmot", res.text)
        self.assertIn('name="rock"', res.text)
        self.assertIn('model="LinearElastic"', res.text)
        self.assertEqual([float(v) for v in self._props(res.text, "Marmot").split(";")],
                         [14.95e9, 0.15])
        self.assertIn("<PorousMarmot", res.text)
        self.assertIn('solidModelName="rock"', res.text)
        # nothing else in the block is disturbed
        for kept in ("CompressibleSinglePhaseFluid", "BiotPorosity",
                     "ConstantPermeability", "NullModel"):
            self.assertIn(f"<{kept}", res.text)
        self.assertNotIn("<PorousElasticIsotropic", res.text)
        self.assertNotIn("<ElasticIsotropic", res.text)

    def test_marmot_from_bulk_and_shear(self):
        res = C.rewrite_deck(KIRSCH_BASE, C.MARMOT)
        self.assertTrue(res.changed)
        young, poisson = (float(v) for v in
                          self._props(res.text, "Marmot").split(";"))
        self.assertAlmostEqual(young, 7.5e8)
        self.assertAlmostEqual(poisson, 0.25)
        self.assertIn('defaultDensity="2700"', res.text)

    def test_marmot_manual_properties_win(self):
        res = C.rewrite_deck(PORO_DECK, C.MARMOT,
                             marmot_properties="1.0e9;0.3")
        self.assertEqual(self._props(res.text, "Marmot"), "1.0e9;0.3")

    def test_marmot_keeps_the_xml_prolog(self):
        res = C.rewrite_deck(KIRSCH_BASE, C.MARMOT)
        self.assertTrue(res.text.startswith('<?xml version="1.0" ?>'))
        self.assertIn("<?xml-model", res.text)

    def test_already_marmot_is_a_no_op(self):
        once = C.rewrite_deck(PORO_DECK, C.MARMOT).text
        again = C.rewrite_deck(once, C.MARMOT)
        self.assertFalse(again.changed)
        self.assertTrue(again.already)
        self.assertIn("already uses <Marmot>", again.note)

    def test_mfront_element_and_property_merge(self):
        res = C.rewrite_deck(
            PORO_DECK, C.MFRONT,
            mfront_library="./libHoekBrownC2.so",
            mfront_behaviour="HoekBrownC2",
            mfront_properties="UniaxialCompressiveStrengthF:30.0")
        self.assertTrue(res.changed)
        self.assertIn("<MFront", res.text)
        self.assertIn("<PorousMFront", res.text)
        self.assertIn('behaviour="HoekBrownC2"', res.text)
        self.assertIn('library="./libHoekBrownC2.so"', res.text)
        # the given property survives, the deck's moduli are merged in
        props = dict(entry.split(":", 1)
                     for entry in self._props(res.text, "MFront").split(";"))
        self.assertEqual(props["UniaxialCompressiveStrengthF"], "30.0")
        self.assertAlmostEqual(float(props["YoungModulus"]), 14.95e9)
        self.assertAlmostEqual(float(props["PoissonRatio"]), 0.15)

    def test_mfront_requires_library_and_behaviour(self):
        res = C.rewrite_deck(PORO_DECK, C.MFRONT)
        self.assertFalse(res.changed)
        self.assertIn("skipped", res.note)

    def test_solid_without_moduli_is_skipped(self):
        deck = """<Problem><Constitutive>
        <ElasticOrthotropic name="rock"/>
        </Constitutive></Problem>"""
        res = C.rewrite_deck(deck, C.MARMOT)
        self.assertFalse(res.changed)
        self.assertIn("skipped", res.note)

    def test_a_carman_kozeny_wrapper_blocks_the_rewrite(self):
        # PorousMarmot is PorousSolid<MarmotSolidModel, ConstantPermeability>;
        # a Carman-Kozeny wrapper has no equivalent, so the solid it wraps must
        # be left alone rather than replaced (which would break the cast).
        deck = """<Problem><Constitutive>
        <PorousElasticIsotropicCarmanKozenyPermeability name="porousRock"
          solidModelName="rock" porosityModelName="p"
          permeabilityModelName="k"/>
        <ElasticIsotropic name="rock" defaultYoungModulus="1.0e9"
          defaultPoissonRatio="0.2"/>
        </Constitutive></Problem>"""
        res = C.rewrite_deck(deck, C.MARMOT)
        self.assertFalse(res.changed)
        self.assertIn("no external-model form", res.note)
        self.assertIn("<ElasticIsotropic", res.text)

    def test_constant_permeability_wrapper_is_rewritten(self):
        deck = """<Problem><Constitutive>
        <PorousElasticIsotropic name="porousRock" solidModelName="rock"
          porosityModelName="p" permeabilityModelName="k"/>
        <ElasticIsotropic name="rock" defaultYoungModulus="1.0e9"
          defaultPoissonRatio="0.2"/>
        </Constitutive></Problem>"""
        res = C.rewrite_deck(deck, C.MARMOT)
        self.assertTrue(res.changed)
        self.assertIn("<PorousMarmot", res.text)
        self.assertIn('solidModelName="rock"', res.text)

    def test_no_constitutive_block(self):
        res = C.rewrite_deck("<Problem><Mesh/></Problem>", C.MARMOT)
        self.assertFalse(res.changed)
        self.assertIn("no <Constitutive>", res.note)

    def test_malformed_xml_is_not_fatal(self):
        res = C.rewrite_deck("<Problem><Constitutive>", C.MARMOT)
        self.assertFalse(res.changed)
        self.assertIn("not valid XML", res.note)


class PrepareCaseTests(unittest.TestCase):
    def _case(self, files: dict) -> Path:
        tmp = Path(tempfile.mkdtemp(prefix="constit-"))
        for name, text in files.items():
            (tmp / name).write_text(text, encoding="utf-8")
        return tmp

    def test_variant_of_the_included_base(self):
        # the Constitutive lives in base.xml; the runnable deck includes it
        case = self._case({"base.xml": KIRSCH_BASE, "kirsch.xml": KIRSCH_DECK})
        res = C.prepare_case(case, case / "kirsch.xml", C.MARMOT)
        self.assertTrue(res.changed)
        self.assertEqual(res.deck.name, "kirsch__marmot.xml")
        variant = res.deck.read_text()
        self.assertIn('name="base__marmot.xml"', variant)
        base_variant = (case / "base__marmot.xml").read_text()
        self.assertIn("<Marmot", base_variant)
        # originals untouched
        self.assertIn("<ElasticIsotropic", (case / "base.xml").read_text())

    def test_single_file_case(self):
        case = self._case({"deck.xml": PORO_DECK})
        res = C.prepare_case(case, case / "deck.xml", C.MARMOT)
        self.assertEqual(res.deck.name, "deck__marmot.xml")
        self.assertIn("<PorousMarmot", res.deck.read_text())

    def test_switching_backend_starts_from_the_original(self):
        case = self._case({"deck.xml": PORO_DECK})
        marmot = C.prepare_case(case, case / "deck.xml", C.MARMOT).deck
        mfront = C.prepare_case(
            case, marmot, C.MFRONT,
            mfront_library="./libHB.so", mfront_behaviour="HB",
            mfront_properties="YoungModulus:1.0").deck
        text = mfront.read_text()
        self.assertIn("<MFront", text)
        self.assertNotIn("<Marmot", text)

    def test_builtin_returns_the_original(self):
        case = self._case({"deck.xml": PORO_DECK})
        res = C.prepare_case(case, case / "deck.xml", C.BUILTIN)
        self.assertFalse(res.changed)
        self.assertEqual(res.deck.name, "deck.xml")

    def test_a_deck_that_already_uses_marmot_runs_as_is(self):
        # uploading the samples/external-models/.../marmot deck (or any deck that
        # already declares <Marmot>) with "Marmot" selected must not be an
        # error: there is simply nothing to rewrite
        marmot_deck = C.rewrite_deck(PORO_DECK, C.MARMOT).text
        case = self._case({"deck.xml": marmot_deck})
        res = C.prepare_case(case, case / "deck.xml", C.MARMOT)
        self.assertEqual(res.deck.name, "deck.xml")
        self.assertFalse(res.changed)
        self.assertTrue(res.already)
        self.assertEqual(res.written, [])
        # ... and the uploaded file is untouched
        self.assertEqual((case / "deck.xml").read_text(), marmot_deck)


class MixedRewriteTests(unittest.TestCase):
    """Per-solid assignment: one deck, several backends."""

    LAYERED = """<?xml version="1.0" ?>
<Problem>
  <Constitutive>
    <MFront name="rock1" library="libIso.so" behaviour="Iso"
            materialProperties="YoungModulus:5.0e9;PoissonRatio:0.25"/>
    <ElasticIsotropic name="rock2" defaultDensity="2700"
      defaultYoungModulus="1.0e10" defaultPoissonRatio="0.2"/>
    <Marmot name="rock3" model="LinearElastic" materialProperties="8.0e9;0.3"/>
  </Constitutive>
  <ElementRegions>
    <CellElementRegion name="Layer1" cellBlocks="{ cb0 }" materialList="{ rock1 }"/>
    <CellElementRegion name="Layer2" cellBlocks="{ cb1 }" materialList="{ rock2 }"/>
    <CellElementRegion name="Layer3" cellBlocks="{ cb2 }" materialList="{ rock3 }"/>
  </ElementRegions>
</Problem>
"""

    def _props(self, text: str, tag: str, name: str) -> str:
        import re
        m = re.search(rf'<{tag}\b[^>]*name="{name}"[^>]*'
                      r'materialProperties="([^"]*)"', text)
        self.assertIsNotNone(m, f"no <{tag} name={name}> in {text}")
        return m.group(1)

    def test_mixed_backends_in_one_deck(self):
        # rock1 stays mfront, rock2 stays built-in, rock3 stays marmot
        res = C.rewrite_deck_mixed(self.LAYERED, {
            "rock1": {"backend": "mfront", "library": "libIso.so",
                      "behaviour": "Iso",
                      "properties": "YoungModulus:5.0e9;PoissonRatio:0.25"},
            "rock2": {"backend": "builtin"},
            "rock3": {"backend": "marmot", "model": "LinearElastic",
                      "properties": "8.0e9;0.3"},
        })
        # nothing needs rewriting: each solid already uses its assigned backend
        self.assertFalse(res.changed)
        self.assertIn("<ElasticIsotropic", res.text)
        self.assertIn("<Marmot", res.text)
        self.assertIn("<MFront", res.text)

    def test_swaps_only_the_assigned_solids(self):
        # a fully built-in deck: assign two of three solids to external models
        builtin = """<Problem><Constitutive>
        <ElasticIsotropic name="rock1" defaultYoungModulus="1.0e9"
          defaultPoissonRatio="0.2"/>
        <ElasticIsotropic name="rock2" defaultYoungModulus="2.0e9"
          defaultPoissonRatio="0.3"/>
        <ElasticIsotropic name="rock3" defaultYoungModulus="3.0e9"
          defaultPoissonRatio="0.25"/>
        </Constitutive></Problem>"""
        res = C.rewrite_deck_mixed(builtin, {
            "rock1": {"backend": "marmot", "model": "LinearElastic"},
            "rock2": {"backend": "builtin"},
            "rock3": {"backend": "mfront", "library": "libHB.so",
                      "behaviour": "HB", "properties": "UCS:30"},
        })
        self.assertTrue(res.changed)
        self.assertEqual(sorted(res.replaced), ["rock1", "rock3"])
        # rock2 untouched, rock1 -> Marmot (moduli mapped), rock3 -> MFront
        self.assertIn('<ElasticIsotropic name="rock2"', res.text)
        self.assertNotIn('<ElasticIsotropic name="rock1"', res.text)
        self.assertAlmostEqual(float(self._props(res.text, "Marmot", "rock1")
                                     .split(";")[0]), 1.0e9)
        self.assertIn('<MFront name="rock3"', res.text)
        self.assertIn('behaviour="HB"', res.text)

    def test_adds_a_missing_entry_a_region_names(self):
        deck = """<Problem>
        <Constitutive><ElasticIsotropic name="rock2"
          defaultYoungModulus="1.0e9" defaultPoissonRatio="0.2"/></Constitutive>
        <ElementRegions>
        <CellElementRegion name="L" cellBlocks="{ * }"
          materialList="{ rock2, rockNew }"/>
        </ElementRegions></Problem>"""
        res = C.rewrite_deck_mixed(deck, {
            "rockNew": {"backend": "marmot", "model": "LinearElastic",
                        "properties": "8.0e9;0.3"},
        })
        self.assertTrue(res.changed)
        self.assertEqual(res.added, ["rockNew"])
        self.assertIn('<Marmot name="rockNew"', res.text)
        self.assertIn('materialProperties="8.0e9;0.3"', res.text)

    def test_wrapper_follows_its_solid(self):
        deck = """<Problem><Constitutive>
        <PorousElasticIsotropic name="porousRock" solidModelName="rock"
          porosityModelName="p" permeabilityModelName="k"/>
        <ElasticIsotropic name="rock" defaultYoungModulus="1.0e9"
          defaultPoissonRatio="0.2"/>
        </Constitutive></Problem>"""
        res = C.rewrite_deck_mixed(deck, {
            "rock": {"backend": "marmot", "model": "LinearElastic"}})
        self.assertTrue(res.changed)
        self.assertIn("<PorousMarmot", res.text)
        self.assertEqual(res.wrappers, ["porousRock"])

    def test_unknown_backend_is_reported_not_applied(self):
        res = C.rewrite_deck_mixed(self.LAYERED, {
            "rock2": {"backend": "quantum"}})
        self.assertFalse(res.changed)
        self.assertIn("unknown backend", res.note)
        self.assertIn("<ElasticIsotropic", res.text)

    def test_converts_an_existing_external_entry(self):
        # rock3 is <Marmot>; assigning it MFront replaces the entry in place
        res = C.rewrite_deck_mixed(self.LAYERED, {
            "rock3": {"backend": "mfront", "library": "libHB.so",
                      "behaviour": "HB", "properties": "UCS:30"}})
        self.assertTrue(res.changed)
        self.assertEqual(res.replaced, ["rock3"])
        self.assertIn('<MFront name="rock3"', res.text)
        self.assertNotIn('<Marmot name="rock3"', res.text)

    def test_porous_wrapper_follows_a_backend_change(self):
        deck = """<Problem><Constitutive>
        <PorousMarmot name="porousRock" solidModelName="rock"
          porosityModelName="p" permeabilityModelName="k"/>
        <Marmot name="rock" model="LinearElastic"
          materialProperties="1.0e9;0.2"/>
        </Constitutive></Problem>"""
        res = C.rewrite_deck_mixed(deck, {
            "rock": {"backend": "mfront", "library": "libX.so",
                     "behaviour": "X", "properties": "YoungModulus:1.0e9"}})
        self.assertTrue(res.changed)
        self.assertIn("<PorousMFront", res.text)
        self.assertNotIn("<PorousMarmot", res.text)

    def test_added_marmot_without_properties_needs_inputs(self):
        deck = """<Problem>
        <Constitutive><ElasticIsotropic name="rock"
          defaultYoungModulus="1.0e9" defaultPoissonRatio="0.2"/></Constitutive>
        <ElementRegions><CellElementRegion name="L" cellBlocks="{ * }"
          materialList="{ rock, ghost }"/></ElementRegions></Problem>"""
        res = C.rewrite_deck_mixed(deck, {
            "ghost": {"backend": "marmot"}})      # no properties, no source
        self.assertFalse(res.changed)
        self.assertTrue(res.needs_inputs)

    def test_marmot_non_elastic_needs_its_full_property_list(self):
        # VONMISES is not a 2-value elastic model: mapping the deck's E;nu onto
        # it (which is what the run would otherwise do) builds a material that
        # crashes at the first stress update.
        deck = ('<Problem><Constitutive><ElasticIsotropic name="rock" '
                'defaultYoungModulus="1.0e9" defaultPoissonRatio="0.2"/>'
                '</Constitutive></Problem>')
        res = C.rewrite_deck_mixed(deck, {
            "rock": {"backend": "marmot", "model": "VONMISES"}})
        self.assertFalse(res.changed)
        self.assertTrue(res.needs_inputs)
        # with the full seven-value set it builds
        res2 = C.rewrite_deck_mixed(deck, {
            "rock": {"backend": "marmot", "model": "VONMISES",
                     "properties": "1.0e9;0.2;6.0e6;10.0;0.0;0.0;2700"}})
        self.assertTrue(res2.changed)
        self.assertIn('model="VONMISES"', res2.text)
        self.assertIn('materialProperties="1.0e9;0.2;6.0e6;10.0;0.0;0.0;2700"',
                      res2.text)

    def test_marmot_linear_elastic_still_maps_automatically(self):
        deck = ('<Problem><Constitutive><ElasticIsotropic name="rock" '
                'defaultYoungModulus="1.0e9" defaultPoissonRatio="0.2"/>'
                '</Constitutive></Problem>')
        res = C.rewrite_deck_mixed(deck, {
            "rock": {"backend": "marmot", "model": "LinearElastic"}})
        self.assertTrue(res.changed)
        self.assertIn('materialProperties="1000000000;0.2"', res.text)

    def test_no_assignments_is_a_no_op(self):
        res = C.rewrite_deck_mixed(self.LAYERED, {})
        self.assertFalse(res.changed)
        self.assertEqual(res.text, self.LAYERED)

    def test_prepare_case_mixed_writes_a_regions_variant(self):
        tmp = Path(tempfile.mkdtemp(prefix="mixed-"))
        (tmp / "base.xml").write_text(
            '<Problem><Constitutive><ElasticIsotropic name="rock" '
            'defaultYoungModulus="1.0e9" defaultPoissonRatio="0.2"/>'
            '</Constitutive></Problem>', encoding="utf-8")
        (tmp / "main.xml").write_text(
            '<Problem><Included><File name="base.xml"/></Included>'
            '<ElementRegions><CellElementRegion name="R" cellBlocks="{ * }" '
            'materialList="{ rock }"/></ElementRegions></Problem>',
            encoding="utf-8")
        res = C.prepare_case_mixed(tmp, tmp / "main.xml", {
            "rock": {"backend": "marmot", "model": "LinearElastic"}})
        self.assertTrue(res.changed)
        self.assertEqual(res.deck.name, "main__regions.xml")
        self.assertIn('name="base__regions.xml"', res.deck.read_text())
        self.assertIn("<Marmot", (tmp / "base__regions.xml").read_text())
        # the originals are untouched
        self.assertIn("<ElasticIsotropic", (tmp / "base.xml").read_text())

    def test_regions_variant_is_rebuilt_from_the_original(self):
        tmp = Path(tempfile.mkdtemp(prefix="mixed-"))
        (tmp / "deck.xml").write_text(
            '<Problem><Constitutive><ElasticIsotropic name="rock" '
            'defaultYoungModulus="1.0e9" defaultPoissonRatio="0.2"/>'
            '</Constitutive></Problem>', encoding="utf-8")
        first = C.prepare_case_mixed(tmp, tmp / "deck.xml", {
            "rock": {"backend": "marmot"}}).deck
        again = C.prepare_case_mixed(tmp, first, {
            "rock": {"backend": "mfront", "library": "libX.so",
                     "behaviour": "X", "properties": "YoungModulus:1.0"}}).deck
        text = again.read_text()
        self.assertIn("<MFront", text)
        self.assertNotIn("<Marmot", text)


if __name__ == "__main__":
    unittest.main(verbosity=2)

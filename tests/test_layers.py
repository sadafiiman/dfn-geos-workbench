#!/usr/bin/env python3
"""The layered-deck generator: a deck with one region per layer.

Run from the workbench root:  python3 tests/test_layers.py
"""
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from conversion import layers as L  # noqa: E402
from panel import regions as RG  # noqa: E402


class ParseLayersTests(unittest.TestCase):
    def test_bare_thicknesses_get_default_names(self):
        layers = L.parse_layers("4,4,4,4,4")
        self.assertEqual([l.name for l in layers],
                         ["Layer1", "Layer2", "Layer3", "Layer4", "Layer5"])
        self.assertEqual([l.thickness for l in layers], [4.0] * 5)

    def test_named_layers(self):
        layers = L.parse_layers("cap:2, reservoir:8, base:10")
        self.assertEqual([(l.name, l.thickness) for l in layers],
                         [("cap", 2.0), ("reservoir", 8.0), ("base", 10.0)])

    def test_blank_items_are_ignored(self):
        self.assertEqual(len(L.parse_layers("4, ,4")), 2)

    def test_empty_and_non_positive_are_errors(self):
        with self.assertRaises(ValueError):
            L.parse_layers("")
        with self.assertRaises(ValueError):
            L.parse_layers("4,0,4")


class LayeredDeckTests(unittest.TestCase):
    def setUp(self):
        self.deck = L.layered_deck(layers=L.parse_layers("4,4,4,4,4"),
                                   top=0.0, title="t")
        self.root = ET.fromstring(self.deck)

    def test_one_region_per_layer(self):
        regions = self.root.findall(".//CellElementRegion")
        self.assertEqual([r.get("name") for r in regions],
                         ["Layer1", "Layer2", "Layer3", "Layer4", "Layer5"])
        # each region names its own solid
        self.assertEqual(regions[0].get("materialList"), "{ rock1 }")
        self.assertEqual(regions[4].get("materialList"), "{ rock5 }")

    def test_one_solid_per_layer(self):
        solids = self.root.findall(".//Constitutive/ElasticIsotropic")
        self.assertEqual([s.get("name") for s in solids],
                         ["rock1", "rock2", "rock3", "rock4", "rock5"])

    def test_mesh_has_one_cell_block_per_layer(self):
        mesh = self.root.find(".//InternalMesh")
        # blocks are listed in ascending-z order: cb4 is the deepest layer
        self.assertEqual(mesh.get("cellBlockNames"),
                         "{ cb4, cb3, cb2, cb1, cb0 }")
        # one nz entry per segment
        self.assertEqual(mesh.get("nz"), "{ 1, 1, 1, 1, 1 }")

    def test_z_coordinates_are_ascending(self):
        mesh = self.root.find(".//InternalMesh")
        zs = [float(v) for v in mesh.get("zCoords").strip("{} ").split(",")]
        self.assertEqual(zs, sorted(zs))
        self.assertEqual(zs[0], -20.0)
        self.assertEqual(zs[-1], 0.0)

    def test_initial_stress_is_set_per_layer(self):
        specs = self.root.findall(".//FieldSpecifications/FieldSpecification")
        stress = [s for s in specs if s.get("fieldName", "").endswith("_stress")]
        # 3 components x 5 layers
        self.assertEqual(len(stress), 15)
        self.assertEqual({s.get("fieldName") for s in stress},
                         {f"rock{i}_stress" for i in range(1, 6)})

    def test_deepest_layer_has_the_largest_stress(self):
        specs = {s.get("name"): float(s.get("scale"))
                 for s in self.root.findall(".//FieldSpecifications/"
                                            "FieldSpecification")
                 if s.get("fieldName", "").endswith("_stress")}
        # component 2 (vertical) of layer 1 (shallow) vs layer 5 (deep)
        self.assertLess(abs(specs["initStress_0_2"]), abs(specs["initStress_4_2"]))

    def test_the_generator_and_the_analyzer_agree(self):
        # the deck the generator writes is exactly what panel.regions reads
        model = RG.analyze_text(self.deck, "layered.xml")
        self.assertEqual(len(model.regions), 5)
        self.assertEqual(model.mesh_cell_blocks,
                         ["cb4", "cb3", "cb2", "cb1", "cb0"])
        self.assertTrue(model.ready())
        # every layer maps to a distinct solid
        self.assertEqual([e.name for e in RG.solid_entries(model)],
                         ["rock1", "rock2", "rock3", "rock4", "rock5"])

    def test_custom_geometry_and_properties(self):
        deck = L.layered_deck(layers=L.parse_layers("sand:5,shale:15"),
                              top=100.0, x=(0.0, 10.0), y=(0.0, 4.0),
                              young=2.5e9, poisson=0.3)
        root = ET.fromstring(deck)
        mesh = root.find(".//InternalMesh")
        self.assertIn("0, 10", mesh.get("xCoords"))
        zs = [float(v) for v in mesh.get("zCoords").strip("{} ").split(",")]
        self.assertEqual(zs, [80.0, 95.0, 100.0])
        solid = root.find(".//Constitutive/ElasticIsotropic")
        self.assertEqual(float(solid.get("defaultYoungModulus")), 2.5e9)

    def test_empty_layers_are_an_error(self):
        with self.assertRaises(ValueError):
            L.layered_deck(layers=[])


if __name__ == "__main__":
    unittest.main(verbosity=2)

#!/usr/bin/env python3
"""Materials-page wording tests (panel.webapp toolchain status table).

The status table is the page's only guidance when a row is red.  It has to
name the *right* fix for the active image: asking the user to "rebuild" an
image that was built without MGIS python bindings on purpose sends them in a
circle (``dfn-geos-mat:1.0`` builds TFEL/MGIS with
``-Denable-python-bindings=OFF`` because GEOS only needs the C++ library).

Run from the workbench root:  python3 tests/test_materials_page.py
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from panel.webapp import _env_rows_html  # noqa: E402


def _env(image="dfn-materials:1.0", mgis="", marmot="/opt/materials",
         backend="docker"):
    return {"backend": backend, "image": image,
            "mfront_exe": f"docker image {image}", "mfront_version": "5.1.0",
            "mtest_exe": "mtest (in the image)", "mgis_version": mgis,
            "mgis_python": "", "marmot_dir": marmot, "expected_mgis": "",
            "pairing_ok": None, "hoek_brown": ""}


class MgisHintTests(unittest.TestCase):
    def test_geos_image_points_at_the_materials_image(self):
        html = _env_rows_html(_env(image="dfn-geos-mat:1.0"))
        self.assertIn("dfn-materials:1.0", html)
        self.assertIn("GEOS solver image", html)
        self.assertNotIn("rebuild", html)

    def test_materials_image_keeps_the_rebuild_hint(self):
        html = _env_rows_html(_env(image="dfn-materials:1.0"))
        self.assertIn("rebuild the image", html)
        self.assertIn("docker build -f docker/materials.Dockerfile", html)

    def test_native_backend_names_the_cmake_flag(self):
        html = _env_rows_html(_env(image="", backend="native"))
        self.assertIn("-Denable-python-bindings=ON", html)

    def test_no_hint_when_mgis_is_present(self):
        html = _env_rows_html(_env(image="dfn-geos-mat:1.0",
                                   mgis="3.1"))
        self.assertIn("3.1", html)
        self.assertNotIn("not importable", html)


class MarmotHintTests(unittest.TestCase):
    def test_missing_marmot_names_the_build_arg(self):
        html = _env_rows_html(_env(marmot=""))
        self.assertIn("WITH_MARMOT=1", html)

    def test_present_marmot_shows_the_prefix(self):
        html = _env_rows_html(_env(marmot="/opt/marmot"))
        self.assertIn("/opt/marmot", html)
        self.assertNotIn("WITH_MARMOT=1", html)


if __name__ == "__main__":
    unittest.main(verbosity=2)

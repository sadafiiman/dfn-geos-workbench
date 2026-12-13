#!/usr/bin/env python3
"""Panel image detection: the extension-enabled solver image is preferred.

Run from the workbench root:  python3 tests/test_config_images.py
"""
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from panel import config  # noqa: E402


def docker_ls_tags(tags):
    """Stub subprocess.run for `docker image ls --format ...`."""
    out = "\n".join(tags) + "\n"

    def fake_run(argv, **kwargs):
        m = mock.Mock()
        m.returncode = 0
        m.stdout = out if any("ls" in a for a in argv) else ""
        return m
    return fake_run


class GeosImagePreferenceTests(unittest.TestCase):
    def setUp(self):
        config._geos_image_cache.clear()
        self.cfg = config.Config()

    def tearDown(self):
        config._geos_image_cache.clear()

    def test_mat_image_is_preferred_over_stock(self):
        with mock.patch.object(config.shutil, "which",
                               return_value="/usr/bin/docker"), \
             mock.patch.object(config.subprocess, "run",
                               docker_ls_tags(["dfn-geos:1.1",
                                               "dfn-geos-mat:1.0"])):
            self.assertEqual(self.cfg.detect_geos_image(), "dfn-geos-mat:1.0")

    def test_stock_image_when_no_mat(self):
        with mock.patch.object(config.shutil, "which",
                               return_value="/usr/bin/docker"), \
             mock.patch.object(config.subprocess, "run",
                               docker_ls_tags(["dfn-geos:1.1"])):
            self.assertEqual(self.cfg.detect_geos_image(), "dfn-geos:1.1")

    def test_custom_mat_tag_fallback(self):
        with mock.patch.object(config.shutil, "which",
                               return_value="/usr/bin/docker"), \
             mock.patch.object(config.subprocess, "run",
                               docker_ls_tags(["alpine:latest",
                                               "dfn-geos-mat:1.1-custom"])):
            self.assertEqual(self.cfg.detect_geos_image(),
                             "dfn-geos-mat:1.1-custom")

    def test_no_docker_means_no_image(self):
        with mock.patch.object(config.shutil, "which", return_value=None):
            self.assertEqual(self.cfg.detect_geos_image(), "")

    def test_resolve_backend_docker_uses_the_detected_image(self):
        with mock.patch.object(config.Config, "detect_geos_image",
                               return_value="dfn-geos-mat:1.0"):
            self.cfg._data["geos_backend"] = "docker"
            self.cfg._data["geos_docker_image"] = ""
            backend, image = self.cfg.resolve_backend("geos")
        self.assertEqual((backend, image), ("docker", "dfn-geos-mat:1.0"))


class GeosMatImageTests(unittest.TestCase):
    """The Marmot/MFront solver image: only dfn-geos-mat:* qualifies."""

    def setUp(self):
        config._geos_image_cache.clear()
        self.cfg = config.Config()
        self.cfg._data["geos_mat_docker_image"] = ""

    def tearDown(self):
        config._geos_image_cache.clear()

    def _with_tags(self, tags):
        return mock.patch.object(config.shutil, "which",
                                 return_value="/usr/bin/docker"), \
            mock.patch.object(config.subprocess, "run", docker_ls_tags(tags))

    def test_detects_the_mat_image(self):
        a, b = self._with_tags(["dfn-geos:1.1", "dfn-geos-mat:1.0"])
        with a, b:
            self.assertEqual(self.cfg.detect_geos_mat_image(), "dfn-geos-mat:1.0")

    def test_stock_image_alone_is_not_enough(self):
        a, b = self._with_tags(["dfn-geos:1.1", "dfn-geos:latest"])
        with a, b:
            self.assertEqual(self.cfg.detect_geos_mat_image(), "")
            self.assertFalse(self.cfg.geos_mat_ready())

    def test_custom_mat_tag_fallback(self):
        a, b = self._with_tags(["dfn-geos-mat:2.0-custom"])
        with a, b:
            self.assertEqual(self.cfg.detect_geos_mat_image(),
                             "dfn-geos-mat:2.0-custom")

    def test_no_docker_means_no_mat_image(self):
        with mock.patch.object(config.shutil, "which", return_value=None):
            self.assertEqual(self.cfg.detect_geos_mat_image(), "")
            self.assertFalse(self.cfg.geos_mat_ready())

    def test_configured_image_wins_over_detection(self):
        self.cfg._data["geos_mat_docker_image"] = "my-mat:9"
        with mock.patch.object(config.shutil, "which", return_value=None):
            self.assertEqual(self.cfg.geos_mat_image(), "my-mat:9")
            self.assertTrue(self.cfg.geos_mat_ready())


if __name__ == "__main__":
    unittest.main(verbosity=2)

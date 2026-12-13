#!/usr/bin/env python3
"""Windows scripts must be plain ASCII.

Windows PowerShell 5.1 (``powershell.exe``) reads .ps1 files WITHOUT a BOM
as ANSI: a UTF-8 em-dash then decodes to a smart-quote character, which the
tokenizer treats as a string delimiter - the script fails to PARSE (the
"The Try statement is missing its Catch or Finally block" cascade).
setup_windows.ps1 is pure ASCII for exactly this reason; this test keeps
every other .ps1/.cmd in the repository honest.

Run from the workbench root:  python3 tests/test_windows_scripts.py
"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class WindowsScriptEncodingTests(unittest.TestCase):
    def test_all_ps1_files_are_ascii(self):
        bad = []
        for p in sorted(ROOT.rglob("*.ps1")):
            if any(part.startswith(("external", "vendor"))
                   for part in p.parts):
                continue          # third-party build trees (gitignored)
            try:
                p.read_bytes().decode("ascii")
            except UnicodeDecodeError as exc:
                bad.append(f"{p.relative_to(ROOT)} ({exc})")
        self.assertEqual(bad, [], "non-ASCII .ps1 files (PS 5.1 reads them "
                         "as ANSI and they stop parsing): " + ", ".join(bad))

    def test_all_cmd_files_are_ascii(self):
        bad = []
        for p in sorted(ROOT.rglob("*.cmd")) + sorted(ROOT.rglob("*.bat")):
            if any(part.startswith(("external", "vendor"))
                   for part in p.parts):
                continue          # third-party build trees (gitignored)
            try:
                p.read_bytes().decode("ascii")
            except UnicodeDecodeError as exc:
                bad.append(f"{p.relative_to(ROOT)} ({exc})")
        self.assertEqual(bad, [], "non-ASCII .cmd/.bat files: " + ", ".join(bad))

    def test_sample_report_prose_is_not_checked_here(self):
        # documentation (docs/*.md, README) keeps its typographic dashes;
        # only scripts handed to Windows command interpreters are restricted
        self.assertTrue((ROOT / "README.md").exists())


class MaterialsSetupScriptTests(unittest.TestCase):
    """setup_materials_windows.ps1 must honour -WithMarmot on the docker route.

    Marmot is opt-in in docker/materials.Dockerfile (``ARG WITH_MARMOT=0``), so
    a build that forgets the flag produces an image the panel reports as
    "Marmot not found" — even though the user asked for Marmot.
    """

    PS1 = ROOT / "setup_materials_windows.ps1"

    def test_with_marmot_reaches_the_docker_build(self):
        text = self.PS1.read_text(encoding="utf-8")
        self.assertIn("--build-arg", text)
        self.assertIn("WITH_MARMOT=1", text)
        self.assertIn("$WithMarmot", text)

    def test_every_docker_build_passes_the_flag(self):
        # only real invocations (& docker build ...), not the Warn/Info text
        builds = [ln.strip() for ln in
                  self.PS1.read_text(encoding="utf-8").splitlines()
                  if ln.strip().startswith("& docker build")
                  and "dfn-materials:1.0" in ln]
        self.assertTrue(builds, "no dfn-materials:1.0 build found")
        for line in builds:
            self.assertIn("@marmotArgs", line,
                          f"build without the Marmot flag: {line}")


if __name__ == "__main__":
    unittest.main(verbosity=2)

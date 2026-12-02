#!/usr/bin/env python3
"""Run every ``tests/test_*.py`` module and print a summary.

Cross-platform on purpose: the GitHub Actions workflow runs this on
``ubuntu-latest`` and ``windows-latest``, so the whole panel/converter/materials
test suite is exercised on both.

    python tests/run_all.py              # every module
    python tests/run_all.py materials    # only modules whose name matches
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TESTS = Path(__file__).resolve().parent


def main(patterns: list[str]) -> int:
    patterns = patterns or [""]
    modules = sorted(p for p in TESTS.glob("test_*.py")
                     if any(pat in p.name for pat in patterns))
    if not modules:
        print(f"no test modules match: {patterns}")
        return 1
    failed = []
    for m in modules:
        print(f"\n=== {m.name} " + "=" * max(0, 36 - len(m.name)))
        rc = subprocess.call([sys.executable, str(m)], cwd=str(ROOT))
        if rc != 0:
            failed.append(m.name)
    print()
    if failed:
        print(f"FAILED ({len(failed)}/{len(modules)}): {', '.join(failed)}")
        return 1
    print(f"All {len(modules)} test modules passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))

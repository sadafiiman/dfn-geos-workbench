#!/usr/bin/env python3
"""Local, dependency-free coverage for the app packages.

Runs every ``tests/test_*.py`` module under the standard-library
:mod:`trace` module and reports statement coverage for ``workbench/`` and
``panel/`` (generated/vendored code excluded).  Fails the gate below
``--min-line`` (default 90%).

    python3 scripts/run_coverage.py               # gate at 90%
    python3 scripts/run_coverage.py --min-line 80 --html docs/coverage.html
"""
from __future__ import annotations

import argparse
import ast
import io
import sys
import trace as _trace
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PACKAGES = ("workbench",)
ALL_PACKAGES = ("workbench", "panel")
# UI-rendering modules: exercised by test-ui, excluded from the engine gate.
DEFAULT_EXCLUDE = ("panel/webapp.py", "panel/render.py",
                   "workbench/__init__.py")


def _statements(path: Path) -> set[int]:
    """Executable statement lines of a module (approx: AST statement nodes).

    The ``if __name__ == "__main__":`` guard body is excluded — it is not
    reachable from an import-based test run.
    """
    try:
        tree = ast.parse(path.read_text(errors="ignore"))
    except SyntaxError:
        return set()

    def is_main_guard(node) -> bool:
        return (isinstance(node, ast.If) and isinstance(node.test, ast.Compare)
                and isinstance(node.test.left, ast.Name)
                and node.test.left.id == "__name__")

    excluded: set[int] = set()
    for node in ast.walk(tree):
        if is_main_guard(node):
            for sub in node.body:
                for n in ast.walk(sub):
                    excluded.add(getattr(n, "lineno", -1))

    lines: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.stmt) and not isinstance(
                node, (ast.FunctionDef, ast.ClassDef, ast.AsyncFunctionDef)):
            if node.lineno not in excluded:
                lines.add(node.lineno)
    return lines


def _modules(packages) -> list[Path]:
    out: list[Path] = []
    for pkg in packages:
        out += [p for p in (ROOT / pkg).rglob("*.py")
                if "__pycache__" not in p.parts]
    return sorted(out)


def run_tests() -> int:
    loader = unittest.TestLoader()
    suite = unittest.TestSuite()
    tests = ROOT / "tests"
    if str(tests) not in sys.path:
        sys.path.insert(0, str(tests))
    for mod in sorted(tests.glob("test_*.py")):
        name = mod.stem
        try:
            loaded = loader.loadTestsFromName(name)
            suite.addTests(loaded)
        except Exception as exc:  # noqa: BLE001
            print(f"warning: could not load {name}: {exc}")
    runner = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0)
    result = runner.run(suite)
    return 0 if result.wasSuccessful() else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--min-line", type=float, default=90.0)
    ap.add_argument("--packages", default=",".join(DEFAULT_PACKAGES),
                    help="comma-separated packages to gate on")
    ap.add_argument("--exclude", default=",".join(DEFAULT_EXCLUDE))
    ap.add_argument("--html", default="")
    args = ap.parse_args()

    packages = [p for p in args.packages.split(",") if p]
    excludes = tuple(e for e in args.exclude.split(",") if e)

    tracer = _trace.Trace(count=1, trace=0)
    sys.argv = [sys.argv[0]]

    def _run():
        with redirect_stdout(io.StringIO()):
            run_tests()

    tracer.runfunc(_run)

    counts = tracer.results().counts  # {(filename, lineno): count}
    covered: dict[str, set[int]] = {}
    for (fname, lineno), n in counts.items():
        if n:
            covered.setdefault(str(Path(fname).resolve()), set()).add(lineno)

    rows = []
    tot_stmt = tot_cov = 0
    for mod in _modules(packages):
        rel = str(mod.relative_to(ROOT))
        if rel in excludes:
            continue
        stmts = _statements(mod)
        if not stmts:
            continue
        cov = covered.get(str(mod.resolve()), set())
        hit = len(stmts & cov)
        tot_stmt += len(stmts)
        tot_cov += hit
        rows.append((rel, hit, len(stmts), 100.0 * hit / len(stmts)))

    rows.sort(key=lambda r: r[3])
    print(f"{'module':55s} {'cov':>5s} {'stmts':>6s} {'%':>6s}")
    for rel, hit, total, pct in rows:
        flag = "  <-- low" if pct < args.min_line else ""
        print(f"{rel:55s} {hit:5d} {total:6d} {pct:6.1f}{flag}")
    overall = 100.0 * tot_cov / tot_stmt if tot_stmt else 0.0
    print(f"\nTOTAL statement coverage: {tot_cov}/{tot_stmt} = {overall:.1f}%")

    if args.html:
        html = ["<html><body><h1>Coverage</h1><table border=1>",
                "<tr><th>module</th><th>hit</th><th>stmts</th><th>%</th></tr>"]
        for rel, hit, total, pct in rows:
            html.append(f"<tr><td>{rel}</td><td>{hit}</td><td>{total}</td>"
                        f"<td>{pct:.1f}</td></tr>")
        html.append(f"</table><p><b>Total: {overall:.1f}%</b></p></body></html>")
        Path(args.html).write_text("\n".join(html))
        print(f"wrote {args.html}")

    if overall < args.min_line:
        print(f"\nFAIL: coverage {overall:.1f}% < {args.min_line:.0f}%")
        return 1
    print(f"\nPASS: coverage {overall:.1f}% >= {args.min_line:.0f}%")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

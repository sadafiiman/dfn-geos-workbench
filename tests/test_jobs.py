#!/usr/bin/env python3
"""Docker command wrapping tests (host -> container path/exec translation).

Covers the Windows-host regressions: a host python.exe leaking into the
container command and backslash paths surviving the mount-point translation
("/app\\name" is a single name on Linux, so GEOS/pydfnworks never find it).

Run from the workbench root:  python3 tests/test_jobs.py
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from panel import jobs  # noqa: E402


class _FakeConfig:
    """Just enough of Config for _dockerize (no docker probing)."""

    def __getitem__(self, key):
        return "ees16/dfnworks:latest" \
            if key == "dfnworks_docker_image" else ""

    def resolve_backend(self, _name):
        return "docker", "dfn-geos:1.1"


class _FakeDB:
    def running_jobs(self):
        return []


class ContainerPathTests(unittest.TestCase):
    def test_case_path_translated_with_posix_separators(self):
        cased = r"C:\proj\cases\test1"
        self.assertEqual(
            jobs._container_path(cased + r"\dfn_driver.py", cased),
            "/app/dfn_driver.py")
        self.assertEqual(
            jobs._container_path(cased + r"\geos_case\a.xml", cased),
            "/app/geos_case/a.xml")

    def test_case_dir_itself_translated(self):
        self.assertEqual(jobs._container_path(r"C:\proj\cases\test1",
                                              r"C:\proj\cases\test1"),
                         "/app")

    def test_unrelated_args_untouched(self):
        self.assertEqual(jobs._container_path("-i", r"C:\proj\cases\test1"),
                         "-i")
        self.assertEqual(jobs._container_path("/opt/geos/bin/geosx",
                                              r"C:\proj\cases\test1"),
                         "/opt/geos/bin/geosx")
        self.assertEqual(jobs._container_path(r"D:\other\f.txt",
                                              r"C:\proj\cases\test1"),
                         r"D:\other\f.txt")

    def test_posix_host_paths(self):
        self.assertEqual(jobs._container_path("/home/u/cases/test1/a.xml",
                                              "/home/u/cases/test1"),
                         "/app/a.xml")


class DockerizeTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def _runner(self, case_dir: Path) -> jobs.JobRunner:
        return jobs.JobRunner(_FakeConfig(), _FakeDB(), case_dir.parent)

    def test_windows_python_and_driver_path(self):
        """The regression from the Windows report: python.exe + /app\\driver."""
        cased = r"C:\dfn-project\dfn-geos-workbench\cases\test1"
        case_dir = Path(cased)
        runner = self._runner(case_dir)
        argv = [r"C:\Users\Iman\AppData\Local\Python\pythoncore-3.15-64"
                r"\python.exe",
                cased + r"\dfn_driver.py"]
        cmd, env = runner._dockerize(argv, {}, case_dir, jobs.STAGE_DFN_MESH)
        self.assertEqual(
            cmd[-2:], ["python3", "/app/dfn_driver.py"])
        self.assertEqual(cmd[0], "docker")
        self.assertIn("-w", cmd)
        self.assertEqual(cmd[cmd.index("-w") + 1], "/app")
        # the host interpreter must not appear anywhere in the command
        self.assertNotIn(argv[0], cmd)

    def test_geos_deck_path_uses_forward_slashes(self):
        cased = r"C:\dfn-project\dfn-geos-workbench\cases\test1"
        case_dir = Path(cased)
        runner = self._runner(case_dir)
        argv = ["/opt/geos/bin/geosx", "-i",
                cased + r"\compressible_single_phase_wells_1d.xml"]
        cmd, _env = runner._dockerize(argv, {}, case_dir,
                                      jobs.STAGE_GEOS_RUN)
        self.assertEqual(
            cmd[-3:],
            ["/opt/geos/bin/geosx", "-i",
             "/app/compressible_single_phase_wells_1d.xml"])

    def test_python3_exe_and_versioned_names_swapped(self):
        case_dir = self.root / "case"
        case_dir.mkdir()
        runner = self._runner(case_dir)
        for exe in ("python", "python.exe", r"C:\py\python3.exe",
                    r"C:\py\python3.12"):
            argv = [exe, str(case_dir / "d.py")]
            cmd, _ = runner._dockerize(argv, {}, case_dir,
                                       jobs.STAGE_DFN_MESH)
            self.assertEqual(cmd[-2], "python3", exe)
            self.assertEqual(cmd[-1], "/app/d.py")

    def test_host_pythonpath_dropped(self):
        case_dir = self.root / "case"
        case_dir.mkdir()
        runner = self._runner(case_dir)
        _cmd, env = runner._dockerize(
            ["python3", str(case_dir / "d.py")],
            {"PATH": "/usr/bin", "PYTHONPATH": "/host/compat"},
            case_dir, jobs.STAGE_DFN_MESH)
        self.assertNotIn("PYTHONPATH", env)
        self.assertEqual(env.get("PATH"), "/usr/bin")


class ResolveDeckTests(unittest.TestCase):
    """Which XML the run stage executes in an uploaded GEOS case."""

    DECK = """<?xml version="1.0" ?>
<Problem>
  <Included><File name="./base.xml"/></Included>
  <Mesh>
    <InternalWellbore name="mesh1" elementTypes="{ C3D8 }"
                      radius="{ 0.1, 5.0 }" theta="{ 0, 180 }"
                      zCoords="{ -1, 1 }" nr="{ 4 }" nt="{ 4 }" nz="{ 2 }"
                      trajectory="{ { 0.0, 0.0, -1.0 }, { 0.0, 0.0, 1.0 } }"
                      cellBlockNames="{ cb1 }"/>
  </Mesh>
</Problem>
"""

    FRAGMENT = """<?xml version="1.0" ?>
<Problem>
  <Constitutive>
    <Marmot name="rock" model="LinearElastic"
            materialProperties="7.5e8;0.25" />
  </Constitutive>
</Problem>
"""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.case_dir = Path(tmp.name)

    def test_a_stored_fragment_falls_back_to_the_real_deck(self):
        # An older case stored "base.xml" as its deck; it must not keep
        # exercising that fragment ("No MeshBodies found in this problem").
        (self.case_dir / "base.xml").write_text(self.FRAGMENT)
        (self.case_dir / "kirsch.xml").write_text(self.DECK)
        case = {"params": {"deck": "base.xml"}}
        self.assertEqual(jobs._resolve_deck(case, self.case_dir).name,
                         "kirsch.xml")

    def test_a_stored_runnable_deck_still_wins_over_generated_ones(self):
        (self.case_dir / "kirsch.xml").write_text(self.DECK)
        (self.case_dir / "geos_case_edfm").mkdir()
        (self.case_dir / "geos_case_edfm" / "geos_dfn_edfm.xml").write_text(
            self.DECK)
        case = {"params": {"deck": "kirsch.xml"}}
        self.assertEqual(jobs._resolve_deck(case, self.case_dir),
                         self.case_dir / "kirsch.xml")


class LogHintTests(unittest.TestCase):
    """Failed runs that need decoding get a plain-language hint."""

    def test_mfront_integration_failure_explains_plasticity(self):
        hint = jobs._log_hint(
            "... MFront behaviour 'HoekBrownC2' failed to integrate the "
            "increment at element 96 quadrature 0 (dt=1) ...")
        self.assertIn("plastic", hint)
        self.assertIn("forceDt", hint)

    def test_old_image_signatures_point_at_a_rebuild(self):
        for signature in ("The constitutive model was not dispatched",
                          "Unknown state variable: ElasticStrain",
                          'The tag "PorousMarmot" is invalid'):
            with self.subTest(signature=signature):
                self.assertIn("rebuild", jobs._log_hint(signature).lower())

    def test_wrong_library_and_nonconvergence(self):
        self.assertIn("Materials page", jobs._log_hint("cannot load behaviour"))
        self.assertIn("load step",
                      jobs._log_hint("Nonconverged solutions not allowed"))

    def test_an_unknown_failure_gets_no_hint(self):
        self.assertEqual(jobs._log_hint("something entirely different"), "")


class _RecordingDB:
    """A tiny in-memory jobs table for exercising ``JobRunner._run()``."""

    def __init__(self, params: dict | None = None):
        self.jobs: dict[int, dict] = {}
        self.params = params or {}
        self._next = 1

    def running_jobs(self):
        return []

    def create_job(self, case_id, stage, backend="", details=None):
        jid = self._next
        self._next += 1
        self.jobs[jid] = {"id": jid, "case_id": case_id, "stage": stage,
                          "backend": backend, "details": dict(details or {}),
                          "status": "queued", "log_path": None,
                          "started_at": None, "ended_at": None,
                          "returncode": None}
        return jid

    def get_job(self, job_id):
        return dict(self.jobs[job_id])

    def get_case(self, case_id):
        # name "" makes cases_root/<name> the case directory the test uses
        return {"id": case_id, "name": "", "params": dict(self.params)}

    def update_job(self, job_id, **fields):
        self.jobs[job_id].update(fields)

    def add_artifact(self, *args, **kwargs):
        pass


class ConstitutiveStageTests(unittest.TestCase):
    """The Marmot/MFront run stage: deck rewrite, image and library routing."""

    DECK = """<?xml version="1.0" ?>
<Problem>
  <Constitutive>
    <PorousElasticIsotropic name="porousRock" solidModelName="rock"
      porosityModelName="rockPorosity" permeabilityModelName="rockPerm"/>
    <ElasticIsotropic name="rock" defaultDensity="2700"
      defaultYoungModulus="14.95e9" defaultPoissonRatio="0.15"/>
  </Constitutive>
</Problem>
"""

    class Config:
        STOCK = "dfn-geos:1.1"
        MAT = "dfn-geos-mat:1.0"

        def __init__(self, mat=True, backend="docker"):
            self._mat, self._backend = mat, backend

        def __getitem__(self, key):
            return {"geos_exe": "" if self._backend == "docker" else "/x/geosx",
                    "dfnworks_docker_image": "ees16/dfnworks:latest"}.get(key, "")

        def resolve_backend(self, _name):
            return self._backend, (self.STOCK if self._backend == "docker"
                                   else "")

        def geos_mat_image(self):
            return self.MAT if self._mat else ""

        def geos_mat_ready(self):
            return bool(self._mat)

        def pythonpath_entries(self):
            return []

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.case_dir = Path(tmp.name)
        (self.case_dir / "deck.xml").write_text(self.DECK)

    def test_marmot_case_runs_the_rewritten_deck(self):
        case = {"name": "c", "params": {"deck": "deck.xml",
                                        "constitutive": "marmot"}}
        argv, _env, _cwd, _shell = jobs.stage_geos_run(
            self.Config(), case, self.case_dir)
        self.assertIn("deck__marmot.xml", argv[-1])      # the variant deck
        self.assertTrue((self.case_dir / "deck__marmot.xml").is_file())
        self.assertIn("<PorousMarmot",
                      (self.case_dir / "deck__marmot.xml").read_text())
        # the report is kept for the user
        log = (self.case_dir / "logs" / "constitutive.log").read_text()
        self.assertIn("marmot", log)
        self.assertIn("replaced rock", log)

    def test_model_label_per_setup(self):
        self.assertEqual(jobs.model_label({}), "Built-in GEOS")
        self.assertEqual(jobs.model_label({"constitutive": "marmot",
                                           "marmot_model": "VONMISES"}),
                         "Marmot · VONMISES")
        self.assertEqual(jobs.model_label({"constitutive": "mfront"}),
                         "MFront · built-in linear-elastic")
        self.assertEqual(jobs.model_label({"regions": {
            "a": {"backend": "marmot"}, "b": {"backend": "mfront"}}}),
            "Mixed (marmot + mfront)")

    def test_collect_artifacts_picks_the_newest_pvd(self):
        tmp = Path(tempfile.mkdtemp(prefix="wb-art-"))
        (tmp / "old__builtin.pvd").write_text("x")
        (tmp / "new__regions.pvd").write_text("x")
        os.utime(tmp / "old__builtin.pvd", (1000, 1000))
        os.utime(tmp / "new__regions.pvd", (2000, 2000))
        det = jobs.collect_artifacts(jobs.STAGE_GEOS_RUN, tmp, None, 0)
        self.assertEqual(det["time_series"], "new__regions.pvd")
        self.assertEqual(det["paraview"][0], "new__regions.pvd")

    def test_the_mesh_probe_output_is_not_a_simulation_result(self):
        tmp = Path(tempfile.mkdtemp(prefix="wb-art-"))
        (tmp / "dfn_edfm.pvd").write_text("x")
        (tmp / "mesh_probe.pvd").write_text("x")
        (tmp / "mesh_probe").mkdir()
        (tmp / "mesh_probe" / "000001.vtm").write_text("x")
        os.utime(tmp / "dfn_edfm.pvd", (1000, 1000))
        os.utime(tmp / "mesh_probe.pvd", (3000, 3000))   # newer than the run
        det = jobs.collect_artifacts(jobs.STAGE_GEOS_RUN, tmp, None, 0)
        self.assertEqual(det["time_series"], "dfn_edfm.pvd")
        self.assertNotIn("mesh_probe.pvd", det["plots"])
        self.assertFalse(any(p.startswith("mesh_probe/")
                             for p in det["plots"]))

    def test_per_region_marmot_uses_the_materials_image(self):
        """A __regions.xml case must run in dfn-geos-mat, not plain dfn-geos."""
        runner = jobs.JobRunner(self.Config(), _FakeDB(), self.case_dir)
        case = {"name": "c", "params": {
            "regions": {"rock": {"backend": "marmot",
                                 "model": "LinearElastic"}}}}
        argv, _env = runner._dockerize(["geosx", "-i", "deck.xml"], {},
                                       self.case_dir, jobs.STAGE_GEOS_RUN, case)
        self.assertIn(self.Config.MAT, " ".join(argv))

    def test_missing_mat_image_is_a_clear_error(self):
        case = {"name": "c", "params": {"deck": "deck.xml",
                                        "constitutive": "marmot"}}
        with self.assertRaises(RuntimeError) as ctx:
            jobs.stage_geos_run(self.Config(mat=False), case, self.case_dir)
        self.assertIn("dfn-geos-mat", str(ctx.exception))

    def test_builtin_case_is_untouched(self):
        case = {"name": "c", "params": {"deck": "deck.xml",
                                        "constitutive": "builtin"}}
        argv, _env, _cwd, _shell = jobs.stage_geos_run(
            self.Config(), case, self.case_dir)
        self.assertIn("deck.xml", argv[-1])
        self.assertNotIn("__marmot", " ".join(argv))
        self.assertFalse((self.case_dir / "deck__marmot.xml").exists())

    def test_a_deck_that_already_declares_mfront_compiles_nothing(self):
        """The kirsch/mfront sample ships its own <MFront>: do not compile."""
        (self.case_dir / "deck.xml").write_text(
            '<Problem><Constitutive><MFront name="rock" '
            'library="/opt/materials/hoek_brown/libHoekBrownC2.so" '
            'behaviour="HoekBrownC2" materialProperties="YoungModulus:1.0"/></Constitutive></Problem>')
        case = {"name": "c", "params": {"deck": "deck.xml",
                                        "constitutive": "mfront"}}
        with mock.patch("panel.mfront_catalog.ensure_compiled") as ensure:
            argv, _env, _cwd, _shell = jobs.stage_geos_run(
                self.Config(), case, self.case_dir)
        ensure.assert_not_called()
        self.assertIn("deck.xml", argv[-1])
        self.assertIn("the deck already declares <MFront>",
                      (self.case_dir / "logs" / "constitutive.log").read_text())

    def test_mfront_falls_back_to_the_built_in_behaviour(self):
        """No library given: the panel compiles the catalog behaviour itself."""
        lib = self.case_dir.parent / "builtin-lib" / "libBehaviour.so"
        lib.parent.mkdir(parents=True, exist_ok=True)
        lib.write_bytes(b"\x7fELF")
        with mock.patch("panel.mfront_catalog.ensure_compiled",
                        return_value={"ok": True, "library": str(lib),
                                      "behaviour": "IsotropicLinearElasticity",
                                      "cached": False, "log": "",
                                      "backend": "docker image dfn-materials:1.0"}):
            case = {"name": "c", "params": {"deck": "deck.xml",
                                            "constitutive": "mfront"}}
            argv, _env, _cwd, _shell = jobs.stage_geos_run(
                self.Config(), case, self.case_dir)
        variant = (self.case_dir / "deck__mfront.xml").read_text()
        self.assertIn('behaviour="IsotropicLinearElasticity"', variant)
        self.assertIn('library="./libIsotropicLinearElasticity.so"', variant)
        # the deck's moduli were mapped automatically
        self.assertIn("YoungModulus:", variant)
        self.assertIn("PoissonRatio:", variant)
        self.assertTrue((self.case_dir / "libIsotropicLinearElasticity.so").is_file())
        self.assertTrue(any("__mfront" in a for a in argv))
        # the case log records what was done
        log = (self.case_dir / "logs" / "constitutive.log").read_text()
        self.assertIn("built-in behaviour IsotropicLinearElasticity", log)

    def test_mfront_infers_the_behaviour_from_the_library_name(self):
        """A library on its own is enough when its name says what it holds."""
        lib = self.case_dir.parent / "libHoekBrownC2.so"
        lib.write_bytes(b"\x7fELF")
        case = {"name": "c", "params": {
            "deck": "deck.xml", "constitutive": "mfront",
            "mfront_library": str(lib),
            "mfront_properties": "UniaxialCompressiveStrengthF:30.0"}}
        jobs.stage_geos_run(self.Config(), case, self.case_dir)
        variant = (self.case_dir / "deck__mfront.xml").read_text()
        self.assertIn('behaviour="HoekBrownC2"', variant)
        log = (self.case_dir / "logs" / "constitutive.log").read_text()
        self.assertIn("using 'HoekBrownC2' from the library name", log)

    def test_mfront_with_a_generic_library_name_still_asks(self):
        """libBehaviour.so says nothing: the panel asks instead of guessing."""
        lib = self.case_dir.parent / "libBehaviour.so"
        lib.write_bytes(b"\x7fELF")
        case = {"name": "c", "params": {
            "deck": "deck.xml", "constitutive": "mfront",
            "mfront_library": str(lib)}}
        with self.assertRaises(jobs.StageBlocked) as ctx:
            jobs.stage_geos_run(self.Config(), case, self.case_dir)
        self.assertEqual(ctx.exception.status, jobs.BLOCKED_CONFIG)
        self.assertIn("behaviour name", str(ctx.exception))

    def test_mfront_when_the_built_in_behaviour_cannot_be_compiled(self):
        with mock.patch("panel.mfront_catalog.ensure_compiled",
                        return_value={"ok": False, "library": "",
                                      "behaviour": "IsotropicLinearElasticity",
                                      "cached": False, "log": "mfront: not found"}):
            case = {"name": "c", "params": {"deck": "deck.xml",
                                            "constitutive": "mfront"}}
            with self.assertRaises(jobs.StageBlocked) as ctx:
                jobs.stage_geos_run(self.Config(), case, self.case_dir)
        self.assertEqual(ctx.exception.status, jobs.BLOCKED_CONFIG)
        message = str(ctx.exception)
        self.assertIn("MFront", message)
        self.assertIn("Materials page", message)

    def test_a_deck_with_nothing_to_replace_is_unsupported(self):
        (self.case_dir / "deck.xml").write_text(
            "<Problem><Mesh/></Problem>")
        case = {"name": "c", "params": {"deck": "deck.xml",
                                        "constitutive": "marmot"}}
        with self.assertRaises(jobs.StageBlocked) as ctx:
            jobs.stage_geos_run(self.Config(), case, self.case_dir)
        self.assertEqual(ctx.exception.status, jobs.BLOCKED_UNSUPPORTED)
        self.assertIn("no solid model to replace", str(ctx.exception))

    def test_a_non_elastic_solid_says_not_supported(self):
        (self.case_dir / "deck.xml").write_text(
            '<Problem><Constitutive>'
            '<DruckerPrager name="rock" defaultCohesion="1e6" '
            'defaultFrictionAngle="30" defaultDilationAngle="0" '
            'defaultHardening="0.001"/></Constitutive></Problem>')
        case = {"name": "c", "params": {"deck": "deck.xml",
                                        "constitutive": "marmot"}}
        with self.assertRaises(jobs.StageBlocked) as ctx:
            jobs.stage_geos_run(self.Config(), case, self.case_dir)
        self.assertEqual(ctx.exception.status, jobs.BLOCKED_UNSUPPORTED)
        message = str(ctx.exception)
        self.assertIn("Not supported", message)
        self.assertIn("DruckerPrager", message)     # names the model
        self.assertIn("Built-in GEOS", message)     # and the way out

    def test_a_deck_that_needs_more_files(self):
        (self.case_dir / "deck.xml").write_text(
            '<Problem>'
            '<Mesh><VTKMesh name="m" file="not-uploaded.vtm"/></Mesh>'
            '<Constitutive><ElasticIsotropic name="rock" '
            'defaultYoungModulus="1.0e9" defaultPoissonRatio="0.2"/>'
            '</Constitutive></Problem>')
        case = {"name": "c", "params": {"deck": "deck.xml",
                                        "constitutive": "builtin"}}
        with self.assertRaises(jobs.StageBlocked) as ctx:
            jobs.stage_geos_run(self.Config(), case, self.case_dir)
        self.assertEqual(ctx.exception.status, jobs.BLOCKED_FILES)
        self.assertIn("not-uploaded.vtm", str(ctx.exception))

    def test_a_blocked_stage_sets_a_blocked_job_status(self):
        """The runner records the status and the message, not a bare failure."""
        (self.case_dir / "deck.xml").write_text("<Problem><Mesh/></Problem>")
        runner = jobs.JobRunner(self.Config(), _FakeDB(), self.case_dir)
        db = _RecordingDB({"deck": "deck.xml", "constitutive": "marmot"})
        runner.db = db
        job_id = db.create_job(1, jobs.STAGE_GEOS_RUN, backend="docker")

        runner._run(job_id)

        job = db.get_job(job_id)
        self.assertEqual(job["status"], jobs.BLOCKED_UNSUPPORTED)
        self.assertEqual(job["details"]["blocked"], jobs.BLOCKED_UNSUPPORTED)
        self.assertIn("no solid model to replace", job["details"]["message"])
        log = (self.case_dir / "logs" / f"job_{job_id}.log").read_text()
        self.assertIn("BLOCKED", log)

    def test_a_deck_that_already_uses_marmot_runs_as_is(self):
        # the marmot/mfront samples ship the external model already: selecting
        # that backend must run the deck, not fail with "cannot be rewritten"
        (self.case_dir / "deck.xml").write_text(self.DECK.replace(
            "<ElasticIsotropic", "<Marmot").replace(
            'defaultYoungModulus="14.95e9" defaultPoissonRatio="0.15"',
            'model="LinearElastic" materialProperties="14.95e9;0.15"'))
        case = {"name": "c", "params": {"deck": "deck.xml",
                                        "constitutive": "marmot"}}
        argv, _env, _cwd, _shell = jobs.stage_geos_run(
            self.Config(), case, self.case_dir)
        self.assertIn("deck.xml", argv[-1])
        self.assertNotIn("__marmot", " ".join(argv))
        self.assertFalse((self.case_dir / "deck__marmot.xml").exists())

    # --- MFront + embedded-fracture solver: refused up front ----------------
    _EF_DECK = """<?xml version="1.0" ?>
<Problem>
  <Solvers>
    <SolidMechanicsEmbeddedFractures name="mechSolve" initialDt="10"/>
  </Solvers>
  <Constitutive>
    <ElasticIsotropic name="rock" defaultDensity="2700"
      defaultYoungModulus="14.95e9" defaultPoissonRatio="0.15"/>
  </Constitutive>
</Problem>
"""

    def _write_ef_deck(self):
        p = self.case_dir / "ef.xml"
        p.write_text(self._EF_DECK)
        return p

    def test_mfront_on_the_embedded_fracture_solver_is_refused(self):
        """The coupled residual stalls and GEOS aborts; block it, don't run it."""
        deck = self._write_ef_deck()
        with self.assertRaises(jobs.StageBlocked) as ctx:
            jobs._guard_compat(deck, "mfront")
        self.assertEqual(ctx.exception.status, jobs.BLOCKED_UNSUPPORTED)
        msg = str(ctx.exception)
        self.assertIn("Nonconverged", msg)
        self.assertIn("Built-in GEOS", msg)             # names the way out

    def test_builtin_and_marmot_on_the_embedded_fracture_solver_pass(self):
        deck = self._write_ef_deck()
        jobs._guard_compat(deck, "builtin")             # must not raise
        jobs._guard_compat(deck, "marmot")              # lays to LinearElastic

    def test_plastic_marmot_on_the_embedded_fracture_solver_is_refused(self):
        """A plastic model only fails once it yields: refuse it, don't run it."""
        deck = self._write_ef_deck()
        for mid in ("VONMISES", "RANKINESOFTENINGPLASTICITY"):
            with self.assertRaises(jobs.StageBlocked) as ctx:
                jobs._guard_compat(deck, "marmot", mid)
            self.assertEqual(ctx.exception.status, jobs.BLOCKED_UNSUPPORTED)
            self.assertIn("yields", str(ctx.exception))
        jobs._guard_compat(deck, "marmot", "LinearElastic")   # must not raise

    def test_a_per_region_plastic_marmot_assignment_is_refused(self):
        self._write_ef_deck()
        case = {"name": "c", "params": {
            "deck": "ef.xml",
            "regions": {"rock": {"backend": "marmot", "model": "VONMISES"}}}}
        with self.assertRaises(jobs.StageBlocked) as ctx:
            jobs.stage_geos_run(self.Config(), case, self.case_dir)
        self.assertEqual(ctx.exception.status, jobs.BLOCKED_UNSUPPORTED)
        self.assertIn("yields", str(ctx.exception))

    def test_a_per_region_mfront_assignment_is_refused_before_the_run(self):
        self._write_ef_deck()
        case = {"name": "c", "params": {
            "deck": "ef.xml",
            "regions": {"rock": {"backend": "mfront",
                                 "library": "", "behaviour": ""}}}}
        with self.assertRaises(jobs.StageBlocked) as ctx:
            jobs.stage_geos_run(self.Config(), case, self.case_dir)
        self.assertEqual(ctx.exception.status, jobs.BLOCKED_UNSUPPORTED)
        self.assertIn("Nonconverged", str(ctx.exception))

    def test_a_per_region_marmot_assignment_is_not_refused_by_the_guard(self):
        self._write_ef_deck()
        case = {"name": "c", "params": {
            "deck": "ef.xml",
            "regions": {"rock": {"backend": "marmot",
                                 "model": "LinearElastic"}}}}
        # The guard must let Marmot through; preparation may still want Docker,
        # so assert only that the block is *not* the compatibility refusal.
        try:
            jobs.stage_geos_run(self.Config(), case, self.case_dir)
        except jobs.StageBlocked as exc:
            self.assertNotIn("Nonconverged", str(exc))

    def test_per_region_mfront_infers_the_behaviour_from_the_library(self):
        """A per-region MFront library with no behaviour name (libHoekBrownC2.so
        -> HoekBrownC2) must not block with 'library/behaviour not given'."""
        case = {"name": "c", "params": {
            "deck": "deck.xml",
            "regions": {"rock": {"backend": "mfront",
                                 "library": "/opt/materials/hoek_brown/"
                                            "libHoekBrownC2.so",
                                 "behaviour": ""}}}}
        jobs.stage_geos_run(self.Config(), case, self.case_dir)
        variant = (self.case_dir / "deck__regions.xml").read_text()
        self.assertIn('behaviour="HoekBrownC2"', variant)
        # the Hoek-Brown-specific properties are filled from the preset,
        # converted from the OGS benchmark's MPa to SI (Pa) ...
        self.assertIn("UniaxialCompressiveStrengthF:30000000", variant)
        # ... and the deck's own stiffness is used, not the OGS example values
        self.assertIn("YoungModulus:14950000000", variant)
        self.assertNotIn("YoungModulus:10000.", variant)
        log = (self.case_dir / "logs" / "constitutive.log").read_text()
        self.assertIn("inferred from libHoekBrownC2.so", log)
        self.assertIn("HoekBrownC2 property preset", log)

    def test_per_region_mfront_with_a_generic_library_still_asks(self):
        """libBehaviour.so says nothing, so the name is still required."""
        case = {"name": "c", "params": {
            "deck": "deck.xml",
            "regions": {"rock": {"backend": "mfront",
                                 "library": "/opt/materials/libBehaviour.so",
                                 "behaviour": ""}}}}
        with self.assertRaises(jobs.StageBlocked) as ctx:
            jobs.stage_geos_run(self.Config(), case, self.case_dir)
        self.assertEqual(ctx.exception.status, jobs.BLOCKED_CONFIG)
        self.assertIn("library/behaviour not given", str(ctx.exception))

    def test_a_behaviour_missing_a_declared_property_is_refused(self):
        """MFront would abort with 'failed to integrate'; refuse it up front."""
        case = {"name": "c", "params": {
            "deck": "deck.xml",
            "regions": {"rock": {"backend": "mfront",
                                 "library": "/opt/materials/libCustom.so",
                                 "behaviour": "Custom"}}}}
        spec = [("UniaxialCompressiveStrengthF", "stress"), ("a", "real")]
        with mock.patch.object(jobs, "_behaviour_property_gap",
                               return_value=["UniaxialCompressiveStrengthF"]):
            with self.assertRaises(jobs.StageBlocked) as ctx:
                jobs.stage_geos_run(self.Config(), case, self.case_dir)
        self.assertEqual(ctx.exception.status, jobs.BLOCKED_CONFIG)
        self.assertIn("missing required material properties", str(ctx.exception))
        self.assertIn("UniaxialCompressiveStrengthF", str(ctx.exception))

    def test_mfront_library_is_copied_and_referenced_relative(self):
        lib = self.case_dir.parent / "libHoekBrownC2.so"
        lib.write_bytes(b"\x7fELF")
        case = {"name": "c", "params": {
            "deck": "deck.xml", "constitutive": "mfront",
            "mfront_library": str(lib), "mfront_behaviour": "HoekBrownC2",
            "mfront_properties": "UniaxialCompressiveStrengthF:30.0"}}
        _argv, _env, _cwd, _shell = jobs.stage_geos_run(
            self.Config(), case, self.case_dir)
        self.assertTrue((self.case_dir / "libHoekBrownC2.so").is_file())
        variant = (self.case_dir / "deck__mfront.xml").read_text()
        self.assertIn('library="./libHoekBrownC2.so"', variant)
        self.assertIn("<PorousMFront", variant)

    def test_mfront_library_reference_depends_on_the_run_mode(self):
        lib = self.case_dir.parent / "libHB.so"
        lib.write_bytes(b"\x7fELF")
        params = {"mfront_library": str(lib)}
        # docker: CWD is the case root (/app), so a relative './name'
        self.assertEqual(jobs._mfront_library(params, self.case_dir, True),
                         "./libHB.so")
        # native: absolute, independent of the working directory
        self.assertEqual(jobs._mfront_library(params, self.case_dir, False),
                         str(self.case_dir / "libHB.so"))
        self.assertTrue((self.case_dir / "libHB.so").is_file())
        # a path that is not on the host is passed through (baked into the image)
        self.assertEqual(jobs._mfront_library({"mfront_library": "/opt/x.so"},
                                              self.case_dir, True),
                         "/opt/x.so")

    def test_dockerize_uses_the_mat_image_for_an_external_case(self):
        runner = jobs.JobRunner(self.Config(), _FakeDB(), self.case_dir)
        case = {"params": {"constitutive": "marmot"}}
        cmd, _env = runner._dockerize(
            ["/opt/geos/bin/geosx", "-i", str(self.case_dir / "d.xml")],
            {}, self.case_dir, jobs.STAGE_GEOS_RUN, case)
        self.assertIn(self.Config.MAT, cmd)

    def test_dockerize_keeps_the_stock_image_for_a_builtin_case(self):
        runner = jobs.JobRunner(self.Config(), _FakeDB(), self.case_dir)
        case = {"params": {"constitutive": "builtin"}}
        cmd, _env = runner._dockerize(
            ["/opt/geos/bin/geosx", "-i", str(self.case_dir / "d.xml")],
            {}, self.case_dir, jobs.STAGE_GEOS_RUN, case)
        self.assertIn(self.Config.STOCK, cmd)
        self.assertNotIn(self.Config.MAT, cmd)


class PerRegionStageTests(unittest.TestCase):
    """The per-region run stage: one deck, several backends."""

    Config = ConstitutiveStageTests.Config

    DECK = """<?xml version="1.0" ?>
<Problem>
  <Constitutive>
    <ElasticIsotropic name="rock1" defaultYoungModulus="1.0e9"
      defaultPoissonRatio="0.2"/>
    <ElasticIsotropic name="rock2" defaultYoungModulus="2.0e9"
      defaultPoissonRatio="0.3"/>
    <ElasticIsotropic name="rock3" defaultYoungModulus="3.0e9"
      defaultPoissonRatio="0.25"/>
  </Constitutive>
  <ElementRegions>
    <CellElementRegion name="L1" cellBlocks="{ cb0 }" materialList="{ rock1 }"/>
    <CellElementRegion name="L2" cellBlocks="{ cb1 }" materialList="{ rock2 }"/>
    <CellElementRegion name="L3" cellBlocks="{ cb2 }" materialList="{ rock3 }"/>
  </ElementRegions>
</Problem>
"""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.case_dir = Path(tmp.name)
        (self.case_dir / "deck.xml").write_text(self.DECK)

    def test_mixed_backends_run_the_regions_variant(self):
        case = {"name": "c", "params": {"deck": "deck.xml", "regions": {
            "rock1": {"backend": "marmot", "model": "LinearElastic"},
            "rock2": {"backend": "builtin"},
            "rock3": {"backend": "marmot", "model": "LinearElastic",
                      "properties": "9.0e9;0.3"},
        }}}
        argv, _env, _cwd, _shell = jobs.stage_geos_run(
            self.Config(), case, self.case_dir)
        self.assertIn("deck__regions.xml", argv[-1])
        variant = (self.case_dir / "deck__regions.xml").read_text()
        self.assertIn('<Marmot name="rock1"', variant)
        self.assertIn('<ElasticIsotropic name="rock2"', variant)
        self.assertIn('materialProperties="9.0e9;0.3"', variant)
        # the per-region review is written for the user
        report = (self.case_dir / "logs" / "constitutive_review.md").read_text()
        self.assertIn("L1", report)
        self.assertIn("marmot", report)
        self.assertIn("builtin", report)

    def test_per_region_mfront_library_is_staged(self):
        lib = self.case_dir.parent / "libHoekBrownC2.so"
        lib.write_bytes(b"\x7fELF")
        case = {"name": "c", "params": {"deck": "deck.xml", "regions": {
            "rock1": {"backend": "mfront", "library": str(lib),
                      "behaviour": "HoekBrownC2",
                      "properties": "UniaxialCompressiveStrengthF:30.0"},
        }}}
        jobs.stage_geos_run(self.Config(), case, self.case_dir)
        variant = (self.case_dir / "deck__regions.xml").read_text()
        self.assertIn('behaviour="HoekBrownC2"', variant)
        self.assertIn('library="./libHoekBrownC2.so"', variant)
        self.assertTrue((self.case_dir / "libHoekBrownC2.so").is_file())

    def test_per_region_mfront_falls_back_to_the_built_in_behaviour(self):
        lib = self.case_dir.parent / "builtin-lib" / "libBehaviour.so"
        lib.parent.mkdir(parents=True, exist_ok=True)
        lib.write_bytes(b"\x7fELF")
        with mock.patch("panel.mfront_catalog.ensure_compiled",
                        return_value={"ok": True, "library": str(lib),
                                      "behaviour": "IsotropicLinearElasticity",
                                      "cached": False, "log": "",
                                      "backend": "docker image"}):
            case = {"name": "c", "params": {"deck": "deck.xml", "regions": {
                "rock1": {"backend": "mfront"}}}}    # no library, no behaviour
            jobs.stage_geos_run(self.Config(), case, self.case_dir)
        variant = (self.case_dir / "deck__regions.xml").read_text()
        self.assertIn('behaviour="IsotropicLinearElasticity"', variant)
        self.assertIn('library="./libIsotropicLinearElasticity.so"', variant)

    def test_per_region_missing_inputs_block_the_run(self):
        # an added solid with no properties cannot be built
        case = {"name": "c", "params": {"deck": "deck.xml", "regions": {
            "rockNew": {"backend": "marmot"}}}}
        with self.assertRaises(jobs.StageBlocked) as ctx:
            jobs.stage_geos_run(self.Config(), case, self.case_dir)
        self.assertEqual(ctx.exception.status, jobs.BLOCKED_CONFIG)

    def test_all_builtin_regions_leave_the_deck_alone(self):
        case = {"name": "c", "params": {"deck": "deck.xml", "regions": {
            "rock1": {"backend": "builtin"},
            "rock2": {"backend": "builtin"},
            "rock3": {"backend": "builtin"},
        }}}
        argv, _env, _cwd, _shell = jobs.stage_geos_run(
            self.Config(), case, self.case_dir)
        self.assertIn("deck.xml", argv[-1])
        self.assertNotIn("__regions", " ".join(argv))


class InpMeshDeckTests(unittest.TestCase):
    """A GEOS XML deck pointing at an uploaded .inp mesh runs on that mesh."""

    DECK = """<?xml version="1.0" ?>
<Problem>
  <Mesh><VTKMesh name="m" file="model.inp" useGlobalIds="0"/></Mesh>
  <Constitutive>
    <ElasticIsotropic name="rock" defaultDensity="2700"
      defaultYoungModulus="1.0e10" defaultPoissonRatio="0.25"/>
  </Constitutive>
</Problem>
"""
    UCD = """4 1 0 0 0
1 0 0 0
2 10 0 0
3 0 20 0
4 0 0 30
1 1 tet 1 2 3 4
"""

    class Config:
        def __getitem__(self, key):
            return "dfn-geos:1.1" if key == "geos_docker_image" else ""

        def resolve_backend(self, _name):
            return "docker", "dfn-geos:1.1"

        def geos_mat_ready(self):
            return False

        def pythonpath_entries(self):
            return []

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.case_dir = Path(tmp.name)
        (self.case_dir / "deck.xml").write_text(self.DECK)
        (self.case_dir / "model.inp").write_text(self.UCD)

    def test_the_referenced_inp_is_converted_and_the_deck_repointed(self):
        case = {"name": "c", "params": {"deck": "deck.xml"}}
        _argv, _env, _cwd, _shell = jobs.stage_geos_run(
            self.Config(), case, self.case_dir)
        text = (self.case_dir / "deck.xml").read_text()
        self.assertIn('file="model.vtu"', text)
        self.assertNotIn('file="model.inp"', text)
        vtu = self.case_dir / "model.vtu"
        self.assertTrue(vtu.is_file(), "the converted mesh is next to the deck")
        self.assertIn('<VTKFile type="UnstructuredGrid"', vtu.read_text())


if __name__ == "__main__":
    unittest.main()

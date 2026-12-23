"""No model calls or benchmark keys. Coordinates below are synthetic."""
import contextlib
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from grader import assembly_change as g


class AssemblyChange(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.folder = self.root / "run"
        self.task = dict(schema=g.VERSION, centers_mm=[[0, 0, 0], [1, 0, 0], [2, 0, 0]],
                         repair=[["1", 0, 1, 0, 0]], change=[["1-2", 0, 1, 0, 90]],
                         input_sha256=g.digest(b"fixture"), change_brief="Change the pose.")
        self.plan = json.dumps(self.task).encode()
        self.first = b'MOVES=[["1",0,1,0,0]]'
        self.final = b'MOVES=[["1-2",0,1,0,90]]'

    def test_freeze_grade_and_tamper(self):
        seal = g.freeze(self.plan, b"fixture", self.first, self.folder)
        self.assertEqual((self.folder / "change.txt").read_text(), self.task["change_brief"])
        grade = g.score(self.plan, self.folder, seal, self.final)
        self.assertEqual(grade["status"], "pass")
        self.assertEqual(grade["export_quality"], "not_assessed")
        self.assertEqual(g.score(self.plan, self.folder, seal, self.first)["status"], "fail")
        with self.assertRaises(FileExistsError):
            g.freeze(self.plan, b"fixture", self.first, self.folder)
        with self.assertRaises(ValueError):
            g.score(self.plan + b" ", self.folder, seal, self.final)
        with self.assertRaises(ValueError):
            g.score(self.plan, self.folder, "0"*64, self.final)
        (self.folder / "repair.txt").write_bytes(self.final)
        with self.assertRaises(ValueError):
            g.score(self.plan, self.folder, seal, self.final)

    def test_reject_before_reveal(self):
        with self.assertRaises(ValueError):
            g.freeze(self.plan, b"stale", self.first, self.folder)
        self.assertFalse(self.folder.exists())
        for bad in [dict(self.task, change=self.task["repair"]),
                    dict(self.task, change=[["1", 0, 1.01, 0, 0]]),
                    dict(self.task, centers_mm=[[0, 0, False]]),
                    dict(self.task, schema="v2")]:
            with self.assertRaises(ValueError):
                g.validate(json.dumps(bad).encode())

    def test_failure_then_recovery_stays_visible(self):
        seal = g.freeze(self.plan, b"fixture", b"MOVES=[]", self.folder)
        result = g.score(self.plan, self.folder, seal, self.final)
        self.assertEqual(result["status"], "fail")
        self.assertEqual(result["revision"]["status"], "pass")

    def test_invalid_answer(self):
        for s in (b'', b'MOVES=[["1,1",0,0,0,0]]', b'MOVES=[["1-3",0,0,0,90]]',
                  b'MOVES=[["1",true,0,0,0]]', b'MOVES=[["1",1e999,0,0,0]]',
                  b'MOVES=null', b'MOVES=[["2-1",0,0,0,0]]', self.final+b'\nMOVES=broken'):
            self.assertEqual(g.evaluate(self.task, "change", s)["status"], "incomplete")

    def test_signed_angle_and_scope(self):
        for s, result in [(b'MOVES=[["1,2",0,1,0,-270]]', "pass"),
                          (b'MOVES=[["1-2",0,1,0,-90]]', "fail"),
                          (b'MOVES=[["1-2",0,1,0,90.03]]', "fail"),
                          (b'MOVES=[["1-2",0.051,1,0,90]]', "fail"),
                          (b'MOVES=[["1-2",0,1,0,90],["0",0,0,0,0]]', "fail")]:
            self.assertEqual(g.evaluate(self.task, "change", s)["status"], result)
        self.assertAlmostEqual(g.position([1, 0, 0], [0, 1, 0, 90])[1], 2)

    def test_cli_outputs_are_exclusive(self):
        for name, data in [("task", self.plan), ("input", b"fixture"),
                           ("a", self.first), ("b", self.final)]:
            (self.root/name).write_bytes(data)
        def call(action, files, *args):
            return g.main([action, *[str(self.root/f) for f in files.split()], *args])
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(call("freeze", "task input a run"), 0)
            seal = out.getvalue().strip()
            self.assertEqual(call("grade", "task run b result", "--seal", seal), 0)
            self.assertEqual(call("grade", "task run b result", "--seal", seal), 3)

    def test_export_quality_is_independent(self):
        try:
            import scipy.optimize  # noqa: F401
        except ImportError:
            self.skipTest("optional export dependencies")
        a = dict(c=[0, 0, 0], b=[1, 1, 1], area=6, v=1, valid=True)
        b = dict(a, c=[1, 0, 0])
        invalid = dict(a, valid=False)
        self.assertEqual(g.compare([a, b], [b, a])["status"], "pass")
        self.assertEqual(g.compare([a, b], [b, invalid])["new_invalid"], 1)
        self.assertEqual(g.compare([invalid], [invalid])["new_invalid"], 0)
        self.assertFalse(g.compare([invalid], [invalid])["all_valid"])
        self.assertFalse(g.compare([a, b], [a])["all_match"])
        self.assertFalse(g.compare([a], [b])["all_match"])
        with self.assertRaises(ValueError):
            g.compare([a], [dict(a, area=float("nan"))])

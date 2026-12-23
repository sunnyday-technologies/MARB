"""Run a synthetic two-stage check without credentials, CAD or a model."""
from pathlib import Path
import argparse

from grader import assembly_change as g


def demo(folder):
    folder.mkdir(mode=0o700)
    source = b"id,x_mm,y_mm,z_mm\n0,0,0,0\n1,2,0,0\n2,4,0,0\n"
    (folder / "input.csv").write_bytes(source)
    task = dict(schema=g.VERSION, input_sha256=g.digest(source),
                centers_mm=[[0, 0, 0], [2, 0, 0], [4, 0, 0]],
                repair=[["1", 0, 1, 0, 0]],
                change=[["1-2", 0, 1, 0, 90]],
                change_brief="Turn bodies 1 and 2 by +90 degrees around world Z, "
                             "then translate them by +1 mm in Y from the original input.")
    g.write(folder / "task.json", task)
    plan = (folder / "task.json").read_bytes()
    repair = b'MOVES=[["1",0,1,0,0]]'
    seal = g.freeze(plan, source, repair, folder / "round")
    for name, answer, expected in [
        ("correct", b'MOVES=[["1-2",0,1,0,90]]', "pass"),
        ("wrong_turn", b'MOVES=[["1-2",0,1,0,-90]]', "fail"),
        ("stale", repair, "fail"),
        ("missing", b"", "incomplete"),
    ]:
        report = g.score(plan, folder / "round", seal, answer)
        g.write(folder / (name + ".json"), report)
        print(name, report["status"])
        if report["status"] != expected:
            raise RuntimeError("Unexpected control result")
    print("Synthetic controls only. STEP quality was not tested.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    demo(parser.parse_args().output)

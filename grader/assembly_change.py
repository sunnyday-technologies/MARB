"""Unranked assembly-change pilot. No solver, network or contestant code execution."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import sys

VERSION = "marb.assembly_change.v1"
MAX_PARTS = 256
MM = 0.05
DEG = 0.02


def require(condition):
    if not condition:
        raise ValueError("invalid assembly-change record")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read(path, limit=4_194_304):
    require(path.is_file() and not path.is_symlink())
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    require(len(data) <= limit)
    return data


def unique(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs))
    return obj


def parse(data):
    return json.loads(data, object_pairs_hook=unique)


def write(path, value):
    data = (json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()
    with path.open("xb") as stream:
        stream.write(data)
    return digest(data)


def number(x):
    return type(x) in (float, int) and abs(x) < 1e12 and math.isfinite(x)


def expand(rows, count):
    require(type(rows) is list and len(rows) <= count)
    patch = {}
    for row in rows:
        require(type(row) is list and len(row) == 5)
        ids, *pose = row
        require(isinstance(ids, str) and all(number(x) and abs(x) < 10000 for x in pose))
        for token in ids.split(","):
            token = token.strip()
            require(re.fullmatch(r"[0-9]{1,3}(-[0-9]{1,3})?", token))
            ends = list(map(int, token.split("-")))
            require(0 <= ends[0] <= ends[-1] < count)
            for i in range(ends[0], ends[-1] + 1):
                require(i not in patch)
                patch[i] = pose
    return patch


def validate(data):
    task = parse(data)
    require(type(task) is dict and set(task) == {
        "schema", "centers_mm", "repair", "change", "change_brief", "input_sha256"
    })
    require(task["schema"] == VERSION)
    require(re.fullmatch("[0-9a-f]{64}", task["input_sha256"]))
    require(isinstance(task["change_brief"], str) and task["change_brief"].strip())
    centers = task["centers_mm"]
    require(type(centers) is list and 0 < len(centers) <= MAX_PARTS)
    for xyz in centers:
        require(type(xyz) is list and len(xyz) == 3 and all(map(number, xyz)))
    repair, change = (expand(task[k], len(centers)) for k in ("repair", "change"))
    require(repair != change)
    require(evaluate(task, 'change', ('MOVES=' + json.dumps(task['repair'])).encode())['status'] == 'fail')
    return task


def position(xyz, pose):
    x, y, z = xyz
    dx, dy, dz, angle = pose
    a = math.radians(angle)
    c, s = math.cos(a), math.sin(a)
    return (x*c - y*s + dx, x*s + y*c + dy, z + dz)


def evaluate(task, phase, answer):
    centers = task["centers_mm"]
    expected = expand(task[phase], len(centers))
    try:
        lines = re.findall(r"(?m)^[ \t*\x60]*MOVES\s*=\s*(.*)$", answer.decode("utf-8"))
        require(lines)
        submitted = expand(parse(lines[-1].strip(" *\x60\r\t")), len(centers))
    except (ValueError, TypeError, RecursionError):
        return {"status": "incomplete", "reason": "missing_or_invalid_moves"}
    failures = []
    for i, center in enumerate(centers):
        want = expected.get(i, (0, 0, 0, 0))
        got = submitted.get(i, (0, 0, 0, 0))
        diff = max(abs(x-y) for x, y in zip(position(center, want), position(center, got)))
        yaw = abs((want[3] - got[3] + 180) % 360 - 180)
        wrong_scope = (i in expected) != (i in submitted)
        if wrong_scope or diff > MM or yaw > DEG:
            failures.append(dict(id=i, max_axis_mm=diff, yaw_deg=yaw, wrong_scope=wrong_scope))
    bad = {f["id"] for f in failures}
    return dict(status="fail" if bad else "pass", bodies=len(centers),
                required=len(expected), correct_edits=len(expected.keys() - bad),
                fixed=len(centers) - len(expected), disturbed=len(bad - expected.keys()),
                failures=failures)


def freeze(plan, source, answer, folder):
    """Capture the first response before releasing the next brief to the operator."""
    task = validate(plan)
    require(task["input_sha256"] == digest(source))
    folder.mkdir(mode=0o700)
    with (folder / "repair.txt").open("xb") as stream:
        stream.write(answer)
    seal = write(folder / "receipt.json", dict(schema=VERSION, task=digest(plan),
                 repair=digest(answer), source=digest(source)))
    with (folder / "change.txt").open("xb") as stream:
        stream.write(task["change_brief"].encode())
    return seal


def score(plan, folder, seal, answer):
    receipt = read(folder / "receipt.json")
    require(digest(receipt) == seal)
    task = validate(plan)
    repair = read(folder / "repair.txt")
    require(parse(receipt) == dict(schema=VERSION, task=digest(plan),
                                  repair=digest(repair), source=task["input_sha256"]))
    require(read(folder / "change.txt") == task["change_brief"].encode())
    first = evaluate(task, "repair", repair)
    later = evaluate(task, "change", answer)
    statuses = [first["status"], later["status"]]
    status = "incomplete" if "incomplete" in statuses else "fail" if "fail" in statuses else "pass"
    return dict(schema=VERSION, metric="engineering", receipt=seal, change=digest(answer),
                status=status, repair=first, revision=later, max_axis_mm=MM, yaw_deg=DEG,
                export_quality="not_assessed")


def measure(shape):
    box = shape.BoundingBox()
    return dict(c=list(shape.Center().toTuple()), b=[box.xlen, box.ylen, box.zlen],
                v=shape.Volume(), area=shape.Area(), valid=shape.isValid())


def compare(reference, returned):
    """Match reopened solids one to one. A matching body may still be invalid."""
    import numpy as np
    from scipy.optimize import linear_sum_assignment

    for collection in (reference, returned):
        require(0 < len(collection) <= MAX_PARTS)
        for row in collection:
            require(type(row["valid"]) is bool and number(row["area"]) and number(row["v"]))
            require(row["area"] > 0 and row["v"] != 0)
            for key in ("c", "b"):
                require(len(row[key]) == 3 and all(map(number, row[key])))

    def arrays(key):
        return (np.asarray([r[key] for r in rows], dtype=float) for rows in (reference, returned))

    def absolute(key):
        a, b = arrays(key)
        return np.max(abs(a[:, None] - b[None, :]), axis=2)

    def relative(key):
        a, b = arrays(key)
        return abs(a[:, None] - b[None, :]) / np.maximum(1, abs(a[:, None]))

    pos, box = absolute("c"), absolute("b")
    volume, area = relative("v"), relative("area")
    cost = pos + box + 1000 * np.minimum(1, volume + area)
    rows, cols = linear_sum_assignment(cost)
    matched = 0
    for i, j in zip(rows, cols):
        if pos[i, j] <= MM and box[i, j] <= .1 and volume[i, j] <= .001 and area[i, j] <= .001:
            matched += 1
    invalid = sum(not b["valid"] for b in returned)
    inherited = sum(not a["valid"] for a in reference)
    new = sum(reference[i]["valid"] and not returned[j]["valid"] for i, j in zip(rows, cols))
    complete = len(reference) == len(returned) == matched
    return dict(schema=VERSION, metric="export", expected=len(reference), returned=len(returned),
                matched=matched, all_match=complete, reference_invalid=inherited,
                invalid=invalid, all_valid=invalid == 0, new_invalid=new if len(reference) == len(returned) else None,
                status="pass" if complete and not invalid else "fail")


def check_files(expected, returned):
    import cadquery as cq
    import tempfile

    def load(data, path):
        require(data.lstrip().startswith(b"ISO-10303-21;"))
        path.write_bytes(data)
        shapes = cq.importers.importStep(str(path)).solids().vals()
        require(0 < len(shapes) <= MAX_PARTS)
        return [measure(s) for s in shapes]

    with tempfile.TemporaryDirectory() as root:
        a = load(expected, Path(root) / "expected.step")
        b = load(returned, Path(root) / "returned.step")
        return dict(compare(a, b), cadquery=cq.__version__,
                    reference_sha256=digest(expected), returned_sha256=digest(returned))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for action, fields in {
        "freeze": "task source repair folder",
        "grade": "task folder change out",
        "export": "expected returned out",
    }.items():
        cmd = sub.add_parser(action)
        for name in fields.split():
            cmd.add_argument(name, type=Path)
        if action == "grade":
            cmd.add_argument("--seal", required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "freeze":
            print(freeze(read(args.task), read(args.source, 128 << 20),
                         read(args.repair), args.folder))
            return 0
        if args.command == "grade":
            result = score(read(args.task), args.folder, args.seal, read(args.change))
        else:
            result = check_files(read(args.expected, 128 << 20), read(args.returned, 128 << 20))
        write(args.out, result)
        print(result["metric"], result["status"])
        return {"pass": 0, "fail": 1, "incomplete": 2}[result["status"]]
    except (Exception, KeyboardInterrupt) as exc:
        print("No grade:", type(exc).__name__, file=sys.stderr)
        return 3


if __name__ == "__main__":
    sys.exit(main())

"""Try schtidy on schematics of your own and count what goes wrong.

    python tests/corpus.py "some/folder/**/*.sch" [more] [--move quarter|all|together|none] [--jobs 6]

On the first sheet of every file, a quarter of the parts goes somewhere else,
each by up to 10 mm in x and y, the same way in every run. `all` does that to
all parts, `together` shifts all by 5.08 mm, `none` leaves them. The files are
only read. The moves are random: a pin can land where no wire gets to it, and
such a sheet is counted as wrong although no router could do better.

The last line adds up what makes a drawing easy or hard to follow, before and
after: rails (straight lines with three or more branches), corners, crossings.

The exit code is 1 if a file crashes, or if a pin the router could not reach
is not reported as a problem.
"""
import argparse
import glob
import multiprocessing
import os
import random
import sys
import tempfile
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))

import schtidy      # noqa: E402
from schtidy.check import wires_of      # noqa: E402
from schtidy.eagle import instance_bbox     # noqa: E402
from schtidy.plan import plan_key       # noqa: E402
from schtidy.stretch import runs_of     # noqa: E402

SHARE = {"quarter": 0.25, "all": 1.0}


def scatter(sch, plan, seed, share):
    """Move some of the parts, each to a free place nearby."""
    rnd, sh = random.Random(seed), sch.sheets[0]
    box, movable = {}, []
    for inst in sh.findall("instances/instance"):
        pins = sch.symbol_for(inst.get("part"), inst.get("gate")).pins
        if pins:
            key = plan_key(sh, inst)
            box[key] = instance_bbox(sch, inst)
            if len(pins) > 1:
                movable.append(key)
    movable.sort()
    rnd.shuffle(movable)
    for key in movable[:max(1, int(len(movable) * share))]:
        for _ in range(12):
            dx, dy = 2.54 * rnd.randint(-4, 4), 2.54 * rnd.randint(-4, 4)
            x0, y0, x1, y1 = (v + d for v, d in zip(box[key], (dx, dy, dx, dy)))
            if (dx or dy) and not any(k != key and x0 - 1.27 < b[2] and b[0] < x1 + 1.27 and
                                      y0 - 1.27 < b[3] and b[1] < y1 + 1.27 for k, b in box.items()):
                plan["parts"][key][0] += dx
                plan["parts"][key][1] += dy
                box[key] = (x0, y0, x1, y1)
                break


def rails(sch):
    n = 0
    for seg in sch.sheets[0].findall("nets/net/segment"):
        runs = runs_of(wires_of(seg)) or []
        for axis, c, lo, hi in runs:
            branches = {d for other, d, a, b in runs
                        if other != axis and lo - 0.01 <= d <= hi + 0.01 and a - 0.01 <= c <= b + 0.01}
            n += len(branches) >= 3
    return n


def one(job):
    path, move = job
    row = {"file": os.path.basename(path)}
    fd, out = tempfile.mkstemp(suffix=".sch")
    os.close(fd)
    try:
        sch, plan = schtidy.Sch(path), schtidy.make_plan(path)
        if not plan["parts"]:
            return dict(row, empty=True)
        if move == "together":
            for p in plan["parts"].values():
                p[0] += 5.08
        elif move in SHARE:
            scatter(sch, plan, row["file"], SHARE[move])
        start = time.time()
        result = schtidy.apply_plan(path, plan, out)
        row["seconds"] = time.time() - start
        before, after = schtidy.report(path), schtidy.report(out, path)
        row["unreached"], row["problems"] = len(result.unreached), schtidy.problems(after)
        row["source"] = bool(schtidy.problems(before))
        for k in ("corners", "crossings", "wire_mm"):
            row[k] = before[k], after[k]
        row["rails"] = rails(sch), rails(schtidy.Sch(out))
    except Exception as e:
        row["crash"] = "%s: %s" % (type(e).__name__, e)
    finally:
        os.remove(out)
    return row


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("globs", nargs="+")
    ap.add_argument("--move", choices=("quarter", "all", "together", "none"), default="quarter")
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 2) // 2))
    a = ap.parse_args()
    sys.stdout.reconfigure(errors="replace")
    files = [f for g in a.globs for f in sorted(glob.glob(g, recursive=True))]
    with multiprocessing.Pool(a.jobs) as pool:
        rows = pool.map(one, [(f, a.move) for f in files], 1)
    crash = [r for r in rows if "crash" in r]
    drawn = [r for r in rows if "problems" in r]
    wrong = [r for r in drawn if r["problems"]]
    missed = [r for r in drawn if r["unreached"] and not r["problems"]]
    for r in crash:
        print("CRASH  %s  %s" % (r["file"], r["crash"][:150]))
    for r in wrong:
        print("wrong  %s  %s%s" % (r["file"], "; ".join(r["problems"])[:150], "  [the source too]" if r["source"] else ""))
    print("%d files: %d right, %d wrong, %d crashed, %d without parts; %d with an unreached pin that was not reported"
          % (len(rows), len(drawn) - len(wrong), len(wrong), len(crash), sum("empty" in r for r in rows), len(missed)))
    if drawn:
        print(", ".join("%s %d -> %d" % (k, sum(r[k][0] for r in drawn), sum(r[k][1] for r in drawn))
                        for k in ("rails", "corners", "crossings", "wire_mm")))
        print("slowest: %.1f s, %s" % max((r["seconds"], r["file"]) for r in drawn))
    return 1 if crash or missed else 0


if __name__ == "__main__":
    sys.exit(main())

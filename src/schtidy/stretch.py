"""Carry the wires of the source drawing along when parts move.

A person drew the supply line above the capacitors and the ground line below
them for a reason. Searching a shortest path from scratch loses that: the
lines end up hugging the parts. So a segment is first taken as it was drawn:

  every straight run of wire keeps its direction and what hangs on it. A run
  with a pin on it goes where the pin goes; a run without one (a rail with
  only drops) shifts with the pins nearest to it. Its ends follow whatever it
  is joined to.

What cannot follow (two pins that were in line and no longer are) is left
out, and the router connects it to the rest.
"""
from collections import Counter

from .geometry import EPS


def runs_of(wires):
    """Collinear touching wires merged: [(axis, c, lo, hi)], axis 0 for a
    horizontal run at y = c, 1 for a vertical one at x = c. None if any wire
    is slanted."""
    lines = {}
    for (x1, y1, x2, y2) in wires:
        if abs(y1 - y2) < EPS and abs(x1 - x2) < EPS:
            continue
        if abs(y1 - y2) < EPS:
            lines.setdefault((0, round(y1, 3)), []).append((min(x1, x2), max(x1, x2)))
        elif abs(x1 - x2) < EPS:
            lines.setdefault((1, round(x1, 3)), []).append((min(y1, y2), max(y1, y2)))
        else:
            return None
    out = []
    for (axis, c), spans in sorted(lines.items()):
        spans.sort()
        lo, hi = spans[0]
        for a, b in spans[1:]:
            if a <= hi + EPS:
                hi = max(hi, b)
            else:
                out.append((axis, c, lo, hi))
                lo, hi = a, b
        out.append((axis, c, lo, hi))
    return out


def _common(values, near):
    """The most frequent value; among equally frequent ones the nearest to `near`."""
    n = Counter(round(v, 3) for v in values)
    return min(n, key=lambda v: (-n[v], abs(v - near), v))


def stretch(wires, junctions, old, new, pitch):
    """wires: the source segment; junctions: [(x, y)]; old, new: pin positions
    before and after, same order. Returns the wires that follow, cut at every
    pin, corner and branch."""
    runs = runs_of(wires)
    if not runs:
        return []
    joints = {(round(x, 2), round(y, 2)) for x, y in junctions}

    def on(run, p):
        axis, c, lo, hi = run
        return abs(p[1 - axis] - c) < EPS and lo - EPS <= p[axis] <= hi + EPS
    pins = [[i for i, p in enumerate(old) if on(r, p)] for r in runs]
    held = [list(p) for p in pins]
    links = [[] for _ in runs]
    for a, (ax, c, lo, hi) in enumerate(runs):
        if ax != 0:
            continue
        for b, (bx, d, lo2, hi2) in enumerate(runs):
            if bx != 1 or not (lo - EPS <= d <= hi + EPS and lo2 - EPS <= c <= hi2 + EPS):
                continue
            at_end = min(abs(d - lo), abs(d - hi), abs(c - lo2), abs(c - hi2)) < EPS
            if at_end or (round(d, 2), round(c, 2)) in joints:
                links[a].append(b)
                links[b].append(a)

    where = []
    for r, (axis, c, lo, hi) in enumerate(runs):
        across = 1 - axis
        if pins[r]:
            where.append(_common([new[i][across] for i in pins[r]], c))
            pins[r] = [i for i in pins[r] if abs(new[i][across] - where[r]) < EPS]
            continue
        # no pin on it: go with the pins that are the fewest corners away
        seen, level, near = {r}, [r], []
        while level and not near:
            level = sorted({q for p in level for q in links[p]} - seen)
            seen.update(level)
            near = [i for q in level for i in held[q]]
        shift = _common([new[i][across] - old[i][across] for i in near], 0.0) if near else 0.0
        where.append(round((c + shift) / pitch) * pitch)

    out = []
    for r, (axis, _, _, _) in enumerate(runs):
        at = sorted({round(where[q], 4) for q in links[r]} | {round(new[i][axis], 4) for i in pins[r]})
        for a, b in zip(at, at[1:]):
            if b - a > EPS:
                out.append((a, where[r], b, where[r]) if axis == 0 else (where[r], a, where[r], b))
    return out

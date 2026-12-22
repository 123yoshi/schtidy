"""Wires, points and boxes. Lengths are millimetres, y points up."""
import math

PITCH = 1.27            # half the usual 0.1 inch grid: every wire lies on it
EPS = 1e-3


def fmt(v):
    """A number as EAGLE writes it: no trailing zeros, no "-0"."""
    s = ("%.4f" % v).rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def snap(v, grid=PITCH):
    return round(v / grid) * grid


def on_lattice(v):
    return abs(v / PITCH - round(v / PITCH)) < EPS


def on_wire(px, py, wire, eps=EPS):
    """Does the point lie on the wire (x1, y1, x2, y2), ends included?"""
    x1, y1, x2, y2 = wire
    off = abs((px - x1) * (y2 - y1) - (py - y1) * (x2 - x1))
    if off > eps * max(1.0, abs(x2 - x1) + abs(y2 - y1)):
        return False
    return (min(x1, x2) - eps <= px <= max(x1, x2) + eps and
            min(y1, y2) - eps <= py <= max(y1, y2) + eps)


def crosses(wire, box, slack=0.3):
    """Does the wire run through the box, not just along its edge?"""
    x1, y1, x2, y2 = wire
    return (max(x1, x2) > box[0] + slack and min(x1, x2) < box[2] - slack and
            max(y1, y2) > box[1] + slack and min(y1, y2) < box[3] - slack)


def cut(wires, points):
    """The same wires, cut wherever one of the points lies inside them."""
    out = []
    for (x1, y1, x2, y2) in wires:
        inside = {(x, y) for (x, y) in points if on_wire(x, y, (x1, y1, x2, y2))
                  and abs(x - x1) + abs(y - y1) > EPS and abs(x - x2) + abs(y - y2) > EPS}
        stops = [(x1, y1)] + sorted(inside, key=lambda p: abs(p[0] - x1) + abs(p[1] - y1)) + [(x2, y2)]
        out += [a + b for a, b in zip(stops, stops[1:])]
    return out


class Lines:
    """Finds the wires through a point without looking at all of them."""

    def __init__(self, tagged):
        """tagged: (tag, (x1, y1, x2, y2)) pairs"""
        self.flat, self.steep, self.slanted = {}, {}, []
        for tag, w in tagged:
            if abs(w[1] - w[3]) < 1e-6:
                self.flat.setdefault(self.slot(w[1]), []).append((tag, w))
            elif abs(w[0] - w[2]) < 1e-6:
                self.steep.setdefault(self.slot(w[0]), []).append((tag, w))
            else:
                self.slanted.append((tag, w))

    @staticmethod
    def slot(v):
        return math.floor(v * 100)

    def at(self, x, y):
        """Tags of the wires through (x, y)."""
        near = list(self.slanted)
        for d in (-1, 0, 1):
            near += self.flat.get(self.slot(y) + d, []) + self.steep.get(self.slot(x) + d, [])
        return [tag for tag, w in near if on_wire(x, y, w)]


def loose_pins(pins, wires):
    """Indices of the pins [(x, y)] that the wires leave off the largest group
    of connected pins. Pins that sit on each other are connected, and so are
    wires where one ends on the other."""
    group = list(range(len(pins) + len(wires)))

    def root(k):
        while group[k] != k:
            k = group[k]
        return k
    for a, (x, y) in enumerate(pins):
        for b in range(a):
            if abs(x - pins[b][0]) < EPS and abs(y - pins[b][1]) < EPS:
                group[root(a)] = root(b)
        for k, w in enumerate(wires):
            if on_wire(x, y, w):
                group[root(a)] = root(len(pins) + k)
    for a, (x1, y1, x2, y2) in enumerate(wires):
        for b, w in enumerate(wires):
            if a != b and (on_wire(x1, y1, w) or on_wire(x2, y2, w)):
                group[root(len(pins) + a)] = root(len(pins) + b)
    size = {}
    for a in range(len(pins)):
        size[root(a)] = size.get(root(a), 0) + 1
    main = max(size, key=size.get) if size else None
    return [a for a in range(len(pins)) if root(a) != main]

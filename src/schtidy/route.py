"""Orthogonal wire router for a schematic sheet.

A net starts from the wires of the source drawing that still fit (stretch.py).
What is missing is found by A* on a 1.27 mm lattice, with the parts as
obstacles, a price on every bend, so that lines stay straight, and one on every
crossing. The result is compared with drawing the net anew.
"""
import heapq
import math
from collections import namedtuple

from .geometry import PITCH

BEND = 4.0        # cost of turning a corner
CROSS = 25.0      # cost of crossing another net's wire at right angles
# running along another net's wire, or touching one of its ends, bends or
# junctions, is not a cost but a prohibition: EAGLE would join the nets


class Grid:
    def __init__(self, x0, y0, x1, y1, pitch=PITCH):
        self.p = pitch
        self.x0, self.y0 = x0, y0
        self.nx = int(round((x1 - x0) / pitch)) + 1
        self.ny = int(round((y1 - y0) / pitch)) + 1
        self.blocked = bytearray(self.nx * self.ny)
        self.used = {}           # cell index -> net name occupying it

    def idx(self, i, j):
        return j * self.nx + i

    def cell(self, x, y):
        return (int(round((x - self.x0) / self.p)),
                int(round((y - self.y0) / self.p)))

    def xy(self, i, j):
        return self.x0 + i * self.p, self.y0 + j * self.p

    def inside(self, i, j):
        return 0 <= i < self.nx and 0 <= j < self.ny

    def block_rect(self, ax, ay, bx, by, inflate=0.4):
        i0, j0 = self.cell(ax - inflate, ay - inflate)
        i1, j1 = self.cell(bx + inflate, by + inflate)
        for j in range(max(j0, 0), min(j1, self.ny - 1) + 1):
            for i in range(max(i0, 0), min(i1, self.nx - 1) + 1):
                self.blocked[self.idx(i, j)] = 1

    def unblock(self, x, y):
        i, j = self.cell(x, y)
        if self.inside(i, j):
            self.blocked[self.idx(i, j)] = 0


STEPS = ((1, 0), (-1, 0), (0, 1), (0, -1))


def astar(grid, sources, targets, net):
    """The cheapest way from any cell in `sources` to any cell in the set
    `targets`, as a list of cells, or None."""
    i0, i1 = min(i for i, _ in targets), max(i for i, _ in targets)
    j0, j1 = min(j for _, j in targets), max(j for _, j in targets)
    blocked, used, used_dir, nx, ny = grid.blocked, grid.used, grid.used_dir, grid.nx, grid.ny

    def left(i, j, d):
        """Never more than what is really left: the distance, and the bends
        needed when heading in direction d."""
        dist, x, y = 0, -1, -1          # x, y: the directions still to go
        if i < i0:
            dist, x = i0 - i, 0
        elif i > i1:
            dist, x = i - i1, 1
        if j < j0:
            dist, y = dist + j0 - j, 2
        elif j > j1:
            dist, y = dist + j - j1, 3
        if x < 0 and y < 0:
            return 0
        if x >= 0 and y >= 0:
            return dist + (BEND if d in (x, y, -1) else 2 * BEND)
        want = max(x, y)
        return dist if d in (want, -1) else dist + (2 * BEND if d == want ^ 1 else BEND)
    queue = [(left(i, j, -1), 0.0, (i, j), -1, None) for (i, j) in sources]
    heapq.heapify(queue)
    best = {}
    came = {}
    while queue:
        _, g, (i, j), d, parent = heapq.heappop(queue)
        key = (i, j, d)
        if key in best and best[key] <= g:
            continue
        best[key] = g
        # the predecessor is fixed here, when the state is settled; a later
        # push must not overwrite it (that produced spurs and bends inside
        # other nets' cells)
        if parent is not None:
            came[key] = parent
        if (i, j) in targets:
            path = [(i, j)]
            while key in came:
                key = came[key]
                if key[:2] != path[-1]:
                    path.append(key[:2])
            path.reverse()
            return path
        # never turn inside another net's cell
        straight_on = used.get(j * nx + i) not in (None, net)
        for nd, (di, dj) in enumerate(STEPS):
            if straight_on and nd != d:
                continue
            ni, nj = i + di, j + dj
            if not (0 <= ni < nx and 0 <= nj < ny):
                continue
            c = nj * nx + ni
            if blocked[c] and (ni, nj) not in targets:
                continue
            ng = g + 1.0 if nd == d or d == -1 else g + 1.0 + BEND
            owner = used.get(c)
            if owner is not None and owner != net:
                # a foreign wire may only be crossed at right angles through
                # a straight run of it; its ends, bends and junctions, and
                # any collinear overlap, would connect the two nets in EAGLE
                kind = used_dir.get(c)
                if kind == NODE or kind == nd // 2 or (ni, nj) in targets:
                    continue
                ng += CROSS
            nkey = (ni, nj, nd)
            if nkey in best and best[nkey] <= ng:
                continue
            heapq.heappush(queue, (ng + left(ni, nj, nd), ng, (ni, nj), nd, key))
    return None


NODE = 2          # used_dir value for a wire end, bend or junction cell


class Sheet(Grid):
    """The lattice plus who owns which cell of it."""

    def __init__(self, bounds):
        x0, y0, x1, y1 = bounds
        # lattice origin on a PITCH multiple, so a pin on the 1.27 mm grid maps
        # to a lattice point exactly and the wire really ends on the pin
        ox = math.floor((x0 - 5) / PITCH) * PITCH
        oy = math.floor((y0 - 5) / PITCH) * PITCH
        super().__init__(ox, oy, x1 + 5, y1 + 5)
        self.used_dir = {}
        self.own = {}           # net -> cells it holds only while its wires lie there
        self.over = {}          # cell -> (net, axis) of a wire crossing the owner's

    def take(self, net, c, kind, wire=False):
        ci = self.idx(*c)
        self.used[ci] = net
        self.used_dir[ci] = kind
        if wire:
            self.own.setdefault(net, set()).add(ci)

    def lay(self, net, path):
        """Mark a cell path as wire of `net`: straight cells may be crossed by
        others at right angles, ends, corners and branches may not."""
        for k, c in enumerate(path):
            ci = self.idx(*c)
            was = self.used.get(ci)
            ends = k == 0 or k == len(path) - 1
            axis = NODE if ends else (0 if path[k - 1][1] == path[k + 1][1] else
                                      1 if path[k - 1][0] == path[k + 1][0] else NODE)
            if was not in (None, net):
                self.over[ci] = (net, axis)     # crossing: the cell stays the other net's
            elif was == net:
                if axis != self.used_dir[ci] != NODE:
                    self.used_dir[ci] = NODE
                    self.own.setdefault(net, set()).add(ci)
            else:
                self.take(net, c, axis, wire=True)

    def lift(self, net, base):
        """Take the wires of `net` off again; `base` is what it held before."""
        for ci in self.own.pop(net, ()):
            if ci in base:
                self.used[ci], self.used_dir[ci] = base[ci]
            elif ci in self.over:
                other, axis = self.over.pop(ci)
                self.used[ci], self.used_dir[ci] = other, axis
                self.own.setdefault(other, set()).add(ci)
            else:
                del self.used[ci], self.used_dir[ci]
        for ci in [ci for ci, (n, _) in self.over.items() if n == net]:
            del self.over[ci]

    def cells(self, wire):
        (i0, j0), (i1, j1) = self.cell(*wire[:2]), self.cell(*wire[2:])
        n = max(abs(i1 - i0), abs(j1 - j0))
        return [(i0 + round((i1 - i0) * t / n), j0 + round((j1 - j0) * t / n)) for t in range(n + 1)] if n else [(i0, j0)]

    def clear(self, net, wire):
        """May this wire lie here without touching another net?"""
        cells = self.cells(wire)
        axis = 0 if cells[0][1] == cells[-1][1] else 1 if cells[0][0] == cells[-1][0] else NODE
        for k, c in enumerate(cells):
            if not self.inside(*c):
                return False
            ci = self.idx(*c)
            if self.used.get(ci) in (None, net):
                continue
            if k in (0, len(cells) - 1) or NODE in (axis, self.used_dir[ci]) or self.used_dir[ci] == axis:
                return False
            if ci in self.over and self.over[ci][0] != net:
                return False
        return True


def _walled_in(g, goal, sources, net, limit=3000):
    """True if nothing can get from the sources to the goal. Looks from the
    goal outwards, so a pin shut in between other pins is found after a few
    cells; the search from the other side would first visit the whole sheet."""
    seen, level = set(goal), list(goal)
    while level and len(seen) < limit:
        nxt = []
        for (i, j) in level:
            for c in ((i + 1, j), (i - 1, j), (i, j + 1), (i, j - 1)):
                if c in sources:
                    return False
                if c in seen or not g.inside(*c):
                    continue
                ci = g.idx(*c)
                if g.blocked[ci] or (g.used.get(ci) not in (None, net) and g.used_dir[ci] == NODE):
                    continue
                seen.add(c)
                nxt.append(c)
        level = nxt
    return not level


def _pieces(paths):
    """[(paths, their cells, their ends)] of the connected pieces."""
    groups = []
    for p in paths:
        merged = ([p], set(p), {p[0], p[-1]})
        for q in [q for q in groups if q[1] & set(p)]:
            merged = (merged[0] + q[0], merged[1] | q[1], merged[2] | q[2])
            groups.remove(q)
        groups.append(merged)
    return groups


def _without_loops(paths, pin_cells):
    """The same connected piece without the lines that only close a loop; of
    the ways around a loop, the longest goes."""
    dirs = _directions(paths)
    if not dirs or sum(len(d) for d in dirs.values()) // 2 < len(dirs):
        return paths            # fewer steps than cells: there can be no loop
    stops = {c for c, d in dirs.items() if len(d) != 2 or c in pin_cells}
    stops |= {min(dirs)}        # a bare ring has no other
    lines, seen = [], set()
    for c in sorted(stops):
        for step in sorted(dirs[c]):
            line, d = [c], step
            while True:
                line.append((line[-1][0] + d[0], line[-1][1] + d[1]))
                if line[-1] in stops:
                    break
                d = next(e for e in dirs[line[-1]] if e != (-d[0], -d[1]))
            if (line[-1], line[-2]) not in seen:
                seen.add((c, line[1]))
                lines.append(line)
    group = {c: c for c in stops}

    def root(c):
        while group[c] != c:
            c = group[c]
        return c
    keep = []
    for line in sorted(lines, key=lambda q: (len(q) + BEND * _corners(q), q)):
        a, b = root(line[0]), root(line[-1])
        if a != b:
            group[a] = b
            keep.append(line)
    return keep


def _corners(path):
    return sum(1 for a, b in zip(path, path[2:]) if a[0] != b[0] and a[1] != b[1])


def _joined(g, net, wires, pin_cells):
    """The wires as cell paths, grouped into connected pieces. Loops are
    opened, and loose ends that lead to no pin are cut off."""
    paths = [p for piece in _pieces([g.cells(w) for w in wires]) for p in _without_loops(piece[0], pin_cells)]
    while True:
        ends = {}
        for p in paths:
            for c in (p[0], p[-1]):
                ends[c] = ends.get(c, 0) + 1
        through = {c for p in paths for c in p[1:-1]}
        keep = [p for p in paths if all(ends[c] > 1 or c in pin_cells or c in through for c in (p[0], p[-1]))]
        if len(keep) == len(paths):
            break
        paths = keep
    return _pieces(paths)


def _in_line(g, net, pin_cells):
    """Straight wires between pins that are next to each other on a line, where
    nothing is in the way."""
    out = []
    for axis in (0, 1):
        rows = {}
        for c in set(pin_cells):
            rows.setdefault(c[1 - axis], []).append(c)
        for row in rows.values():
            row.sort()
            for a, b in zip(row, row[1:]):
                wire = g.xy(*a) + g.xy(*b)
                if g.clear(net, wire) and not any(g.blocked[g.idx(*c)] for c in g.cells(wire)):
                    out.append(wire)
    return out


def _connect(g, net, pin_cells, groups):
    """Join the groups and the pins into one tree. Returns (paths, failed pins)."""
    paths = [p for q in groups for p in q[0]]
    parts = [(set(q[1]), q[2]) for q in groups]
    held = set().union(*(q[0] for q in parts)) if parts else set()
    parts += [({c}, {c}) for c in dict.fromkeys(pin_cells) if c not in held]
    if len(parts) < 2:
        return paths, []

    def free(cells):        # where another net crosses, no branch may start
        return {c for c in cells if g.used.get(g.idx(*c)) in (None, net)}
    # a pin under another net's pin or wire cannot be reached at all
    failed = [c for cells, _ in parts if not free(cells) for c in cells if c in pin_cells]
    parts = [q for q in parts if free(q[0])]
    if len(parts) < 2:
        return paths, failed
    # start with the largest piece; without one, with the first pin
    first = max(range(len(parts)), key=lambda k: (len(parts[k][0]) > 1 and len(parts[k][0]), -k))
    tree = free(parts.pop(first)[0])
    near = [min(abs(a - i) + abs(b - j) for (a, b) in tips for (i, j) in tree) for _, tips in parts]
    while parts:
        k = min(range(len(parts)), key=near.__getitem__)
        cells, tips = parts.pop(k)
        near.pop(k)
        goal = free(cells)
        path = None if _walled_in(g, goal, tree, net) else astar(g, tree, goal, net)
        grown = goal
        if path is None:
            failed += [c for c in cells if c in pin_cells]
        else:
            paths.append(path)
            g.lay(net, path)
            grown = grown | free(path)
        tree |= grown
        for m, (_, tips) in enumerate(parts):
            near[m] = min([near[m]] + [abs(a - i) + abs(b - j) for (a, b) in tips for (i, j) in grown])
    return paths, failed


def _directions(paths):
    out = {}
    for p in paths:
        for (a, b) in zip(p, p[1:]):
            out.setdefault(a, set()).add((b[0] - a[0], b[1] - a[1]))
            out.setdefault(b, set()).add((a[0] - b[0], a[1] - b[1]))
    return out


def _looks(paths):
    """(corners, length in cells, rails) of a drawn net; a rail is a straight
    line with three or more branches."""
    dirs = _directions(paths)
    corners = sum(1 for d in dirs.values() if len(d) == 2 and sum(a for a, _ in d) != 0)
    rails = 0
    for ahead, back, sides in (((1, 0), (-1, 0), ((0, 1), (0, -1))), ((0, 1), (0, -1), ((1, 0), (-1, 0)))):
        for c, d in dirs.items():
            if ahead not in d or back in d:
                continue
            n = 0
            while True:
                n += any(s in dirs[c] for s in sides)
                if ahead not in dirs[c]:
                    break
                c = (c[0] + ahead[0], c[1] + ahead[1])
            rails += n >= 3
    return corners, sum(len(d) for d in dirs.values()) / 2.0, rails


def _effort(g, net, drawing):
    """What a drawing costs the reader; the measure the search uses too."""
    paths, failed = drawing
    corners, length, _ = _looks(paths)
    over = {c for p in paths for c in p if g.used.get(g.idx(*c)) not in (None, net)}
    return len(failed), length + BEND * corners + CROSS * len(over)


def _better(kept, fresh, steady):
    """Is the drawing that follows the source to be preferred to a fresh one?
    Not when it leaves more pins open, and not when it is a detour: more than
    a corner extra, or a good deal longer without saving a corner. A supply
    line above its parts is longer than a chain from pin to pin, and wanted.
    Where the pins did not keep their places to each other (not `steady`), the
    old shape means nothing and has to be the better one by itself."""
    (kp, kf), (fp, ff) = kept, fresh
    if len(kf) != len(ff):
        return len(kf) < len(ff)
    (kc, kl, kr), (fc, fl, fr) = _looks(kp), _looks(fp)
    if not steady:
        return (kc, kl) < (fc, fl)
    if kr > fr:
        return kl <= 4 * fl + 4
    return kc < fc or (kc <= fc + 1 and kl <= 1.5 * fl + 4)


def _wires(g, paths, pins):
    """Cell paths -> wires: straight runs, cut at the net's own pins and where
    they meet (EAGLE connects a wire to what it ends on, not to a pin or a
    wire it passes over)."""
    dirs = _directions(paths)
    stops = {g.cell(px, py) for (px, py), _ in pins} | {c for c, d in dirs.items() if len(d) > 2}
    segs = []
    for step in ((1, 0), (0, 1)):
        back = (-step[0], -step[1])
        for c in sorted(dirs):
            if step not in dirs[c] or (back in dirs[c] and c not in stops):
                continue
            e = (c[0] + step[0], c[1] + step[1])
            while step in dirs[e] and e not in stops:
                e = (e[0] + step[0], e[1] + step[1])
            segs.append(g.xy(*c) + g.xy(*e))
    # a pin that is not on the lattice gets a short exact stub, so the
    # drawn wire touches the pin coordinate itself
    for (px, py), _ in pins:
        cx, cy = g.xy(*g.cell(px, py))
        if abs(cx - px) > 1e-6 or abs(cy - py) > 1e-6:
            segs.append((px, py, cx, cy))
    # a dot where three or more lines or pins meet, as EAGLE puts it
    at = [g.cell(px, py) for (px, py), _ in pins]
    return segs, [g.xy(*c) for c, d in sorted(dirs.items()) if len(d) + at.count(c) > 2]


Routing = namedtuple("Routing", "wires junctions failed along stubs")
Routing.__doc__ = """wires: {net: [(x1, y1, x2, y2)]}, junctions: {net: [(x, y)]}, failed: [(net,
cell)] of the pins that could not be reached, along: the nets whose drawing
moved as a whole, stubs: {net: length of the short wire at a single pin}."""


def route_sheet(pins_by_net, obstacles, bounds, reserved=None, fixed=None, along=None, drawn=None, steady=(),
                stubs=None):
    """pins_by_net: {net: [((x, y), (dx, dy)), ...]}
    obstacles: [(x0, y0, x1, y1)] symbol bodies
    reserved: {net: [(x, y), ...]} points already taken by that net (label
              stubs of single-pin segments); no other net may run through them
    fixed: {net: [wire]} wires that stay where they are
    along: {net: [wire]} drawings that moved as a whole with their parts; used
           as they are where they touch nothing
    drawn: {net: [wire]} what is left of the source drawing (stretch.stretch)
    steady: the nets most of whose pins kept their places to each other
    stubs: {net: ((x, y), (dx, dy))} single pins that need a short wire for
           their label, unless their drawing in `along` could be used
    Returns a Routing."""
    g = Sheet(bounds)
    for (ax, ay, bx, by) in obstacles:
        g.block_rect(ax, ay, bx, by)
    # pins and their first step out must stay free for their own net, and a
    # pin cell belongs to its net from the start so no other net runs over it
    for net, pins in pins_by_net.items():
        for (px, py), (dx, dy) in pins:
            g.unblock(px, py)
            g.unblock(px + dx * PITCH, py + dy * PITCH)
            g.unblock(px + dx * PITCH * 2, py + dy * PITCH * 2)
            # and the two cells beside the pin: a rail runs through pins
            # sideways, and a symbol body's inflated box must not cut it
            for t in (1, 2):
                g.unblock(px - dy * PITCH * t, py + dx * PITCH * t)
                g.unblock(px + dy * PITCH * t, py - dx * PITCH * t)
            g.take(net, g.cell(px, py), NODE)
            # a connector is often drawn with its pins inside the outline:
            # open the shortest straight way out
            for (ax, ay, bx, by) in obstacles:
                if ax + PITCH < px < bx - PITCH and ay + PITCH < py < by - PITCH:
                    far, sx, sy = min((px - ax, -1, 0), (bx - px, 1, 0), (py - ay, 0, -1), (by - py, 0, 1))
                    for k in range(1, int(far / PITCH) + 3):
                        g.unblock(px + sx * k * PITCH, py + sy * k * PITCH)
    for net, pts in (reserved or {}).items():
        for (px, py) in pts:
            if g.inside(*g.cell(px, py)):
                g.take(net, g.cell(px, py), NODE)
    for net, wires in (fixed or {}).items():
        for wire in wires:
            g.lay(net, [c for c in g.cells(wire) if g.inside(*c)])
    # drawings that moved as a whole, largest first; but first the stubs of
    # which it is already known that they have to be drawn anew
    lengths = {}

    def stub(net):
        """Two steps out of the pin; one, three or four where something else is."""
        (px, py), (dx, dy) = stubs[net]
        for n in (2, 1, 3, 4, 2):
            cells = [g.cell(px + dx * PITCH * k, py + dy * PITCH * k) for k in range(1, n + 1)]
            lengths[net] = n * PITCH
            if all(g.inside(*c) and g.used.get(g.idx(*c)) in (None, net) for c in cells):
                break
        for c in cells:
            if g.inside(*c) and g.used.get(g.idx(*c)) in (None, net):
                g.take(net, c, NODE)
    for net in stubs or {}:
        if net not in (along or {}):
            stub(net)
    used = set()
    for net, wires in sorted((along or {}).items(), key=lambda kv: -len(kv[1])):
        if all(g.clear(net, wire) for wire in wires):
            used.add(net)
            for wire in wires:
                g.lay(net, g.cells(wire))
    for net in stubs or {}:
        if net in (along or {}) and net not in used:
            stub(net)
    # the first step out of a pin is the pin's own too: another net may cross
    # it at right angles but not end, bend or run along it there
    for net, pins in pins_by_net.items():
        for (px, py), (dx, dy) in pins:
            c = g.cell(px + dx * PITCH, py + dy * PITCH)
            if net not in used and g.inside(*c) and g.idx(*c) not in g.used:
                g.take(net, c, 0 if dy == 0 else 1)

    todo = [n for n in pins_by_net if n not in used and len(pins_by_net[n]) > 1]
    cells = {n: [g.cell(px, py) for (px, py), _ in pins_by_net[n]] for n in todo}
    base = {n: {} for n in todo}
    for ci, n in g.used.items():
        if n in base:
            base[n][ci] = (n, g.used_dir[ci])
    # what is left of the source drawing goes down first, for all nets: the
    # long lines give the sheet its order, the rest finds its way around them
    groups = {}
    for net in sorted(todo, key=lambda n: -len(pins_by_net[n])):
        groups[net] = _joined(g, net, [x for x in (drawn or {}).get(net, []) if g.clear(net, x)], set(cells[net]))
        for q in groups[net]:
            for path in q[0]:
                g.lay(net, path)

    wires, junctions, failed = {}, {}, []
    for net in sorted(todo, key=lambda n: len(pins_by_net[n])):
        best = _connect(g, net, cells[net], groups[net])
        whole = len(groups[net]) == 1 and set(cells[net]) <= groups[net][0][1]
        if not (net in steady and whole and _looks(best[0])[2]):
            # other ways to draw it: from nothing, and from the pins that are
            # in line with each other
            fresh = [] if groups[net] else [best]
            for in_line in [False] * bool(groups[net]) + [True] * (len(cells[net]) > 2):
                g.lift(net, base[net])
                first = _in_line(g, net, cells[net]) if in_line else []
                fresh.append(_connect(g, net, cells[net], _joined(g, net, first, set(cells[net]))))
            fresh = min(fresh, key=lambda drawing: _effort(g, net, drawing))
            if not (groups[net] and _better(best, fresh, net in steady)):
                best = fresh
            g.lift(net, base[net])
            for path in best[0]:
                g.lay(net, path)
        paths, lost = best
        failed += [(net, c) for c in lost]
        wires[net], junctions[net] = _wires(g, paths, pins_by_net[net])
    return Routing(wires, junctions, failed, used, lengths)

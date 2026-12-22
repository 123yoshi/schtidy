"""Moves the parts of a sheet to their planned places and takes the wires along.

A segment is a connected piece of a net: some pins and the wires between them.
Segments keep the drawing they had wherever that is possible:

  1. where no part moved, the wires stay as they are;
  2. where all parts moved by the same amount, so do the wires and labels;
  3. otherwise the lines that can follow their pins do (stretch.py), and the
     router connects what is left (route.py).

The pins of every net are copied over unchanged, so the netlist cannot change.
Whether the drawing still shows it is for check.py to say.
"""
import math
import xml.etree.ElementTree as ET
from collections import Counter, namedtuple

from . import route, stretch
from .check import instances_of, joints_of, wires_of
from .eagle import Sch, TidyError, carry_rot, instance_bbox, instance_boxes, natural_key, place, rot_of
from .geometry import PITCH, Lines, crosses, cut, fmt, loose_pins, on_lattice, snap
from .plan import check_plan, load_plan, plan_key

Result = namedtuple("Result", "sch kept moved_along redrawn unreached dropped_labels")
Result.__doc__ = """What apply_plan did: the changed Sch, the number of segments kept, moved along
and redrawn, the nets with pins the router could not reach (one entry per pin),
and how many labels found no place."""

LABEL = {"size": "1.778", "layer": "95"}
WIRE = {"width": "0.1524", "layer": "91"}


class Segment:
    """A connected piece of a net. `source` is its element in the file, or
    None when the plan put it together anew."""

    def __init__(self, net, source, pins, labels):
        self.net, self.source, self.pins, self.labels = net, source, pins, labels
        self.key = None
        self.joints = joints_of(source) if source is not None else []
        self.wires = cut(wires_of(source), self.joints) if source is not None else []
        # the port of a module instance: its position is not known here, so
        # what is wired to it can only stay as it is
        self.port = source is not None and source.find("portref") is not None

    @property
    def name(self):
        return self.net.get("name")

    def take(self, parts):
        """Take the pins of these parts out of the segment."""
        out = [p for p in self.pins if p[0] in parts]
        if out:
            if self.port:
                raise TidyError("net %s is wired to a module port there; its wires cannot be regrouped" % self.name)
            self.pins = [p for p in self.pins if p[0] not in parts]
            self.source, self.wires, self.joints = None, [], []
        return out

    def references(self):
        """Its cross-reference labels, if it has no pin left to put them to."""
        return [] if self.pins else [lb for lb in self.labels if lb.get("xref") == "yes"]


class Placement:
    """Where the parts, their pins and their outlines are on a sheet."""

    def __init__(self, sch, sh):
        self.sch = sch
        self.insts = instances_of(sh)
        self.pose = {k: (round(float(i.get("x")), 4), round(float(i.get("y")), 4), i.get("rot") or "R0")
                     for k, i in self.insts.items()}
        self.pin = {(p, g, name): sch.pin_xy(i, name) for (p, g), i in self.insts.items()
                    for name in sch.symbol_for(p, g).pins}
        self.box = {k: instance_bbox(sch, i) for k, i in self.insts.items()}

    def solid(self, key):
        """A symbol without pins (a sheet frame, a logo) is not in the way of
        a wire: the frame's box is the whole sheet."""
        return bool(self.sch.symbol_for(*key).pins)


def pin_geometry(sch, inst, pin_name):
    """(connection point, unit vector pointing away from the symbol)."""
    pin = sch.symbol_for(inst.get("part"), inst.get("gate")).pins[pin_name]
    deg, mirror, _ = rot_of(inst.get("rot"))
    a = rot_of(pin.get("rot"))[0] + deg
    a = math.radians((180.0 - a if mirror else a) + 180.0)
    return sch.pin_xy(inst, pin_name), (round(math.cos(a)), round(math.sin(a)))


# -- 1. the parts ---------------------------------------------------------

def _move_parts(sh, places):
    for inst in sh.findall("instances/instance"):
        x, y, rot = (tuple(places[plan_key(sh, inst)]) + ("R0",))[:3]
        old = float(inst.get("x")), float(inst.get("y")), inst.get("rot") or "R0"
        new = snap(x), snap(y), rot
        inst.set("x", fmt(new[0]))
        inst.set("y", fmt(new[1]))
        _set_rot(inst, rot)
        # a name or value placed by hand keeps its place beside the symbol
        for at in inst.findall("attribute"):
            _carry_text(at, old, new)


def _set_rot(el, rot):
    if rot == "R0":
        el.attrib.pop("rot", None)
    else:
        el.set("rot", rot)


def _carry_text(at, old, new):
    if at.get("x") is None or at.get("y") is None:
        return
    (ox, oy, orot), (nx, ny, nrot) = old, new
    odeg, omir, _ = rot_of(orot)
    ndeg, nmir, _ = rot_of(nrot)
    dx, dy = float(at.get("x")) - ox, float(at.get("y")) - oy
    # undo the old placement (mirror, then turn back), redo it with the new one
    lx, ly = place(-dx if omir else dx, dy, 0, 0, -odeg, False)
    ax, ay = place(lx, ly, nx, ny, ndeg, nmir)
    at.set("x", fmt(ax))
    at.set("y", fmt(ay))
    _set_rot(at, carry_rot(at.get("rot"), orot, nrot))


# -- 2. which wires stay, which go along, which are drawn again -----------

def _segments(sh, rules):
    segs = [Segment(net, el, [(r.get("part"), r.get("gate"), r.get("pin")) for r in el.findall("pinref")],
                    el.findall("label"))
            for net in sh.findall("nets/net") for el in net.findall("segment")]
    segs = _regroup(segs, rules)
    for k, seg in enumerate(segs):
        seg.key = "%s#%d" % (seg.name, k)
    return segs


def _regroup(segs, rules):
    """Apply the plan's split and merge rules. Which pins are on which net
    does not change, only which of them are connected by a drawn line."""
    for rule in rules.get("split", []):
        for seg in [s for s in segs if s.name == rule["net"] and (len(s.pins) > 1 or s.port)]:
            new = [Segment(seg.net, None, [p], []) for p in seg.take(rule["parts"])]
            if new:
                new[0].labels = seg.references()
                segs = segs + new
    for rule in rules.get("merge", []):
        pool, labels, net = [], [], None
        for seg in [s for s in segs if s.name == rule["net"]]:
            taken = seg.take(rule["parts"])
            if taken:
                pool, labels, net = pool + taken, labels + seg.references(), seg.net
        if pool:
            segs = segs + [Segment(net, None, pool, labels)]
    # drop the segments the rules emptied, not those that never had a pin
    return [s for s in segs if s.pins or s.source is not None]


def _sound(seg, was):
    """The segment's wires, cut at its pins, if they connect all of them, else
    None. A wire passing over a pin looks connected but is not; cut there, it
    looks the same and is."""
    at = [was.pin[p] for p in seg.pins]
    wires = cut(seg.wires, at)
    ends = {(round(x, 3), round(y, 3)) for w in wires for x, y in (w[:2], w[2:])}
    if loose_pins(at, wires) or (wires and any((round(x, 3), round(y, 3)) not in ends for x, y in at)):
        return None
    return wires


def _in_the_way(seg, was, now):
    """-> a test whether a wire of this segment would run over a part. Over a
    part that it already crossed in the source, it may."""
    over = {k for k, box in was.box.items() if any(crosses(w, box) for w in seg.wires)}
    solid = [box for k, box in now.box.items() if k not in over and now.solid(k)]
    return lambda wire: any(crosses(wire, box) for box in solid)


def _staying(segs, was, now):
    """Keys of the segments whose wires stay exactly as they are."""
    moved = {k for k in now.pose if now.pose[k] != was.pose[k]}
    stay = {}
    for seg in segs:
        # a segment without any pin (a no-connect mark, a loose wire) is never
        # drawn again, and one with a module port cannot be
        if seg.port or not seg.pins:
            stuck = sorted({p for p, g, _ in seg.pins if (p, g) in moved}, key=natural_key)
            if stuck:
                raise TidyError("%s: wired to a module port on net %s, which cannot be redrawn; leave it in its place"
                                % (", ".join(stuck), seg.name))
            stay[seg.key] = seg
        elif seg.wires and not any(p[:2] in moved for p in seg.pins) and _sound(seg, was) is not None:
            blocked = _in_the_way(seg, was, now) if moved else None
            if not (blocked and any(blocked(w) for w in seg.wires)):
                stay[seg.key] = seg
    # A source can have two nets touching. A wire over another net's pin has
    # to go, and where wires touch, that of the smaller segment.
    lines = Lines((key, w) for key, seg in stay.items() for w in seg.wires)
    net_of = {p: seg.name for seg in segs for p in seg.pins}
    name_of = {seg.key: seg.name for seg in segs}
    for pin, (x, y) in now.pin.items():
        for key in lines.at(x, y):
            if key in stay and stay[key].pins and not stay[key].port and name_of[key] != net_of.get(pin):
                del stay[key]
    for key in sorted(stay, key=lambda k: (len(stay[k].pins), k)):
        seg = stay[key]
        points = [now.pin[p] for p in seg.pins] + [e for w in seg.wires for e in (w[:2], w[2:])]
        if seg.pins and not seg.port and any(other in stay and name_of[other] != seg.name
                                             for x, y in points for other in lines.at(x, y)):
            del stay[key]
    return set(stay)


def _steps(seg, was, now):
    """How far each pin of the segment moved, as (dx, dy)."""
    return [tuple(round(b - a, 4) for a, b in zip(was.pin[p], now.pin[p])) for p in seg.pins]


def _moved_together(seg, was, now):
    """(dx, dy) if all pins of the segment moved by the same amount and no
    part of it turned, else None."""
    steps = set(_steps(seg, was, now))
    turned = any(was.pose[p[:2]][2] != now.pose[p[:2]][2] for p in seg.pins)
    return next(iter(steps)) if len(steps) == 1 and not turned else None


def _route(sch, segs, stay, was, now):
    """Decide the wires of all other segments. Returns the router's answer and
    {key: (dx, dy)} for the segments that could move as a whole."""
    fixed, along, drawn, shift = {}, {}, {}, {}
    pins, reserved, stubs, steady = {}, {}, {}, set()
    for seg in segs:
        key = seg.key
        if key in stay:
            fixed[key] = seg.wires
            if seg.pins:
                reserved[key] = [now.pin[p] for p in seg.pins]
            continue
        blocked = _in_the_way(seg, was, now)
        whole = _sound(seg, was) if seg.source is not None and (len(seg.pins) > 1 or seg.wires) else None
        step = _moved_together(seg, was, now)
        if whole is not None and step is not None:
            dx, dy = step
            wires = [(a + dx, b + dy, c + dx, d + dy) for a, b, c, d in whole]
            if not any(blocked(w) for w in wires):
                along[key], shift[key] = wires, step
        at = [pin_geometry(sch, now.insts[p[:2]], p[2]) for p in seg.pins]
        if len(at) == 1:
            stubs[key], reserved[key] = at[0], [at[0][0]]
            continue
        pins[key] = at
        follow = stretch.stretch(seg.wires, seg.joints, [was.pin[p] for p in seg.pins],
                                 [now.pin[p] for p in seg.pins], PITCH)
        if Counter(_steps(seg, was, now)).most_common(1)[0][1] * 2 > len(seg.pins):
            steady.add(key)
        drawn[key] = [w for w in follow if all(on_lattice(v) for v in w) and not blocked(w)]

    # a wire that ends on or runs over a pin of no net would connect it
    used = {p for seg in segs for p in seg.pins}
    taken = {(round(x, 3), round(y, 3)) for p, (x, y) in now.pin.items() if p in used}
    for p, (x, y) in now.pin.items():
        if p not in used and (round(x, 3), round(y, 3)) not in taken:
            reserved["unconnected %s:%s:%s" % p] = [(x, y)]

    # room to route: around the parts, and as far as the drawing reaches
    boxes = [box for k, box in now.box.items() if now.solid(k)] or list(now.box.values())
    reach = [(min(b[0] for b in boxes) - 15, min(b[1] for b in boxes) - 15,
              max(b[2] for b in boxes) + 15, max(b[3] for b in boxes) + 15)]
    reach += [w for group in (fixed, along, drawn) for wires in group.values() for w in wires]
    bounds = (min(min(w[0], w[2]) for w in reach), min(min(w[1], w[3]) for w in reach),
              max(max(w[0], w[2]) for w in reach), max(max(w[1], w[3]) for w in reach))
    obstacles = [box for k, inst in now.insts.items() if now.solid(k) for box in instance_boxes(sch, inst)]
    answer = route.route_sheet(pins, obstacles, bounds, reserved=reserved, fixed=fixed, along=along,
                               drawn=drawn, steady=steady, stubs=stubs)
    return answer, {key: shift[key] for key in answer.along}


# -- 3. writing the nets --------------------------------------------------

def _write_nets(sch, sh, segs, stay, shift, answer, was, now):
    nets, out = sh.find("nets"), {}
    for net in list(nets):
        nets.remove(net)
        if net.get("name") not in out:
            out[net.get("name")] = ET.SubElement(nets, "net", dict(net.attrib))
    for seg in segs:
        el = ET.SubElement(out[seg.name], "segment")
        for part, gate, pin in seg.pins:
            ET.SubElement(el, "pinref", {"part": part, "gate": gate, "pin": pin})
        if seg.key in stay or seg.key in shift:
            _copy_drawing(seg, el, shift.get(seg.key, (0.0, 0.0)), [now.pin[p] for p in seg.pins])
        elif len(seg.pins) > 1:
            wires = answer.wires.get(seg.key, [])
            for w in wires:
                _wire(el, w)
            for x, y in answer.junctions.get(seg.key, []):
                ET.SubElement(el, "junction", {"x": fmt(x), "y": fmt(y)})
            if seg.labels:
                _place_labels(el, seg.labels, wires, [(was.pin[p], now.pin[p]) for p in seg.pins])
        else:
            part, gate, pin = seg.pins[0]
            _stub(el, seg.labels, pin_geometry(sch, now.insts[part, gate], pin), answer.stubs[seg.key])


def _wire(el, w, style=WIRE):
    ends = {k: fmt(v) for k, v in zip(("x1", "y1", "x2", "y2"), w)}
    ET.SubElement(el, "wire", dict(style, **ends))


def _copy_drawing(seg, el, step, pins):
    """Everything drawn in the source segment, moved by `step`."""
    for child in list(seg.source):
        if child.tag == "pinref":
            continue
        for k in ("x", "y", "x1", "y1", "x2", "y2"):
            d = step[0] if k[0] == "x" else step[1]
            if d and child.get(k) is not None:
                child.set(k, fmt(float(child.get(k)) + d))
        if child.tag == "wire":
            pieces = cut([tuple(float(child.get(k)) for k in ("x1", "y1", "x2", "y2"))], pins)
            if len(pieces) > 1:
                for w in pieces:
                    _wire(el, w, child.attrib)
                continue
        el.append(child)


def _place_labels(el, labels, wires, pins):
    """Labels of a redrawn segment. One goes along with the pin nearest to it
    if it still has a wire beside it there. If none does, the longest
    horizontal wire gets the first; a cross-reference label is never dropped."""
    def beside(x, y):
        return any(min(x1, x2) - 0.01 <= x <= max(x1, x2) + 0.01 and abs(y - y1) <= 2.54 if abs(y1 - y2) < 1e-6 else
                   min(y1, y2) - 0.01 <= y <= max(y1, y2) + 0.01 and abs(x - x1) <= 2.54
                   for x1, y1, x2, y2 in wires)
    placed, homeless = 0, []
    for lb in labels:
        x, y = float(lb.get("x")), float(lb.get("y"))
        (ax, ay), (bx, by) = min(pins, key=lambda p: abs(p[0][0] - x) + abs(p[0][1] - y))
        x, y = x + bx - ax, y + by - ay
        if beside(x, y):
            ET.SubElement(el, "label", dict(lb.attrib, x=fmt(x), y=fmt(y)))
            placed += 1
        else:
            homeless.append(dict(lb.attrib))
    again = [a for a in homeless if a.get("xref") == "yes"]
    if not placed and not again:
        again = homeless[:1]
    if not wires:
        return
    flat = [w for w in wires if abs(w[1] - w[3]) < 1e-6]
    x1, y1, x2, y2 = max(flat or wires, key=lambda w: abs(w[2] - w[0]) + abs(w[3] - w[1]))
    for k, style in enumerate(again):
        style.pop("rot", None)
        y = y1 + 0.762 if flat else (y1 + y2) / 2
        ET.SubElement(el, "label", dict(style, x=fmt((x1 + x2) / 2), y=fmt(y + 2.54 * k)))


def _stub(el, labels, geometry, length):
    """A single pin: a short wire and the net's name."""
    (px, py), (dx, dy) = geometry
    x, y = px + dx * length, py + dy * length
    _wire(el, (px, py, x, y))
    styles = [lb.attrib for lb in labels]
    for k, style in enumerate([a for a in styles if a.get("xref") == "yes"] or styles[:1] or [{}]):
        label = dict(LABEL, **style)
        label.pop("rot", None)
        if abs(dy) > abs(dx):
            label.update(rot="R90", x=fmt(x + 0.762 + 2.54 * k), y=fmt(y))
        else:
            label.update(x=fmt(x), y=fmt(y + 0.762 + 2.54 * k))
        ET.SubElement(el, "label", label)


# -------------------------------------------------------------------------

def apply_plan(sch, plan, out=None):
    """Move the parts of the schematic at path `sch` as `plan` says (a path or
    a dict), redraw the wires, and write the result to `out` if given."""
    sch = Sch(sch)
    if isinstance(plan, dict):
        check_plan(plan)
    else:
        plan = load_plan(plan)
    sh = sch.sheet(plan.get("sheet", 1) - 1)
    names = {plan_key(sh, i) for i in sh.findall("instances/instance")}
    if not names:
        raise TidyError("sheet %d has no parts" % plan.get("sheet", 1))
    for what, extra in (("lacks", names - set(plan["parts"])), ("has unknown", set(plan["parts"]) - names)):
        if extra:
            some = sorted(extra, key=natural_key)
            raise TidyError("the plan %s parts: %s%s" % (what, ", ".join(some[:12]), " ..." if len(some) > 12 else ""))
    netlist, marks = sch.netlist(), sch.no_connects()
    labels = len(sh.findall("nets/net/segment/label"))

    was = Placement(sch, sh)
    segs = _segments(sh, plan.get("segments") or {})
    _move_parts(sh, plan["parts"])
    now = Placement(sch, sh)
    stay = _staying(segs, was, now)
    answer, shift = _route(sch, segs, stay, was, now)
    if sh.find("nets") is not None:
        _write_nets(sch, sh, segs, stay, shift, answer, was, now)

    # this cannot happen, and if it does, no file may come of it
    if sch.netlist() != netlist or sch.no_connects() != marks:
        raise TidyError("the netlist changed. This is a bug in schtidy; nothing was written")
    if out is not None:
        sch.save(out)
    return Result(sch, len(stay), len(shift), len(segs) - len(stay) - len(shift),
                  [key.rsplit("#", 1)[0] for key, _ in answer.failed],
                  max(0, labels - len(sh.findall("nets/net/segment/label"))))

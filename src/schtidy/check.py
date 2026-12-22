"""Is it still the same circuit, and how easy is the drawing to follow?

The netlist in the file proves little on its own: it is a list of pins that is
copied over, so it matches even when a wire is missing. problems() therefore
also reads the drawn lines, the way a person looking at the sheet would.
"""
import re

from .eagle import Sch, instance_bbox, natural_key
from .geometry import EPS, Lines, cut, loose_pins

GND_NET = re.compile(r"^(GND|AGND|DGND|PGND|SGND|VSS|0V)$", re.I)


def wires_of(seg):
    return [tuple(float(w.get(k)) for k in ("x1", "y1", "x2", "y2")) for w in seg.findall("wire")]


def joints_of(seg):
    return [(float(j.get("x")), float(j.get("y"))) for j in seg.findall("junction")]


def instances_of(sh):
    return {(i.get("part"), i.get("gate")): i for i in sh.findall("instances/instance")}


def _connected_pins(sch, sh):
    """(net name, [("R1.2", (x, y))], segment) per segment."""
    insts = instances_of(sh)
    for net in sh.findall("nets/net"):
        for seg in net.findall("segment"):
            pins = [("%s.%s" % (r.get("part"), r.get("pin")),
                     sch.pin_xy(insts[r.get("part"), r.get("gate")], r.get("pin")))
                    for r in seg.findall("pinref") if (r.get("part"), r.get("gate")) in insts]
            yield net.get("name"), pins, seg


# -- does the drawing show the netlist? -----------------------------------

def open_pins(sch, sheet=0):
    """Pins that the drawing leaves off the rest of their net."""
    bad = []
    for name, pins, seg in _connected_pins(sch, sch.sheet(sheet)):
        # wires that cross under a junction are joined there
        wires = cut(wires_of(seg), joints_of(seg))
        bad += ["%s (%s)" % (pins[k][0], name) for k in loose_pins([xy for _, xy in pins], wires)]
    return bad


def dangling_pins(sch, sheet=0):
    """Pins without a wire end, although their segment has wires: a wire may
    pass over the pin, but EAGLE connects only what ends on it."""
    bad = []
    for name, pins, seg in _connected_pins(sch, sch.sheet(sheet)):
        wires = wires_of(seg)
        ends = [e for w in wires for e in (w[:2], w[2:])]
        bad += ["%s (%s)" % (pin, name) for pin, (x, y) in pins
                if wires and not any(abs(x - a) <= EPS and abs(y - b) <= EPS for a, b in ends)]
    return bad


def net_touches(sch, sheet=0):
    """Places where two nets touch: a wire end or a pin of one on a wire or
    pin of the other. In the file they are two nets, on the sheet they look
    connected, and they are joined as soon as somebody draws there. A pin that
    is on no net counts as a net of its own."""
    sh = sch.sheet(sheet)
    wires = [(net.get("name"), w) for net in sh.findall("nets/net")
             for seg in net.findall("segment") for w in wires_of(seg)]
    net_of = {(r.get("part"), r.get("gate"), r.get("pin")): net.get("name")
              for net in sh.findall("nets/net") for r in net.findall("segment/pinref")}
    pins = []
    for (part, gate), inst in instances_of(sh).items():
        for pin in sch.symbol_for(part, gate).pins:
            net = net_of.get((part, gate, pin))
            pins.append((net or ("no net", part, gate, pin), "%s.%s (%s)" % (part, pin, net or "no net"),
                         sch.pin_xy(inst, pin)))
    bad, at = [], {}
    for net, text, (x, y) in pins:
        here = at.setdefault((round(x, 2), round(y, 2)), [])
        bad += ["pin %s on pin %s" % (text, other) for n, other in here if n != net]
        here.append((net, text))
    lines = Lines(wires)
    for net, w in wires:
        for x, y in (w[:2], w[2:]):
            other = next((n for n in lines.at(x, y) if n != net), None)
            if other is not None:
                bad.append("%s ends at (%.2f, %.2f) on %s" % (net, x, y, other))
                continue
            bad += ["%s ends at (%.2f, %.2f) on pin %s" % (net, x, y, text)
                    for n, text in at.get((round(x, 2), round(y, 2)), []) if n != net][:1]
    for net, text, (x, y) in pins:
        other = next((n for n in lines.at(x, y) if n != net), None)
        if other is not None:
            bad.append("pin %s on a wire of %s" % (text, other))
    for net in sh.findall("nets/net"):
        for x, y in [xy for seg in net.findall("segment") for xy in joints_of(seg)]:
            other = next((n for n in lines.at(x, y) if n != net.get("name")), None)
            if other is not None:
                bad.append("%s has a junction at (%.2f, %.2f) on %s" % (net.get("name"), x, y, other))
    return list(dict.fromkeys(bad))


# -- how easy is it to follow? --------------------------------------------

def crossings(wires):
    """Wires that cross at right angles."""
    flat = [(sorted((w[0], w[2])), w[1]) for w in wires if abs(w[1] - w[3]) < 1e-6]
    steep = [(w[0], sorted((w[1], w[3]))) for w in wires if abs(w[0] - w[2]) < 1e-6]
    return sum(1 for (x0, x1), y in flat for x, (y0, y1) in steep if x0 < x < x1 and y0 < y < y1)


def corners(sch, sheet=0):
    """Places where a wire turns with nothing else there."""
    n = 0
    for seg in sch.sheet(sheet).findall("nets/net/segment"):
        ends = {}
        for x1, y1, x2, y2 in wires_of(seg):
            axis = (abs(x2 - x1) > 1e-6, abs(y2 - y1) > 1e-6)
            for x, y in ((x1, y1), (x2, y2)):
                ends.setdefault((round(x, 3), round(y, 3)), []).append(axis)
        n += sum(1 for d in ends.values() if len(d) == 2 and d[0] != d[1])
    return n


def overlaps(sch, sheet=0):
    """Pairs of parts drawn over each other. A sheet frame does not count."""
    boxes = [(part, instance_bbox(sch, i)) for (part, gate), i in instances_of(sch.sheet(sheet)).items()
             if sch.symbol_for(part, gate).pins]
    e = 1e-6            # boxes that only touch do not overlap
    return ["%s+%s" % (n, m) for k, (n, a) in enumerate(boxes) for m, b in boxes[k + 1:]
            if a[0] < b[2] - e and b[0] < a[2] - e and a[1] < b[3] - e and b[1] < a[3] - e]


def off_grid(sch, sheet=0, grid=2.54):
    """Parts with a pin off the 0.1 inch grid."""
    def off(v):
        return abs(v / grid - round(v / grid)) > 1e-6
    bad = {part for (part, gate), i in instances_of(sch.sheet(sheet)).items()
           if any(off(v) for pin in sch.symbol_for(part, gate).pins for v in sch.pin_xy(i, pin))}
    return sorted(bad, key=natural_key)


def supply_upside_down(sch, sheet=0):
    """Ground symbols that do not hang below their pin, and other supply
    symbols that do not stand above it."""
    sh = sch.sheet(sheet)
    net_of = {r.get("part"): net.get("name") for net in sh.findall("nets/net") for r in net.findall("segment/pinref")}
    bad = []
    for (part, gate), inst in instances_of(sh).items():
        supply = [n for n, p in sch.symbol_for(part, gate).pins.items() if p.get("direction") == "sup"]
        if not supply:
            continue
        y = sch.pin_xy(inst, supply[0])[1]
        _, y0, _, y1 = instance_bbox(sch, inst)
        ground = any(GND_NET.match(n or "") for n in (net_of.get(part), supply[0]))
        if (y0 + y1) / 2 > y - 0.1 if ground else (y0 + y1) / 2 < y + 0.1:
            bad.append(part)
    return bad


def report(sch, ref=None, sheet=0):
    """Everything above as one dict. `sch` and `ref` are paths or Sch objects."""
    sch = sch if isinstance(sch, Sch) else Sch(sch)
    wires = [w for seg in sch.sheet(sheet).findall("nets/net/segment") for w in wires_of(seg)]
    netlist = sch.netlist()
    r = {
        "nets": len(netlist),
        "pins": sum(len(v) for v in netlist.values()),
        "open_pins": open_pins(sch, sheet),
        "net_touches": net_touches(sch, sheet),
        "dangling_pins": dangling_pins(sch, sheet),
        "corners": corners(sch, sheet),
        "crossings": crossings(wires),
        "wire_mm": round(sum(abs(w[2] - w[0]) + abs(w[3] - w[1]) for w in wires), 1),
        "overlaps": overlaps(sch, sheet),
        "off_grid": off_grid(sch, sheet),
        "supply_upside_down": supply_upside_down(sch, sheet),
    }
    if ref is not None:
        ref = ref if isinstance(ref, Sch) else Sch(ref)
        r["same_netlist"] = netlist == ref.netlist() and sch.no_connects() == ref.no_connects()
    return r


def problems(r):
    """Where the drawing does not show the netlist, or the netlist is not the
    reference's; [] if all is well. `r` comes from report()."""
    out = []
    if r.get("same_netlist") is False:
        out.append("the netlist differs from the reference")
    for key, what in (("open_pins", "not connected to the rest of the net"),
                      ("net_touches", "two nets touch"),
                      ("dangling_pins", "no wire ends on the pin")):
        if r[key]:
            more = ", ... (%d in all)" % len(r[key]) if len(r[key]) > 3 else ""
            out.append("%s: %s%s" % (what, ", ".join(r[key][:3]), more))
    return out

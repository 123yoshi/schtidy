"""Reads and writes EAGLE schematics (.sch, the XML format since version 6),
which is also what Autodesk Fusion exports."""
import math
import re
import xml.etree.ElementTree as ET


class TidyError(Exception):
    """Something about the schematic or the plan that has to be changed first."""


PIN_LEN = {"point": 0.0, "short": 2.54, "middle": 5.08, "long": 7.62}


def natural_key(s):
    """R2 before R10."""
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", s)]


def rot_of(s):
    """EAGLE rot string -> (degrees, mirrored, spin)."""
    if not s:
        return 0.0, False, False
    mirror = "M" in s
    spin = "S" in s
    deg = float(s.lstrip("MSR") or 0)
    return deg, mirror, spin


def place(x, y, ox, oy, deg, mirror):
    """Symbol-local (x, y) -> sheet coordinates for an instance at (ox, oy).

    EAGLE turns the symbol first and mirrors it afterwards. The other order
    gives the same result at MR0 and MR180 but swaps the two ends of a part at
    MR90 and MR270."""
    a = math.radians(deg)
    ca, sa = math.cos(a), math.sin(a)
    x, y = x * ca - y * sa, x * sa + y * ca
    return ox + (-x if mirror else x), oy + y


def carry_rot(rot, old, new):
    """Rotation string of a text that belongs to an instance, after the
    instance went from rotation `old` to `new`. A rotation string (mirror,
    angle) means "turn by angle, then mirror"."""
    def join(a, b):                 # first b, then a
        return a[0] != b[0], ((-a[1] if b[0] else a[1]) + b[1]) % 360
    (td, tm, spin), (od, om, _), (nd, nm, _) = rot_of(rot), rot_of(old), rot_of(new)
    back = (om, od if om else -od)
    m, d = join((nm, nd), join(back, (tm, td)))
    return ("S" if spin else "") + ("M" if m else "") + "R%d" % (int(round(d)) % 360)


def _pin_shape(sym_el):
    """What matters here about a symbol: its pins' name, position, rotation and
    length. Graphics and text often differ between library versions."""
    return sorted((p.get("name"), p.get("x"), p.get("y"), p.get("rot"),
                   p.get("length")) for p in sym_el.findall("pin"))


class Symbol:
    def __init__(self, el):
        self.name = el.get("name")
        self.el = el
        self.pins = {p.get("name"): p for p in el.findall("pin")}


class Sch:
    def __init__(self, path):
        self.path = path
        with open(path, "rb") as fh:
            raw = fh.read()
        try:
            self.root = ET.fromstring(raw)
        except ET.ParseError as e:
            raise TidyError("%s is not an EAGLE XML file (%s)" % (path, e))
        self.schematic = self.root.find("drawing/schematic")
        if self.schematic is None:
            raise TidyError("%s holds no schematic" % path)
        # the DOCTYPE line, which the XML parser does not keep
        doctype = re.search(rb"<!DOCTYPE\s[^>\[]*>", raw.split(b"<eagle", 1)[0])
        self.doctype = doctype.group().decode("ascii", "replace") if doctype else ""
        self.sheets = self.schematic.findall("sheets/sheet")

        # library name -> ({symbol name -> Symbol}, {deviceset -> {gate -> symbol}})
        #
        # A Fusion export can hold several <library> elements with the same
        # name, one per library version a part was placed from. Parts point at
        # the library by name, so these are merged into one entry. The first
        # definition wins; a later one only adds what is missing so far. Where
        # a later one differs in a way that matters, self.notes says so.
        self.libs = {}
        self.notes = []
        for lib in self.schematic.findall("libraries/library"):
            name = lib.get("name")
            syms, devs = self.libs.setdefault(name, ({}, {}))
            for s in lib.findall("symbols/symbol"):
                sname = s.get("name")
                if sname not in syms:
                    syms[sname] = Symbol(s)
                elif _pin_shape(syms[sname].el) != _pin_shape(s):
                    self.notes.append("library %r: symbol %r defined again with different pins; keeping the first"
                                      % (name, sname))
            for ds in lib.findall("devicesets/deviceset"):
                dname = ds.get("name")
                gates = {g.get("name"): g.get("symbol")
                         for g in ds.findall("gates/gate")}
                if dname not in devs:
                    devs[dname] = gates
                    continue
                have = devs[dname]
                for gname, gsym in gates.items():
                    if gname not in have:
                        have[gname] = gsym
                        self.notes.append("library %r: deviceset %r defined again; took gate %r -> %r from the later "
                                          "copy (the first had no such gate)" % (name, dname, gname, gsym))
                    elif have[gname] != gsym:
                        self.notes.append("library %r: deviceset %r defined again with gate %r -> %r; keeping the "
                                          "first (%r)" % (name, dname, gname, gsym, have[gname]))

        self.parts = {}
        for p in self.schematic.findall("parts/part"):
            self.parts[p.get("name")] = p

    def save(self, path):
        body = ET.tostring(self.root, encoding="unicode")
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write('<?xml version="1.0" encoding="utf-8"?>\n')
            if self.doctype:
                fh.write(self.doctype + "\n")
            fh.write(body + "\n")

    def symbol_for(self, part_name, gate):
        try:
            p = self.parts[part_name]
            syms, devs = self.libs[p.get("library")]
            return syms[devs[p.get("deviceset")][gate]]
        except KeyError as e:
            raise TidyError("no symbol for %s, gate %s (%s not found)" % (part_name, gate, e))

    def pin_xy(self, inst, pin_name):
        """Sheet coordinates of one pin's connection point."""
        sym = self.symbol_for(inst.get("part"), inst.get("gate"))
        pin = sym.pins[pin_name]
        deg, mirror, _ = rot_of(inst.get("rot"))
        return place(float(pin.get("x")), float(pin.get("y")), float(inst.get("x")), float(inst.get("y")), deg, mirror)

    def netlist(self):
        """{net name: sorted [(part, gate, pin)]} straight from <pinref>."""
        out = {}
        for sh in self.sheets:
            for net in sh.findall("nets/net"):
                conns = out.setdefault(net.get("name"), set())
                for seg in net.findall("segment"):
                    for pr in seg.findall("pinref"):
                        conns.add((pr.get("part"), pr.get("gate"), pr.get("pin")))
                    for pr in seg.findall("portref"):       # port of a module instance
                        conns.add(("module:" + (pr.get("moduleinst") or ""), "", pr.get("port")))
        return {k: sorted(v) for k, v in out.items()}

    def no_connects(self):
        """{(part, gate, pin)} with Fusion's no-connect mark. The marks hang in
        segments of their own and are not part of the netlist."""
        return {(m.get("part"), m.get("gate"), m.get("pin"))
                for sh in self.sheets for m in sh.iterfind("nets/net/segment/unconnectmark")}

    def sheet(self, index):
        if not 0 <= index < len(self.sheets):
            raise TidyError("there is no sheet %d; the schematic has %d" % (index + 1, len(self.sheets)))
        return self.sheets[index]


def pin_lines(sym_el):
    """[(x1, y1, x2, y2)] of the pins, from the connection point inwards."""
    out = []
    for pin in sym_el.findall("pin"):
        x, y, a = float(pin.get("x")), float(pin.get("y")), math.radians(rot_of(pin.get("rot"))[0])
        n = PIN_LEN.get(pin.get("length") or "long", 7.62)
        out.append((x, y, x + n * math.cos(a), y + n * math.sin(a)))
    return out


def symbol_points(sym_el):
    """Corners of what is drawn in a symbol, pins and texts aside."""
    pts = []
    for w in sym_el.findall("wire"):
        pts += [(float(w.get("x1")), float(w.get("y1"))),
                (float(w.get("x2")), float(w.get("y2")))]
    for r in sym_el.findall("rectangle") + sym_el.findall("frame"):
        pts += [(float(r.get("x1")), float(r.get("y1"))),
                (float(r.get("x2")), float(r.get("y2")))]
    for c in sym_el.findall("circle"):
        cx, cy, rr = float(c.get("x")), float(c.get("y")), float(c.get("radius"))
        pts += [(cx - rr, cy - rr), (cx + rr, cy + rr)]
    for p in sym_el.findall("polygon"):
        pts += [(float(v.get("x")), float(v.get("y"))) for v in p.findall("vertex")]
    return pts


def _box(points, inst):
    deg, mirror, _ = rot_of(inst.get("rot"))
    xs, ys = zip(*(place(x, y, float(inst.get("x")), float(inst.get("y")), deg, mirror) for x, y in points))
    return min(xs), min(ys), max(xs), max(ys)


def instance_bbox(sch, inst):
    """Sheet-space bounding box of an instance with its pins, without texts."""
    el = sch.symbol_for(inst.get("part"), inst.get("gate")).el
    points = symbol_points(el) + [p for w in pin_lines(el) for p in (w[:2], w[2:])]
    # a symbol of nothing but text: its origin
    return _box(points or [(0.0, 0.0)], inst)


def instance_boxes(sch, inst):
    """The same in parts: the body, if there is one, and a flat box per pin."""
    el = sch.symbol_for(inst.get("part"), inst.get("gate")).el
    body = symbol_points(el)
    return ([_box(body, inst)] if body else []) + [_box([w[:2], w[2:]], inst) for w in pin_lines(el)]

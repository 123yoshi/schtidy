"""Builds small EAGLE schematics for the tests and the example. Every symbol in
here was drawn for this purpose; none comes from a library."""
import os
import tempfile

NAME = '<text x="%s" y="%s" size="1.778" layer="95">&gt;NAME</text>'
VALUE = '<text x="%s" y="%s" size="1.778" layer="96">&gt;VALUE</text>'


def _box(x1, y1, x2, y2):
    return wire((x1, y1), (x2, y1), (x2, y2), (x1, y2), (x1, y1), width=0.254, layer=94)


def wire(*pts, width=0.1524, layer=91):
    return "".join('<wire x1="%s" y1="%s" x2="%s" y2="%s" width="%s" layer="%s"/>' % (a + b + (width, layer))
                   for a, b in zip(pts, pts[1:]))


def pins(*refs):
    """pins("R1.1", "U1:A.G") -> pinref elements"""
    out = ""
    for r in refs:
        part, pin = r.split(".")
        part, _, gate = part.partition(":")
        out += '<pinref part="%s" gate="%s" pin="%s"/>' % (part, gate or "G$1", pin)
    return out


SYMBOLS = {
    # two pins on a horizontal axis, 1 on the left
    "R": _box(-2.54, -0.889, 2.54, 0.889) + NAME % (-2.54, 1.524) + VALUE % (-2.54, -3.302) +
         '<pin name="1" x="-5.08" y="0" visible="off" length="short" direction="pas"/>'
         '<pin name="2" x="5.08" y="0" visible="off" length="short" direction="pas" rot="R180"/>',
    # three pins that no rotation or mirroring maps onto each other
    "Q": '<rectangle x1="-2.54" y1="-2.54" x2="2.54" y2="2.54" layer="94"/>'
         '<pin name="G" x="-5.08" y="0" length="short"/>'
         '<pin name="D" x="2.54" y="5.08" length="short" rot="R270"/>'
         '<pin name="S" x="2.54" y="-5.08" length="short" rot="R90"/>',
    # a box with a pin in the middle of each long side: walls a wire in
    "BOX": '<rectangle x1="-2.54" y1="-10.16" x2="2.54" y2="10.16" layer="94"/>'
           '<pin name="A" x="-5.08" y="0" length="short"/>'
           '<pin name="B" x="5.08" y="0" length="short" rot="R180"/>',
    "GND": wire((-1.905, 0), (1.905, 0), width=0.254, layer=94) + VALUE % (-2.54, -2.54) +
           '<pin name="GND" x="0" y="2.54" visible="off" length="short" direction="sup" rot="R270"/>',
    "VCC": wire((-1.27, -1.27), (0, 0), (1.27, -1.27), width=0.254, layer=94) + VALUE % (-2.54, 1.27) +
           '<pin name="VCC" x="0" y="-2.54" visible="off" length="short" direction="sup" rot="R90"/>',
    # a connector with its pin drawn inside the outline
    "INNER": '<rectangle x1="-7.62" y1="-7.62" x2="7.62" y2="7.62" layer="94"/>'
             '<pin name="1" x="0" y="0" length="point"/>',
    "NOTE": '<text x="0" y="0" size="2.54" layer="94">text only</text>',
    "FRAME": wire((0, 0), (250, 0), (250, 180), (0, 180), (0, 0), width=0.4, layer=94),
    # upright, plate 1 on top
    "C": '<rectangle x1="-2.032" y1="0.381" x2="2.032" y2="0.889" layer="94"/>'
         '<rectangle x1="-2.032" y1="-0.889" x2="2.032" y2="-0.381" layer="94"/>'
         + wire((0, 2.54), (0, 0.889), layer=94) + wire((0, -0.889), (0, -2.54), layer=94) +
         NAME % (2.54, 0.762) + VALUE % (2.54, -2.54) +
         '<pin name="1" x="0" y="5.08" visible="off" length="short" direction="pas" rot="R270"/>'
         '<pin name="2" x="0" y="-5.08" visible="off" length="short" direction="pas" rot="R90"/>',
    "LED": wire((-1.27, 1.27), (1.27, 1.27), (0, -1.27), (-1.27, 1.27), width=0.254, layer=94) +
           wire((-1.27, -1.27), (1.27, -1.27), width=0.254, layer=94) +
           wire((0, 2.54), (0, 1.27), layer=94) + wire((0, -1.27), (0, -2.54), layer=94) +
           wire((-2.032, 0.254), (-3.302, -1.016), layer=94) + wire((-2.032, -1.016), (-3.302, -2.286), layer=94) +
           NAME % (2.54, 0.762) + VALUE % (2.54, -2.54) +
           '<pin name="A" x="0" y="5.08" visible="off" length="short" direction="pas" rot="R270"/>'
           '<pin name="K" x="0" y="-5.08" visible="off" length="short" direction="pas" rot="R90"/>',
    "TIMER": _box(-10.16, -12.7, 12.7, 12.7) + NAME % (5.08, 14.224) + VALUE % (5.08, -16.002) +
             '<pin name="DIS" x="-15.24" y="7.62" length="middle" direction="oc"/>'
             '<pin name="THR" x="-15.24" y="-2.54" length="middle" direction="in"/>'
             '<pin name="TRG" x="-15.24" y="-7.62" length="middle" direction="in"/>'
             '<pin name="OUT" x="17.78" y="7.62" length="middle" direction="out" rot="R180"/>'
             '<pin name="CTL" x="17.78" y="-7.62" length="middle" direction="pas" rot="R180"/>'
             '<pin name="VCC" x="-2.54" y="17.78" length="middle" direction="pwr" rot="R270"/>'
             '<pin name="RST" x="2.54" y="17.78" length="middle" direction="in" rot="R270"/>'
             '<pin name="GND" x="0" y="-17.78" length="middle" direction="pwr" rot="R90"/>',
    "PLUG": _box(-5.08, -5.08, 0, 5.08) + NAME % (-5.08, 6.35) + VALUE % (-5.08, -7.62) +
            '<pin name="+" x="5.08" y="2.54" length="middle" direction="pas" rot="R180"/>'
            '<pin name="-" x="5.08" y="-2.54" length="middle" direction="pas" rot="R180"/>',
}
GATES = {"OPAMP": {"A": "Q", "B": "Q"}}          # one part, two boxes
LAYERS = ((91, "Nets", 2), (92, "Busses", 1), (93, "Pins", 2), (94, "Symbols", 4), (95, "Names", 7),
          (96, "Values", 7), (97, "Info", 7), (98, "Guide", 6))


def write(parts, nets, extra_sheets="", modules="", path=None, values=None, plain="", title=""):
    """parts: {name: (deviceset, x, y, rot)} or {name: (deviceset, {gate: (x, y, rot)})}
    nets: {name: [segment xml, ...]}; returns the path of the .sch"""
    sets = {n: {"G$1": n} for n in SYMBOLS}
    sets.update(GATES)
    used = {p[0] for p in parts.values()}
    symbols = "\n".join('<symbol name="%s">%s</symbol>' % (n, SYMBOLS[n]) for n in SYMBOLS
                        if any(n in sets[ds].values() for ds in used))
    devicesets = "\n".join(
        '<deviceset name="%s"><gates>%s</gates><devices><device name=""><technologies><technology name=""/>'
        '</technologies></device></devices></deviceset>'
        % (n, "".join('<gate name="%s" symbol="%s" x="0" y="0"/>' % g for g in gates.items()))
        for n, gates in sets.items() if n in used)
    part_xml, inst_xml = [], []
    for name, p in parts.items():
        value = (values or {}).get(name)
        part_xml.append('<part name="%s" library="demo" deviceset="%s" device=""%s/>'
                        % (name, p[0], ' value="%s"' % value if value else ""))
        gates = p[1] if isinstance(p[1], dict) else {"G$1": p[1:]}
        for g, pose in gates.items():
            x, y, rot = (tuple(pose) + ("R0",))[:3]
            inst_xml.append('<instance part="%s" gate="%s" x="%s" y="%s"%s/>'
                            % (name, g, x, y, "" if rot == "R0" else ' rot="%s"' % rot))
    net_xml = "\n".join('<net name="%s" class="0">%s</net>' % (n, "".join(
        "<segment>%s</segment>" % s for s in segs)) for n, segs in nets.items())
    layers = "\n".join('<layer number="%d" name="%s" color="%d" fill="1" visible="%s" active="yes"/>'
                       % (v + ("no" if v[1] == "Pins" else "yes",)) for v in LAYERS)
    xml = """<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE eagle SYSTEM "eagle.dtd">
<eagle version="7.1.0">
<drawing>
<settings><setting alwaysvectorfont="no"/><setting verticaltext="up"/></settings>
<grid distance="0.1" unitdist="inch" unit="inch" style="lines" multiple="1" display="no" altdistance="0.01" \
altunitdist="inch" altunit="inch"/>
<layers>
%s
</layers>
<schematic xreflabel="%%F%%N/%%S.%%C%%R" xrefpart="/%%S.%%C%%R">
%s<libraries>
<library name="demo">
<packages/>
<symbols>
%s
</symbols>
<devicesets>
%s
</devicesets>
</library>
</libraries>
<attributes/>
<variantdefs/>
<classes><class number="0" name="default" width="0" drill="0"/></classes>
%s<parts>
%s
</parts>
<sheets>
<sheet>
<plain>%s</plain>
<instances>
%s
</instances>
<busses/>
<nets>
%s
</nets>
</sheet>%s
</sheets>
</schematic>
</drawing>
</eagle>
""" % (layers, "<description>%s</description>\n" % title if title else "", symbols, devicesets, modules,
       "\n".join(part_xml), plain, "\n".join(inst_xml), net_xml, extra_sheets)
    if path is None:
        fd, path = tempfile.mkstemp(suffix=".sch", prefix="schtidy_")
        os.close(fd)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(xml)
    return path

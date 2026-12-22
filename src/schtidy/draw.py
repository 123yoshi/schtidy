"""Draws a sheet as SVG, or as PNG with Pillow, to look at it without a CAD
program. Close to what EAGLE shows, not identical to it."""
import math
from xml.sax.saxutils import escape

from .eagle import Sch, TidyError, instance_bbox, pin_lines, place, rot_of, symbol_points
from .geometry import fmt

SYMBOL, WIRE, NAME, VALUE, LABEL, PIN_NAME, PLAIN = (
    "#8a2b2b", "#0b7a4b", "#444444", "#444444", "#0b5fa8", "#777777", "#999999")
FONT = 1.2              # EAGLE gives the height of a capital letter, a font its full height


class SVG:
    def __init__(self, box):
        self.box, self.out = box, []

    def line(self, x1, y1, x2, y2, color, w):
        self.out.append('<line x1="%s" y1="%s" x2="%s" y2="%s" stroke="%s" stroke-width="%s"/>'
                        % (fmt(x1), fmt(-y1), fmt(x2), fmt(-y2), color, fmt(w)))

    def circle(self, x, y, r, color, w):
        """w = 0 draws a filled dot."""
        style = 'fill="none" stroke="%s" stroke-width="%s"' % (color, fmt(w)) if w else 'fill="%s"' % color
        self.out.append('<circle cx="%s" cy="%s" r="%s" %s/>' % (fmt(x), fmt(-y), fmt(r), style))

    def text(self, s, x, y, size, color, side, angle):
        turn = ' transform="rotate(%s %s %s)"' % (fmt(-angle), fmt(x), fmt(-y)) if angle else ""
        self.out.append('<text x="%s" y="%s" font-size="%s" fill="%s" text-anchor="%s"%s>%s</text>'
                        % (fmt(x), fmt(-y), fmt(size * FONT), color, side, turn, escape(s)))

    def save(self, path):
        x0, y0, x1, y1 = self.box
        size = fmt(x0), fmt(-y1), fmt(x1 - x0), fmt(y1 - y0)
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write('<svg xmlns="http://www.w3.org/2000/svg" viewBox="%s %s %s %s" width="%smm" height="%smm" '
                     'font-family="Arial, Helvetica, sans-serif" stroke-linecap="round">\n' % (size + size[2:]))
            fh.write('<rect x="%s" y="%s" width="%s" height="%s" fill="#ffffff"/>\n' % size)
            fh.write("\n".join(self.out) + "\n</svg>\n")


class PNG:
    SMOOTH = 2          # drawn this much larger, then scaled down

    def __init__(self, box, px_per_mm):
        try:
            from PIL import Image, ImageDraw, ImageFont
        except ImportError:
            raise TidyError("PNG needs Pillow: pip install pillow (SVG works without it)")
        self.Image, self.ImageDraw, self.ImageFont = Image, ImageDraw, ImageFont
        self.x0, self.y1, self.k = box[0], box[3], px_per_mm * self.SMOOTH
        self.img = Image.new("RGB", (int((box[2] - box[0]) * self.k) + 1, int((box[3] - box[1]) * self.k) + 1), "white")
        self.draw = ImageDraw.Draw(self.img)
        self.fonts = {}

    def at(self, x, y):
        return (x - self.x0) * self.k, (self.y1 - y) * self.k

    def line(self, x1, y1, x2, y2, color, w):
        self.draw.line([self.at(x1, y1), self.at(x2, y2)], fill=color, width=max(1, round(w * self.k)))

    def circle(self, x, y, r, color, w):
        (cx, cy), r = self.at(x, y), r * self.k
        box = [cx - r, cy - r, cx + r, cy + r]
        if w:
            self.draw.ellipse(box, outline=color, width=max(1, round(w * self.k)))
        else:
            self.draw.ellipse(box, fill=color)

    def font(self, size):
        px = max(6, round(size * FONT * self.k))
        if px not in self.fonts:
            for name in ("arial.ttf", "DejaVuSans.ttf", "Helvetica.ttc"):
                try:
                    self.fonts[px] = self.ImageFont.truetype(name, px)
                    break
                except OSError:
                    continue
            else:
                self.fonts[px] = self.ImageFont.load_default(px)
        return self.fonts[px]

    def text(self, s, x, y, size, color, side, angle):
        font = self.font(size)
        r = int(font.getlength(s) + font.size) + 2
        patch = self.Image.new("L", (2 * r, 2 * r))
        self.ImageDraw.Draw(patch).text((r, r), s, font=font, fill=255, anchor={"start": "ls", "middle": "ms", "end": "rs"}[side])
        if angle:
            patch = patch.rotate(angle)
        px, py = self.at(x, y)
        self.img.paste(color, (round(px) - r, round(py) - r), patch)

    def save(self, path):
        w, h = self.img.size
        self.img.resize((max(1, w // self.SMOOTH), max(1, h // self.SMOOTH)), self.Image.LANCZOS).save(path)


def _text(canvas, s, el, color, pose=(0.0, 0.0, 0.0, False)):
    """A text element, turned with its part. EAGLE does not show a text upside
    down, unless its rotation says so (spin): it turns it over and swaps the
    side it is anchored at."""
    ox, oy, deg, mirror = pose
    x, y = place(float(el.get("x")), float(el.get("y")), ox, oy, deg, mirror)
    own, own_mirror, spin = rot_of(el.get("rot"))

    def turned(dx, dy):
        dx, dy = place(dx, dy, 0, 0, own, own_mirror)
        return place(dx, dy, 0, 0, deg, mirror)
    (rx, ry), (ux, uy) = turned(1, 0), turned(0, 1)         # reading direction, up
    align = el.get("align") or "bottom-left"
    along = -1 if "left" in align else 1 if "right" in align else 0
    up = -1 if "bottom" in align else 1 if "top" in align else 0
    if not spin and (rx < -0.01 or (abs(rx) <= 0.01 and ry < 0)):
        rx, ry, along = -rx, -ry, -along
    if ux * -ry + uy * rx < 0:
        up = -up
    size = float(el.get("size") or 1.778)
    lines = s.split("\n")
    for k, line in enumerate(lines):
        # from the anchor down to the line the letters stand on
        d = size * (up + 1) / 2 + size * (1 + float(el.get("distance") or 50) / 100) * (k - (len(lines) - 1) * (1 - up) / 2)
        canvas.text(line, x + ry * d, y - rx * d, size, color, ("start", "middle", "end")[along + 1],
                    round(math.degrees(math.atan2(ry, rx)), 3))


def _shapes(canvas, el, color, pose=(0.0, 0.0, 0.0, False)):
    def at(e, x="x", y="y"):
        return place(float(e.get(x)), float(e.get(y)), *pose)

    def ring(points, w):
        for a, b in zip(points, points[1:] + points[:1]):
            canvas.line(*a, *b, color, w)
    for w in el.findall("wire"):
        canvas.line(*at(w, "x1", "y1"), *at(w, "x2", "y2"), color, max(float(w.get("width") or 0), 0.18))
    for r in el.findall("rectangle") + el.findall("frame"):
        ring([at(r, *k) for k in (("x1", "y1"), ("x2", "y1"), ("x2", "y2"), ("x1", "y2"))], 0.2)
    for c in el.findall("circle"):
        canvas.circle(*at(c), float(c.get("radius")), color, max(float(c.get("width") or 0), 0.18))
    for p in el.findall("polygon"):
        ring([at(v) for v in p.findall("vertex")], 0.2)


def _pins(canvas, sym, pose):
    for pin, (x, y, x2, y2) in zip(sym.el.findall("pin"), pin_lines(sym.el)):
        canvas.line(*place(x, y, *pose), *place(x2, y2, *pose), SYMBOL, 0.18)
        if (pin.get("visible") or "both") in ("both", "pin"):
            a = math.radians(rot_of(pin.get("rot"))[0])
            _text(canvas, pin.get("name").split("@")[0],
                  {"x": x2 + 2.3 * math.cos(a), "y": y2 + 2.3 * math.sin(a), "size": 1.778,
                   "rot": pin.get("rot"), "align": "center-left"}, PIN_NAME, pose)


def _part(canvas, sch, inst):
    sym = sch.symbol_for(inst.get("part"), inst.get("gate"))
    deg, mirror, _ = rot_of(inst.get("rot"))
    pose = float(inst.get("x")), float(inst.get("y")), deg, mirror
    _shapes(canvas, sym.el, SYMBOL, pose)
    _pins(canvas, sym, pose)
    part = sch.parts[inst.get("part")]
    gate = inst.get("gate") or ""
    shown = {">NAME": part.get("name") + (gate if "$" not in gate and _boxes(sch, part) > 1 else ""),
             ">VALUE": part.get("value") or (part.get("deviceset") or "") + (part.get("device") or "")}
    smashed = inst.get("smashed") == "yes"
    for t in sym.el.findall("text"):
        s = (t.text or "").strip()
        if s.upper() in shown:
            if not smashed:
                _text(canvas, shown[s.upper()], t, NAME if s.upper() == ">NAME" else VALUE, pose)
        elif not s.startswith(">"):
            _text(canvas, s, t, SYMBOL, pose)
    for at in inst.findall("attribute") if smashed else ():
        s = shown.get(">" + at.get("name").upper())
        if s and at.get("x") and at.get("display") != "off":
            _text(canvas, s, at, NAME if at.get("name").upper() == "NAME" else VALUE)


def _boxes(sch, part):
    return len(sch.libs[part.get("library")][1][part.get("deviceset")])


def _nets(canvas, sh):
    for net in sh.findall("nets/net"):
        for seg in net.findall("segment"):
            _shapes(canvas, seg, WIRE)
            for j in seg.findall("junction"):
                canvas.circle(float(j.get("x")), float(j.get("y")), 0.5, WIRE, 0)
            for label in seg.findall("label"):
                _text(canvas, net.get("name"), label, LABEL)


def _bounds(sch, sh, margin):
    boxes = [instance_bbox(sch, i) for i in sh.findall("instances/instance")]
    drawn = sh.findall("plain") + sh.findall("nets/net/segment")
    points = [p for el in drawn for p in symbol_points(el)]
    points += [(float(e.get("x")), float(e.get("y"))) for el in drawn for tag in ("text", "label", "junction")
               for e in el.findall(tag)]
    boxes = boxes + [(x, y, x, y) for x, y in points] or [(0, 0, 0, 0)]
    return (min(b[0] for b in boxes) - margin, min(b[1] for b in boxes) - margin,
            max(b[2] for b in boxes) + margin, max(b[3] for b in boxes) + margin)


def draw(sch, path, sheet=0, px_per_mm=6.0, margin=8.0):
    """Draw one sheet to `path`; the ending says whether as .svg or .png."""
    sch = sch if isinstance(sch, Sch) else Sch(sch)
    sh = sch.sheet(sheet)
    box = _bounds(sch, sh, margin)
    if path.lower().endswith(".png"):
        if not 0.1 <= px_per_mm <= 100:
            raise TidyError("the scale has to be between 0.1 and 100 pixels per mm")
        canvas = PNG(box, px_per_mm)
    elif path.lower().endswith(".svg"):
        canvas = SVG(box)
    else:
        raise TidyError("the picture has to be an .svg or a .png file, not %s" % path)
    if sh.find("plain") is not None:
        _shapes(canvas, sh.find("plain"), PLAIN)
        for t in sh.findall("plain/text"):
            _text(canvas, t.text or "", t, PLAIN)
    _nets(canvas, sh)
    for inst in sh.findall("instances/instance"):
        _part(canvas, sch, inst)
    canvas.save(path)
    return path

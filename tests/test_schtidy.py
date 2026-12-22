"""python -m unittest discover -s tests"""
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "src")]

from sheet import pins, wire, write     # noqa: E402

import schtidy      # noqa: E402
from schtidy import check, cli, geometry, redraw, route     # noqa: E402
from schtidy.eagle import Sch, TidyError, carry_rot, instance_bbox      # noqa: E402

ROTATIONS = ("R0", "R90", "R180", "R270", "MR0", "MR90", "MR180", "MR270")


class Case(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="schtidy_")
        self.addCleanup(shutil.rmtree, self.dir, ignore_errors=True)

    def p(self, name):
        return os.path.join(self.dir, name)

    def sch(self, *a, **k):
        return write(*a, path=self.p(k.pop("name", "in.sch")), **k)

    def tidy(self, src, move=None, **more):
        """Move the named parts. Returns the new schematic and its report."""
        plan = schtidy.make_plan(src)
        plan["parts"].update(move or {})
        plan.update(more)
        self.result = schtidy.apply_plan(src, plan, self.p("out.sch"))
        return Sch(self.p("out.sch")), schtidy.report(self.p("out.sch"), src)

    def assertDrawn(self, r):
        self.assertEqual([], schtidy.problems(r))

    def wires(self, sch, net):
        return {tuple(round(float(w.get(k)), 2) for k in ("x1", "y1", "x2", "y2"))
                for w in sch.root.iterfind(".//net[@name='%s']/segment/wire" % net)}

    def covers(self, sch, net, x1, y1, x2, y2):
        """Is there wire of the net all the way from one point to the other?"""
        lines = geometry.Lines((None, w) for w in self.wires(sch, net))
        return all(lines.at(x1 + (x2 - x1) * k / 40, y1 + (y2 - y1) * k / 40) for k in range(41))


class Transform(Case):
    """EAGLE turns a symbol, then mirrors it."""

    def test_pin_positions(self):
        # Q's drain is at (2.54, 5.08) in the symbol
        want = {"R0": (2.54, 5.08), "R90": (-5.08, 2.54), "R180": (-2.54, -5.08), "R270": (5.08, -2.54),
                "MR0": (-2.54, 5.08), "MR90": (5.08, 2.54), "MR180": (2.54, -5.08), "MR270": (-5.08, -2.54)}
        for rot, xy in want.items():
            s = Sch(self.sch({"Q1": ("Q", 0, 0, rot)}, {}))
            got = s.pin_xy(s.root.find(".//instance"), "D")
            self.assertAlmostEqual(got[0], xy[0], 6, rot)
            self.assertAlmostEqual(got[1], xy[1], 6, rot)

    def test_outward_direction_points_away_from_the_body(self):
        for rot in ROTATIONS:
            s = Sch(self.sch({"Q1": ("Q", 0, 0, rot)}, {}))
            inst = s.root.find(".//instance")
            for pin in "GDS":
                (x, y), (dx, dy) = redraw.pin_geometry(s, inst, pin)
                x0, y0, x1, y1 = instance_bbox(s, inst)
                self.assertFalse(x0 < x + dx < x1 and y0 < y + dy < y1, (rot, pin))

    def test_text_rotation_round_trip(self):
        for old in ROTATIONS:
            for new in ROTATIONS:
                for t in ROTATIONS + ("SR90",):
                    self.assertEqual(carry_rot(carry_rot(t, old, new), new, old), t)
        self.assertEqual(carry_rot("R0", "R0", "R90"), "R90")

    def test_wire_reaches_the_right_pin_of_a_mirrored_part(self):
        src = self.sch({"R1": ("R", 0, 0, "MR90"), "R2": ("R", 25.4, 5.08)},
                       {"A": [pins("R1.1", "R2.1")], "B": [pins("R1.2", "R2.2")]})
        out, r = self.tidy(src)
        ends = {e for w in self.wires(out, "A") for e in (w[:2], w[2:])}
        self.assertIn((0.0, -5.08), ends)       # pin 1: turned to the bottom, mirroring leaves it there
        self.assertDrawn(r)

    def test_a_name_placed_by_hand_goes_with_the_part(self):
        src = self.sch({"R1": ("R", 0, 0)}, {})
        s = Sch(src)
        inst = s.root.find(".//instance")
        inst.set("smashed", "yes")
        ET.SubElement(inst, "attribute", {"name": "NAME", "x": "3", "y": "2", "size": "1.778", "layer": "95"})
        s.save(src)
        out, _ = self.tidy(src, {"R1": (25.4, 12.7, "R90")})
        at = out.root.find(".//instance/attribute")
        self.assertEqual(("23.4", "15.7", "R90"), (at.get("x"), at.get("y"), at.get("rot")))


class Redraw(Case):
    def test_no_connect_marks_survive(self):
        mark = '<unconnectmark part="Q1" gate="G$1" pin="S"/>'
        src = self.sch({"Q1": ("Q", 0, 0), "R1": ("R", 25.4, 0)},
                       {"A": [pins("Q1.G", "R1.1")], "NOT-CONNECTED-PINS": [mark]})
        out, r = self.tidy(src, {"Q1": (0, 12.7, "R90")})
        self.assertEqual({("Q1", "G$1", "S")}, out.no_connects())
        self.assertDrawn(r)

    def test_loose_wire_and_label_are_kept(self):
        loose = wire((50, 50), (60, 50)) + '<label x="50" y="51" size="1.778" layer="95"/>'
        src = self.sch({"R1": ("R", 0, 0), "R2": ("R", 25.4, 0)}, {"A": [pins("R1.2", "R2.1")], "X": [loose]})
        out, _ = self.tidy(src, {"R1": (0, 12.7, "R0")})
        self.assertEqual(1, len(out.root.findall(".//net[@name='X']/segment/wire")))
        self.assertEqual(1, len(out.root.findall(".//net[@name='X']/segment/label")))

    def test_a_sheet_frame_is_not_an_obstacle(self):
        src = self.sch({"FRAME1": ("FRAME", -50, -50), "R1": ("R", 0, 0), "R2": ("R", 25.4, 12.7)},
                       {"A": [pins("R1.2", "R2.1")]})
        self.assertDrawn(self.tidy(src)[1])

    def test_wires_keep_off_unconnected_pins(self):
        # Q1's drain sits on the straight line between the two resistors
        src = self.sch({"R1": ("R", 0, 0), "R2": ("R", 50.8, 0), "Q1": ("Q", 27.94, -5.08)},
                       {"A": [pins("R1.2", "R2.1")]})
        s = Sch(src)
        self.assertEqual(0, round(s.pin_xy(s.root.find(".//instance[@part='Q1']"), "D")[1], 6))
        self.assertDrawn(self.tidy(src)[1])

    def test_a_wire_ends_on_every_pin_it_passes(self):
        # three pins on one line: the wire to the far one runs over the middle one
        src = self.sch({"R%d" % k: ("R", 20.32 * k, 0, "R90") for k in (1, 2, 3)},
                       {"A": [pins("R1.1", "R2.1", "R3.1")]})
        self.assertDrawn(self.tidy(src)[1])

    def test_symbol_without_a_drawing(self):
        src = self.sch({"T1": ("NOTE", 0, 0), "R1": ("R", 0, 0), "R2": ("R", 25.4, 0)}, {"A": [pins("R1.2", "R2.1")]})
        self.assertDrawn(self.tidy(src)[1])

    def test_module_ports_stay_in_the_netlist(self):
        seg = pins("R1.1") + '<portref moduleinst="M1" port="IN"/>' + wire((-5.08, 0), (-20, 0))
        src = self.sch({"R1": ("R", 0, 0), "R2": ("R", 25.4, 0)}, {"IN": [seg], "A": [pins("R1.2", "R2.1")]})
        out, _ = self.tidy(src, {"R2": (25.4, 12.7, "R0")})
        self.assertIn(("module:M1", "", "IN"), out.netlist()["IN"])

    def test_a_part_on_a_module_port_may_not_move(self):
        seg = pins("R1.1") + '<portref moduleinst="M1" port="IN"/>'
        src = self.sch({"R1": ("R", 0, 0)}, {"IN": [seg]})
        with self.assertRaisesRegex(TidyError, "module port"):
            self.tidy(src, {"R1": (0, 12.7, "R0")})
        for rule in ("split", "merge"):
            for more in ("", pins("R2.1")):
                src = self.sch({"R1": ("R", 0, 0), "R2": ("R", 0, 10.16)}, {"IN": [seg + more]})
                with self.assertRaisesRegex(TidyError, "module port"):
                    self.tidy(src, segments={rule: [{"net": "IN", "parts": ["R1"]}]})

    def test_a_part_put_on_the_wire_of_a_module_port(self):
        # the wire cannot make way, so this has to be reported, not refused
        seg = pins("R1.1") + '<portref moduleinst="M1" port="IN"/>' + wire((-5.08, 0), (-50.8, 0))
        src = self.sch({"R1": ("R", 0, 0), "R2": ("R", -25.4, 25.4, "R90")}, {"IN": [seg]})
        out, r = self.tidy(src, {"R2": (-25.4, 5.08, "R90")})
        self.assertIn(("module:M1", "", "IN"), out.netlist()["IN"])
        self.assertIn("two nets touch", schtidy.problems(r)[0])

    def test_a_net_without_anything(self):
        src = self.sch({"R1": ("R", 0, 0), "R2": ("R", 25.4, 0)}, {"N$1": [], "A": [pins("R1.2", "R2.1")]})
        self.assertDrawn(self.tidy(src, {"R1": (0, 12.7, "R0")})[1])

    def bank(self):
        """Three upright resistors between a supply line and a ground line,
        both well clear of them, the way a person draws it."""
        xs = (0, 20.32, 40.64)
        up = pins("R1.1", "R2.1", "R3.1") + wire((0, 20.32), (20.32, 20.32), (40.64, 20.32))
        down = pins("R1.2", "R2.2", "R3.2") + wire((0, -20.32), (20.32, -20.32), (40.64, -20.32))
        for x in xs:
            up += wire((x, 5.08), (x, 20.32))
            down += wire((x, -5.08), (x, -20.32))
        return self.sch({"R%d" % k: ("R", x, 0, "R270") for k, x in enumerate(xs, 1)}, {"VIN": [up], "GND": [down]})

    def test_supply_lines_stay_when_one_part_moves(self):
        out, r = self.tidy(self.bank(), {"R2": (15.24, 5.08, "R270")})
        self.assertDrawn(r)
        self.assertTrue(self.covers(out, "VIN", 0, 20.32, 40.64, 20.32))
        self.assertTrue(self.covers(out, "GND", 0, -20.32, 40.64, -20.32))
        self.assertTrue(self.covers(out, "GND", 15.24, 0, 15.24, -20.32))      # and R2 hangs straight on it
        self.assertEqual(4, r["corners"])

    def test_supply_lines_grow_with_the_part_at_the_end(self):
        out, r = self.tidy(self.bank(), {"R3": (60.96, 0, "R270")})
        self.assertDrawn(r)
        self.assertTrue(self.covers(out, "VIN", 0, 20.32, 60.96, 20.32))
        self.assertEqual(4, r["corners"])

    def test_a_block_that_moves_keeps_its_drawing(self):
        src = self.bank()
        want = {(round(a + 12.7, 2), round(b + 7.62, 2), round(c + 12.7, 2), round(d + 7.62, 2))
                for a, b, c, d in self.wires(Sch(src), "VIN")}
        out, r = self.tidy(src, {"R%d" % k: (20.32 * (k - 1) + 12.7, 7.62, "R270") for k in (1, 2, 3)})
        self.assertEqual(want, self.wires(out, "VIN"))
        self.assertDrawn(r)
        self.assertEqual((0, 2, 0), self.result[1:4])

    def test_a_drawing_that_reaches_out_moves_whole(self):
        src = self.sch({"R1": ("R", 0, 0, "R270"), "R2": ("R", 25.4, 0, "R270")},
                       {"A": [pins("R1.1", "R2.1") + wire((0, 5.08), (0, 40.64), (25.4, 40.64), (25.4, 5.08))]})
        out, _ = self.tidy(src, {"R1": (0, 2.54, "R270"), "R2": (25.4, 2.54, "R270")})
        self.assertTrue(self.covers(out, "A", 0, 43.18, 25.4, 43.18))

    def test_no_detour_when_the_parts_come_close(self):
        up = wire((0, 5.08), (0, 40.64), (25.4, 40.64), (25.4, 5.08))
        src = self.sch({"R1": ("R", 0, 0, "R270"), "R2": ("R", 25.4, 0, "R270")}, {"A": [pins("R1.1", "R2.1") + up]})
        self.assertLess(self.tidy(src, {"R2": (10.16, 0, "R270")})[1]["wire_mm"], 20)

    def test_a_loop_is_opened(self):
        ring = (wire((0, 5.08), (0, 10.16), (0, 20.32), (25.4, 20.32), (25.4, 10.16), (25.4, 5.08)) +
                wire((0, 10.16), (25.4, 10.16)))
        src = self.sch({"R1": ("R", 0, 0, "R270"), "R2": ("R", 25.4, 0, "R270"), "R3": ("R", 50.8, 0, "R270")},
                       {"A": [pins("R1.1", "R2.1", "R3.1") + ring + wire((25.4, 10.16), (50.8, 10.16), (50.8, 5.08))]})
        out, r = self.tidy(src, {"R3": (50.8, 2.54, "R270")})
        self.assertDrawn(r)
        self.assertFalse(self.covers(out, "A", 0, 20.32, 25.4, 20.32))

    def test_loops_in_several_pieces(self):
        # a ring on its own, a long line beside it, and a ring between two pins
        def box(x):
            return [(x, 0, x + 10.16, 0), (x + 10.16, 0, x + 10.16, 10.16), (x + 10.16, 10.16, x, 10.16), (x, 10.16, x, 0)]
        g = route.Sheet((0, -20, 160, 40))
        line, ends = (0, 20.32, 101.6, 20.32), [(0, 20.32), (101.6, 20.32), (60.96, 0), (71.12, 10.16)]
        cells = {g.cell(*p) for p in ends}
        pieces = route._joined(g, "A", box(40.64) + [line] + box(60.96), cells)
        self.assertEqual(2, len(pieces))
        for paths, _, _ in pieces:
            dirs = route._directions(paths)
            self.assertEqual(len(dirs) - 1, sum(len(d) for d in dirs.values()) // 2)

    def test_pins_in_line_get_a_straight_wire(self):
        # nothing is left of the old order, so its shape must not be left either
        old = wire((0, 5.08), (0, 12.7), (30.48, 12.7), (30.48, -20.32)) + wire((30.48, 12.7), (60.96, 12.7), (60.96, 33.02))
        src = self.sch({"R1": ("R", 0, 0, "R270"), "R2": ("R", 30.48, -25.4, "R270"), "R3": ("R", 60.96, 27.94, "R270")},
                       {"A": [pins("R1.1", "R2.1", "R3.1") + old]})
        _, r = self.tidy(src, {"R1": (0, 0, "R270"), "R2": (20.32, 0, "R270"), "R3": (40.64, 0, "R270")})
        self.assertEqual((0, 40.6), (r["corners"], r["wire_mm"]))

    def test_a_wire_may_pass_level_with_the_tips_of_the_pins(self):
        src = self.sch({"U1": ("TIMER", 0, 0), "R1": ("R", -30.48, 12.7, "R270")},
                       {"VCC": [pins("R1.1", "U1.VCC", "U1.RST")]})
        self.assertEqual(0, self.tidy(src)[1]["corners"])

    def test_a_label_stub_stops_short_of_another_line(self):
        lab = '<label x="-10" y="21" size="1.778" layer="95"/>'
        src = self.sch({"R1": ("R", 0, 0), "R2": ("R", 50.8, 0), "R3": ("R", 25.4, 25.4)},
                       {"A": [pins("R1.2", "R2.1") + wire((5.08, 0), (45.72, 0))],
                        "B": [pins("R3.2") + wire((30.48, 25.4), (38.1, 25.4)) + lab]})
        out, r = self.tidy(src, {"R3": (25.4, 7.62, "R270")})       # its pin 2 comes to 2.54 above A
        self.assertDrawn(r)
        self.assertTrue(self.wires(out, "B"))

    def test_labels_keep_their_kind(self):
        ref = '<label x="%s" y="1" size="1.27" layer="95" xref="yes"/>'
        plain = '<label x="9" y="1" size="2" layer="95"/>'
        src = self.sch({"R1": ("R", 0, 0), "R2": ("R", 50.8, 0), "R3": ("R", 0, 25.4)},
                       {"A": [pins("R1.2", "R2.1") + wire((5.08, 0), (45.72, 0)) + ref % 20 + ref % 35],
                        "B": [pins("R3.2") + wire((5.08, 25.4), (12.7, 25.4)) + plain + ref % 8 + ref % 12.7]})
        out, _ = self.tidy(src, {"R2": (15.24, 0, "R0"), "R3": (0, 25.4, "R90")})
        for net in "AB":
            got = out.root.findall(".//net[@name='%s']/segment/label" % net)
            self.assertEqual([("1.27", "yes")] * 2, [(e.get("size"), e.get("xref")) for e in got])

    def test_a_line_makes_way_for_a_part_put_on_it(self):
        src = self.sch({"R1": ("R", 0, 0), "R2": ("R", 50.8, 0), "B1": ("BOX", 25.4, 40.64)},
                       {"A": [pins("R1.2", "R2.1") + wire((5.08, 0), (45.72, 0))]})
        out, r = self.tidy(src, {"B1": (25.4, 0, "R0")})
        self.assertDrawn(r)
        self.assertFalse(self.covers(out, "A", 5.08, 0, 45.72, 0))

    def test_wires_of_two_nets_that_touch_are_parted(self):
        src = self.sch({"R1": ("R", 0, 0), "R2": ("R", 50.8, 0), "R3": ("R", 0, 20.32), "R4": ("R", 50.8, 20.32)},
                       {"A": [pins("R1.2", "R2.1") + wire((5.08, 0), (45.72, 0))],
                        "B": [pins("R3.2", "R4.1") + wire((5.08, 20.32), (25.4, 20.32), (25.4, 0), (30.48, 0),
                                                          (30.48, 20.32), (45.72, 20.32))]})
        self.assertTrue(check.net_touches(Sch(src)))
        self.assertDrawn(self.tidy(src)[1])

    def test_lines_of_one_net_that_cross_are_joined(self):
        # drawn as two groups that cross without a junction; the crossing has to become a joint
        cross = wire((5.08, 0), (45.72, 0)) + wire((25.4, 20.32), (25.4, -20.32))
        src = self.sch({"R1": ("R", 0, 0), "R2": ("R", 50.8, 0), "R3": ("R", 25.4, 25.4, "R90"),
                        "R4": ("R", 25.4, -25.4, "R90")}, {"A": [pins("R1.2", "R2.1", "R3.1", "R4.2") + cross]})
        self.assertDrawn(self.tidy(src)[1])

    def test_a_pin_inside_the_outline_gets_a_way_out(self):
        src = self.sch({"J1": ("INNER", 0, 0), "R1": ("R", 50.8, 0)}, {"A": [pins("J1.1", "R1.1")]})
        self.assertDrawn(self.tidy(src)[1])

    def test_nothing_moves_nothing_changes(self):
        lab = '<label x="-8" y="3" size="1.27" layer="95" rot="R90" xref="yes"/>'
        src = self.sch({"R1": ("R", 0, 0)}, {"A": [pins("R1.1") + wire((-5.08, 0), (-10.16, 0)) + lab]})
        self.tidy(src)
        self.assertEqual(ET.canonicalize(from_file=src, strip_text=True),
                         ET.canonicalize(from_file=self.p("out.sch"), strip_text=True))
        with open(self.p("out.sch"), encoding="utf-8") as fh:
            self.assertEqual('<!DOCTYPE eagle SYSTEM "eagle.dtd">\n', fh.readlines()[1])

    def test_attributes_of_a_net_survive(self):
        src = self.sch({"R1": ("R", 0, 0), "R2": ("R", 25.4, 0)}, {"A": [pins("R1.2", "R2.1")]})
        s = Sch(src)
        s.root.find(".//net").attrib.update({"uuid": "7", "power": "yes"})
        s.save(src)
        out, _ = self.tidy(src, {"R1": (0, 12.7, "R0")})
        self.assertEqual({"name": "A", "class": "0", "uuid": "7", "power": "yes"}, out.root.find(".//net").attrib)


class Plan(Case):
    def two(self, **k):
        return self.sch({"R1": ("R", 0, 0), "R2": ("R", 25.4, 0)}, {"A": [pins("R1.2", "R2.1")]}, **k)

    def write_json(self, data):
        with open(self.p("bad.json"), "w", encoding="utf-8") as fh:
            json.dump(data, fh)
        return self.p("bad.json")

    def test_file_round_trip(self):
        plan = schtidy.make_plan(self.sch({"R10": ("R", 0, 0), "R2": ("R", 25.4, 0, "MR90"),
                                           "U1": ("OPAMP", {"A": (0, 20), "B": (0, 40)})}, {}))
        plan["segments"] = {"split": [{"net": "A", "parts": ["R2"]}]}
        schtidy.save_plan(plan, self.p("p.json"))
        self.assertEqual(plan, schtidy.load_plan(self.p("p.json")))
        with open(self.p("p.json"), encoding="utf-8") as fh:
            names = [line.split('"')[1] for line in fh if line.startswith("  ")]
        self.assertEqual(["R2", "R10", "U1:A", "U1:B"], names)

    def test_an_entry_without_rotation(self):
        out, _ = self.tidy(self.two(), {"R1": (0, 12.7)})
        self.assertEqual("12.7", out.root.find(".//instance").get("y"))

    def test_what_is_wrong_with_a_plan(self):
        src = self.two()
        both = {"R1": [0, 0, "R0"], "R2": [25.4, 0, "R0"]}
        for parts, said in (({"R1": [0, 0, "R0"]}, "lacks parts: R2"), (dict(both, R9=[0, 0]), "unknown parts: R9"),
                            (dict(both, R1=[0, 0, "R45"]), "entry for R1"), (dict(both, R1=["0", 0]), "entry for R1"),
                            (dict(both, R1={"x": 0}), "entry for R1"), (dict(both, R1=[float("nan"), 0]), "entry for R1"),
                            (dict(both, R1=[0, 0, "R0\n"]), "entry for R1")):
            with self.assertRaisesRegex(TidyError, said):
                schtidy.apply_plan(src, {"parts": parts})
        for plan, said in (([], "parts"), ({"parts": both, "sheet": "1"}, "sheet"), ({"parts": both, "sheet": True}, "sheet"),
                           ({"parts": both, "sheet": 2}, "no sheet 2"), ({"parts": both, "sheet": 0}, "no sheet 0"),
                           ({"parts": both, "segments": {"join": []}}, "segments"),
                           ({"parts": both, "segments": {"split": [{"net": "A", "parts": [["R1"]]}]}}, "segments"),
                           ({"parts": both, "segments": []}, None), ({"parts": both, "segments": ["split"]}, "segments")):
            if said is None:
                schtidy.apply_plan(src, self.write_json(plan))
                continue
            with self.assertRaisesRegex(TidyError, said):
                schtidy.apply_plan(src, self.write_json(plan))

    def test_the_second_sheet(self):
        two = ('<sheet><plain/><instances><instance part="R3" gate="G$1" x="0" y="0"/><instance part="R4" gate="G$1" '
               'x="25.4" y="0"/></instances><busses/><nets><net name="B" class="0"><segment>%s</segment></net></nets></sheet>'
               % pins("R3.2", "R4.1"))
        src = self.two(extra_sheets=two)
        s = Sch(src)
        for name in ("R3", "R4"):
            ET.SubElement(s.root.find(".//parts"), "part", {"name": name, "library": "demo", "deviceset": "R", "device": ""})
        s.save(src)
        plan = schtidy.make_plan(src, 1)
        self.assertEqual((2, ["R3", "R4"]), (plan["sheet"], sorted(plan["parts"])))
        plan["parts"]["R4"] = [25.4, 12.7, "R0"]
        schtidy.apply_plan(src, plan, self.p("out.sch"))
        self.assertDrawn(schtidy.report(self.p("out.sch"), src, 1))
        self.assertEqual([], Sch(self.p("out.sch")).sheets[0].findall(".//wire"))

    def test_split_and_merge(self):
        src = self.sch({"R%d" % k: ("R", 25.4 * k, 0, "R270") for k in (1, 2, 3)},
                       {"A": [pins("R1.1", "R2.1", "R3.1")], "B": [pins("R1.2"), pins("R2.2"), pins("R3.2")]})
        out, r = self.tidy(src, segments={"split": [{"net": "A", "parts": ["R3"]}],
                                          "merge": [{"net": "B", "parts": ["R1", "R2"]}]})
        self.assertDrawn(r)

        def groups(net):
            return sorted(sorted(p.get("part") for p in s.findall("pinref"))
                          for s in out.root.findall(".//net[@name='%s']/segment" % net))
        self.assertEqual([["R1", "R2"], ["R3"]], groups("A"))
        self.assertEqual([["R1", "R2"], ["R3"]], groups("B"))
        self.assertEqual(1, len(out.root.findall(".//net[@name='A']/segment/label")))

    def test_a_cross_reference_survives_split_and_merge(self):
        def stub(part):
            return pins(part + ".1") + '<label x="0" y="9" size="1.27" layer="95" xref="%s"/>' % ("yes" if part == "R1" else "no")
        src = self.sch({"R%d" % k: ("R", 25.4 * k, 0, "R270") for k in (1, 2)}, {"A": [stub("R1"), stub("R2")]})
        out, _ = self.tidy(src, segments={"merge": [{"net": "A", "parts": ["R1", "R2"]}]})
        self.assertEqual(["yes"], [e.get("xref") for e in out.root.findall(".//label")])
        both = pins("R1.1", "R2.1") + '<label x="25.4" y="9" size="1.27" layer="95" xref="yes"/>'
        src = self.sch({"R%d" % k: ("R", 25.4 * k, 0, "R270") for k in (1, 2)}, {"A": [both]})
        out, _ = self.tidy(src, segments={"split": [{"net": "A", "parts": ["R1", "R2"]}]})
        self.assertEqual(["yes", None], [e.get("xref") for e in out.root.findall(".//label")])

    def test_empty_sheet(self):
        src = self.sch({}, {})
        self.assertEqual(0, schtidy.report(src)["pins"])
        with self.assertRaisesRegex(TidyError, "no parts"):
            self.tidy(src)

    def test_another_encoding(self):
        src = self.two()
        with open(src, encoding="utf-8") as fh:
            text = fh.read().replace('encoding="utf-8"', 'encoding="iso-8859-1"').replace("<eagle ", "<!-- \xb5 --><eagle ", 1)
        with open(src, "w", encoding="iso-8859-1") as fh:
            fh.write(text.replace('part name="R1"', 'part name="R1" value="1\xb5"'))
        out, _ = self.tidy(src)
        self.assertEqual("1\xb5", out.parts["R1"].get("value"))
        self.assertEqual('<!DOCTYPE eagle SYSTEM "eagle.dtd">', out.doctype)

    def test_not_a_schematic(self):
        for text, said in (("not xml", "not an EAGLE XML"), ("<eagle><drawing><board/></drawing></eagle>", "no schematic")):
            with open(self.p("x.sch"), "w") as fh:
                fh.write(text)
            with self.assertRaisesRegex(TidyError, said):
                Sch(self.p("x.sch"))


class Check(Case):
    def touches(self, *a):
        return check.net_touches(Sch(self.sch(*a)))

    def test_a_missing_wire_is_seen_although_the_netlist_matches(self):
        src = self.sch({"R1": ("R", 0, 0), "R2": ("R", 25.4, 0)}, {"A": [pins("R1.2", "R2.1")]})
        r = schtidy.report(src, src)
        self.assertTrue(r["same_netlist"])
        self.assertEqual(1, len(r["open_pins"]))
        self.assertIn("not connected", schtidy.problems(r)[0])

    def test_a_pin_the_router_cannot_reach_is_a_problem(self):
        src = self.sch({"B2": ("BOX", 0, 0), "R1": ("R", 50.8, 0)}, {"A": [pins("B2.A", "R1.1")]})
        real, route.astar = route.astar, lambda *a: None
        try:
            _, r = self.tidy(src)
        finally:
            route.astar = real
        self.assertEqual(["A"], self.result.unreached)
        self.assertTrue(schtidy.problems(r))

    def test_pins_on_each_other_need_no_wire(self):
        src = self.sch({"R1": ("R", 0, 0), "R2": ("R", 10.16, 0)}, {"A": [pins("R1.2", "R2.1")]})
        self.assertDrawn(schtidy.report(src, src))

    def test_a_wire_over_a_pin_does_not_connect_it(self):
        src = self.sch({"R%d" % k: ("R", 20.32 * k, 0, "R90") for k in (1, 2, 3)},
                       {"A": [pins("R1.1", "R2.1", "R3.1") + wire((20.32, -5.08), (60.96, -5.08))]})
        self.assertEqual(["R2.1 (A)"], schtidy.report(src)["dangling_pins"])

    def test_wires_that_cross_under_a_junction(self):
        cross = wire((5.08, 0), (45.72, 0)) + wire((25.4, 20.32), (25.4, -20.32))
        parts = {"R1": ("R", 0, 0), "R2": ("R", 50.8, 0), "R3": ("R", 25.4, 25.4, "R90"), "R4": ("R", 25.4, -25.4, "R90")}
        refs = pins("R1.2", "R2.1", "R3.1", "R4.2")
        self.assertEqual(2, len(schtidy.report(self.sch(parts, {"A": [refs + cross]}))["open_pins"]))
        src = self.sch(parts, {"A": [refs + cross + '<junction x="25.4" y="0"/>']})
        self.assertDrawn(schtidy.report(src))
        self.tidy(src)
        self.assertEqual(1, self.result.kept)

    def test_nets_that_touch(self):
        r12 = {"R1": ("R", 0, 0), "R2": ("R", 25.4, 0)}
        near = {"R1": ("R", 0, 0), "R2": ("R", 10.16, 0)}
        a = pins("R1.2", "R2.1") + wire((5.08, 0), (20.32, 0))
        self.assertEqual([], self.touches(r12, {"A": [a]}))
        # a pin of no net on the wire
        self.assertEqual(1, len(self.touches(dict(r12, Q1=("Q", 12.7, -5.08)), {"A": [a]})))
        # two pins of different nets on one point; two of no net; two of one part
        self.assertEqual(1, len(self.touches(near, {"A": [pins("R1.2")], "B": [pins("R2.1")]})))
        self.assertEqual(1, len(self.touches(near, {})))
        self.assertEqual(1, len(self.touches({"U1": ("OPAMP", {"A": (0, 0), "B": (-10.16, 0, "R180")})}, {})))
        # a junction of B on a wire of A
        self.assertEqual(1, len(self.touches(r12, {"A": [a], "B": ['<junction x="12.7" y="0"/>']})))
        # two wires that cross do not touch
        self.assertEqual([], self.touches(r12, {"A": [a], "B": [wire((12.7, -5), (12.7, 5))]}))

    def test_a_touch_between_two_slots(self):
        self.assertTrue(self.touches(
            {"R1": ("R", -5.08, 0.00499), "R2": ("R", 15.08, 0.00499), "R3": ("R", 5, 10.085, "R90")},
            {"A": [pins("R1.2", "R2.1") + wire((0, 0.00499), (10, 0.00499))],
             "B": [pins("R3.1") + wire((5, 0.005), (5, 5.005))]}))

    def test_another_circuit(self):
        near = {"R1": ("R", 0, 0), "R2": ("R", 10.16, 0)}
        a = self.sch(near, {"A": [pins("R1.2", "R2.1")]}, name="a.sch")
        b = self.sch(near, {"B": [pins("R1.2", "R2.1")]}, name="b.sch")
        self.assertIn("netlist differs", schtidy.problems(schtidy.report(a, b))[0])

    def test_supply_symbols(self):
        src = self.sch({"G1": ("GND", 0, 0), "G2": ("GND", 20, 0, "R180"), "V1": ("VCC", 40, 0),
                        "V2": ("VCC", 60, 0, "R180")}, {})
        self.assertEqual(["G2", "V2"], schtidy.report(src)["supply_upside_down"])

    def test_parts_over_each_other(self):
        src = self.sch({"FRAME1": ("FRAME", -50, -50), "R1": ("R", 0, 0), "R2": ("R", 2.54, 0), "R3": ("R", 26, 0)}, {})
        r = schtidy.report(src)
        self.assertEqual((["R1+R2"], ["R3"]), (r["overlaps"], r["off_grid"]))


class CommandLine(Case):
    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def test_from_plan_to_picture(self):
        src = self.sch({"R1": ("R", 0, 0), "R2": ("R", 25.4, 0)}, {"A": [pins("R1.2", "R2.1")]}, values={"R1": "10k&amp;1"})
        self.assertEqual(0, self.run_cli("plan", src, "-o", self.p("p.json"))[0])
        code, out, _ = self.run_cli("apply", src, self.p("p.json"), "-o", self.p("o.sch"))
        self.assertEqual(0, code)
        self.assertIn("ok:", out)
        self.assertEqual(0, self.run_cli("check", self.p("o.sch"), "--ref", src)[0])
        code, out, _ = self.run_cli("check", src, "--json")
        self.assertEqual(1, code)
        self.assertEqual(1, len(json.loads(out)["problems"]))
        code, out, _ = self.run_cli("show", src, "--parts", "R1", "--nets")
        self.assertEqual(0, code)
        self.assertRegex(out, r"R1 +\(0, 0\) +R0 +\[-5.08, -0.889, 5.08, 0.889\] +10k&1 +1:- 2:A")
        self.assertNotIn("R2", out)
        two = self.sch({"U1": ("OPAMP", {"A": (0, 0), "B": (0, 30)})}, {}, name="two.sch")
        self.assertEqual([2, 3], [len(self.run_cli("show", two, "--parts", p)[1].splitlines()) for p in ("U1:B", "U1")])
        self.assertEqual(0, self.run_cli("draw", self.p("o.sch"), "-o", self.p("o.svg"))[0])
        ET.parse(self.p("o.svg"))

    def test_mistakes_are_said_and_not_thrown(self):
        src = self.sch({"R1": ("R", 0, 0)}, {})
        with open(src, "rb") as fh:
            before = fh.read()
        self.run_cli("plan", src, "-o", self.p("p.json"))
        for argv, said in ((("apply", src, self.p("p.json"), "-o", src), "must not be the input"),
                           (("plan", src, "-o", src), "must not be the input"),
                           (("plan", self.p("none.sch"), "-o", self.p("x.json")), "none.sch"),
                           (("draw", src, "-o", self.p("x.pdf")), ".svg or a .png"),
                           (("draw", src, "-o", self.p("x.png"), "--scale", "-1"), "scale"),
                           (("draw", src, "-o", self.p("x.png"), "--scale", "nan"), "scale"),
                           (("show", src, "--sheet", "3"), "no sheet 3")):
            code, _, err = self.run_cli(*argv)
            self.assertEqual(2, code)
            self.assertIn(said, err)
        with open(src, "rb") as fh:
            self.assertEqual(before, fh.read())


class Draw(Case):
    def everything(self):
        label = '<label x="8" y="1" size="1.778" layer="95" rot="%s"/>'
        parts = {"%s%d" % (ds, k): (ds, 30 * k, 30 * n, rot)
                 for n, ds in enumerate(("R", "Q", "C", "TIMER", "GND", "PLUG")) for k, rot in enumerate(ROTATIONS)}
        net = pins("R0.2") + wire((5.08, 0), (12.7, 0)) + "".join(label % r for r in ROTATIONS) + '<junction x="8" y="0"/>'
        return self.sch(dict(parts, FRAME1=("FRAME", -20, -20), T1=("NOTE", 0, 200)), {"A": [net]},
                        plain='<text x="0" y="-10" size="2" layer="97" align="center">two\nlines</text>'
                              '<wire x1="0" y1="-12" x2="9" y2="-12" width="0.1" layer="97"/>')

    def test_text_is_never_upside_down(self):
        schtidy.draw(self.everything(), self.p("o.svg"))
        turns = [float(t.get("transform")[7:].split()[0])
                 for t in ET.parse(self.p("o.svg")).iter("{http://www.w3.org/2000/svg}text") if t.get("transform")]
        self.assertEqual({-90.0}, set(turns))       # SVG counts clockwise: read from the bottom up

    def texts(self, *lines):
        """[(text, x, y, transform)] of a picture with these texts on the sheet"""
        schtidy.draw(self.sch({"R1": ("R", 0, 0)}, {}, plain="".join(lines), name="t.sch"), self.p("t.svg"))
        return [(t.text, float(t.get("x")), -float(t.get("y")), t.get("transform"))
                for t in ET.parse(self.p("t.svg")).iter("{http://www.w3.org/2000/svg}text") if t.text not in ("R1", "R")]

    def test_where_the_lines_of_a_text_go(self):
        text = '<text x="0" y="50" size="2" layer="97" align="%s"%s>a\nb</text>'
        for align, want in (("bottom-left", (53, 50)), ("top-left", (48, 45)), ("center", (50.5, 47.5))):
            self.assertEqual(want, tuple(t[2] for t in self.texts(text % (align, ""))), align)
        self.assertEqual({"rotate(-180 0 -50)"}, {t[3] for t in self.texts(text.replace("a\n", "") % ("bottom-left", ' rot="SR180"'))})
        self.assertEqual({None}, {t[3] for t in self.texts(text % ("bottom-left", ' rot="R180"'))})

    def test_a_frame_fits_into_the_picture(self):
        frame = '<frame x1="-100" y1="-50" x2="200" y2="150" columns="8" rows="5" layer="94"/>'
        schtidy.draw(self.sch({"R1": ("R", 0, 0)}, {}, plain=frame), self.p("o.svg"), margin=0)
        self.assertEqual("-100 -150 300 200", ET.parse(self.p("o.svg")).getroot().get("viewBox"))
        note = '<text x="100" y="80" size="2" layer="97">far away</text>'
        schtidy.draw(self.sch({"R1": ("R", 0, 0)}, {}, plain=note), self.p("o.svg"), margin=5)
        x, y, w, h = map(float, ET.parse(self.p("o.svg")).getroot().get("viewBox").split())
        self.assertTrue(x + w == 105 and y == -85)

    def test_png(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow is not installed")
        schtidy.draw(self.everything(), self.p("o.png"), px_per_mm=2)
        with Image.open(self.p("o.png")) as img:
            self.assertGreater(len(img.getcolors(1 << 20)), 5)


class Example(Case):
    def test_the_example_is_up_to_date(self):
        folder = os.path.join(HERE, "..", "examples")
        src = os.path.join(folder, "untidy.sch")
        result = schtidy.apply_plan(src, os.path.join(folder, "plan.json"), self.p("o.sch"))
        self.assertEqual([], result.unreached)
        r = schtidy.report(self.p("o.sch"), src)
        self.assertDrawn(r)
        self.assertEqual(0, r["crossings"])
        svg = schtidy.draw(self.p("o.sch"), self.p("o.svg"), margin=5)
        for a, b in ((self.p("o.sch"), "tidy.sch"), (svg, "tidy.svg")):
            with open(a, encoding="utf-8") as x, open(os.path.join(folder, b), encoding="utf-8") as y:
                self.assertEqual(x.read(), y.read(), "run examples/build.py")


if __name__ == "__main__":
    unittest.main()

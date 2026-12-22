"""Command line. Exit code 0: all well, 1: the drawing does not show the
connections, 2: the command could not be carried out."""
import argparse
import json
import os
import sys

from . import __version__
from .check import problems, report
from .draw import draw
from .eagle import Sch, TidyError
from .plan import load_plan, make_plan, save_plan
from .redraw import apply_plan
from .show import show


def _print_report(r):
    bad = problems(r)
    print("%d nets, %d pins; %d corners, %d crossings, %.0f mm of wire"
          % (r["nets"], r["pins"], r["corners"], r["crossings"], r["wire_mm"]))
    for key, what in (("overlaps", "parts drawn over each other"), ("off_grid", "off the 2.54 mm grid"),
                      ("supply_upside_down", "supply symbols upside down")):
        if r[key]:
            print("%s: %s%s" % (what, ", ".join(r[key][:12]), " ..." if len(r[key]) > 12 else ""))
    if "same_netlist" not in r:
        print("netlist not compared (no --ref)")
    for line in bad:
        print("PROBLEM  " + line)
    if not bad:
        print("ok: the drawing shows the netlist")
    return 1 if bad else 0


def _plan(a):
    save_plan(make_plan(a.sch, a.sheet - 1), a.output)
    print("wrote %s" % a.output)
    return 0


def _apply(a):
    plan = load_plan(a.plan)
    result = apply_plan(a.sch, plan, a.output)
    print("wrote %s: wires of %d segments kept, %d moved along, %d redrawn"
          % (a.output, result.kept, result.moved_along, result.redrawn))
    if result.dropped_labels:
        print("%d labels found no place on their shorter wires" % result.dropped_labels)
    return _print_report(report(a.output, a.sch, plan.get("sheet", 1) - 1))


def _check(a):
    r = report(a.sch, a.ref, a.sheet - 1)
    if a.json:
        print(json.dumps(dict(r, problems=problems(r)), indent=1, ensure_ascii=False))
        return 1 if problems(r) else 0
    return _print_report(r)


def _show(a):
    sch = Sch(a.sch)
    for note in sch.notes:
        print("note: " + note, file=sys.stderr)
    print("\n".join(show(sch, a.sheet - 1, set(a.parts.split(",")) if a.parts else None, a.nets)))
    return 0


def _draw(a):
    print("wrote %s" % draw(a.sch, a.output, a.sheet - 1, a.scale))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="schtidy", description="Move the parts of an EAGLE or Fusion schematic, "
                                 "redraw the wires, and check that it is still the same circuit.")
    ap.add_argument("--version", action="version", version="schtidy " + __version__)
    sub = ap.add_subparsers(dest="command", required=True, metavar="command")

    def command(name, run, text, output=None):
        p = sub.add_parser(name, help=text, description=text)
        p.set_defaults(run=run)
        p.add_argument("sch", help="schematic (.sch)")
        if name != "apply":
            p.add_argument("--sheet", type=int, default=1, help="sheet number, default 1")
        if output:
            p.add_argument("-o", "--output", required=True, help=output)
        return p
    command("plan", _plan, "write where the parts are now, as a plan to edit", "plan to write (.json)")
    p = command("show", _show, "list the parts, their outlines and nets")
    p.add_argument("--parts", help="only these, comma-separated")
    p.add_argument("--nets", action="store_true", help="also list the nets")
    p = command("apply", _apply, "move the parts as planned, redraw the wires, check the result",
                "schematic to write (.sch)")
    p.add_argument("plan", help="plan (.json)")
    p = command("check", _check, "check a schematic")
    p.add_argument("--ref", help="schematic whose netlist it has to match")
    p.add_argument("--json", action="store_true")
    p = command("draw", _draw, "draw a sheet", "picture to write (.svg or .png)")
    p.add_argument("--scale", type=float, default=6.0, help="pixels per mm in a .png, default 6")
    a = ap.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):         # a console may not know every sign in a part's value
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="replace")
    try:
        out = getattr(a, "output", None)
        for given in (a.sch, getattr(a, "plan", None)):
            if out and given and os.path.exists(out) and os.path.exists(given) and os.path.samefile(given, out):
                raise TidyError("the output must not be the input file %s" % given)
        return a.run(a)
    except (TidyError, OSError) as e:
        print("schtidy: %s" % e, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())

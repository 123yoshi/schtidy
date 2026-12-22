"""The plan: where every part of one sheet goes.

    {
     "sheet": 1,
     "parts": {
      "R1": [30.48, -12.7, "R90"],
      "U1:A": [55.88, 20.32, "R0"]
     }
    }

x and y in millimetres, then the rotation as EAGLE writes it (R0, R90, R180,
R270, or MR0 ... for a mirrored part). A part drawn as several boxes has one
entry per box, "part:gate". Positions are rounded to 1.27 mm.

Two optional rules regroup the pins of a net without changing the net:

     "segments": {
      "split": [{"net": "VIN", "parts": ["R5"]}],
      "merge": [{"net": "GND", "parts": ["C1", "C2", "SUPPLY3"]}]
     }

split gives those pins a short wire with the net's name instead of a drawn
connection; merge draws one connection between those pins.
"""
import json
import math
import re

from .eagle import Sch, TidyError, natural_key

ROTATION = re.compile(r"M?R(0|90|180|270)")


def plan_key(sheet, inst):
    """Name of an instance in the plan: the part, or part:gate when the part
    is drawn as more than one box on this sheet."""
    part = inst.get("part")
    n = sum(1 for i in sheet.findall("instances/instance") if i.get("part") == part)
    return part if n == 1 else "%s:%s" % (part, inst.get("gate"))


def make_plan(sch, sheet=0):
    """The plan that leaves everything where it is."""
    sch = sch if isinstance(sch, Sch) else Sch(sch)
    sh = sch.sheet(sheet)
    return {"sheet": sheet + 1,
            "parts": {plan_key(sh, i): [float(i.get("x")), float(i.get("y")), i.get("rot") or "R0"]
                      for i in sh.findall("instances/instance")}}


def load_plan(path):
    with open(path, encoding="utf-8") as fh:
        try:
            plan = json.load(fh)
        except ValueError as e:
            raise TidyError("%s is not valid JSON: %s" % (path, e))
    check_plan(plan)
    return plan


def check_plan(plan):
    if not isinstance(plan, dict) or not isinstance(plan.get("parts"), dict):
        raise TidyError('the plan needs a "parts" object')
    if type(plan.get("sheet", 1)) is not int:
        raise TidyError('"sheet" in the plan has to be a number, 1 for the first sheet')
    for name, p in plan["parts"].items():
        if not (isinstance(p, (list, tuple)) and len(p) in (2, 3) and
                all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in p[:2]) and
                ROTATION.fullmatch(str(p[2]) if len(p) == 3 else "R0")):
            raise TidyError('the plan entry for %s has to look like [30.48, -12.7, "R90"], not %s'
                            % (name, json.dumps(p)))
    rules = plan.get("segments") or {}
    if not isinstance(rules, dict):
        raise TidyError('"segments" in the plan has to be an object')
    for kind, entries in rules.items():
        if kind not in ("split", "merge") or not isinstance(entries, list) or not all(
                isinstance(r, dict) and isinstance(r.get("net"), str) and isinstance(r.get("parts"), list) and
                all(isinstance(p, str) for p in r["parts"]) for r in entries):
            raise TidyError('"segments" takes "split" and "merge", each a list of {"net": ..., "parts": [...]}')


def save_plan(plan, path):
    """One line per part, so that a changed position is a one-line diff."""
    lines = ["{", ' "sheet": %d,' % plan.get("sheet", 1)]
    if plan.get("segments"):
        lines.append(' "segments": %s,' % json.dumps(plan["segments"], ensure_ascii=False))
    lines.append(' "parts": {')
    entries = sorted(plan["parts"].items(), key=lambda kv: natural_key(kv[0]))
    lines += ["  %s: %s%s" % (json.dumps(name, ensure_ascii=False), json.dumps(list(p)), "," if k < len(entries) else "")
              for k, (name, p) in enumerate(entries, 1)]
    lines += [" }", "}"]
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(lines) + "\n")

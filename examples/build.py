"""Makes the files in this folder: a blinking light, untidy and tidied.

    python examples/build.py
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "..", "src"), os.path.join(HERE, "..", "tests")]

from sheet import pins, write       # noqa: E402

import schtidy      # noqa: E402

VALUES = {"R1": "10k", "R2": "68k", "R3": "1k", "C1": "10u", "C2": "100n", "C3": "10u", "C4": "10n",
          "D1": "red", "U1": "timer", "J1": "5 V", "V1": "VCC", "G1": "GND"}
NETS = {"VCC": ["J1.+", "C1.1", "C2.1", "R1.1", "U1.VCC", "U1.RST", "V1.VCC"],
        "GND": ["J1.-", "C1.2", "C2.2", "C3.2", "C4.2", "D1.K", "U1.GND", "G1.GND"],
        "DIS": ["R1.2", "R2.1", "U1.DIS"], "RAMP": ["R2.2", "C3.1", "U1.THR", "U1.TRG"],
        "CTL": ["U1.CTL", "C4.1"], "OUT": ["U1.OUT", "R3.1"], "LED": ["R3.2", "D1.A"]}
UNTIDY = {"J1": ("PLUG", -83.82, -20.32), "C1": ("C", -17.78, 43.18), "C2": ("C", 45.72, 27.94), "R1": ("R", -53.34, 22.86),
          "R2": ("R", -48.26, -10.16, "R90"), "C3": ("C", -27.94, -27.94), "U1": ("TIMER", 0, 0), "C4": ("C", 58.42, -5.08),
          "R3": ("R", 40.64, -25.4), "D1": ("LED", 20.32, -38.1), "V1": ("VCC", -66.04, 45.72), "G1": ("GND", -10.16, -45.72)}
# V1, R1 and two pins of U1 meet at y = 17.78, all pins on GND but the plug's at
# y = -17.78, so both become straight lines
TIDY = {"J1": [-83.82, 0, "R0"], "V1": [-66.04, 20.32, "R0"], "G1": [-66.04, -20.32, "R0"],
        "C1": [-66.04, -12.7, "R0"], "C2": [-50.8, -12.7, "R0"],
        "R1": [-30.48, 12.7, "R270"], "R2": [-30.48, 2.54, "R270"], "C3": [-30.48, -12.7, "R0"],
        "U1": [0, 0, "R0"], "C4": [25.4, -12.7, "R0"], "R3": [38.1, 2.54, "R270"], "D1": [38.1, -12.7, "R0"]}


def main():
    def path(name):
        return os.path.join(HERE, name)
    # drawn once with nothing but pins in the nets; the router adds the wires
    bare = write(UNTIDY, {n: [pins(*p)] for n, p in NETS.items()}, path=path("untidy.sch"), values=VALUES,
                 title="A light that blinks. Example for schtidy; every symbol was drawn for it.")
    schtidy.apply_plan(bare, schtidy.make_plan(bare), bare)
    schtidy.save_plan({"sheet": 1, "parts": TIDY}, path("plan.json"))
    schtidy.apply_plan(bare, path("plan.json"), path("tidy.sch"))
    for name in ("untidy", "tidy"):
        schtidy.draw(path(name + ".sch"), path(name + ".svg"), margin=5)
        r = schtidy.report(path(name + ".sch"), bare)
        print(name, r["corners"], "corners,", r["crossings"], "crossings,", schtidy.problems(r) or "ok")


if __name__ == "__main__":
    main()

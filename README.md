# schtidy

Rearrange an EAGLE or Autodesk Fusion schematic without changing the circuit.

You say where the parts go. schtidy moves them, takes the wires along, and
checks that the new drawing still shows the same connections. It reads and
writes `.sch` files (EAGLE XML) and needs neither EAGLE nor Fusion to run.

| before | after |
|---|---|
| ![untidy](https://raw.githubusercontent.com/123yoshi/schtidy/main/examples/untidy.svg) | ![tidy](https://raw.githubusercontent.com/123yoshi/schtidy/main/examples/tidy.svg) |

The [plan](https://github.com/123yoshi/schtidy/blob/main/examples/plan.json) for this example has twelve lines, one per part.

## Install

Python 3.11 or newer, no other packages. PNG pictures need Pillow; SVG pictures
do not.

```
pip install schtidy             # or: pip install "schtidy[png]"
```

## Use

```
schtidy plan  board.sch -o plan.json            # where the parts are now
schtidy show  board.sch                         # parts, outlines, values, nets
# edit plan.json
schtidy apply board.sch plan.json -o tidy.sch   # move, redraw, check
schtidy draw  tidy.sch -o tidy.svg              # look at it
```

A plan has one line per part: x and y in millimetres, then the rotation as
EAGLE writes it.

```json
{
 "sheet": 1,
 "parts": {
  "C1": [-66.04, -12.7, "R0"],
  "R1": [-30.48, 12.7, "R270"],
  "U2:A": [55.88, 20.32, "MR0"]
 }
}
```

`U2:A` is box A of a part that is drawn as several boxes. Positions are rounded
to 1.27 mm, half the usual 0.1 inch grid. A plan covers one sheet; use
`--sheet 2` for the second.

Put pins that belong to one net on one line and the wire between them comes out
straight. In the example, the ground pins of C1 to C4, D1 and U1 are all at
y = -17.78.

`show` prints numbers and names instead of a picture, so the plan can also be
written by a program or a language model:

```
part  (x, y)            rot   [outline]                         value  pin:net
C1    (-66.04, -12.7)   R0    [-68.072, -17.78, -64.008, -7.62]  10u    1:VCC 2:GND
```

Exit codes: 0 all well, 1 the drawing does not show the connections, 2 the
command could not be carried out. `schtidy check tidy.sch --ref board.sch --json`
gives the details.
From Python, `import schtidy` has the same steps as functions.

### Changing how a net is drawn

Two optional rules in the plan change which pins are joined by a drawn line.
The net itself stays the same.

```json
"segments": {
 "split": [{"net": "VIN", "parts": ["R5"]}],
 "merge": [{"net": "GND", "parts": ["C1", "C2", "SUPPLY3"]}]
}
```

`split` gives those pins a short wire with the name of the net. `merge` draws
one connection between those pins.

## What happens to the wires

- Where no part moved, the wires stay exactly as they are.
- Where all parts of a connection moved by the same amount, the wires and labels
  move with them.
- Otherwise the lines follow their pins, so a supply line above its parts stays
  one. What cannot follow is routed again: around parts, with few bends and few
  crossings.
- If the parts of a net were rearranged altogether, the old lines are used only
  where they are better than new ones.

## What is checked

The list of pins per net is copied over unchanged, so comparing netlists alone
would not notice a missing wire. `apply` and `check` also read the drawn lines
and report

- pins that no line connects to the rest of their net,
- wires that pass over a pin without ending there, which EAGLE does not connect,
- places where two nets touch,
- a netlist that differs from the original.

They also count corners and crossings, and list parts drawn over each other,
parts off the 0.1 inch grid, and supply symbols that are upside down.

## How well it works

Tried on 101 schematics, 88 private ones and 13 published by Adafruit and
SparkFun, with parts moved at random:

| moved | sheets drawn right | corners before → after | crossings before → after |
|---|---|---|---|
| nothing | 97 of 101 | 3800 → 3885 | 1803 → 1810 |
| everything, by the same 5 mm | 101 of 101 | 3800 → 3917 | 1803 → 1808 |
| a quarter of the parts, up to 10 mm in x and y | 98 of 101 | 3800 → 4985 | 1803 → 1701 |
| every part, up to 10 mm in x and y | 94 of 101 | 3800 → 7187 | 1803 → 1641 |

"Right" means that none of the problems above was found. The four sheets in the
first row have a stray wire of one net lying on another net in the original. In
the last two rows one of these is left, and the rest have a pin that no wire got
to after the random move. `apply` reported all of them. The largest sheets take
about half a minute, most a few seconds.
[tests/corpus.py](https://github.com/123yoshi/schtidy/blob/main/tests/corpus.py)
runs the same trial on your files.

## Limits

- You decide the placement. schtidy does not choose it.
- It works on files. It does not write into a design that is open in Fusion, and
  it does not touch the board.
- Fusion opens the example, before and after, with every part, wire and junction
  in its place, and its electrical rule check finds nothing (December 2026). The
  other results were only checked against the published EAGLE 7.1 file format
  definition, and none was opened in EAGLE itself. Keep the original.
- Pins off the 1.27 mm grid get a short diagonal wire.
- Buses are not moved, so a wire that led to one may no longer reach it. A part
  wired to a port of a design block cannot be moved.

## Develop

```
python -m unittest discover -s tests
python examples/build.py                 # after a change to the drawing
```

MIT license. EAGLE and Fusion are trademarks of Autodesk; this project has no
connection to Autodesk.

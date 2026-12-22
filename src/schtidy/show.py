"""A sheet as text: what each part is, where it sits, how much room it takes,
and what its pins connect to. That is what somebody, or a language model,
needs to know to write a plan; a picture does not give the numbers."""
from .eagle import Sch, instance_bbox, natural_key
from .geometry import fmt
from .plan import plan_key


def show(sch, sheet=0, only=None, nets=False):
    """Lines of text. `only`: the parts to list, with or without the gate.
    `nets`: also list what hangs on each net with three or more pins."""
    sch = sch if isinstance(sch, Sch) else Sch(sch)
    sh = sch.sheet(sheet)
    net_of = {}
    for net in sh.findall("nets/net"):
        for r in net.findall("segment/pinref"):
            net_of[r.get("part"), r.get("gate"), r.get("pin")] = net.get("name")
    rows = []
    for inst in sh.findall("instances/instance"):
        part, gate = inst.get("part"), inst.get("gate")
        if only and part not in only and plan_key(sh, inst) not in only:
            continue
        p = sch.parts[part]
        what = p.get("value") or (p.get("deviceset") or "") + (p.get("device") or "")
        pins = " ".join("%s:%s" % (pin, net_of.get((part, gate, pin), "-")) for pin in sch.symbol_for(part, gate).pins)
        rows.append((plan_key(sh, inst), "(%s, %s)" % (fmt(float(inst.get("x"))), fmt(float(inst.get("y")))),
                     inst.get("rot") or "R0", "[%s, %s, %s, %s]" % tuple(fmt(v) for v in instance_bbox(sch, inst)),
                     what.replace("\n", " ")[:20], pins))
    rows.sort(key=lambda r: natural_key(r[0]))
    rows.insert(0, ("part", "(x, y)", "rot", "[outline]", "value", "pin:net"))
    width = [max(len(r[k]) for r in rows) for k in range(5)]
    out = [("  ".join(c.ljust(w) for c, w in zip(r, width)) + "  " + r[5]).rstrip() for r in rows]
    if nets:
        out += ["", "nets with three or more pins"]
        found = {}
        for (part, _, _), net in net_of.items():
            found.setdefault(net, []).append(part)
        out += ["%s (%d): %s" % (net, len(parts), " ".join(sorted(set(parts), key=natural_key)))
                for net, parts in sorted(found.items(), key=lambda kv: (-len(kv[1]), kv[0])) if len(parts) > 2]
    return out

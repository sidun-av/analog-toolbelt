"""Compare two nets in the drawn layout, before any extraction: area, edge, vias, neighbours."""
import math

from atb import geom, table


def _profile(layout, nets):
    out = {}
    for net in nets:
        for s in net.shapes:
            a = out.setdefault(s.layer, [0, 0.0, 0.0])
            a[0] += 1
            a[1] += s.area()
            a[2] += sum(math.hypot(p[0] - q[0], p[1] - q[1]) for p, q in zip(s.ring, s.ring[1:] + s.ring[:1]))
    return out


def _neighbours(layout, nets, reach):
    """Length of edge running next to other nets on the same layer, within reach. Bounding boxes only."""
    mine = set(n.index for n in nets)
    out = {}
    for net in nets:
        for s in net.shapes:
            layer = layout.stack.layers[s.layer]
            if layer.kind not in ("metal", "poly"):
                continue
            for p in s.pieces:
                for q, other in layout.grids[s.layer].near(p, reach):
                    if other.net in mine or other.net < 0:
                        continue
                    gx, gy = max(p[0], q[0]) - min(p[2], q[2]), max(p[1], q[1]) - min(p[3], q[3])
                    run = -gy if 0 < gx <= reach and gy < 0 else -gx if 0 < gy <= reach and gx < 0 else 0
                    if run > geom.EPS:
                        near = layout.nets[other.net]
                        key = (layer.name, near.name if near.labels else "nets without a label")
                        out[key] = out.get(key, 0.0) + run
    return out


def report(layout, a, b, swap=(), reach=1.0, limit=1.0):
    na, nb = layout.find_net(a), layout.find_net(b)
    for w in layout.warnings:
        print("Note: " + w)
    if set(n.index for n in na) & set(n.index for n in nb):
        print("%s and %s are one net in this layout: a short.  <--" % (a, b))
        return 1
    twin = {a: b, b: a}
    for x, y in swap:
        twin[x], twin[y] = y, x
    pa, pb = _profile(layout, na), _profile(layout, nb)
    rows, bad = [], 0
    for i in sorted(set(pa) | set(pb), key=lambda i: layout.stack.layers[i].z):
        x, y = pa.get(i, [0, 0.0, 0.0]), pb.get(i, [0, 0.0, 0.0])
        via = layout.stack.layers[i].kind == "via"
        pct = lambda u, v: 200.0 * (u - v) / (u + v) if u + v else 0.0
        worst = max(abs(pct(x[k], y[k])) for k in ((0, 1) if via else (1, 2)))
        flag = worst > limit
        bad += flag
        rows.append((layout.stack.layers[i].name, x[0], y[0], "%.3f" % x[1], "%.3f" % y[1],
                     "%.2f" % x[2], "%.2f" % y[2], "%.1f %%" % worst, "<--" if flag else ""))
    print("%s against %s, as drawn (um)" % (a, b))
    print("")
    table.show(rows, ["layer", "shapes", "", "area", "", "edge", "", "differs", ""], range(1, 8))
    ra, rb = _neighbours(layout, na, reach), _neighbours(layout, nb, reach)
    rows = []
    for layer, other in set(ra) | set((l, twin.get(o, o)) for l, o in rb):
        if other in (a, b):
            continue
        x, y = ra.get((layer, other), 0.0), rb.get((layer, twin.get(other, other)), 0.0)
        flag = abs(x - y) > 0.05 * max(x, y)
        bad += flag
        name = other if twin.get(other, other) == other else "%s / %s" % (other, twin[other])
        rows.append((abs(x - y), (layer, name, "%.2f" % x, "%.2f" % y, "<--" if flag else "")))
    if rows:
        print("")
        print("Edge running within %g um of" % reach)
        print("")
        table.show([r[1] for r in sorted(rows, key=lambda r: -r[0])[:20]], ["layer", "net", a, b, ""], (2, 3))
    return bad

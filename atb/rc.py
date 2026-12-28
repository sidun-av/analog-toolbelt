"""Questions about extracted parasitics, answered in the terminal."""
from atb import solve, table
from atb.units import eng


def summary(para, top=20):
    rows = [(n.name, eng(n.ctotal, "F"), eng(n.cground, "F"), eng(n.cc, "F"),
             "%s %s" % (max(n.coupling, key=n.coupling.get), eng(max(n.coupling.values()), "F"))
             if n.coupling else "-", len(n.res), len(n.pins))
            for n in sorted(para.nets.values(), key=lambda n: -n.ctotal)[:top]]
    table.show(rows, ["net", "C total", "to ground", "to nets", "biggest neighbour", "R count", "pins"], (1, 2, 3, 5, 6))


def pin_resistances(net, driver):
    network = solve.Network(net.res, driver)
    seen, out = set(), []
    for node, label, _ in net.pins:
        if node != driver and (node, label) not in seen:
            seen.add((node, label))
            out.append((label, node, network.resistance(node)))
    return sorted(out, key=lambda t: -t[2])


def longest(net):
    """(highest resistance from the port, or the first pin, to any pin; pins with no resistive path)."""
    if not net.pins:
        return 0.0, []
    start = next((p[0] for p in net.pins if p[2] == "port"), net.pins[0][0])
    if not net.res:
        return 0.0, []
    found = pin_resistances(net, start)
    return (max([r for _, _, r in found if r != float("inf")] or [0.0]),
            sorted(label for label, _, r in found if r == float("inf")))


def warn(para):
    for w in para.warnings:
        print("Note: " + w)


def net_report(para, name, driver=None, top=15):
    net = para.net(name)
    print("%s: %s total, %s to ground, %d resistors" %
          (net.name, eng(net.ctotal, "F"), eng(net.cground, "F"), len(net.res)))
    if net.coupling:
        print("")
        table.show([(k, eng(v, "F"), "%.1f %%" % (100 * v / net.ctotal))
                    for k, v in sorted(net.coupling.items(), key=lambda t: -t[1])[:top]],
                   ["coupled to", "C", "of total"], (1, 2))
    if net.res and len(set(p[0] for p in net.pins)) > 1:
        node = para.pin(net, driver) if driver else \
            next((p[0] for p in net.pins if p[2] == "port"), net.pins[0][0])
        label = next((p[1] for p in net.pins if p[0] == node), node)
        delay = solve.elmore(net, para.caps, node)
        print("")
        table.show([(pin, eng(r, "Ohm"), eng(delay[n], "s") if n in delay else "-")
                    for pin, n, r in pin_resistances(net, node)[:top]],
                   ["from %s to" % label, "R", "RC delay"], (1, 2))


def path_report(para, name, a, b, top=12):
    net = para.net(name)
    na, nb = para.pin(net, a), para.pin(net, b)
    network = solve.Network(net.res, nb)
    total = network.resistance(na)
    print("%s, %s to %s: %s" % (net.name, a, b, eng(total, "Ohm")))
    if total in (0.0, float("inf")):
        if total:
            print("There is no resistive path between these pins.")
        return total
    parts = network.contributions(na)
    layers = {}
    for ohm, _, r in parts:
        layers[r.layer or "?"] = layers.get(r.layer or "?", 0.0) + ohm
    print("")
    table.show([(k, eng(v, "Ohm"), "%.1f %%" % (100 * v / total)) for k, v in
                sorted(layers.items(), key=lambda t: -t[1])], ["layer", "adds", "share"], (1, 2))
    print("")

    def place(n):
        return "%.3f, %.3f" % para.xy[n] if n in para.xy else "-"
    table.show([(r.name, r.layer or "?", eng(r.value, "Ohm"), eng(ohm, "Ohm"), "%.1f %%" % (100 * ohm / total),
                 "%.0f %%" % (100 * abs(i)), place(r.a), r.line) for ohm, i, r in parts[:top]],
               ["resistor", "layer", "value", "adds", "share", "current", "at", "line"], (2, 3, 4, 5, 7))
    return total


def match_report(para, a, b, swap=(), limit=1.0):
    """Two nets that should be twins. swap: other pairs that trade places in the mirror image."""
    na, nb = para.net(a), para.net(b)
    twin = {na.name: nb.name, nb.name: na.name}
    for x, y in swap:
        x, y = para.net(x).name, para.net(y).name
        twin[x], twin[y] = y, x
    bad = 0
    rows = []

    def add(what, va, vb, unit, base):
        diff = va - vb
        pct = 100.0 * diff / base if base else 0.0
        rows.append((abs(diff) if unit == "F" else 0, what, eng(va, unit), eng(vb, unit), eng(diff, unit), pct))
    base = 0.5 * (na.ctotal + nb.ctotal)
    add("C total", na.ctotal, nb.ctotal, "F", base)
    add("C to ground", na.cground, nb.cground, "F", base)
    others = set(na.coupling) | set(twin.get(k, k) for k in nb.coupling)
    detail = []
    for k in others:
        if k == nb.name or k == na.name:
            continue
        va, vb = na.coupling.get(k, 0.0), nb.coupling.get(twin.get(k, k), 0.0)
        label = "C to %s" % k if twin.get(k, k) == k else "C to %s / %s" % (k, twin[k])
        detail.append((va, vb, label))
    for va, vb, label in sorted(detail, key=lambda t: -abs(t[0] - t[1]))[:15]:
        add(label, va, vb, "F", base)
    if na is nb:
        raise ValueError("%s and %s are the same net" % (a, b))
    warn(para)
    (ra, cut_a), (rb, cut_b) = longest(na), longest(nb)
    add("R to the farthest pin", ra, rb, "Ohm", 0.5 * (ra + rb))
    print("%s against %s; C differences in %% of the average C total" % (na.name, nb.name))
    if na.coupling.get(nb.name):
        print("Coupled to each other: %s" % eng(na.coupling[nb.name], "F"))
    print("")
    out = []
    for _, what, va, vb, diff, pct in rows:
        flag = abs(pct) > limit
        bad += flag
        out.append((what, va, vb, diff, "%+.2f %%" % pct, "<--" if flag else ""))
    table.show(out, ["", na.name, nb.name, "difference", "", ""], (1, 2, 3, 4))
    for n, cut in ((na, cut_a), (nb, cut_b)):
        if cut:
            print("\n%s: no resistive path to %s" % (n.name, ", ".join(cut[:8])))
    if len(cut_a) != len(cut_b) or bool(na.res) != bool(nb.res):
        print("The two nets are not connected alike.  <--")
        bad += 1
    return bad


def diff_report(old, new, top=20, limit=2.0):
    """What a layout change did to the parasitics."""
    warn(old)
    warn(new)
    names = set(old.nets) & set(new.nets)
    gone, added = sorted(set(old.nets) - names), sorted(set(new.nets) - names)
    rows = []
    for n in names:
        a, b = old.nets[n], new.nets[n]
        d = b.ctotal - a.ctotal
        moves = [(k, b.coupling.get(k, 0.0) - a.coupling.get(k, 0.0)) for k in set(a.coupling) | set(b.coupling)]
        moves.append(("ground", b.cground - a.cground))
        k, dk = max(moves, key=lambda t: abs(t[1]))
        (ra, cut_a), (rb, cut_b) = longest(a), longest(b)
        pct = 100 * d / a.ctotal if a.ctotal else (100.0 if d else 0.0)
        rpct = 100 * (rb - ra) / ra if ra else (100.0 if rb else 0.0)
        if len(cut_a) != len(cut_b) or abs(pct) >= limit or abs(rpct) >= limit or (a.ctotal and 100 * abs(dk) / a.ctotal >= limit):
            rows.append((abs(d) + abs(dk), n, eng(a.ctotal, "F"), eng(b.ctotal, "F"), "%+.1f %%" % pct,
                         "%s %s%s" % (k, "+" if dk > 0 else "", eng(dk, "F")), "%+.1f %%" % rpct +
                         (", %d pins cut off" % len(cut_b) if len(cut_b) > len(cut_a) else "")))
    rows.sort(key=lambda r: -r[0])
    print("%d nets in both, %d changed by more than %g %%" % (len(names), len(rows), limit))
    for title, items in (("Only in the old one", gone), ("Only in the new one", added)):
        if items:
            print("%s: %s%s" % (title, ", ".join(items[:12]), " ..." if len(items) > 12 else ""))
    if rows:
        print("")
        table.show([r[1:] for r in rows[:top]],
                   ["net", "C before", "C after", "", "biggest move", "R farthest"], (1, 2, 3, 5))
    return len(rows)

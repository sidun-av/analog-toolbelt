"""Command line. Every command reads files and prints or writes files; nothing goes to a network."""
import argparse
import json
import os
import sys

from atb import __version__


def _pairs(values):
    out = []
    for v in values or ():
        a, sep, b = v.partition("=")
        if not sep:
            raise ValueError("--swap wants two names, like OUTP=OUTN; got %r" % v)
        out.append((a, b))
    return out


def _layout(args):
    from atb import gds, nets, stack
    lib = gds.read(args.gds)
    tops = lib.top_cells()
    if not tops:
        raise ValueError("%s has no cells" % args.gds)
    cell = args.cell or tops[0]
    if not args.cell and len(tops) > 1:
        sys.stderr.write("using cell %s; others: %s\n" % (cell, ", ".join(tops[1:6])))
    st = stack.load(args.stack) if args.stack else None
    wanted = set(st.by_gds) if st else None
    if st is None:
        keys = set(k for c in lib.cells.values() for k, _ in c.polys)
        st = stack.guess(keys)
        if st is None:
            raise ValueError("this process is not built in; make a stack file once with: atb layers %s -o stack.json"
                             % args.gds)
        sys.stderr.write("layer stack: %s\n" % st.name)
        wanted = set(st.by_gds)
    polys, texts, missing = lib.flatten(cell, wanted)
    if missing:
        sys.stderr.write("cells referenced but not in the file: %s\n" % ", ".join(missing[:8]))
    box = getattr(args, "window", None)
    if box:
        try:
            x0, y0, x1, y1 = [float(v) for v in box.split(",")]
        except ValueError:
            raise ValueError("--window wants x0,y0,x1,y1 in um")
        polys = [(k, p) for k, p in polys if max(q[0] for q in p) >= x0 and min(q[0] for q in p) <= x1
                 and max(q[1] for q in p) >= y0 and min(q[1] for q in p) <= y1]
        texts = [t for t in texts if x0 <= t[1] <= x1 and y0 <= t[2] <= y1]
    return cell, nets.Layout(st, polys, texts)


def cmd_where(args):
    """The places of a net as a call for atb_show.il: for layouts whose shapes do not know their net."""
    from atb import geom
    note = args.note or args.net
    if any(ord(c) > 126 for c in note):
        raise ValueError("the note must be plain ASCII ('deg', 'uA', 'Ohm'): Virtuoso's label font has nothing else")
    cell, layout = _layout(args)
    known = [l.name for l in layout.stack.layers]
    unknown = [name for name in args.layer or () if name not in known]
    if unknown:
        raise ValueError("no layer %s; this stack has %s" % (", ".join(unknown), ", ".join(known)))
    hits = layout.find_net(args.net)
    if len(hits) > 1:
        sys.stderr.write("OPEN? %s is %d separate pieces; all are marked\n" % (args.net, len(hits)))
    for net in hits:
        names = sorted(set(label[0] for label in net.labels))
        if len(names) > 1:
            sys.stderr.write("SHORT? what is marked carries the labels %s\n" % ", ".join(names))
    # pieces, not shapes: the box around a guard ring is the whole block inside it
    pieces = []
    for net in hits:
        for s in net.shapes:
            layer = layout.stack.layers[s.layer]
            if layer.name in args.layer if args.layer else layer.kind != "via":
                pieces += s.pieces
    if not pieces:
        raise ValueError("net %s has nothing on %s" % (args.net, ", ".join(args.layer or ["these layers"])))
    pieces.sort(key=lambda p: -abs(geom.area(p[4])))
    longest = max(p[3] - p[1] for p in pieces)
    for part in (0, 1 / 64.0, 1 / 32.0, 1 / 16.0, 1 / 8.0):      # coarser slanted wires, before a piece is left out
        places = [geom.boxes(p, longest * part) for p in pieces]
        if sum(map(len, places)) <= args.most:
            break
    kept, total = [], 0
    for some in places:
        total += len(some)
        if total > args.most and kept:
            break
        kept.append(some)
    if len(kept) < len(pieces):
        sys.stderr.write("the %d largest of %d pieces\n" % (len(kept), len(pieces)))
    boxes = " ".join("list(%.3f:%.3f %.3f:%.3f)" % b for some in kept for b in some)
    note = note.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")
    print('atbShow(list(%s) ?note "%s" ?view "layout" ?cell "%s")' % (boxes, note, cell))


def cmd_view(args):
    from atb import dspf, view
    cell, layout = _layout(args)
    para = dspf.read(args.dspf) if args.dspf else None
    data = view.payload(layout, args.title or cell, para, args.coord_scale)
    out = args.output or cell + ".html"
    with open(out, "w", encoding="utf-8") as fh:
        fh.write(view.html(data))
    for w in layout.warnings[:20]:
        print(w)
    print("%s: %d shapes, %d nets%s" % (out, len(layout.shapes), len(layout.nets),
          ", %d of %d extracted nets placed" % (sum(p["layout"] >= 0 for p in data["para"]), len(data["para"]))
          if para else ""))
    if args.open:
        import webbrowser
        webbrowser.open("file://" + os.path.abspath(out))


def cmd_layers(args):
    from atb import gds, stack
    counts = {}
    for c in gds.read(args.gds).cells.values():
        for key, _ in c.polys:
            counts[key] = counts.get(key, 0) + 1
    names = stack.read_layermap(args.layermap) if args.layermap else {}
    if args.output:
        with open(args.output, "w") as fh:
            json.dump(stack.template(counts, names), fh, indent=1)
        print("%s: %d layers. Fill in kind, z, h and connects; see docs/stack.md." % (args.output, len(counts)))
        return
    from atb import table
    table.show([("%d/%d" % k, names.get(k, ""), n) for k, n in sorted(counts.items())],
               ["layer", "name", "shapes"], (2,))


def cmd_symmetry(args):
    from atb import symmetry
    _, layout = _layout(args)
    return 1 if symmetry.report(layout, args.a, args.b, _pairs(args.swap), args.reach, args.limit) else 0


def cmd_rc(args):
    from atb import dspf, rc
    para = dspf.read(args.dspf)
    for w in para.warnings:
        sys.stderr.write(w + "\n")
    if not args.net:
        rc.summary(para, args.top)
    elif getattr(args, "from_pin") and args.to:
        rc.path_report(para, args.net, args.from_pin, args.to, args.top)
    else:
        rc.net_report(para, args.net, args.from_pin, args.top)


def cmd_match(args):
    from atb import dspf, rc
    return 1 if rc.match_report(dspf.read(args.dspf), args.a, args.b, _pairs(args.swap), args.limit) else 0


def cmd_rcdiff(args):
    from atb import dspf, rc
    rc.diff_report(dspf.read(args.old), dspf.read(args.new), args.top, args.limit)


def cmd_kpex(args):
    from atb import kpex
    layout = _layout(args)[1] if args.gds else None
    para = kpex.convert(args.run_dir, args.output, layout)
    print("%s: %d nets, %d R, %d C, %d nodes with a position" %
          (args.output, len(para.nets), len(para.res), len(para.caps), len(para.xy)))


def cmd_corners(args):
    from atb import corners
    run = corners.read(args.results)
    before = corners.read(args.before) if args.before else None
    if args.specs:
        specs = corners.read_specs(args.specs)
        for name in corners.apply_specs(run, specs):
            sys.stderr.write("spec %s matches no output\n" % name)
        if before:
            corners.apply_specs(before, specs)
    return 1 if corners.report(run, before, args.near / 100.0, args.markdown) else 0


def cmd_netdiff(args):
    from atb import netlist
    return 1 if netlist.report(args.old, args.new, args.ignore or (), args.derived) else 0


def cmd_op(args):
    from atb import op, units
    need = units.si(args.need)
    if need is None:
        raise ValueError("--need wants a voltage such as 50m")
    return 1 if op.report(args.files, need, args.ignore or ()) else 0


def parser():
    p = argparse.ArgumentParser(prog="atb", description="Small offline tools for analog IC designers.")
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="command", metavar="command")

    def add(name, func, text):
        q = sub.add_parser(name, help=text, description=text)
        q.set_defaults(func=func)
        return q

    def layout_args(q):
        q.add_argument("gds")
        q.add_argument("--cell", help="top cell (default: the largest)")
        q.add_argument("--stack", help="layer stack: a JSON file or a built-in name (default: guessed)")
        q.add_argument("--window", help="only this area, um: x0,y0,x1,y1")

    q = add("view", cmd_view, "3D view of a layout with its nets and parasitics, as one HTML file")
    layout_args(q)
    q.add_argument("--dspf", help="extracted netlist to put on top")
    q.add_argument("--coord-scale", type=float, help="um per DSPF coordinate unit (default: found by fitting)")
    q.add_argument("--title")
    q.add_argument("-o", "--output")
    q.add_argument("--open", action="store_true", help="open it in the browser")

    q = add("where", cmd_where, "the places of a net as a call that marks them in Virtuoso (atb_show.il)")
    layout_args(q)
    q.add_argument("net")
    q.add_argument("--note", help="what to write beside it (default: the net)")
    q.add_argument("--layer", action="append", help="only this layer of the stack, may repeat")
    q.add_argument("--most", type=int, default=200, help="mark only this many pieces, the largest (default 200)")

    q = add("symmetry", cmd_symmetry, "compare two matched nets as drawn, before extraction")
    layout_args(q)
    q.add_argument("a")
    q.add_argument("b")
    q.add_argument("--swap", action="append", metavar="X=Y", help="another pair that trades places, may repeat")
    q.add_argument("--reach", type=float, default=1.0, help="how far a neighbour counts, um")
    q.add_argument("--limit", type=float, default=1.0, help="allowed difference, %%")

    q = add("layers", cmd_layers, "list GDS layers, or start a stack file for your process")
    q.add_argument("gds")
    q.add_argument("--layermap", help="Virtuoso stream layer map, for names")
    q.add_argument("-o", "--output", help="write a stack file to fill in")

    q = add("rc", cmd_rc, "what an extraction holds: all nets, one net, or one path")
    q.add_argument("dspf")
    q.add_argument("net", nargs="?")
    q.add_argument("--from", dest="from_pin", metavar="PIN")
    q.add_argument("--to", metavar="PIN")
    q.add_argument("--top", type=int, default=20)

    q = add("match", cmd_match, "compare the parasitics of two matched nets")
    q.add_argument("dspf")
    q.add_argument("a")
    q.add_argument("b")
    q.add_argument("--swap", action="append", metavar="X=Y", help="another pair that trades places, may repeat")
    q.add_argument("--limit", type=float, default=1.0, help="flag differences above this, %%")

    q = add("rcdiff", cmd_rcdiff, "what a layout change did to the parasitics")
    q.add_argument("old")
    q.add_argument("new")
    q.add_argument("--limit", type=float, default=2.0, help="ignore changes below this, %%")
    q.add_argument("--top", type=int, default=25)

    q = add("kpex", cmd_kpex, "turn a KLayout-PEX 2.5D run into DSPF with coordinates")
    q.add_argument("run_dir")
    q.add_argument("--gds", help="take net names from the labels of this layout")
    q.add_argument("--cell")
    q.add_argument("--stack")
    q.add_argument("-o", "--output", default="kpex.dspf")

    q = add("corners", cmd_corners, "margins and worst corners from an ADE results CSV")
    q.add_argument("results")
    q.add_argument("--before", help="an earlier export to compare with")
    q.add_argument("--specs", help="CSV of output, spec, unit; for exports without specs")
    q.add_argument("--near", type=float, default=10.0, help="call it near the limit below this margin, %%")
    q.add_argument("--markdown", metavar="FILE", help="also write the table for a review document")

    q = add("netdiff", cmd_netdiff, "what really changed between two netlists")
    q.add_argument("old")
    q.add_argument("new")
    q.add_argument("--ignore", action="append", metavar="PARAM", help="parameter to leave out, may repeat")
    q.add_argument("--derived", action="store_true", help="include as, ad, ps, pd, sa, sb and the like")

    q = add("op", cmd_op, "devices short of saturation, over all corners")
    q.add_argument("files", nargs="+", help="dcOpInfo.info files, one per corner")
    q.add_argument("--need", default="50m", help="room wanted above vdsat (default 50m)")
    q.add_argument("--ignore", action="append", metavar="REGEX", help="devices to leave out, may repeat")
    return p


def main(argv=None):
    p = parser()
    args = p.parse_args(argv)
    if not getattr(args, "func", None):
        p.print_help()
        return 2
    try:
        code = args.func(args) or 0
        sys.stdout.flush()
        return code
    except (ValueError, OSError) as e:
        sys.stderr.write("atb %s: %s\n" % (args.command, e))
        return 2
    except BrokenPipeError:
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        return 0

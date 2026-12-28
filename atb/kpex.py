"""Turn a KLayout-PEX 2.5D run into DSPF with coordinates.

kpex writes R and C into a SPICE netlist and the position of every node into a KLayout report
database. This joins the two, so the open PDKs get the same 3D view as a commercial extraction.
"""
import glob
import gzip
import os
import re
import xml.etree.ElementTree as ET

from atb import dspf


def _find(run_dir, pattern):
    hits = sorted(glob.glob(os.path.join(run_dir, "**", pattern), recursive=True))
    if not hits:
        raise ValueError("no %s under %s; run kpex with --2.5D --mode RC first" % (pattern, run_dir))
    return hits[0]


def positions(rdb):
    opener = gzip.open if rdb.endswith(".gz") else open
    xy, layers = {}, {}
    with opener(rdb, "rb") as fh:
        root = ET.fromstring(fh.read())
    for item in root.iter("item"):
        category = item.findtext("category") or ""
        if ".Nodes." not in category:
            continue
        m = re.search(r"port net (.+?), layer ([\w.]+)", category)
        polygon = next((v.text for v in item.iter("value") if v.text and v.text.startswith("polygon:")), None)
        if not m or not polygon:
            continue
        pts = [tuple(float(c) for c in p.split(",")) for p in
               re.findall(r"-?[\d.]+(?:e-?\d+)?,-?[\d.]+(?:e-?\d+)?", polygon)]
        xy[m.group(1)] = (0.5 * (min(p[0] for p in pts) + max(p[0] for p in pts)),
                          0.5 * (min(p[1] for p in pts) + max(p[1] for p in pts)))
        layers[m.group(1)] = m.group(2)
    return xy, layers


def _rename(para, layout):
    """Use the labels of the layout instead of KLayout's $17."""
    from atb import view
    mapping, _ = view.map_nets(para, layout, 1.0)
    new = {}
    for old, i in mapping.items():
        net = layout.nets[i]
        if net.labels and net.name not in para.nets and net.name not in new.values():
            new[old] = net.name

    def node(n):
        base = para.node_net.get(n)
        return new[base] + n[len(base):] if base in new and n.startswith(base) else n
    for r in para.res + para.caps:
        r.a, r.b = node(r.a), node(r.b)
    for net in para.nets.values():
        net.coupling = {new.get(k, k): v for k, v in net.coupling.items()}
        net.nodes = set(node(n) for n in net.nodes)
        net.pins = [(node(p[0]),) + p[1:] for p in net.pins]
        net.name = new.get(net.name, net.name)
    para.devices = [(d[0], d[1], [node(n) for n in d[2]]) for d in para.devices]
    para.xy = {node(n): v for n, v in para.xy.items()}
    para.node_layer = {node(n): v for n, v in para.node_layer.items()}
    para.nets = {net.name: net for net in para.nets.values()}


def convert(run_dir, out, layout=None):
    netlist = _find(run_dir, "*k25d_pex_netlist.spice")
    para = dspf.read(netlist)
    para.xy, para.node_layer = positions(_find(run_dir, "*k25d_pex_report.rdb*"))
    if layout is not None:
        _rename(para, layout)
    write(para, out)
    return para


def write(para, path):
    with open(path, "w") as fh:
        w = fh.write
        w("*|DSPF 1.5\n*|DESIGN %s\n*|PROGRAM \"KLayout-PEX, joined by analog-toolbelt\"\n" % (para.cell or "top"))
        w("*|DIVIDER /\n*|DELIMITER :\n*|GROUND_NET 0\n.SUBCKT %s\n" % (para.cell or "top"))
        owner = {}
        for net in para.nets.values():
            for n in net.nodes:
                owner[n] = net.name
        caps = {}
        for c in para.caps:
            caps.setdefault(owner.get(c.a) or owner.get(c.b), []).append(c)
        for name in sorted(para.nets):
            net = para.nets[name]
            w("\n*|NET %s %.6gPF\n" % (name, net.ctotal * 1e12))
            pins = {}
            for node, label, kind in net.pins:
                pins.setdefault(node, (label, kind))
            for node in sorted(net.nodes):
                x, y = para.xy.get(node, (None, None))
                where = " %.4f %.4f" % (x, y) if x is not None else ""
                if node in pins and pins[node][1] == "device":
                    inst, pin = pins[node][0].rsplit(":", 1)
                    w("*|I (%s %s %s B 0%s)\n" % (node, inst, pin, where))
                elif node in pins:
                    w("*|P (%s B 0%s)\n" % (node, where))
                elif where:
                    w("*|S (%s%s)\n" % (node, where))
            for r in net.res:
                la, lb = para.node_layer.get(r.a), para.node_layer.get(r.b)
                w("%s %s %s %.6g%s\n" % (r.name, r.a, r.b, r.value, " $layer=%s" % (la if la == lb else "%s-%s" % (la, lb)) if la and lb else ""))
            for c in caps.get(name, ()):
                w("%s %s %s %.6g\n" % (c.name, c.a, c.b, c.value))
        w("\n* Instance Section\n")
        for name, model, nodes in para.devices:
            w("%s %s %s\n" % (name, " ".join(nodes), model))
        w(".ENDS\n")

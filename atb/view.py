"""Build one self-contained HTML file: the layout in 3D, its nets, and the parasitics on top."""
import base64
import json
import pkgutil
import struct

from atb import geom

MAX_SHAPES = 1500000


def _match_layer(stack, name):
    if not name:
        return None
    low = name.lower()
    for i, l in enumerate(stack.layers):
        if l.name.lower() == low:
            return i
    for i, l in enumerate(stack.layers):       # 'met1_con', 'li1_c' and the like
        if low.startswith(l.name.lower() + "_"):
            return i
    return None


def coordinate_scale(para, layout, forced=None):
    """DSPF coordinates come in um, nm or metres. Pick the one that lands inside the layout."""
    if forced:
        return forced
    pts = list(para.xy.values())
    if not pts:
        return 1.0
    pts = pts[::max(1, len(pts) // 2000)]
    x0, y0, x1, y1 = layout.box
    m = 0.02 * max(x1 - x0, y1 - y0)
    best, score = 1.0, -1
    for scale in (1.0, 1e-3, 1e6, 1e-4, 5e-4):
        inside = [p for p in pts if x0 - m <= p[0] * scale <= x1 + m and y0 - m <= p[1] * scale <= y1 + m]
        if not inside:
            continue
        # nm read as um can also "fit" when everything collapses to a dot: demand some spread
        spread = max(max(p[0] for p in inside) - min(p[0] for p in inside),
                     max(p[1] for p in inside) - min(p[1] for p in inside)) * scale
        value = len(inside) / float(len(pts)) + (0.5 if spread > 0.05 * max(x1 - x0, y1 - y0) else 0)
        if value > score + 1e-9:
            best, score = scale, value
    return best


def map_nets(para, layout, scale):
    """{parasitic net: layout net index}: where its nodes lie decides, then equal names."""
    stack, result = layout.stack, {}
    names = {}
    for n in layout.nets:
        for label in [l[0] for l in n.labels]:
            names.setdefault(label.lower(), n.index)
    layer_of = {}
    for r in para.res:
        i = _match_layer(stack, r.layer)
        if i is not None:
            layer_of.setdefault(r.a, set()).add(i)
            layer_of.setdefault(r.b, set()).add(i)
    for node, name in para.node_layer.items():
        i = _match_layer(stack, name)
        if i is not None:
            layer_of[node] = set([i])
    for name, net in para.nets.items():
        votes = {}
        nodes = [n for n in net.nodes if n in para.xy]
        for n in nodes[::max(1, len(nodes) // 200)]:
            x, y = para.xy[n]
            x, y = x * scale, y * scale
            hits = [s for i in layer_of.get(n, ()) for s in layout.at(x, y, i)] or \
                ([] if n in layer_of else layout.at(x, y))
            seen = set(s.net for s in hits)
            for k in seen:
                votes[k] = votes.get(k, 0.0) + 1.0 / len(seen)
        if votes:
            result[name] = max(votes, key=votes.get)
        elif name.lower() in names:
            result[name] = names[name.lower()]
    return result, layer_of


def _parasitics(para, layout, scale, cx, cy):
    if scale is None:
        scale = coordinate_scale(para, layout)
    mapping, layer_of = map_nets(para, layout, scale)
    stack = layout.stack
    out = []
    order = sorted(para.nets.values(), key=lambda n: -n.ctotal)
    for net in order:
        index = {n: i for i, n in enumerate(sorted(net.nodes))}
        target = mapping.get(net.name)
        nodes = []
        for n in sorted(net.nodes):
            if n not in para.xy:
                nodes.append(None)
                continue
            x, y = para.xy[n][0] * scale, para.xy[n][1] * scale
            known = layer_of.get(n)
            if known:
                z = max(stack.layers[i].z + stack.layers[i].h / 2 for i in known)
            else:
                hits = [s for s in layout.at(x, y) if target is None or s.net == target]
                l = stack.layers[hits[0].layer] if hits else None
                z = l.z + l.h / 2 if l else 0.0
            nodes.append([round(x - cx, 4), round(y - cy, 4), round(z, 4)])
        out.append({
            "name": net.name, "layout": mapping.get(net.name, -1), "cg": net.cground,
            "cc": sorted(([k, v] for k, v in net.coupling.items()), key=lambda t: -t[1])[:60],
            "nodes": nodes,
            "pins": [[index[p[0]], p[1]] for p in sorted(net.pins, key=lambda p: (p[2] != "port", p[1]))],
            "res": [[index[r.a], index[r.b], r.value, _where(r, layer_of, stack), r.name] for r in net.res]})
    return out, mapping


def _bottom(layout, s):
    """A contact stands on whatever it lands on: poly is higher than diffusion."""
    layer = layout.stack.layers[s.layer]
    if len(layer.connects) < 3:
        return layer.z
    z, p = layer.z, s.pieces[0]
    x, y = 0.5 * (p[0] + p[2]), 0.5 * (p[1] + p[3])
    for name in layer.connects:
        i = layout.stack.by_name[name]
        top = layout.stack.layers[i].z + layout.stack.layers[i].h
        if z < top < layer.z + layer.h and layout.at(x, y, i):
            z = top
    return z


def _where(r, layer_of, stack):
    if r.layer:
        return r.layer
    a, b = layer_of.get(r.a, set()), layer_of.get(r.b, set())
    if len(a) == 1 and len(b) == 1 and a != b:
        return "-".join(stack.layers[i].name for i in sorted(a | b, key=lambda i: stack.layers[i].z))
    return ""


def payload(layout, title, para=None, coord_scale=None):
    x0, y0, x1, y1 = layout.box
    cx, cy = 0.5 * (x0 + x1), 0.5 * (y0 + y1)
    if len(layout.shapes) > MAX_SHAPES:
        raise ValueError("%d shapes are too many for one page (limit %d); use --window or --layers"
                         % (len(layout.shapes), MAX_SHAPES))
    ints, boxes = [], []
    for s in layout.shapes:
        if len(s.ring) == 4 and len(s.pieces) == 1 and geom.is_rect(s.pieces[0]):      # nearly every shape
            boxes += [s.layer, s.net, int(round(_bottom(layout, s) * 1e4))]
            boxes += [int(round((v - c) * 1e4)) for v, c in zip(s.box, (cx, cy, cx, cy))]
            continue
        ring = s.ring if geom.area(s.ring) > 0 else s.ring[::-1]
        ints += [s.layer, s.net, len(ring), len(s.pieces), int(round(_bottom(layout, s) * 1e4))]
        for x, y in ring:
            ints += [int(round((x - cx) * 1e4)), int(round((y - cy) * 1e4))]
        for p in s.pieces:
            ints.append(len(p[4]))
            for x, y in p[4]:
                ints += [int(round((x - cx) * 1e4)), int(round((y - cy) * 1e4))]
    counts = [0] * len(layout.stack.layers)
    for s in layout.shapes:
        counts[s.layer] += 1
    data = {
        "title": title, "stack": layout.stack.name, "center": [cx, cy],
        "size": [x1 - x0, y1 - y0],
        "layers": [{"name": l.name, "kind": l.kind, "z": l.z, "h": l.h, "color": l.color,
                    "visible": l.visible, "count": counts[i]} for i, l in enumerate(layout.stack.layers)],
        "nets": [{"name": n.name, "label": bool(n.labels)} for n in layout.nets],
        "warnings": layout.warnings, "para": [],
        "boxes": base64.b64encode(struct.pack("<%di" % len(boxes), *boxes)).decode("ascii"),
        "geo": base64.b64encode(struct.pack("<%di" % len(ints), *ints)).decode("ascii")}
    if para is not None:
        data["para"], mapping = _parasitics(para, layout, coord_scale, cx, cy)
        for name, i in mapping.items():        # the extractor's name beats 'net17'
            if not layout.nets[i].labels:
                data["nets"][i]["name"] = name
    return data


def html(data):
    page = pkgutil.get_data("atb", "viewer.html").decode("utf-8")     # works inside atb.pyz too
    text = json.dumps(data, separators=(",", ":")).replace("<", "\\u003c")
    title = data["title"].replace("&", "&amp;").replace("<", "&lt;")
    return page.replace("{{TITLE}}", title, 1).replace("{{DATA}}", text, 1)

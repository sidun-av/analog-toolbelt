"""Read extracted parasitics: DSPF, or a plain SPICE netlist with R and C elements."""
import gzip
import re

from atb import units


class R(object):
    __slots__ = ("name", "a", "b", "value", "layer", "line")

    def __init__(self, name, a, b, value, layer, line):
        self.name, self.a, self.b, self.value, self.layer, self.line = name, a, b, value, layer, line


class C(object):
    __slots__ = ("name", "a", "b", "value", "line")

    def __init__(self, name, a, b, value, line):
        self.name, self.a, self.b, self.value, self.line = name, a, b, value, line


class Net(object):
    def __init__(self, name):
        self.name, self.res, self.nodes, self.pins = name, [], set(), []
        self.cground, self.coupling = 0.0, {}

    @property
    def cc(self):
        return sum(self.coupling.values())

    @property
    def ctotal(self):
        return self.cground + self.cc


class Parasitics(object):
    def __init__(self):
        self.title, self.cell = "", ""
        self.grounds = set(["0"])
        self.nets, self.node_net = {}, {}
        self.xy, self.node_layer = {}, {}
        self.res, self.caps = [], []
        self.devices = []            # (name, model, [nodes])
        self.warnings = []
        self.has_nets = False

    def net(self, name):
        if name not in self.nets:
            low = [n for n in self.nets if n.lower() == name.lower()]
            if len(low) == 1:
                return self.nets[low[0]]
            near = [n for n in self.nets if name.lower() in n.lower()][:8]
            raise ValueError("no net %r in the parasitics%s" % (name, "; close: " + ", ".join(near) if near else ""))
        return self.nets[name]

    def pin(self, net, name):
        """A node by its name, by 'instance:pin', or by the bare pin name."""
        if name in net.nodes:
            return name
        hits = [p for p in net.pins if name in (p[1], p[0])]
        if not hits:
            hits = [p for p in net.pins if p[1].split(":")[0].lower() == name.lower()]
        nodes = sorted(set(p[0] for p in hits))
        if len(nodes) == 1:
            return nodes[0]
        some = ", ".join(p[1] for p in (hits or net.pins)[:12])
        raise ValueError("%s: %s pin %r on net %s; pins: %s"
                         % (net.name, "more than one" if nodes else "no", name, net.name, some or "none"))


def _lines(path):
    opener = gzip.open if path.endswith(".gz") else open
    with opener(path, "rb") as fh:
        pending, start = None, 0
        for number, raw in enumerate(fh, 1):
            line = raw.decode("latin-1").rstrip("\r\n")
            if line[:1] == "+":
                if pending is not None:
                    pending += " " + line[1:]
                continue
            if line.startswith("*+") and pending is not None and pending.startswith("*|"):
                pending += " " + line[2:]
                continue
            if not line.strip() or (line[:1] == "*" and line[:2] != "*|"):
                yield number, line        # a comment does not end the element it interrupts
                continue
            if pending is not None:
                yield start, pending
            pending, start = line, number
        if pending is not None:
            yield start, pending


def _clean(node):
    return node.replace("\\", "") if "\\" in node else node


_LAYER = re.compile(r"\$(?:lvl|layer|lyr|LVL)\s*=\s*(\S+)|\$\.?([A-Za-z_][\w.]*)(?=\s|$)")
_COORD = re.compile(r"\$([xyXY])([12]?)\s*=\s*([-+.\deE]+)|\$(llx|lly|urx|ury)\s*=\s*([-+.\deE]+)")


def read(path):
    p = Parasitics()
    current, depth = None, 0
    layer_map, coords, ports = {}, [], []
    in_map = False
    for number, line in _lines(path):
        s = line.strip()
        if not s:
            continue
        head = s[0]
        if head == "*":
            if s.startswith("*|"):
                in_map = False
                tag = s[2:].split(None, 1)
                key = tag[0].upper() if tag else ""
                rest, _, comment = (tag[1] if len(tag) > 1 else "").partition("//")
                f = [_clean(x) for x in rest.replace("(", " ").replace(")", " ").split()]
                if key == "NET" and f:
                    p.has_nets = True
                    current = p.nets.get(f[0]) or p.nets.setdefault(f[0], Net(f[0]))
                    current.nodes.add(f[0])
                    p.node_net[f[0]] = f[0]
                elif key == "GROUND_NET" and f:
                    p.grounds.update(f)
                elif key == "DESIGN" and f:
                    p.cell = f[0].strip('"')
                elif key == "PROGRAM" and f:
                    p.title = " ".join(x.strip('"') for x in f)
                elif key in ("P", "I", "S") and current is not None and f:
                    node = f[0]
                    current.nodes.add(node)
                    p.node_net[node] = current.name
                    xy = []
                    for x in f[-2:]:
                        try:
                            xy.append(float(x))
                        except ValueError:
                            pass
                    m = _LAYER.search(comment)
                    if m and m.group(1):
                        p.node_layer[node] = m.group(1)
                    if len(xy) == 2 and len(f) >= {"S": 3, "P": 5, "I": 7}[key]:
                        p.xy[node] = tuple(xy)
                    if key == "P":
                        current.pins.append((node, node, "port"))
                    elif key == "I" and len(f) >= 3:
                        current.pins.append((node, "%s:%s" % (f[1], f[2]), "device"))
            elif "LAYER_MAP" in s.upper():
                in_map = True
            elif in_map:
                f = s[1:].split()
                if len(f) >= 2 and f[0].isdigit():
                    layer_map[f[0]] = f[1]
                elif f:
                    in_map = False
            continue
        if head == ".":
            word = s.split()[0].lower()
            if word == ".subckt":
                depth += 1
                f = s.split()
                if depth == 1 and len(f) > 1 and not p.cell:
                    p.cell = f[1]
                if depth == 1:
                    ports.extend(_clean(x) for x in f[2:] if "=" not in x)
            elif word == ".ends":
                depth = max(0, depth - 1)
            continue
        kind = head.upper()
        if kind not in "RCXMDQL":
            continue
        # Node names may start with "$" too (KLayout), so a comment can only begin after the value.
        f = s.split()
        if kind in "RC" and len(f) > 3 and "$" in f[3]:       # 'R1 a b 100$layer=m1'
            value, _, rest = f[3].partition("$")
            f[3:4] = [value, "$" + rest]
        cut = next((i for i in range(4, len(f)) if f[i][0] == "$" and (kind in "RC" or "=" in f[i])), len(f))
        comment = " ".join(f[cut:])
        f = f[:cut]
        if kind in "RC" and len(f) >= 4:
            value = units.spice(f[3])
            if value is None:           # 'R1 a b model r=12' and 'C1 a b C=1f'
                for x in f[3:]:
                    k, eq, v = x.partition("=")
                    if eq and k.lower() in ("r", "c"):
                        value = units.spice(v)
            if value is not None:
                a, b = _clean(f[1]), _clean(f[2])
                if kind == "C":
                    p.caps.append(C(f[0], a, b, value, number))
                    continue
                layer = None
                if comment:
                    m = _LAYER.search(comment)
                    if m:
                        layer = m.group(1) or m.group(2)
                r = R(f[0], a, b, value, layer, number)
                p.res.append(r)
                if comment and "=" in comment:
                    xy = {}
                    for m in _COORD.finditer(comment):
                        try:
                            if m.group(1):
                                xy[m.group(1).lower() + (m.group(2) or "1")] = float(m.group(3))
                            else:
                                xy[m.group(4)] = float(m.group(5))
                        except ValueError:
                            pass
                    if xy:
                        coords.append((r, xy))
                if current is not None:
                    for n in (a, b):
                        p.node_net.setdefault(n, current.name)
                continue
        nodes = [_clean(x) for x in f[1:] if "=" not in x]
        if kind == "X" and len(nodes) >= 2:
            p.devices.append((f[0], nodes[-1], nodes[:-1]))
        elif kind == "M" and len(nodes) >= 5:
            p.devices.append((f[0], nodes[4], nodes[:4]))
        elif kind in "RCDL" and len(nodes) >= 3:
            p.devices.append((f[0], nodes[2], nodes[:2]))
        elif kind == "Q" and len(nodes) >= 4:
            p.devices.append((f[0], nodes[-1], nodes[:-1]))
    for r in p.res:
        if r.layer in layer_map:
            r.layer = layer_map[r.layer]
    for n, l in p.node_layer.items():
        p.node_layer[n] = layer_map.get(l, l)
    for r, xy in coords:                # extractors that put x/y on the resistor, not on the node
        for node, suffix in ((r.a, "1"), (r.b, "2")):
            if node not in p.xy and "x" + suffix in xy and "y" + suffix in xy:
                p.xy[node] = (xy["x" + suffix], xy["y" + suffix])
    _finish(p)
    for name in ports:
        net = p.nets.get(p.node_net.get(name))
        if net is not None and not any(pin[2] == "port" for pin in net.pins):
            net.pins.insert(0, (name, name, "port"))
    return p


def _finish(p):
    """Give every node a net, then add up the capacitance."""
    parent = {}

    def find(n):
        root = n
        while parent.setdefault(root, root) != root:
            root = parent[root]
        while parent[n] != root:
            parent[n], n = root, parent[n]
        return root

    for r in p.res:
        a, b = find(r.a), find(r.b)
        if a != b:
            parent[a] = b
    groups = {}
    for n in list(parent):
        groups.setdefault(find(n), []).append(n)
    for members in groups.values():
        known = set(p.node_net[n] for n in members if n in p.node_net)
        if len(known) > 1 and p.has_nets:
            p.warnings.append("nets %s are joined by a resistor" % ", ".join(sorted(known)[:4]))
        name = sorted(known)[0] if known else min(members, key=lambda n: (len(n), n))
        for n in members:
            p.node_net.setdefault(n, name)

    def owner(n):
        name = p.node_net.get(n)
        if name is None:
            for sep in (":", "#", "."):
                base = n.rsplit(sep, 1)[0]
                if base != n and base in p.nets:
                    name = base
                    break
            p.node_net[n] = name = name or n
        return name

    def get(name):
        if name not in p.nets:
            p.nets[name] = Net(name)
        return p.nets[name]

    for r in p.res:
        net = get(owner(r.a))
        net.res.append(r)
        net.nodes.update((r.a, r.b))
    def grounded(n):
        return n in p.grounds or owner(n) in p.grounds     # VSS:12 is as much ground as VSS

    for c in p.caps:
        a_gnd, b_gnd = grounded(c.a), grounded(c.b)
        na, nb = None if a_gnd else get(owner(c.a)), None if b_gnd else get(owner(c.b))
        if na is not None:
            na.nodes.add(c.a)
        if nb is not None:
            nb.nodes.add(c.b)
        if na is nb:
            continue                    # a cap inside one net does not load it
        if na is None or nb is None:
            (na or nb).cground += c.value
        else:
            na.coupling[nb.name] = na.coupling.get(nb.name, 0.0) + c.value
            nb.coupling[na.name] = nb.coupling.get(na.name, 0.0) + c.value
    declared = set(pin[0] for net in p.nets.values() for pin in net.pins)
    for name, _, nodes in p.devices:
        letters = "dgsb" if len(nodes) == 4 else None
        for i, n in enumerate(nodes):
            if n in p.grounds or n in declared:
                continue
            net = get(owner(n))
            net.nodes.add(n)
            net.pins.append((n, "%s:%s" % (_clean(name), letters[i] if letters else i + 1), "device"))

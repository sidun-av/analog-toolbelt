"""Trace electrical nets through a flattened layout."""
from atb import geom


class Shape(object):
    __slots__ = ("layer", "ring", "pieces", "net", "box")

    def __init__(self, layer, ring, pieces):
        self.layer, self.ring, self.pieces, self.net = layer, ring, pieces, -1
        self.box = (min(p[0] for p in pieces), min(p[1] for p in pieces),
                    max(p[2] for p in pieces), max(p[3] for p in pieces))

    def area(self):
        return sum(abs(geom.area(p[4])) for p in self.pieces)


class Net(object):
    def __init__(self, index):
        self.index, self.name, self.labels, self.shapes = index, None, [], []


class Layout(object):
    """shapes: every drawn shape. nets: list of Net; shape.net is an index or -1 for wells and markers."""

    def __init__(self, stack, polys, texts):
        self.stack = stack
        self.shapes = []
        self.warnings = []
        by_layer = [[] for _ in stack.layers]
        self.unknown = {}
        for key, pts in polys:
            i = stack.by_gds.get(key)
            if i is None:
                self.unknown[key] = self.unknown.get(key, 0) + 1
                continue
            pieces = geom.decompose(pts)
            if pieces:
                by_layer[i].append(Shape(i, pts, pieces))
        boxes = [s.box for shapes in by_layer for s in shapes]
        if not boxes:
            raise ValueError("no shapes on the layers of stack %r; run 'atb layers' to see what the file has"
                             % stack.name)
        self.box = (min(b[0] for b in boxes), min(b[1] for b in boxes),
                    max(b[2] for b in boxes), max(b[3] for b in boxes))
        self.grids = [None] * len(stack.layers)
        for i, layer in enumerate(stack.layers):
            if not layer.cut_by:
                self.grids[i] = self._grid(by_layer[i])
        for i, layer in enumerate(stack.layers):
            if layer.cut_by:
                by_layer[i] = self._cut(by_layer[i], [stack.by_name[n] for n in layer.cut_by])
                self.grids[i] = self._grid(by_layer[i])
        for shapes in by_layer:
            self.shapes.extend(shapes)
        self._connect(by_layer)
        self._name(texts)

    def _grid(self, shapes):
        grid = geom.Grid(self.box[0], self.box[1], self.box[2], self.box[3], sum(len(s.pieces) for s in shapes))
        for s in shapes:
            for p in s.pieces:
                grid.add(p, (p, s))
        return grid

    def _cut(self, shapes, cutters):
        result = []
        for s in shapes:
            for p in s.pieces:
                parts = [p]
                for c in cutters:
                    for q, _ in self.grids[c].near(p):
                        parts = [r for part in parts for r in geom.subtract(part, q)]
                result.extend(Shape(s.layer, r[4], [r]) for r in parts)
        return result

    def _connect(self, by_layer):
        parent = {id(s): s for s in self.shapes}

        def find(s):
            while parent[id(s)] is not s:
                parent[id(s)] = s = parent[id(parent[id(s)])]
            return s

        for i, layer in enumerate(self.stack.layers):
            if not layer.conducts:
                continue
            targets = [self.grids[i]] if layer.kind != "via" else \
                [self.grids[i]] + [self.grids[self.stack.by_name[n]] for n in layer.connects]
            for s in by_layer[i]:
                for k, grid in enumerate(targets):
                    for p in s.pieces:
                        for q, other in grid.near(p):
                            a, b = find(s), find(other)
                            if a is not b and geom.overlap(p, q, need_area=k > 0):
                                parent[id(a)] = b
        groups = {}
        for s in self.shapes:
            if self.stack.layers[s.layer].conducts:
                groups.setdefault(id(find(s)), []).append(s)
        self.nets = []
        for shapes in sorted(groups.values(), key=len, reverse=True):
            net = Net(len(self.nets))
            net.shapes = shapes
            for s in shapes:
                s.net = net.index
            self.nets.append(net)

    def at(self, x, y, layer=None, tol=2e-3):
        """Shapes that cover a point, topmost layer first."""
        found = {}
        order = [layer] if layer is not None else \
            sorted(range(len(self.stack.layers)), key=lambda i: -self.stack.layers[i].z)
        for i in order:
            for p, s in self.grids[i].near((x, y, x, y), tol):
                if s.net >= 0 and geom.contains(p, x, y, tol):
                    found.setdefault(id(s), s)
        return list(found.values())

    def _name(self, texts):
        """Top-level labels name nets. Labels inside sub-cells are used only when nothing better exists."""
        owners = {}
        for key, x, y, text, depth in sorted(texts, key=lambda t: t[4]):
            layer = self.stack.by_label.get(key)
            if layer is None or not text.strip():
                continue
            hits = self.at(x, y, layer)
            if not hits:
                if depth == 0:
                    self.warnings.append("label %s at (%.3f, %.3f) is not on any %s shape"
                                         % (text, x, y, self.stack.layers[layer].name))
                continue
            net = self.nets[hits[0].net]
            if depth == 0:
                if text not in [l[0] for l in net.labels]:
                    net.labels.append((text, x, y, layer))
                owners.setdefault(text, set()).add(net.index)
            elif not net.labels and net.name is None:
                net.name = "(%s)" % text
        for net in self.nets:
            if net.labels:
                net.name = net.labels[0][0]
                names = [l[0] for l in net.labels]
                if len(names) > 1:
                    self.warnings.append("SHORT? one net carries the labels " + ", ".join(names))
        for text, nets in sorted(owners.items()):
            if len(nets) > 1:
                self.warnings.append("OPEN? label %s sits on %d separate pieces" % (text, len(nets)))
        for net in self.nets:
            if net.name is None:
                net.name = "net%d" % net.index

    def find_net(self, name):
        hits = [n for n in self.nets if n.name == name or name in [l[0] for l in n.labels]]
        if not hits:
            low = [n for n in self.nets if n.name.lower() == name.lower()]
            hits = low
        if not hits:
            named = [n.name for n in self.nets if n.labels][:20]
            raise ValueError("no net called %r in the layout; labelled nets: %s" % (name, ", ".join(named) or "none"))
        return hits

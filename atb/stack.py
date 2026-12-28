"""Layer stack: which GDS layers exist, how high they sit, and what vias connect."""
import json
import os
import pkgutil

BUILTIN = ["gf180mcuD", "ihp-sg13g2", "sky130"]
PALETTE = ["#5b8def", "#e0605e", "#4fb286", "#e2a33d", "#9a6dd7", "#3fb0c6", "#d6679f", "#8a9a3b",
           "#c77b4a", "#6f7fd1"]


class Layer(object):
    def __init__(self, d, index):
        self.name = d["name"]
        self.gds = [tuple(k) for k in d["gds"]]
        self.labels = [tuple(k) for k in d.get("labels", [])]
        self.kind = d.get("kind", "metal")        # metal, via, poly, diffusion, well, other
        self.z, self.h = float(d["z"]), float(d["h"])
        self.connects = d.get("connects", [])     # for vias: names of the layers it can join
        self.cut_by = d.get("cut_by", [])         # diffusion is cut by the gates
        self.color = d.get("color") or PALETTE[index % len(PALETTE)]
        self.visible = d.get("visible", self.kind != "well")
        self.conducts = self.kind in ("metal", "poly", "diffusion", "via")


class Stack(object):
    def __init__(self, d):
        self.name = d.get("name", "stack")
        self.source = d.get("source", "")
        self.layers = [Layer(x, i) for i, x in enumerate(d["layers"])]
        self.by_name = {}
        self.by_gds, self.by_label = {}, {}
        for i, l in enumerate(self.layers):
            if l.name in self.by_name:
                raise ValueError("layer %s is listed twice in the stack" % l.name)
            self.by_name[l.name] = i
            for key in l.gds:
                self.by_gds[key] = i
            for key in l.labels + l.gds:
                self.by_label.setdefault(key, i)
        for l in self.layers:
            for ref in l.connects + l.cut_by:
                if ref not in self.by_name:
                    raise ValueError("layer %s refers to %s, which is not in the stack" % (l.name, ref))


def builtin():
    return list(BUILTIN)


def load(name):
    """A path to a JSON file, or the name of a built-in stack."""
    if not os.path.exists(name) and name not in builtin():
        raise ValueError("no stack file %r; built in: %s" % (name, ", ".join(builtin())))
    if os.path.exists(name) and not os.path.isdir(name):
        with open(name) as fh:
            return Stack(json.load(fh))
    return Stack(json.loads(pkgutil.get_data("atb", "stacks/%s.json" % name).decode("utf-8")))


def guess(keys):
    """The built-in stack that knows most of the GDS layers present, or None."""
    best, score = None, 0.0
    for name in builtin():
        st = load(name)
        conductors = set(k for l in st.layers if l.kind in ("metal", "via") for k in l.gds)
        hit = len(conductors & keys)
        value = hit / float(len(keys) or 1)
        if hit >= 3 and value > score:
            best, score = st, value
    return best


def template(counts, names=None):
    """A starting stack for an unknown process: one entry per GDS layer that has shapes."""
    names = names or {}
    layers = []
    for i, (key, n) in enumerate(sorted(counts.items())):
        layers.append({"name": names.get(key, "L%d_%d" % key), "gds": [list(key)], "kind": "other",
                       "z": round(0.5 * i, 3), "h": 0.3, "_shapes": n})
    return {"name": "my-process",
            "source": "generated; set kind (metal, via, poly, diffusion, well, other), z and h in um, "
                      "and 'connects' for every via",
            "layers": layers}


def read_layermap(path):
    """Virtuoso stream layer map: 'met1 drawing 68 20' -> {(68, 20): 'met1'}. Drawing purposes win."""
    names = {}
    with open(path) as fh:
        for line in fh:
            f = line.split("#")[0].split()
            if len(f) < 4 or not f[2].isdigit() or not f[3].isdigit():
                continue
            key = (int(f[2]), int(f[3]))
            drawing = f[1].lower() in ("drawing", "drw")
            name = f[0] if drawing else "%s_%s" % (f[0], f[1])
            if key not in names or drawing:
                names[key] = name
    return names

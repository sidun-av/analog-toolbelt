"""Read Spectre, SPICE and CDL netlists and say what really changed between two of them."""
import re

from atb import table, units

TOP = "(top level)"


class Inst(object):
    def __init__(self, name, model, nodes, params, line):
        self.name, self.model, self.nodes, self.params, self.line = name, model, nodes, params, line


class Sub(object):
    def __init__(self, name, ports):
        self.name, self.ports, self.insts, self.params = name, ports, {}, {}
        self.setup = {}       # analyses, options and included files, top level only


def _logical_lines(path):
    with open(path, "rb") as fh:
        text = fh.read().decode("latin-1")
    out, joined = [], False
    for number, raw in enumerate(text.splitlines(), 1):
        line = raw.rstrip()
        more = line.endswith("\\")
        if more:
            line = line[:-1]
        if joined and out:
            out[-1][1] += " " + line
        elif line[:1] == "+" and out:
            out[-1][1] += " " + line[1:]
        elif line.lstrip()[:1] == "*" or line.lstrip()[:2] == "//":
            joined = False
            continue
        elif line.strip():
            out.append([number, line])
        joined = more
    return out


# A value runs up to the next 'name=': Spectre writes val0=VCM - vstep/2 without quotes.
_PARAM = re.compile(r"([A-Za-z_][\w.]*)\s*=(?!=)\s*(.*?)(?=\s+[A-Za-z_][\w.]*\s*=(?!=)|\s*$)")


def _params(text):
    found = {}

    def keep(m):
        found[m.group(1).lower()] = m.group(2).strip()
        return " "
    return _PARAM.sub(keep, text), found


# Statements that look like instances but describe analyses, options or models.
_SKIP = set("simulator include ahdl_include global options save ic nodeset model library section endsection "
            "endlibrary statistics real if else return function info dc ac tran noise pss pac pnoise pstb stb sp "
            "xf hb hbac hbnoise envlp montecarlo sweep alter altergroup set shell check".split())


def read(path):
    subs = {TOP: Sub(TOP, [])}
    stack = [subs[TOP]]
    lines = _logical_lines(path)
    spectre = not any(l.lstrip().lower().startswith(".subckt") for _, l in lines) and \
        any(re.match(r"\s*(simulator\s+lang\s*=\s*spectre|(inline\s+)?subckt\s|\S+\s*\()", l) for _, l in lines)
    for number, line in lines:
        s = line.strip()
        m = re.match(r"simulator\s+lang\s*=\s*(\w+)", s, re.I)
        if m:
            spectre = m.group(1).lower() == "spectre"
            continue
        low = s.lower()
        if spectre:
            s = re.sub(r"(^|\s)//.*", "", s).strip()      # not the // of a path
            m = re.match(r"(include|ahdl_include)\s+\"?([^\"\s]+)\"?\s*(.*)", s, re.I)
            if m:
                key = "%s %s" % (m.group(1).lower(), m.group(2))
                sections = subs[TOP].setup.setdefault(key, {})
                section = _params(m.group(3))[1].get("section", "")
                sections["sections"] = (sections.get("sections", "") + " " + section).strip()
                continue
            m = re.match(r"(?:inline\s+)?subckt\s+(\S+)\s*(.*)", s, re.I)
            if m:
                rest, _ = _params(m.group(2))
                sub = subs[m.group(1)] = Sub(m.group(1), rest.replace("\\", "").replace("(", " ").replace(")", " ").split())
                stack.append(sub)
                continue
            if low.startswith("ends"):
                if len(stack) > 1:
                    stack.pop()
                continue
            if low.startswith("parameters"):
                stack[-1].params.update(_params(s[10:])[1])
                continue
            m = re.match(r"(\S+?)\s*\(([^()=]*)\)\s*(\S+)\s*(.*)$", s) 
            if m:
                name, nodes, model, rest = m.group(1), m.group(2).split(), m.group(3), m.group(4)
            else:                                  # parentheses are optional in Spectre
                body, params = _params(s)
                f = body.split()
                if len(f) >= 2 and f[1].lower() in _SKIP and len(stack) == 1:
                    subs[TOP].setup["%s %s" % (f[1], f[0])] = params
                    continue
                if len(f) < 3 or f[0].lower() in _SKIP or f[1].lower() in _SKIP:
                    continue
                name, nodes, model, rest = f[0], f[1:-1], f[-1], s
            if name.lower() in _SKIP or "{" in name:
                continue
            if model.lower() in _SKIP:
                subs[TOP].setup["%s %s" % (model, name)] = _params(rest)[1]
                continue
            _, params = _params(rest)
            stack[-1].insts[name] = Inst(name, model, [n.replace("\\", "") for n in nodes], params, number)
        else:
            if low.startswith(".subckt"):
                rest, params = _params(s[7:])
                f = [x for x in rest.split() if x != "/" and x.lower() != "params:"]
                if not f:
                    continue
                sub = subs[f[0]] = Sub(f[0], f[1:])
                sub.params.update(params)
                stack.append(sub)
                continue
            if low.startswith(".ends"):
                if len(stack) > 1:
                    stack.pop()
                continue
            if low.startswith(".param"):
                stack[-1].params.update(_params(s[6:])[1])
                continue
            if s[0] == "." or not s[0].isalpha():
                continue
            body = re.split(r"\s\$\s", s)[0]
            body, params = _params(body)
            f = [x for x in body.split() if x != "/"]
            m = re.search(r"\$\[(\S+)\]", s)
            if m:
                f = [x for x in f if not x.startswith("$")] + [m.group(1)]
            f = [x for x in f if not x.startswith("$")]
            kind, name = s[0].upper(), f[0]
            fixed = {"M": 4, "R": 2, "C": 2, "L": 2, "D": 2, "V": 2, "I": 2, "E": 4, "G": 4}.get(kind)
            if fixed and len(f) > fixed + 1:
                nodes, model = f[1:1 + fixed], f[1 + fixed]
                if units.spice(model) is not None or kind in "VIEG":
                    params["value"] = " ".join(f[1 + fixed:])
                    model = {"R": "resistor", "C": "capacitor", "L": "inductor", "V": "vsource",
                             "I": "isource", "E": "vcvs", "G": "vccs"}.get(kind, model)
            elif len(f) >= 3:
                nodes, model = f[1:-1], f[-1]
            else:
                continue
            stack[-1].insts[name] = Inst(name, model, nodes, params, number)
    top = subs[TOP]
    if not (top.insts or top.setup or top.params) and len(subs) > 1:
        del subs[TOP]
    if not any(s.insts or s.setup for s in subs.values()):
        raise ValueError("%s: no devices found; is it a Spectre, SPICE or CDL netlist?" % path)
    return subs


def same_value(a, b):
    if a == b:
        return True
    x, y = units.si(a.strip("'\"{}()")), units.si(b.strip("'\"{}()"))
    if x is None or y is None:
        return re.sub(r"[\s'\"{}]", "", a).lower() == re.sub(r"[\s'\"{}]", "", b).lower()
    return abs(x - y) <= 1e-6 * max(abs(x), abs(y))


# Written by the netlister from w, l and the layout; they change whenever anything does.
DERIVED = set("as ad ps pd nrs nrd sa sb sd sca scb scc spa spa1 spa2 spa3 spb spba spmt sap sapb "
              "nrg xpos ypos x y _ccoflag rcoflag".split())


def compare(old, new, ignore=()):
    """[(sub-circuit, kind, name, text)] of real differences, and what was only renamed."""
    changes, renames = [], []
    skip = set(i.lower() for i in ignore)
    for name in sorted(set(old) - set(new)):
        changes.append((name, "removed", "", "the whole sub-circuit"))
    for name in sorted(set(new) - set(old)):
        changes.append((name, "added", "", "the whole sub-circuit"))
    for name in sorted(set(old) & set(new)):
        a, b = old[name], new[name]
        if a.ports != b.ports:
            if sorted(a.ports) == sorted(b.ports):
                changes.append((name, "ports", "", "same ports, different order: %s -> %s"
                                % (" ".join(a.ports), " ".join(b.ports))))
            else:
                gone = [p for p in a.ports if p not in b.ports]
                come = [p for p in b.ports if p not in a.ports]
                changes.append((name, "ports", "", "; ".join(
                    x for x in ("removed " + " ".join(gone) if gone else "",
                                "added " + " ".join(come) if come else "") if x)))
        pairs = [(a.insts[i], b.insts[i]) for i in a.insts if i in b.insts]
        left = [a.insts[i] for i in a.insts if i not in b.insts]
        right = [b.insts[i] for i in b.insts if i not in a.insts]
        by_shape = {}
        for i in right:
            by_shape.setdefault((i.model, tuple(i.nodes)), []).append(i)
        for i in list(left):
            twins = by_shape.get((i.model, tuple(i.nodes)))
            if twins:
                j = twins.pop(0)
                pairs.append((i, j))
                left.remove(i)
                right.remove(j)
                renames.append((name, "device", i.name, j.name))
        # A net is only renamed when it maps one to one on every pin of every device.
        fwd, back = {}, {}
        for i, j in pairs:
            if len(i.nodes) == len(j.nodes):
                for u, v in zip(i.nodes, j.nodes):
                    fwd.setdefault(u, set()).add(v)
                    back.setdefault(v, set()).add(u)
        renamed = {}
        for u, vs in fwd.items():
            v = next(iter(vs))
            if len(vs) == 1 and u != v and back[v] == set([u]) and u not in b.ports and v not in a.ports:
                if u not in back and v not in fwd:
                    renamed[u] = v
                    renames.append((name, "net", u, v))
        for i in left:
            changes.append((name, "removed", i.name, "%s (%s)" % (i.model, " ".join(i.nodes))))
        for j in right:
            changes.append((name, "added", j.name, "%s (%s)" % (j.model, " ".join(j.nodes))))
        for i, j in pairs:
            if i.model != j.model:
                changes.append((name, "model", i.name, "%s -> %s" % (i.model, j.model)))
            if len(i.nodes) != len(j.nodes):
                changes.append((name, "wiring", i.name, "%d pins -> %d pins" % (len(i.nodes), len(j.nodes))))
            else:
                for k, (u, v) in enumerate(zip(i.nodes, j.nodes)):
                    if renamed.get(u, u) != v:
                        changes.append((name, "wiring", i.name, "%s: %s -> %s" % (_pin(new, old, i, k), u, v)))
            for p in sorted(set(i.params) | set(j.params)):
                if p in skip:
                    continue
                u, v = i.params.get(p), j.params.get(p)
                if u is None or v is None or not same_value(u, v):
                    changes.append((name, "size", i.name, "%s: %s -> %s" % (p, u or "not set", v or "not set")))
        for k in sorted(set(a.setup) | set(b.setup)):
            if k not in a.setup or k not in b.setup:
                changes.append((name, "setup", k, "added" if k in b.setup else "removed"))
                continue
            for p in sorted(set(a.setup[k]) | set(b.setup[k])):
                u, v = a.setup[k].get(p), b.setup[k].get(p)
                if u is None or v is None or not same_value(u, v):
                    changes.append((name, "setup", k, "%s: %s -> %s" % (p, u or "not set", v or "not set")))
        for p in sorted(set(a.params) | set(b.params)):
            u, v = a.params.get(p), b.params.get(p)
            if u is None or v is None or not same_value(u, v):
                changes.append((name, "parameter", p, "%s -> %s" % (u or "not set", v or "not set")))
    return changes, renames


def _pin(new, old, inst, k):
    sub = old.get(inst.model) or new.get(inst.model)
    if sub and k < len(sub.ports):
        return sub.ports[k]
    if len(inst.nodes) == 4:
        return ("drain", "gate", "source", "bulk")[k]
    return "pin %d" % (k + 1)


def report(path_a, path_b, ignore=(), derived=False):
    skip = set(ignore) if derived else set(ignore) | DERIVED
    changes, renames = compare(read(path_a), read(path_b), skip)
    if not changes:
        print("Same circuit." + (" Only names differ." if renames else ""))
    last = None
    rows = []
    for sub, kind, name, text in changes:
        rows.append((sub if sub != last else "", kind, name, text))
        last = sub
    if rows:
        table.show(rows, ["cell", "what", "name", "change"])
    if renames:
        print("\nRenamed, no electrical change: " +
              ", ".join("%s -> %s" % (r[2], r[3]) for r in renames[:12]) +
              (" and %d more" % (len(renames) - 12) if len(renames) > 12 else ""))
    return len(changes)

"""Read Spectre, SPICE and CDL netlists and say what really changed between two of them."""
import re

from atb import table, units

TOP = "(top level)"


class Inst(object):
    def __init__(self, name, model, nodes, params, line, pins=None):
        self.name, self.model, self.nodes, self.params, self.line = name, model, nodes, params, line
        self.pins = pins          # pin names, when the netlist gives them


class Sub(object):
    def __init__(self, name, ports, lang, shared):
        self.name, self.ports, self.lang, self.insts, self.params = name, ports, lang, {}, {}
        self.setup = {}           # everything else: analyses, options, models, included files
        self.globals = shared     # nets that mean the same everywhere; one set for the whole netlist

    def add(self, inst):
        key, k = inst.name, 1
        while key in self.insts:  # the same name in two branches of an if
            k += 1
            key = "%s (%d)" % (inst.name, k)
        inst.name = key
        self.insts[key] = inst

    def note(self, key, params, text=""):
        entry = self.setup.setdefault(key, {})
        entry.update(params)
        if text:                  # one file can be included with several sections
            entry["arguments"] = (entry.get("arguments", "") + " " + text).strip()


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


def _params(text, lower=False):
    found = {}

    def keep(m):
        found[m.group(1).lower() if lower else m.group(1)] = m.group(2).strip()
        return " "
    return _PARAM.sub(keep, text), found


_ANALYSES = set("options info dc ac tran noise pz pss pac pnoise pxf psp pstb qpss qpac qpnoise stb sp xf hb hbac "
                "hbnoise hbsp hbstb hbxf envlp montecarlo sweep alter altergroup set shell check checklimit dcmatch "
                "acmatch sens".split())
_STATEMENTS = set("ic nodeset model library section endsection endlibrary statistics real if else return function "
                  "paramset assert".split())
_PRIMITIVE = {"R": "resistor", "C": "capacitor", "L": "inductor", "V": "vsource", "I": "isource",
              "E": "vcvs", "G": "vccs", "F": "cccs", "H": "ccvs"}


def _spectre(s, stack, subs, shared, number):
    s = re.sub(r"(^|\s)//.*", "", s).strip()                 # not the // inside a path
    if not s or s in ("{", "}"):
        return
    here = stack[-1]
    m = re.match(r"(?:inline\s+)?subckt\s+(\S+)\s*(.*)", s)
    if m:
        rest, params = _params(m.group(2))
        ports = _clean(rest).replace("(", " ").replace(")", " ").split()
        stack.append(subs.setdefault(m.group(1), Sub(m.group(1), ports, "spectre", shared)))
        return
    word = s.split()[0]
    if word == "ends":
        if len(stack) > 1:
            stack.pop()
        return
    if word == "parameters":
        here.params.update(_params(s[10:])[1])
        return
    if word == "global":
        shared.update(_clean(s).split()[1:])
        return
    if word == "save":                                      # what is stored does not change the circuit
        return
    m = re.match(r"(include|ahdl_include)\s+\"?([^\"\s]+)\"?\s*(.*)", s)
    if m:
        here.note("%s %s" % (m.group(1), m.group(2)), {}, _params(m.group(3))[1].get("section", ""))
        return
    m = re.match(r"((?:\\.|[^\s(\\])+)\s*\(((?:\\.|[^()=\\])*)\)\s*([^\s{]+)\s*(.*)$", s)
    if m and word not in _STATEMENTS:
        _, params = _params(m.group(4))
        here.add(Inst(_clean(m.group(1)), m.group(3), _clean(m.group(2)).split(), params, number))
        return
    body, params = _params(s)
    f = _clean(body).split()
    if word not in _STATEMENTS and len(f) >= 2 and f[1] in _ANALYSES:
        here.note("%s %s" % (f[1], f[0]), params, " ".join(f[2:]))
    elif word not in _STATEMENTS and len(f) >= 3 and "{" not in s:
        here.add(Inst(f[0], f[-1], f[1:-1], params, number))     # parentheses are optional in Spectre
    elif f:
        here.note(" ".join(f), params)                      # unknown: never drop it silently


def _spice(s, stack, subs, shared, number):
    here = stack[-1]
    low = s.lower()
    if s[0] == ".":
        word = low.split()[0]
        rest = s[len(word):].strip()
        if word == ".subckt":
            ports, params = _params(rest, True)
            f = [x for x in _clean(ports).split() if x != "/" and x.lower() != "params:"]
            if f:
                sub = subs.setdefault(f[0], Sub(f[0], f[1:], "spice", shared))
                sub.params.update(params)
                stack.append(sub)
        elif word == ".ends":
            if len(stack) > 1:
                stack.pop()
        elif word in (".param", ".params"):
            here.params.update(_params(rest, True)[1])
        elif word == ".global":
            shared.update(_clean(rest).split())
        elif word not in (".end", ".save", ".print", ".plot", ".probe"):
            body, params = _params(rest, True)
            f = body.split()
            named = word in (".model", ".lib", ".include", ".inc", ".ic", ".nodeset", ".measure", ".meas") and f
            here.note(" ".join([word] + (f[:1] if named else [])), params, " ".join(f[1:] if named else f))
        return
    if not s[0].isalpha():
        here.note(s, {})
        return
    if re.search(r"\s\$PINS\s", s, re.I):                      # CDL: XI0 inv $PINS A=a Y=b
        before, after = re.split(r"\s\$PINS\s", s, maxsplit=1, flags=re.I)
        f = before.split()
        pins = _params(after.split(" $")[0], True)[1]
        if len(f) >= 2:
            names = sorted(pins)
            here.add(Inst(_clean(f[0]), f[-1], [_clean(pins[n]) for n in names], {}, number, names))
            return
    model = re.search(r"\$\[(\S+)\]", s)
    dollars = dict(re.findall(r"\$(\w+)=(\S+)", s))            # CDL keeps some sizes here: $W=1u $SUB=vss
    body, params = _params(re.split(r"\s\$", s)[0], True)
    params.update({k.lower(): v for k, v in dollars.items() if k.lower() not in ("x", "y", "d")})
    f = [x for x in _clean(body).split() if x != "/"]
    kind = s[0].upper()
    fixed = {"M": 4, "R": 2, "C": 2, "L": 2, "D": 2, "V": 2, "I": 2, "E": 4, "G": 4, "F": 2, "H": 2}.get(kind)
    if fixed and len(f) > fixed:
        nodes, rest = f[1:1 + fixed], f[1 + fixed:]
        name = _PRIMITIVE.get(kind, "")
        if model:
            name = model.group(1)
        elif rest and kind in "MDRCL" and units.spice(rest[0]) is None:
            name = rest.pop(0)
        if rest:
            params["value"] = " ".join(rest)
    elif len(f) >= 3:
        nodes, name = (f[1:], model.group(1)) if model else (f[1:-1], f[-1])
    else:
        here.note(s, {})
        return
    here.add(Inst(f[0], name, nodes, params, number))


def _clean(text):
    return text.replace("\\", "")


def read(path):
    lines = _logical_lines(path)
    spectre = not any(l.lstrip().lower().startswith(".subckt") for _, l in lines) and \
        any(re.match(r"\s*(simulator\s+lang\s*=\s*spectre|(inline\s+)?subckt\s|\S+\s*\()", l) for _, l in lines)
    shared = set(["0"])
    subs = {TOP: Sub(TOP, [], "spectre" if spectre else "spice", shared)}
    stack = [subs[TOP]]
    for number, line in lines:
        s = line.strip()
        m = re.match(r"simulator\s+lang\s*=\s*(\w+)", s, re.I)
        if m:
            spectre = m.group(1).lower() == "spectre"
        elif spectre:
            _spectre(s, stack, subs, shared, number)
        else:
            _spice(s, stack, subs, shared, number)
    if not any(x.insts or x.setup for x in subs.values()):
        raise ValueError("%s: no devices found; is it a Spectre, SPICE or CDL netlist?" % path)
    top = subs[TOP]
    if not (top.insts or top.setup or top.params) and len(subs) > 1:
        del subs[TOP]
    return subs


def same_value(a, b, lang_a="spectre", lang_b="spectre"):
    if a == b and lang_a == lang_b:
        return True
    number = {"spectre": units.si, "spice": units.spice}
    strip = "'\"{}() "
    x, y = number[lang_a](a.strip(strip)), number[lang_b](b.strip(strip))
    if x is None or y is None:
        a, b = [re.sub(r"[\s'\"{}]", "", v) for v in (a, b)]
        return a == b or (lang_a == lang_b == "spice" and a.lower() == b.lower())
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
        fixed = a.globals | b.globals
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
            if u in fixed or v in fixed or u.endswith("!") or v.endswith("!"):
                continue                  # a supply or ground is never "just renamed"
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
            if i.pins != j.pins:
                changes.append((name, "wiring", i.name, "pins %s -> %s" % (" ".join(i.pins or ["by order"]),
                                                                         " ".join(j.pins or ["by order"]))))
            elif len(i.nodes) != len(j.nodes):
                changes.append((name, "wiring", i.name, "%d pins -> %d pins" % (len(i.nodes), len(j.nodes))))
            else:
                for k, (u, v) in enumerate(zip(i.nodes, j.nodes)):
                    if renamed.get(u, u) != v:
                        changes.append((name, "wiring", i.name, "%s: %s -> %s" % (_pin(new, old, i, k), u, v)))
            for p in sorted(set(i.params) | set(j.params)):
                if p.lower() in skip:
                    continue
                u, v = i.params.get(p), j.params.get(p)
                if u is None or v is None or not same_value(u, v, a.lang, b.lang):
                    changes.append((name, "size", i.name, "%s: %s -> %s" % (p, u or "not set", v or "not set")))
        for k in sorted(set(a.setup) | set(b.setup)):
            if k not in a.setup or k not in b.setup:
                changes.append((name, "setup", k, "added" if k in b.setup else "removed"))
                continue
            for p in sorted(set(a.setup[k]) | set(b.setup[k])):
                u, v = a.setup[k].get(p), b.setup[k].get(p)
                if u is None or v is None or not same_value(u, v, a.lang, b.lang):
                    changes.append((name, "setup", k, "%s%s -> %s" % ("" if p == "arguments" else p + ": ",
                                                                     u or "not set", v or "not set")))
        for p in sorted(set(a.params) | set(b.params)):
            u, v = a.params.get(p), b.params.get(p)
            if u is None or v is None or not same_value(u, v, a.lang, b.lang):
                changes.append((name, "parameter", p, "%s -> %s" % (u or "not set", v or "not set")))
    return changes, renames


def _pin(new, old, inst, k):
    if inst.pins:
        return inst.pins[k]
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

"""A small interpreter for the part of Cadence SKILL that skills/virtuoso-pointer/atb_show.il uses, with stub windows.

There is no Virtuoso on the machine that runs the tests. This runs the real file and records what it draws. It is
strict on purpose: anything outside the subset, an attribute that no database object has, a wrong number of
arguments and a variable that was not declared are errors, not guesses. The argument counts are those of Cadence's
reference. It cannot prove that Virtuoso's own functions behave as the stubs do; atbShowTest() is there for that.
"""
import os
import re

TOKEN = re.compile(r'''\s+|;[^\n]*|(?P<str>"(?:[^"\\]|\\.)*")|(?P<num>\d+\.\d+|\d+)|(?P<key>[?@][A-Za-z]\w*)
    |(?P<id>[A-Za-z_]\w*)|(?P<op>->|~>|\?(?![A-Za-z])|\.(?=[A-Za-z])|==|!=|<=|>=|&&|\|\||[-+*/<>=!:'()])''', re.X)
ATTRIBUTES = set("libName cellName viewName cellView displayCellView cellViewType bBox instances nets shapes name figs "
                 "term pins fig objType points enable modifiedButNotSaved layerName width dimmingOn dimmingScope "
                 "dimmingIntensity".split())
LEVELS = [["="], [":"], ["||"], ["&&"], ["==", "!="], ["<", "<=", ">", ">="], ["+", "-"], ["*", "/"]]


class SkillError(Exception):
    pass


class Return(Exception):
    pass


class Sym(str):
    pass


class Obj(object):
    """A database object, a window or a highlight set."""

    def __init__(self, **kw):
        self.__dict__.update(kw)


def tokenize(text):
    out, i = [], 0
    while i < len(text):
        m = TOKEN.match(text, i)
        if not m:
            raise SkillError("cannot read: %r" % text[i:i + 30])
        if m.lastgroup:
            out.append((m.lastgroup, m.group(), i > 0 and text[i - 1].isspace()))
        i = m.end()
    return out


class Parser(object):
    def __init__(self, text):
        self.t, self.i = tokenize(text), 0

    def peek(self, k=0):
        return self.t[self.i + k] if self.i + k < len(self.t) else (None, None, True)

    def take(self, op=None):
        tok = self.peek()
        if op and tok[1] != op:
            raise SkillError("expected %s, found %r near token %d" % (op, tok[1], self.i))
        self.i += 1
        return tok

    def program(self):
        out = []
        while self.peek()[0]:
            out.append(self.expr())
        return out

    def expr(self, level=0):
        if level == len(LEVELS):
            return self.unary()
        left = self.expr(level + 1)
        while self.peek()[0] == "op" and self.peek()[1] in LEVELS[level]:
            if self.peek()[1] == "-" and self.peek()[2] and not self.peek(1)[2]:
                break                         # 'a -b' is two things, 'a - b' and 'a-b' are one
            op = self.take()[1]
            right = self.expr(level if op == "=" else level + 1)
            left = ("op", op, left, right)
        return left

    def unary(self):
        if self.peek()[1] == "!" and self.peek()[0] == "op":
            self.take()
            return ("not", self.unary())
        if self.peek()[1] == "-" and self.peek()[0] == "op":
            self.take()
            return ("op", "-", ("const", 0), self.unary())
        node = self.atom()
        while self.peek()[1] in ("->", "~>") and self.peek()[0] == "op":
            op = self.take()[1]
            node = ("get", op, node, self.take()[1])
        if self.peek()[1] == "." and node == ("var", "errset"):      # errset.errset, what went wrong last
            self.take(".")
            self.take("errset")
            return ("why",)
        return node

    def items(self):
        self.take("(")
        out = []
        while self.peek()[1] != ")" or self.peek()[0] != "op":
            if self.peek()[0] is None:
                raise SkillError("a parenthesis is not closed")
            out.append(self.expr())
        self.take(")")
        return out

    def atom(self):
        kind, text, _ = self.peek()
        if kind == "str":
            self.take()
            return ("const", re.sub(r"\\(.)", lambda m: {"n": "\n"}.get(m.group(1), m.group(1)), text[1:-1]))
        if kind == "num":
            self.take()
            return ("const", float(text) if "." in text else int(text))
        if kind == "key":
            self.take()
            return ("key", text)
        if kind == "id":
            self.take()
            if self.peek()[1] == "(" and self.peek()[0] == "op":
                if self.peek()[2]:
                    return ("var", text)          # 'f (x)' is not a call
                return ("call", text, self.items())
            return ("var", text)
        if text == "'":
            self.take()
            if self.peek()[1] == "(":
                return ("const", [self.quoted(x) for x in self.items()])
            return ("const", Sym(self.take()[1]))
        if text == "(":
            items = self.items()
            return items[0] if len(items) == 1 and items[0][0] in ("op", "not") else ("raw", items)
        raise SkillError("unexpected %r" % (text,))

    def quoted(self, node):
        if node[0] == "const":
            return node[1]
        raise SkillError("only constants in a quoted list")


def fmt(form, args):
    args = list(args)

    def one(m):
        if m.group(2) == "%":
            return "%"
        v = args.pop(0)
        if m.group(2) == "L":
            return show(v)
        if m.group(2) == "s" and not isinstance(v, str):
            raise SkillError("%%s wants a string, got %r" % (v,))
        if m.group(2) == "f" and not isinstance(v, float):
            raise SkillError("%%f wants a floating-point number, got %r" % (v,))
        if m.group(2) == "d" and not isinstance(v, int):
            raise SkillError("%%d wants an integer, got %r" % (v,))
        return ("%" + m.group(1) + m.group(2)) % v
    out = re.sub(r"%([-\d.]*)([a-zA-Z%])", one, form)
    if args:
        raise SkillError("too many arguments for %r" % form)
    return out


def show(v):
    if v is None:
        return "nil"
    if v is True:
        return "t"
    if isinstance(v, str):
        return v if type(v) is Sym else '"%s"' % v
    if isinstance(v, list):
        return "(" + " ".join(show(x) for x in v) + ")"
    return str(v)


class Skill(object):
    def __init__(self):
        self.scopes, self.funcs, self.out, self.why = [{"t": True, "nil": None}], {}, [], None
        num = (int, float)
        self.builtin = {
            "list": lambda *a: list(a) or None, "cons": lambda a, b: [a] + (b or []),
            "car": lambda x: self.nth(0, x), "cdr": lambda x: self.items(x)[1:] or None,
            "cadr": lambda x: self.nth(1, x), "caddr": lambda x: self.nth(2, x), "nth": self.nth,
            "length": lambda x: len(self.items(x)), "reverse": lambda x: self.items(x)[::-1] or None,
            "append": lambda a, b: ((a or []) + (b or [])) or None,
            "member": lambda x, l: next((l[i:] for i in range(len(l or [])) if l[i] == x), None),
            "equal": lambda a, b: a == b or None,
            "listp": lambda x: x is None or isinstance(x, list) or None, "stringp": lambda x: type(x) is str or None,
            "symbolp": lambda x: x is None or x is True or isinstance(x, str) and type(x) is not str or None,
            "numberp": lambda x: (isinstance(x, num) and not isinstance(x, bool)) or None,
            "min": lambda *a: min(a), "max": lambda *a: max(a), "abs": abs,
            "xCoord": lambda p: self.point(p)[0], "yCoord": lambda p: self.point(p)[1],
            "fixp": lambda x: (isinstance(x, int) and not isinstance(x, bool)) or None,
            "rexMatchp": lambda p, s: bool(re.search(p, self.text(s))) or None,
            "strcat": lambda *a: "".join(self.text(x) for x in a), "strlen": lambda s: len(self.text(s)),
            "strncmp": lambda a, b, n: (self.text(a)[:n] > self.text(b)[:n]) - (a[:n] < b[:n]),
            "substring": lambda s, i, n=None: (self.text(s)[i - 1:] if n is None else s[i - 1:i - 1 + n]) or None,
            "parseString": lambda s, seps: [
                x for x in re.split("[" + re.escape(seps) + "]", self.text(s)) if x] or None,
            "buildString": lambda l, sep=" ": sep.join(self.text(x) for x in self.items(l)),
            "sprintf": lambda port, f, *a: fmt(f, a), "printf": lambda f, *a: self.out.append(fmt(f, a)) or True,
            "error": self.error, "makeTable": lambda name, default: Table(default),
            "arrayref": lambda t, k: t.get(k), "setarray": lambda t, k, v: t.set(k, v),
            "boundp": lambda s: any(s in d for d in self.scopes) or None,
            "funcall": lambda f, *a: self.apply(f, a, {}),
            "apply": lambda f, l: self.apply(self.funcs.get(f) or self.builtin[f], self.items(l), {}),
            "mapcar": lambda f, l: [self.apply((self.funcs.get(f) or self.builtin[f]) if isinstance(f, Sym) else f, [x], {})
                                    for x in self.items(l)] or None,
            "sqrt": lambda x: float(x) ** 0.5, "get_pname": self.pname, "isFile": lambda p: os.path.isfile(p) or None,
            "isCallable": lambda s: (s in self.funcs or s in self.builtin and s not in getattr(self, "missing", ())) or None,
            "get": lambda x, name: self.get("->", x, name), "putprop": self.putprop,
            "getVersion": lambda: "@(#)$CDS: virtuoso version IC23.1-64b",
        }

    @staticmethod
    def pname(s):
        if type(s) is not Sym:
            raise SkillError("a symbol is needed, got %r" % (s,))
        return str(s)

    @staticmethod
    def putprop(x, value, name):
        if not isinstance(x, Obj):
            raise SkillError("cannot set %s" % name)
        setattr(x, name, value)
        return value

    @staticmethod
    def text(x):
        if type(x) is not str:
            raise SkillError("a string is needed, got %r" % (x,))
        return x

    @staticmethod
    def items(x):
        if x is not None and not isinstance(x, list):
            raise SkillError("a list is needed, got %r" % (x,))
        return x or []

    def nth(self, n, x):
        return self.items(x)[n] if n < len(self.items(x)) else None

    def point(self, p):
        if len(self.items(p)) != 2 or not all(isinstance(c, (int, float)) for c in p):
            raise SkillError("a point is needed, got %r" % (p,))
        return p

    @staticmethod
    def error(f, *a):
        raise SkillError(fmt(f, a))

    def load(self, text):
        for node in Parser(text).program():
            self.eval(node)

    def run(self, text):
        nodes, value = Parser(text).program(), None
        for node in nodes:
            value = self.eval(node)
        return value

    def lookup(self, name):
        for d in reversed(self.scopes):
            if name in d:
                return d[name]
        raise SkillError("unbound variable %s" % name)

    def assign(self, node, value):
        if node[0] == "var":
            for d in reversed(self.scopes):
                if node[1] in d:
                    d[node[1]] = value
                    return value
            if len(self.scopes) > 1:
                raise SkillError("the variable %s is not declared" % node[1])
            self.scopes[0][node[1]] = value
        elif node[0] == "get":
            target = self.eval(node[2])
            if isinstance(target, list) and target[:1] == [None]:
                for i in range(1, len(target), 2):
                    if target[i] == node[3]:
                        target[i + 1] = value
                        return value
                target += [Sym(node[3]), value]
            elif isinstance(target, Obj):
                setattr(target, node[3], value)
            else:
                raise SkillError("cannot set %s" % node[3])
        else:
            raise SkillError("cannot assign")
        return value

    def get(self, op, x, name):
        if x is None:
            return None
        if isinstance(x, list):
            if x[:1] == [None]:
                return next((x[i + 1] for i in range(1, len(x), 2) if x[i] == name), None)
            if op == "~>":
                return [self.get(op, y, name) for y in x]
            raise SkillError("-> on a list")
        if isinstance(x, Obj):
            if name == "?":
                return [Sym(n) for n in sorted(vars(x))]
            if name not in ATTRIBUTES and name not in getattr(x, "more", ()):
                raise SkillError("no database object has %s" % name)
            return getattr(x, name, None)
        raise SkillError("no attributes on %r" % (x,))

    def body(self, nodes):
        value = None
        for n in nodes:
            value = self.eval(n)
        return value

    def scoped(self, names, nodes):
        self.scopes.append(names)
        try:
            return self.body(nodes)
        finally:
            self.scopes.pop()

    def apply(self, f, args, keys):
        if callable(f):
            try:
                return f(*args, **keys)
            except TypeError as e:
                raise SkillError("wrong arguments: %s" % e)
        params, nodes = f
        names, args, named = {}, list(args), False
        for p in params:
            if p == ("key", "@key"):
                named = True
                continue
            name, default = (p[1], None) if p[0] == "var" else (p[1][0][1], p[1][1])
            if named:
                names[name] = keys.pop(name) if name in keys else self.eval(default) if default else None
            elif args:
                names[name] = args.pop(0)
            else:
                raise SkillError("too few arguments")
        if args or keys:
            raise SkillError("unknown arguments %r %r" % (args, keys))
        return self.scoped(names, nodes)

    def eval(self, node):
        kind = node[0]
        if kind == "const":
            return node[1]
        if kind == "var":
            return self.lookup(node[1])
        if kind == "why":
            return self.why
        if kind == "not":
            return None if self.eval(node[1]) is not None else True
        if kind == "get":
            return self.get(node[1], self.eval(node[2]), node[3])
        if kind == "op":
            return self.infix(*node[1:])
        if kind == "call":
            special = getattr(self, "do_" + node[1], None)
            if special:
                return special(node[2])
            args, keys, items = [], {}, list(node[2])
            while items:
                x = items.pop(0)
                if x[0] == "key":
                    keys[x[1][1:]] = self.eval(items.pop(0))
                else:
                    args.append(self.eval(x))
            f = self.funcs.get(node[1]) or self.builtin.get(node[1])
            if f is None:
                raise SkillError("undefined function %s" % node[1])
            return self.apply(f, args, keys)
        raise SkillError("cannot evaluate %r" % (node,))

    def infix(self, op, a, b):
        if op == "=":
            return self.assign(a, self.eval(b))
        if op in ("&&", "||"):
            x = self.eval(a)
            return x if (x is None) == (op == "&&") else self.eval(b)
        x, y = self.eval(a), self.eval(b)
        if op == ":":
            return [x, y]
        if op in ("==", "!="):
            return (x == y) == (op == "==") or None
        if not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in (x, y)):
            raise SkillError("%s wants numbers, got %r and %r" % (op, x, y))
        if op == "/":
            return x // y if isinstance(x, int) and isinstance(y, int) else x / float(y)
        return {"+": lambda: x + y, "-": lambda: x - y, "*": lambda: x * y, "<": lambda: x < y or None,
                ">": lambda: x > y or None, "<=": lambda: x <= y or None, ">=": lambda: x >= y or None}[op]()

    # special forms
    def do_procedure(self, n):
        self.funcs[n[0][1]] = (n[0][2], n[1:])

    def do_lambda(self, n):
        return (n[0][1], n[1:])

    def do_let(self, n):
        names = {}
        for v in n[0][1]:
            if v[0] == "var":
                names[v[1]] = None
            else:
                names[v[1][0][1]] = self.eval(v[1][1])
        return self.scoped(names, n[1:])

    def do_if(self, n):
        if len(n) > 3 or any(x in (("var", "then"), ("var", "else")) for x in n):
            raise SkillError("write if(test a b)")
        return self.eval(n[1]) if self.eval(n[0]) is not None else self.eval(n[2]) if len(n) > 2 else None

    def do_when(self, n):
        return self.body(n[1:]) if self.eval(n[0]) is not None else None

    def do_while(self, n):
        while self.eval(n[0]) is not None:
            self.body(n[1:])
        return True

    def do_unless(self, n):
        return self.body(n[1:]) if self.eval(n[0]) is None else None

    def do_cond(self, n):
        for clause in n:
            value = self.eval(clause[1][0])
            if value is not None:
                return self.body(clause[1][1:]) if len(clause[1]) > 1 else value

    def do_foreach(self, n):
        items = self.eval(n[1])
        for x in items.keys() if isinstance(items, Table) else list(items or []):
            self.scoped({n[0][1]: x}, n[2:])
        return items

    def do_setof(self, n):
        return [x for x in self.eval(n[1]) or [] if self.scoped({n[0][1]: x}, n[2:]) is not None] or None

    def do_exists(self, n):
        items = self.eval(n[1]) or []
        return next((items[i:] for i in range(len(items)) if self.scoped({n[0][1]: items[i]}, n[2:]) is not None), None)

    def do_errset(self, n):
        depth = len(self.scopes)
        self.why = None
        try:
            return [self.eval(n[0])]
        except SkillError as e:
            assert len(self.scopes) == depth
            self.why = ["error", 0, True, None, ["*Error* " + str(e)]]
            return None


class Table(object):
    def __init__(self, default):
        self.default, self.d = default, {}

    def get(self, k):
        return self.d.get(k, self.default)

    def set(self, k, v):
        self.d[k] = v
        return v

    def keys(self):
        return list(self.d)


class Virtuoso(Skill):
    """Stub windows. sets: live highlight sets; missing: functions that fail; raised: windows brought to the front."""

    def __init__(self, path):
        Skill.__init__(self)
        self.windows, self.current, self.sets, self.missing, self.colours = [], None, [], set(), range(10)
        self.raised = []
        layers = [(m, p) for m in ("M1", "V1", "M2") for p in ("drawing", "pin")] + [("y1", "drawing")]
        self.tech = Obj(layers=layers, visible=set(layers) - {("V1", "pin")})
        api = {
            "hiGetWindowList": lambda: list(self.windows) or None, "hiGetCurrentWindow": lambda: self.current,
            "geGetEditCellView": lambda w: getattr(w, "edited", None) or w.cellView, "hiGetViewBBox": lambda w: w.view,
            "geEditToWindowPoint": lambda w, p: [self.point(p)[0] + w.at[0], p[1] + w.at[1]],
            "techGetTechFile": lambda cv: self.tech, "leGetValidLayerList": lambda tech: [list(l) for l in tech.layers],
            "leIsLayerVisible": lambda l, tech: tuple(l) in tech.visible or None,
            "leSetLayerVisible": lambda l, on, tech: self.layer(tuple(l), on, tech),
            "hiWindowSaveImage": self.picture,
            "hiRedraw": lambda w: True, "hiRaiseWindow": lambda w: self.raised.append(w) or True,
            "hiZoomIn": lambda w, box: setattr(w, "view", box) or True,
            "dbFindAnyInstByName": lambda cv, name: next((i for i in cv.instances or [] if i.name == name), None),
            "dbFindNetByName": lambda cv, name: next((n for n in cv.nets or [] if n.name == name), None),
            "dbFindMemInstByName": self.member, "dbGetSigNameMemNets": self.bus,
            "geCreateHilightSet": self.create, "geDeleteHilightSet": self.delete,
            "geAddHilightRectangle": lambda s, box: self.add(s, "rect", [self.point(p) for p in self.items(box)]),
            "geAddHilightLine": lambda s, pts: self.add(s, "line", [self.point(p) for p in self.items(pts)]),
            "geAddHilightFig": lambda s, f, whole=None: self.add(s, "fig", f),
            "geAddHilightLabel": lambda s, at, text, just, orient, font, h, draft, bar=None:
                self.add(s, "text", self.point(at), self.text(text), h),
        }
        for name, f in api.items():
            self.builtin[name] = self.guard(name, f)
        with open(path) as fh:
            self.load(fh.read())

    @staticmethod
    def layer(l, on, tech):
        (tech.visible.discard if on is None else tech.visible.add)(l)
        return True

    @staticmethod
    def picture(target, path, format):
        with open(path, "w") as f:
            f.write(format)
        return True

    def add(self, s, kind, *what):
        if s not in self.sets or what[0] is None:
            raise SkillError("a highlight set and a %s are needed, got %r, %r" % (kind, s, what[0]))
        s.items.append((kind,) + what)
        return True

    def guard(self, name, f):
        def call(*a, **k):
            if name in self.missing:
                raise SkillError("undefined function %s" % name)
            return f(*a, **k)
        return call

    @staticmethod
    def bits(name):
        """D<3:0> is ("D", [3, 2, 1, 0]), D<2> is ("D", [2]), D is ("D", None)."""
        m = re.match(r"(.*)<(\d+)(?::(\d+))?>$", name)
        if not m:
            return name, None
        a, b = int(m.group(2)), int(m.group(3) or m.group(2))
        return m.group(1), list(range(a, b + (1 if b >= a else -1), 1 if b >= a else -1))

    def member(self, cv, name):
        base, bits = self.bits(name)
        for i in cv.instances or []:
            b, have = self.bits(i.name)
            if i.name == name or bits and len(bits) == 1 and b == base and bits[0] in (have or []):
                return [i, have.index(bits[0]) if bits else 0]

    def bus(self, cv, name):
        base, bits = self.bits(name)
        return [[n.name, 0] for n in cv.nets or [] if bits and n.name != name and self.bits(n.name)[0] == base
                and bits[0] in (self.bits(n.name)[1] or [])] or None

    def create(self, cv, lpp, private=None):
        if int(lpp[0][1:]) not in self.colours:
            return None
        s = Obj(cellView=cv, layer=lpp[0], items=[], enable=None)
        self.sets.append(s)
        return s

    def delete(self, s):
        if s not in self.sets:
            raise SkillError("the highlight set is gone")
        self.sets.remove(s)
        return True

    def open(self, cell, view, instances=(), nets=(), box=((0, 0), (10, 10))):
        cv = Obj(libName="lib", cellName=cell, viewName=view, bBox=[list(p) for p in box], modifiedButNotSaved=None,
                 cellViewType={"layout": "maskLayout", "symbol": "schematicSymbol"}.get(view, "schematic"), shapes=None,
                 instances=[Obj(name=n, bBox=[[x, y], [x + 1, y + 1]], libName="lib", cellName=m)
                            for n, x, y, m in instances] or None)
        cv.nets = [Obj(name=n, figs=list(figs) or None, term=None) for n, figs in nets] or None
        w = Obj(cellView=cv, displayCellView=cv, view=[[0, 0], [100, 100]], edited=None, at=(0, 0), dimmingOn=None,
                dimmingScope="none", dimmingIntensity=50)
        self.windows.append(w)
        return w

    @staticmethod
    def edit_in_place(w, cv, at):
        """As Virtuoso IC25.1 does it: while a cell is edited in place, the window's cellView is the edited cell, and
        only displayCellView is still the cell that the window shows and counts its coordinates in."""
        w.edited, w.cellView, w.at = cv, cv, at


def wire(*points):
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    return Obj(objType="line", points=[list(p) for p in points], bBox=[[min(xs), min(ys)], [max(xs), max(ys)]])


def metal(x0, y0, x1, y1, layer="M1"):
    return Obj(objType="rect", bBox=[[x0, y0], [x1, y1]], layerName=layer)

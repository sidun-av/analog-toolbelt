"""Results exported from ADE (Explorer, Assembler, XL) as CSV: margins, worst corners, what moved."""
import csv
import re

from atb import table, units


class Result(object):
    """One output of one test: its spec and a value for every corner or sweep point."""

    def __init__(self, test, name):
        self.test, self.name, self.spec, self.values, self.status = test, name, "", {}, {}
        self.missing = []            # points with an empty cell
        self.unit, self.own_specs = "", {}       # own_specs: corners that override the spec

    def limit(self, point):
        return limits(self.own_specs.get(point) or self.spec)


class Run(object):
    def __init__(self):
        self.results = {}       # (test, output) -> Result
        self.conditions = {}    # point -> {parameter: value}


def read(path):
    with open(path, newline="", encoding="utf-8-sig", errors="replace") as fh:
        rows = [[c.strip() for c in r] for r in csv.reader(fh)]
    run, head, columns, spec_of = Run(), None, {}, {}
    corner_params, params, name_column, split = [], {}, 1, []
    for row in rows:
        low = [c.lower() for c in row]
        if "output" in low and ("test" in low or "nominal" in low):
            head = {c: i for i, c in reversed(list(enumerate(low)))}
            fixed = ("point", "test", "output", "spec", "weight", "pass/fail", "min", "max", "", "unit", "units",
                     "corner")
            columns = {i: row[i] for i, c in enumerate(low) if c not in fixed and not c.endswith(" spec")}
            spec_of = {row[i]: low.index(c + " spec") for i, c in enumerate(low) if c + " spec" in low}
            continue
        if head is None:
            if "Parameter" in row[:4]:
                corner_params, name_column = [row], row.index("Parameter")
            elif corner_params and len(row) > name_column + 1 and row[name_column]:
                corner_params.append(row)
            continue
        if row and row[0].startswith("Parameters:"):
            params = dict(p.strip().split("=", 1) for p in row[0][11:].split(",") if "=" in p)
            continue
        if len(row) <= head["output"] or not row[head["output"]]:
            continue

        def cell(name):
            i = head.get(name)
            return row[i] if i is not None and i < len(row) else ""
        name, point = cell("output"), cell("point")
        key = (cell("test"), name)
        numbers, own, empty = {}, {}, []
        judged = bool(cell("spec")) or any(i < len(row) and units.si(row[i]) is not None for i in columns)
        for i, corner in columns.items():
            text = row[i] if i < len(row) else ""
            v = units.si(text)
            failed = bool(text) and v is None and (judged or "err" in text.lower())
            where = "%s %s" % (point, corner) if point and len(columns) > 1 else point or corner
            if v is None and not failed:
                if judged and not text and corner.lower() != "nominal":
                    empty.append(where)
                continue
            if point and params:
                run.conditions.setdefault(where, {}).update(params)
            if where != corner:
                split.append((where, corner))
            j = spec_of.get(corner)
            if j is not None and j < len(row) and row[j]:
                own[where] = row[j]
            numbers[where] = float("nan") if failed else v
        if not numbers and not cell("spec"):
            continue
        r = run.results.setdefault(key, Result(*key))
        r.values.update(numbers)
        r.own_specs.update(own)
        if numbers:
            r.missing.extend(empty)
        r.spec = cell("spec") or r.spec
        r.unit = cell("unit") or cell("units") or r.unit
    if head is None:
        raise ValueError("%s: no 'Test, Output, Nominal, ...' header; export the results table as CSV" % path)
    if corner_params:                     # the block of model files and variables above the results
        names, repeat = corner_params[0], {}
        for row in corner_params[1:]:
            label = row[name_column]
            k = repeat[label] = repeat.get(label, 0) + 1
            name = label if k == 1 else "%s #%d" % (label, k)     # one model file, several sections
            for i in range(name_column + 1, min(len(row), len(names))):
                if names[i] and row[i]:
                    run.conditions.setdefault(names[i], {})[name] = row[i]
    corner_conditions = {}
    for where, corner in set(split):      # a sweep point in a corner has the conditions of both
        corner_conditions[where] = run.conditions.get(corner, {})
    for where, c in corner_conditions.items():
        run.conditions.setdefault(where, {}).update(c)
    for _, corner in set(split):
        run.conditions.pop(corner, None)
    return run


_SPEC = re.compile(r"^(<=|>=|<|>|=|(?:minimize|maximize|min|max|range|tol|info)\b)?\s*(.*)$", re.I)


def limits(spec):
    """'< 100u' -> (None, 1e-4); 'range -5m 5m' -> (-0.005, 0.005); no limit -> None."""
    m = _SPEC.match(spec.strip())
    op, text = (m.group(1) or "").lower(), m.group(2)
    if op in ("<", "<=", "max", ">", ">=", "min"):
        v = units.si(text)                # all of it: '0.5 * VAR("VDD")' is not 0.5
        if v is None:
            return None
        return (None, v) if op in ("<", "<=", "max") else (v, None)
    v = [units.si(x) for x in text.replace(",", " ").split()]
    if len(v) != 2 or None in v:
        return None
    if op == "range":
        return min(v), max(v)
    if op == "tol":                       # tol target percent
        d = abs(v[0]) * v[1] / 100.0
        return v[0] - d, v[0] + d
    return None


def margin(value, lim):
    """Distance to the nearest limit, as a fraction of the limit (or of the range). Negative fails."""
    lo, hi = lim
    if value != value:
        return float("-inf")
    if lo is not None and hi is not None:
        width = (hi - lo) / 2.0 or 1.0
        return min(value - lo, hi - value) / width
    ref = lo if lo is not None else hi
    d = value - lo if lo is not None else hi - value
    return d / (abs(ref) or 1.0)


def worst(result):
    """(point, value, margin) of the point closest to, or furthest beyond, its limit. None without limits."""
    judged = [(margin(v, result.limit(p)), p, v) for p, v in result.values.items() if result.limit(p)]
    if not judged:
        return None
    m, point, value = min(judged, key=lambda t: t[0])
    return point, value, m


def varying(run):
    """Parameters that differ between points, with duplicates folded (ten model files moving as one)."""
    names = {}
    points = sorted(run.conditions)
    for p in points:
        for k in run.conditions[p]:
            names.setdefault(k, None)
    out, seen = [], set()
    for k in names:
        column = tuple(run.conditions[p].get(k, "") for p in points)
        # Two parameters that always change together tell the same story; keep the first.
        ids = {}
        shape = tuple(ids.setdefault(v, len(ids)) for v in column)
        if len(set(column)) > 1 and shape not in seen:
            seen.add(shape)
            out.append(k)
    return out


def drivers(run, result, names):
    """How much of the spread each parameter explains alone (0 to 1), largest first."""
    data = [(run.conditions.get(p, {}), v) for p, v in result.values.items() if v == v and p in run.conditions]
    if len(data) < 4:
        return []
    mean = sum(v for _, v in data) / len(data)
    total = sum((v - mean) ** 2 for _, v in data)
    if total <= 0:
        return []
    out = []
    for k in names:
        groups = {}
        for c, v in data:
            groups.setdefault(c.get(k, ""), []).append(v)
        if len(groups) < 2 or len(groups) > 0.6 * len(data):
            continue
        out.append((sum(len(g) * (sum(g) / len(g) - mean) ** 2 for g in groups.values()) / total, k))
    return sorted(out, reverse=True)


def read_specs(path):
    """CSV with 'output, spec' and an optional unit column; the output may be 'test:output'."""
    out = {}
    with open(path, newline="", encoding="utf-8-sig") as fh:
        for row in csv.reader(fh):
            if len(row) >= 2 and row[0].strip() and not row[0].startswith("#") and row[0].strip().lower() != "output":
                out[row[0].strip()] = (row[1].strip(), row[2].strip() if len(row) > 2 else "")
    return out


def apply_specs(run, specs):
    used = set()
    for r in run.results.values():
        for key in ("%s:%s" % (r.test, r.name), r.name):
            if key in specs:
                r.spec, unit = specs[key]
                r.unit = unit or r.unit
                used.add(key)
                break
    return sorted(set(specs) - used)


def num(v, unit=""):
    return "failed" if v != v else units.eng(v, unit if unit not in ("dB", "deg", "%") else "") + \
        (" " + unit if unit in ("dB", "deg", "%") else "")


def _is_model(name):
    return ".scs" in name or ".lib" in name or "/" in name


def describe(run, point, names, count=5):
    """Variables as name=value; for model files the section name alone says it."""
    c = run.conditions.get(point, {})
    text = ", ".join(c[k] if _is_model(k) else "%s=%s" % (k, c[k]) for k in names[:count] if k in c)
    return "%s (%s)" % (point, text) if text else point


def _short(names):
    # model files say little by themselves; put design variables and temperature first
    return sorted(names, key=lambda k: (_is_model(k), k.lower() not in ("temperature", "temp")))


def report(run, before=None, near=0.1, markdown=None):
    names = _short(varying(run))
    rows, fails, loose, unread, broken = [], 0, [], [], []
    for key, r in run.results.items():
        w = worst(r)
        if w is None:
            if any(v != v for v in r.values.values()):
                broken.append(r)
            elif r.values and (r.spec or r.own_specs) and not r.spec.lower().startswith(("info", "minimize", "maximize")):
                unread.append(r)
            elif r.values:
                loose.append(r)
            elif r.spec:
                broken.append(r)                  # has a spec but no value at all
            continue
        point, value, m = w
        spec = r.own_specs.get(point) or r.spec
        fails += m < 0
        why = drivers(run, r, names)
        old = ""
        if before is not None:
            b = before.results.get(key)
            if b is not None:                     # judge the earlier run by today's spec
                b.spec, b.own_specs = r.spec, r.own_specs
            earlier = worst(b) if b is not None else None
            if earlier is None:
                old = "new"
            else:
                bp, bv, bm = earlier
                old = "%s %s" % (num(bv, r.unit), "point gone" if bp not in r.values else "fixed" if bm < 0 <= m else "BROKE" if m < 0 <= bm else
                                 "same" if abs(m - bm) < 0.005 else "better" if m > bm else "worse")
        rows.append((m, ["FAIL" if m < 0 else "near" if m < near else "ok", r.test, r.name, spec,
                         num(value, r.unit), "%+.0f %%" % (100 * m) if m > float("-inf") else "-",
                         describe(run, point, names),
                         "%s %.0f %%" % (re.sub(r"(\.lib)?\.scs", "", why[0][1].split("/")[-1]), 100 * why[0][0]) if why and why[0][0] > 0.3 else ""]
                     + ([old] if before is not None else [])))
    rows.sort(key=lambda r: r[0])
    head = ["", "test", "output", "spec", "worst", "margin", "where", "moved by"] + \
        (["before"] if before is not None else [])
    points = set(p for r in run.results.values() for p in r.values)
    print("%d specs over %d points: %d fail, %d within %d %% of the limit" %
          (len(rows), len(points), fails, sum(0 <= r[0] < near for r in rows), round(100 * near)))
    print("")
    if rows:
        table.show([r[1] for r in rows], head, (4, 5))
    if broken:
        print("\nDid not evaluate: " + ", ".join(r.name for r in broken[:15]) +
              (" and %d more" % (len(broken) - 15) if len(broken) > 15 else ""))
    if unread:
        print("\nSpec is an expression, check by hand: " + ", ".join("%s %s" % (r.name, r.spec) for r in unread[:15]))
    if loose:
        print("\nNo spec, so not judged: " + ", ".join(r.name for r in loose[:15]) +
              (" and %d more" % (len(loose) - 15) if len(loose) > 15 else ""))
    if before is not None:
        lost = [k[1] for k in before.results if k not in run.results and before.results[k].values]
        if lost:
            print("Was in the earlier run, missing now: " + ", ".join(lost[:15]))
    if markdown:
        with open(markdown, "w", encoding="utf-8") as fh:
            fh.write("| " + " | ".join(h or "Result" for h in head) + " |\n" + "|---" * len(head) + "|\n")
            for _, r in rows:
                fh.write("| " + " | ".join(str(c).replace("|", "\\|") for c in r) + " |\n")
    holes = [r for r in run.results.values() if r.missing and (r.spec or r.own_specs)]
    if holes:
        print("\nEmpty cells, not judged: " + ", ".join("%s at %s" % (r.name, ", ".join(r.missing[:4])) for r in holes[:10]))
    if before is not None:
        gone = sorted(set(p for r in before.results.values() for p in r.values) - points)
        if gone:
            print("\nPoints of the earlier run that are missing now: " + ", ".join(gone[:12]))
            holes = holes or gone
    return fails + len(broken) + len(holes) + len(unread)

"""Find devices that left saturation, from the operating-point files Spectre writes (PSF ASCII)."""
import os
import re

from atb import table
from atb.units import eng

_TOKEN = re.compile(r'"((?:[^"\\]|\\.)*)"|([()])|([^\s()"]+)')


def _common(names):
    """The text all names start with."""
    names = list(names)
    a, b = min(names), max(names)
    k = 0
    while k < min(len(a), len(b)) and a[k] == b[k]:
        k += 1
    return a[:k]


def read_psf(path):
    """{instance: (type, {field: value})}"""
    with open(path, "rb") as fh:
        data = fh.read()
    if b"HEADER" not in data[:200] or b"\0" in data[:4096]:
        raise ValueError("%s is not PSF ASCII; run Spectre with '-format psfascii', or convert it with "
                         "'psf -i in -o out'" % path)
    tokens = [(m.group(1), "s") if m.group(1) is not None else (m.group(2) or m.group(3), "p" if m.group(2) else "w")
              for m in _TOKEN.finditer(data.decode("latin-1"))]
    n = len(tokens)

    def skip(i):                      # i is on "("; returns the index after its ")"
        depth = 0
        while i < n:
            if tokens[i] == ("(", "p"):
                depth += 1
            elif tokens[i] == (")", "p"):
                depth -= 1
                if depth == 0:
                    return i + 1
            i += 1
        return i

    def section(name, start=0):
        for i in range(start, n):
            if tokens[i] == (name, "w"):
                return i + 1
        return None
    if section("SWEEP") is not None:      # one entry per device and point; the last would hide the others
        raise ValueError("%s holds a sweep; op reads one operating point per file" % path)
    types, i = {}, section("TYPE")
    ends = ("SWEEP", "TRACE", "VALUE", "END")
    while i is not None and i < n and not (tokens[i][1] == "w" and tokens[i][0] in ends):
        if tokens[i][1] == "s" and i + 2 < n and tokens[i + 1] == ("STRUCT", "w"):
            name, stop, fields = tokens[i][0], skip(i + 2), []
            j = i + 3
            while j < stop - 1:
                if tokens[j][1] == "s":
                    fields.append(tokens[j][0])
                    j += 1
                    while j < stop - 1 and tokens[j][1] != "s":
                        j = skip(j) if tokens[j] == ("(", "p") else j + 1
                else:
                    j += 1
            types[name] = fields
            i = stop
        elif tokens[i] == ("(", "p"):
            i = skip(i)
        else:
            i += 1
    out, i = {}, section("VALUE")
    while i is not None and i + 2 < n and tokens[i] != ("END", "w"):
        if tokens[i][1] == "s" and tokens[i + 1][1] == "s" and tokens[i + 2] == ("(", "p"):
            stop, values = skip(i + 2), []
            for t, kind in tokens[i + 3:stop - 1]:
                if kind == "s":
                    values.append(t)
                elif kind == "w":
                    try:
                        values.append(float(t))
                    except ValueError:
                        values.append(t)
            out[tokens[i][0]] = (tokens[i + 1][0], dict(zip(types.get(tokens[i + 1][0], []), values)))
            i = stop
        elif tokens[i] == ("(", "p"):
            i = skip(i)
        else:
            i += 1
    return out


REGIONS = {0: "off", 1: "triode", 2: "saturation", 3: "subthreshold", 4: "breakdown"}


def devices(path):
    """[(instance, region, |vds|-|vdsat|, |vgs|-|vth|, id, gm/id)] of the MOS devices in one file."""
    out = []
    for name, (_, f) in read_psf(path).items():
        low = {k.lower(): v for k, v in f.items() if isinstance(v, float)}
        if "vds" not in low or "vdsat" not in low:
            continue
        ids = low.get("ids", low.get("id", 0.0))
        over = abs(low["vgs"]) - abs(low["vth"]) if "vgs" in low and "vth" in low else None
        region = REGIONS.get(int(low["region"]), "?") if "region" in low else "?"
        out.append((name, region, abs(low["vds"]) - abs(low["vdsat"]), over, ids,
                    abs(low["gm"] / ids) if ids and "gm" in low else None))
    return out


def report(paths, need=0.05, ignore=(), quiet_current=1e-9):
    """The worst point of every device over all files given (one file per corner)."""
    worst, count, broken, off = {}, {}, set(), {}
    files = [os.path.dirname(p) if os.path.basename(p).startswith("dcOp") and os.path.dirname(p) else p for p in paths]
    prefix = _common(files) if len(files) > 1 else ""
    prefix = prefix[:prefix.rfind("/") + 1]
    skip = [re.compile(x) for x in ignore]
    seen = 0
    for path, label in zip(paths, files):
        for name, region, room, over, ids, gmid in devices(path):
            seen += 1
            if room != room:
                broken.add(name)
                continue
            if any(x.search(name) for x in skip):
                continue
            if abs(ids) < quiet_current:
                off.setdefault(name, []).append(label[len(prefix):] or label)
                continue
            count[name] = count.get(name, 0) + (room < need)
            if name not in worst or room < worst[name][0]:
                worst[name] = (room, region, over, ids, gmid, label[len(prefix):] or label)
    if not seen:
        raise ValueError("no MOS operating points (vds, vdsat) in these files; look for dcOpInfo.info")
    bad = sorted((v[0], n, v) for n, v in worst.items() if v[0] < need)
    print("%d devices, %d corners: %d with less than %s of room above vdsat" %
          (len(worst), len(paths), len(bad), eng(need, "V")))
    if broken:
        print("No numbers (nan) for: " + ", ".join(sorted(broken)[:12]))
    dropped = sorted(n for n in off if n in worst)
    if dropped:
        print("Off in some corners, on in others: " +
              ", ".join("%s (off in %s)" % (n, ", ".join(off[n][:3])) for n in dropped[:12]) + "  <--")
    dead = sorted(n for n in off if n not in worst)
    if dead:
        print("Below %s everywhere: %s%s" % (eng(quiet_current, "A"), ", ".join(dead[:12]),
                                             " and %d more" % (len(dead) - 12) if len(dead) > 12 else ""))
    if bad:
        print("")
        table.show([(n, eng(room, "V"), v[1], eng(v[2], "V"), eng(v[3], "A"), "%.1f" % v[4] if v[4] else "-",
                     "%d of %d" % (count[n], len(paths)), v[5]) for room, n, v in bad],
                   ["device", "vds-vdsat", "region", "vgs-vth", "id", "gm/id", "corners", "worst in"], (1, 3, 4, 5, 6))
    return len(bad) + len(dropped) + len(broken)

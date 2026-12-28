"""Read (and write, for the examples) GDSII. Standard library only.

Everything is flattened to polygons in micrometres, tagged with (layer, datatype).
"""
import gzip
import math
import struct


class Cell(object):
    def __init__(self, name):
        self.name = name
        self.polys = []   # ((layer, datatype), [(x, y), ...]) in database units
        self.texts = []   # ((layer, texttype), x, y, string)
        self.refs = []    # (name, matrix, columns, rows, column step, row step)


def _real8(b):
    if not b[0] & 0x7F and not any(b[1:]):
        return 0.0
    exponent = (b[0] & 0x7F) - 64
    mantissa = int(int.from_bytes(b[1:8], "big")) / float(1 << 56)
    return (-1.0 if b[0] & 0x80 else 1.0) * mantissa * 16.0 ** exponent


def _records(data):
    pos, end = 0, len(data)
    while pos + 4 <= end:
        size, kind = struct.unpack_from(">HB", data, pos)
        if size == 0:         # tape padding after ENDLIB
            return
        if size < 4 or pos + size > end:
            raise ValueError("GDS record at byte %d is truncated" % pos)
        yield kind, data[pos + 4:pos + size]
        pos += size


def _path_polygon(points, width, pathtype, bgn, end):
    """Outline of a GDS PATH with mitred corners."""
    pts = [points[0]]
    for p in points[1:]:
        if p != pts[-1]:
            pts.append(p)
    if len(pts) < 2 or width <= 0:
        return None
    half = width / 2.0
    dirs = []
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        length = math.hypot(x1 - x0, y1 - y0)
        dirs.append(((x1 - x0) / length, (y1 - y0) / length))
    head = {0: 0, 1: half, 2: half, 4: bgn}.get(pathtype, 0)
    tail = {0: 0, 1: half, 2: half, 4: end}.get(pathtype, 0)
    pts = [tuple(p) for p in pts]
    pts[0] = (pts[0][0] - dirs[0][0] * head, pts[0][1] - dirs[0][1] * head)
    pts[-1] = (pts[-1][0] + dirs[-1][0] * tail, pts[-1][1] + dirs[-1][1] * tail)
    left, right = [], []
    for i, (x, y) in enumerate(pts):
        if i == 0 or i == len(pts) - 1:
            dx, dy = dirs[0] if i == 0 else dirs[-1]
            offsets = [(-dy * half, dx * half)]
        else:
            (ax, ay), (bx, by) = dirs[i - 1], dirs[i]
            cos = ax * bx + ay * by
            if cos < -0.999:
                offsets = [(-ay * half, ax * half), (-by * half, bx * half)]
            else:
                k = half / (1 + cos)
                offsets = [(-(ay + by) * k, (ax + bx) * k)]
        for ox, oy in offsets:
            left.append((x + ox, y + oy))
            right.append((x - ox, y - oy))
    return left + right[::-1]


class Library(object):
    def __init__(self):
        self.cells = {}
        self.dbu = 1e-3       # micrometres per database unit

    def top_cells(self):
        used = set(ref[0] for c in self.cells.values() for ref in c.refs)
        tops = [n for n in self.cells if n not in used]
        # The biggest hierarchy first: stray utility cells are common in real streams.
        return sorted(tops, key=lambda n: -self._weight(n, {}))

    def _weight(self, name, memo):
        if name in memo:
            return memo[name]
        memo[name] = 0        # guards against recursive cells
        cell = self.cells.get(name)
        if cell is None:
            return 0
        total = len(cell.polys)
        for ref in cell.refs:
            total += self._weight(ref[0], memo) * ref[2] * ref[3]
        memo[name] = total
        return total

    def flatten(self, top, wanted=None, max_polys=2000000):
        """Return (polygons, texts) of a cell in um. wanted: set of (layer, datatype) or None."""
        if top not in self.cells:
            raise ValueError("cell %r is not in the file; top cells: %s" % (top, ", ".join(self.top_cells()[:8])))
        polys, texts, missing = [], [], set()
        dbu = self.dbu

        def walk(name, m, depth, trail):
            if name in trail:
                raise ValueError("cell %s contains itself" % name)
            cell = self.cells.get(name)
            if cell is None:
                missing.add(name)
                return
            a, b, c, d, e, f = m
            for key, pts in cell.polys:
                if wanted is None or key in wanted:
                    if len(polys) >= max_polys:
                        raise ValueError("more than %d polygons; pick a smaller cell with --cell" % max_polys)
                    polys.append((key, [((a * x + c * y + e) * dbu, (b * x + d * y + f) * dbu) for x, y in pts]))
            for key, x, y, s in cell.texts:
                texts.append((key, (a * x + c * y + e) * dbu, (b * x + d * y + f) * dbu, s, depth))
            for child, (ra, rb, rc, rd, re, rf), cols, rows, (cx, cy), (rx, ry) in cell.refs:
                for i in range(cols):
                    for j in range(rows):
                        te, tf = re + i * cx + j * rx, rf + i * cy + j * ry
                        walk(child, (a * ra + c * rb, b * ra + d * rb, a * rc + c * rd, b * rc + d * rd,
                                     a * te + c * tf + e, b * te + d * tf + f), depth + 1, trail | {name})
        walk(top, (1, 0, 0, 1, 0, 0), 0, frozenset())
        return polys, texts, sorted(missing)


def read(path):
    with open(path, "rb") as fh:
        data = fh.read()
    if data[:2] == b"\x1f\x8b":
        data = gzip.decompress(data)
    if data[:13] == b"%SEMI-OASIS\r\n":
        raise ValueError("this is OASIS; please stream out GDSII")
    if data[2:4] != b"\x00\x02":
        raise ValueError("not a GDSII file")
    lib, cell, el, complete = Library(), None, None, False
    for kind, body in _records(data):
        if kind == 0x04:                                   # ENDLIB
            complete = True
        elif kind == 0x03:                                 # UNITS
            lib.dbu = _real8(body[8:16]) * 1e6
        elif kind == 0x06:                                 # STRNAME
            name = body.rstrip(b"\0").decode("latin-1")
            cell = lib.cells[name] = Cell(name)
        elif kind in (0x08, 0x09, 0x0A, 0x0B, 0x0C, 0x2D):  # element start
            el = {"kind": kind, "layer": 0, "type": 0, "width": 0, "pathtype": 0, "bgn": 0, "end": 0,
                  "strans": 0, "mag": 1.0, "angle": 0.0, "colrow": (1, 1), "xy": [], "s": ""}
        elif el is None:
            continue
        elif kind == 0x0D:
            el["layer"] = struct.unpack(">H", body[:2])[0]
        elif kind in (0x0E, 0x16, 0x2E):
            el["type"] = struct.unpack(">H", body[:2])[0]
        elif kind == 0x0F:
            el["width"] = struct.unpack(">i", body[:4])[0]
        elif kind == 0x10:
            v = struct.unpack(">%di" % (len(body) // 4), body)
            el["xy"].extend(zip(v[::2], v[1::2]))
        elif kind == 0x12:
            el["s"] = body.rstrip(b"\0").decode("latin-1")
        elif kind == 0x13:
            el["colrow"] = struct.unpack(">hh", body[:4])
        elif kind == 0x19:
            el["s"] = body.rstrip(b"\0").decode("latin-1")
        elif kind == 0x1A:
            el["strans"] = struct.unpack(">H", body[:2])[0]
        elif kind == 0x1B:
            el["mag"] = _real8(body)
        elif kind == 0x1C:
            el["angle"] = _real8(body)
        elif kind == 0x21:
            el["pathtype"] = struct.unpack(">h", body[:2])[0]
        elif kind == 0x30:
            el["bgn"] = struct.unpack(">i", body[:4])[0]
        elif kind == 0x31:
            el["end"] = struct.unpack(">i", body[:4])[0]
        elif kind == 0x11:                                 # ENDEL
            _finish(cell, el)
            el = None
    if not complete:
        raise ValueError("%s ends too early (no ENDLIB); the stream-out or the copy did not finish" % path)
    return lib


def _finish(cell, el):
    kind, key, xy = el["kind"], (el["layer"], el["type"]), el["xy"]
    if not xy:
        return
    if kind in (0x08, 0x2D):                               # BOUNDARY, BOX
        pts = xy[:-1] if len(xy) > 1 and xy[0] == xy[-1] else xy
        if len(pts) >= 3:
            cell.polys.append((key, pts))
    elif kind == 0x09:                                     # PATH
        poly = _path_polygon(xy, abs(el["width"]), el["pathtype"], el["bgn"], el["end"])
        if poly:
            cell.polys.append((key, poly))
    elif kind == 0x0C:
        cell.texts.append((key, xy[0][0], xy[0][1], el["s"]))
    elif kind in (0x0A, 0x0B):                             # SREF, AREF
        ang = math.radians(el["angle"])
        co, si = math.cos(ang) * el["mag"], math.sin(ang) * el["mag"]
        if abs(el["angle"] % 90) < 1e-9:
            co, si = float(round(co / el["mag"])) * el["mag"], float(round(si / el["mag"])) * el["mag"]
        flip = -1 if el["strans"] & 0x8000 else 1
        m = (co, si, -si * flip, co * flip, xy[0][0], xy[0][1])
        cols, rows = el["colrow"] if kind == 0x0B else (1, 1)
        step_c = step_r = (0.0, 0.0)
        if kind == 0x0B and len(xy) >= 3:
            step_c = ((xy[1][0] - xy[0][0]) / float(cols), (xy[1][1] - xy[0][1]) / float(cols))
            step_r = ((xy[2][0] - xy[0][0]) / float(rows), (xy[2][1] - xy[0][1]) / float(rows))
        cell.refs.append((el["s"], m, cols, rows, step_c, step_r))


# --- a minimal writer, used by the examples and the tests ---------------------------------------

def _rec(kind, dtype, body=b""):
    if len(body) % 2:
        body += b"\0"
    return struct.pack(">HBB", len(body) + 4, kind, dtype) + body


def _to_real8(v):
    if v == 0:
        return b"\0" * 8
    sign, v, e = (0x80 if v < 0 else 0), abs(v), 64
    while v >= 1:
        v /= 16.0
        e += 1
    while v < 1 / 16.0:
        v *= 16.0
        e -= 1
    return bytes([sign | e]) + int(v * (1 << 56)).to_bytes(7, "big")


def write(path, cells, dbu_um=0.001):
    """cells: {name: {"polys": [((l, d), pts_um)], "texts": [((l, t), x, y, s)], "refs": [(name, x, y)]}}"""
    stamp = struct.pack(">12h", *([2026, 1, 1, 0, 0, 0] * 2))

    def xy(points):
        return _rec(0x10, 3, b"".join(struct.pack(">ii", int(round(x / dbu_um)), int(round(y / dbu_um)))
                                      for x, y in points))
    out = [_rec(0x00, 2, struct.pack(">h", 600)), _rec(0x01, 2, stamp), _rec(0x02, 6, b"ATB"),
           _rec(0x03, 5, _to_real8(dbu_um) + _to_real8(dbu_um * 1e-6))]
    for name, c in cells.items():
        out += [_rec(0x05, 2, stamp), _rec(0x06, 6, name.encode())]
        for (l, d), pts in c.get("polys", ()):
            out += [_rec(0x08, 0), _rec(0x0D, 2, struct.pack(">h", l)), _rec(0x0E, 2, struct.pack(">h", d)),
                    xy(list(pts) + [pts[0]]), _rec(0x11, 0)]
        for (l, t), x, y, s in c.get("texts", ()):
            out += [_rec(0x0C, 0), _rec(0x0D, 2, struct.pack(">h", l)), _rec(0x16, 2, struct.pack(">h", t)),
                    xy([(x, y)]), _rec(0x19, 6, s.encode()), _rec(0x11, 0)]
        for child, x, y in c.get("refs", ()):
            out += [_rec(0x0A, 0), _rec(0x12, 6, child.encode()), xy([(x, y)]), _rec(0x11, 0)]
        out.append(_rec(0x07, 0))
    out.append(_rec(0x04, 0))
    with open(path, "wb") as fh:
        fh.write(b"".join(out))

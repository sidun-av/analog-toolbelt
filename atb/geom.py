"""Just enough polygon geometry to find out what touches what.

Every polygon becomes a list of convex pieces (trapezoids). A piece is
(x0, y0, x1, y1, points): its bounding box and its corners, counter-clockwise.
Units are micrometres.
"""
EPS = 1e-6


def piece(points):
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    return (min(xs), min(ys), max(xs), max(ys), points)


def rect(x0, y0, x1, y1):
    return (x0, y0, x1, y1, [(x0, y0), (x1, y0), (x1, y1), (x0, y1)])


def is_rect(p):
    pts = p[4]
    return len(pts) == 4 and all(abs(a[0] - b[0]) < EPS or abs(a[1] - b[1]) < EPS
                                 for a, b in zip(pts, pts[1:] + pts[:1]))


def area(points):
    return 0.5 * sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(points, points[1:] + points[:1]))


def decompose(points):
    """Cut a polygon into convex pieces with horizontal lines. Copes with keyholes."""
    if len(points) == 4:
        p = piece(points)
        if is_rect(p):
            return [rect(*p[:4])] if p[2] - p[0] > EPS and p[3] - p[1] > EPS else []
    edges = []
    for (xa, ya), (xb, yb) in zip(points, points[1:] + points[:1]):
        if abs(ya - yb) > EPS:
            edges.append((ya, yb, xa, xb, 1) if ya < yb else (yb, ya, xb, xa, -1))
    edges.sort()
    levels = []
    for y in sorted([e[0] for e in edges] + [e[1] for e in edges]):
        if not levels or y - levels[-1] > EPS:
            levels.append(y)
    done, growing, active, k = [], {}, [], 0
    for y0, y1 in zip(levels, levels[1:]):
        mid = 0.5 * (y0 + y1)
        while k < len(edges) and edges[k][0] < mid:
            active.append(edges[k])
            k += 1
        active = [e for e in active if e[1] > mid]
        cuts = []
        for ya, yb, xa, xb, turn in active:
            slope = (xb - xa) / (yb - ya)
            cuts.append((xa + (mid - ya) * slope, xa + (y0 - ya) * slope, xa + (y1 - ya) * slope, turn))
        cuts.sort()
        spans, winding = [], 0           # non-zero winding: a path that folds over itself stays solid
        for c in cuts:
            if winding == 0:
                spans.append([c, c])
            winding += c[3]
            spans[-1][1] = c
        now = {}
        for (_, l0, l1, _), (_, r0, r1, _) in spans:
            if max(r0 - l0, r1 - l1) < EPS:
                continue
            if abs(l0 - l1) < EPS and abs(r0 - r1) < EPS:   # a rectangle: join it to the one below
                key = (round(l0, 6), round(r0, 6))
                now[key] = growing.pop(key, y0)
            else:
                pts = [(l0, y0), (r0, y0), (r1, y1), (l1, y1)]
                pts = [p for i, p in enumerate(pts)
                       if abs(p[0] - pts[i - 1][0]) > EPS or abs(p[1] - pts[i - 1][1]) > EPS]
                if len(pts) >= 3:
                    done.append(piece(pts))
        for (l, r), start in growing.items():
            done.append(rect(l, start, r, y0))
        growing = now
    for (l, r), start in growing.items():
        done.append(rect(l, start, r, levels[-1]))
    return done


def boxes(p, step=0.0):
    """Rectangles that follow a piece. One box around a slanted wire would cover everything beside it.
    step: how far a box may lean over, at least; larger means fewer boxes."""
    if is_rect(p):
        return [p[:4]]
    edges = [(a, b) for a, b in zip(p[4], p[4][1:] + p[4][:1]) if abs(a[1] - b[1]) > EPS]

    def ends(y):
        xs = [a[0] + (b[0] - a[0]) * (y - a[1]) / (b[1] - a[1]) for a, b in edges
              if min(a[1], b[1]) - EPS <= y <= max(a[1], b[1]) + EPS]
        return min(xs), max(xs)
    y0, y1 = p[1], p[3]
    (l0, r0), (l1, r1), (l, r) = ends(y0), ends(y1), ends(0.5 * (y0 + y1))
    n = min(40, int(max(abs(l1 - l0), abs(r1 - r0)) / max(r - l, step, 1e-3)) + 1)
    cuts = [y0 + (y1 - y0) * i / n for i in range(n)] + [y1]
    return [(min(ends(a)[0], ends(b)[0]), a, max(ends(a)[1], ends(b)[1]), b) for a, b in zip(cuts, cuts[1:])]


def overlap(p, q, need_area=False):
    """Do two pieces touch? Sharing an edge counts, sharing one corner does not (rectangles)."""
    w = min(p[2], q[2]) - max(p[0], q[0])
    h = min(p[3], q[3]) - max(p[1], q[1])
    if w < -EPS or h < -EPS:
        return False
    if need_area and (w < EPS or h < EPS):
        return False
    if w < EPS and h < EPS:
        return False
    if is_rect(p) and is_rect(q):
        return True
    margin = EPS if need_area else -EPS
    for a in (p[4], q[4]):                    # separating axis test
        for (x0, y0), (x1, y1) in zip(a, a[1:] + a[:1]):
            nx, ny = y1 - y0, x0 - x1
            length = (nx * nx + ny * ny) ** 0.5
            if length < EPS:
                continue
            pa = [(x * nx + y * ny) / length for x, y in p[4]]
            pb = [(x * nx + y * ny) / length for x, y in q[4]]
            depth = min(max(pa), max(pb)) - max(min(pa), min(pb))
            if depth < margin:
                return False
            if depth < EPS:                   # they only touch here: is it a stretch or one corner?
                line = min(max(pa), max(pb))
                ends = []
                for poly, along in ((p[4], pa), (q[4], pb)):
                    t = [(y * nx - x * ny) / length for (x, y), a in zip(poly, along) if abs(a - line) < 2 * EPS]
                    ends.append((min(t), max(t)) if t else (0.0, 0.0))
                if min(ends[0][1], ends[1][1]) - max(ends[0][0], ends[1][0]) < EPS:
                    return False
    return True


def contains(p, x, y, tol=1e-3):
    if x < p[0] - tol or x > p[2] + tol or y < p[1] - tol or y > p[3] + tol:
        return False
    pts = p[4]
    for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1]):
        dx, dy = x1 - x0, y1 - y0
        if dx * (y - y0) - dy * (x - x0) < -tol * (abs(dx) + abs(dy)):
            return False
    return True


def _clip(points, x0, y0, nx, ny):
    """Split a convex polygon by a line. Returns (part with n.p > n.p0, the rest)."""
    out, rest = [], []
    d = [(x - x0) * nx + (y - y0) * ny for x, y in points]
    for i, p in enumerate(points):
        q, dp, dq = points[(i + 1) % len(points)], d[i], d[(i + 1) % len(points)]
        if dp >= 0:
            out.append(p)
        if dp <= 0:
            rest.append(p)
        if dp * dq < 0:
            t = dp / (dp - dq)
            c = (p[0] + t * (q[0] - p[0]), p[1] + t * (q[1] - p[1]))
            out.append(c)
            rest.append(c)
    return out, rest


def subtract(p, q):
    """Convex p minus convex q, as convex pieces."""
    if not overlap(p, q, need_area=True):
        return [p]
    result, left = [], p[4]
    pts = q[4]
    for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1]):
        outside, left = _clip(left, x0, y0, y1 - y0, x0 - x1)
        if len(outside) >= 3 and abs(area(outside)) > 1e-9:
            result.append(piece(outside))
        if len(left) < 3:
            break
    return result


class Grid(object):
    """Bins of pieces for quick 'what is near here' questions."""

    def __init__(self, x0, y0, x1, y1, count):
        side = max(x1 - x0, y1 - y0, 1e-3)
        n = max(1, min(400, int(count ** 0.5) + 1))
        self.x0, self.y0, self.size, self.bins = x0, y0, side / n, {}

    def _span(self, b, tol):
        s = self.size
        return (int((b[0] - tol - self.x0) // s), int((b[1] - tol - self.y0) // s),
                int((b[2] + tol - self.x0) // s), int((b[3] + tol - self.y0) // s))

    def add(self, box, item):
        i0, j0, i1, j1 = self._span(box, EPS)
        for i in range(i0, i1 + 1):
            for j in range(j0, j1 + 1):
                self.bins.setdefault((i, j), []).append(item)

    def near(self, box, tol=EPS):
        i0, j0, i1, j1 = self._span(box, tol)
        if i0 == i1 and j0 == j1:
            return self.bins.get((i0, j0), ())
        found = {}
        for i in range(i0, i1 + 1):
            for j in range(j0, j1 + 1):
                for item in self.bins.get((i, j), ()):
                    found[id(item)] = item
        return list(found.values())

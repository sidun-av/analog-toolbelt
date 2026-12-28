"""Resistor networks: effective resistance, who contributes to it, and Elmore delay."""


class Network(object):
    """The resistors of one net, with one node held at 0 V. Factored once, solved many times."""

    SHORT = 1e-6      # ohm; anything smaller is treated as a wire

    def __init__(self, resistors, ground):
        self.resistors, self.ground = resistors, ground
        parent = {}

        def find(n):
            while parent.setdefault(n, n) != n:
                parent[n] = parent[parent[n]]
                n = parent[n]
            return n

        for r in resistors:
            a, b = find(r.a), find(r.b)
            if abs(r.value) < self.SHORT and a != b:
                parent[a] = b
        self._find = find
        rows = {}
        for r in resistors:
            a, b = find(r.a), find(r.b)
            if a == b:
                continue                  # negative values are kept: reduction in extractors makes them
            g = 1.0 / r.value
            for u, v in ((a, b), (b, a)):
                row = rows.setdefault(u, {})
                row[v] = row.get(v, 0.0) + g
        self.root = find(ground)
        self.reached = set([self.root])   # only what is wired to the ground node can be solved
        queue = [self.root]
        while queue:
            for v in rows.get(queue.pop(), ()):
                if v not in self.reached:
                    self.reached.add(v)
                    queue.append(v)
        rows = {n: rows[n] for n in self.reached if n in rows}
        self._factor(rows)

    def _factor(self, rows):
        import heapq
        diag = {n: sum(r.values()) for n, r in rows.items()}
        off = {n: {m: g for m, g in r.items() if m != self.root} for n, r in rows.items() if n != self.root}
        heap = [(len(r), i, n) for i, (n, r) in enumerate(off.items())]
        heapq.heapify(heap)
        done, self.steps, tick = set(), [], len(heap)
        while heap:                       # eliminate the least connected node first
            size, _, n = heapq.heappop(heap)
            if n in done:
                continue
            row = off[n]
            if size > len(row):
                heapq.heappush(heap, (len(row), tick, n))
                tick += 1
                continue
            done.add(n)
            d = diag[n]
            if abs(d) < 1e-15 * (1.0 + sum(abs(g) for g in row.values())):
                raise ValueError("the resistor network has no unique solution near node %s (negative resistors?)" % (n,))
            items = list(row.items())
            self.steps.append((n, d, items))
            for i, (u, gu) in enumerate(items):
                ru = off[u]
                del ru[n]
                diag[u] -= gu * gu / d
                for v, gv in items[i + 1:]:
                    add = gu * gv / d
                    ru[v] = ru.get(v, 0.0) + add
                    off[v][u] = off[v].get(u, 0.0) + add
                heapq.heappush(heap, (len(ru), tick, u))
                tick += 1

    def solve(self, currents):
        """Node voltages for currents {node: A} injected and taken out at the ground node."""
        b = {}
        for n, i in currents.items():
            n = self._find(n)
            b[n] = b.get(n, 0.0) + i
        for n, d, items in self.steps:
            x = b.get(n, 0.0)
            if x:
                for m, g in items:
                    b[m] = b.get(m, 0.0) + g * x / d
        v = {self.root: 0.0}
        for n, d, items in reversed(self.steps):
            v[n] = (b.get(n, 0.0) + sum(g * v[m] for m, g in items)) / d
        return v

    def connected(self, node):
        return self._find(node) in self.reached

    def resistance(self, node):
        """Ohms between this node and the ground node; infinity when they are not joined."""
        if not self.connected(node):
            return float("inf")
        n = self._find(node)
        return self.solve({n: 1.0})[n]

    def contributions(self, node):
        """[(share of the total in ohm, current share, resistor)], largest first. The shares add up to R."""
        if not self.connected(node):
            return []
        v = self.solve({node: 1.0})
        out = []
        for r in self.resistors:
            a, b = self._find(r.a), self._find(r.b)
            if a == b or a not in v:
                continue
            dv = v[a] - v[b]
            out.append((dv * dv / r.value, dv / r.value, r))
        out.sort(key=lambda t: -t[0])
        return out


def elmore(net, caps, driver):
    """{node: seconds}: first moment of the step response with the driver at one node, all other ends quiet."""
    network = Network(net.res, driver)
    load = {}
    for c in caps:
        inside_a, inside_b = c.a in net.nodes, c.b in net.nodes
        if inside_a and inside_b:
            continue
        n = c.a if inside_a else c.b if inside_b else None
        if n is not None and network.connected(n):
            load[n] = load.get(n, 0.0) + c.value
    v = network.solve(load)
    return {n: v[network._find(n)] for n in net.nodes if network._find(n) in v}

"""Draw the example: an input pair on sky130 layers with three planted layout mistakes.

  1. CLK runs right beside INP and nowhere near INN.
  2. INP reaches its gates through one poly contact, INN through three.
  3. OUTN is routed over the INP side longer than OUTP is over the INN side.

    python3 examples/make_diffpair.py out.gds           # with the mistakes
    python3 examples/make_diffpair.py out.gds --fixed   # without them

It is a teaching picture, not a DRC-clean cell.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from atb import gds  # noqa: E402

DIFF, TAP, NSDM, PSDM, POLY, NPC = (65, 20), (65, 44), (93, 44), (94, 20), (66, 20), (95, 20)
LICON, LI, MCON, M1, VIA, M2, VIA2, M3 = (66, 44), (67, 20), (67, 44), (68, 20), (68, 44), (69, 20), (69, 44), (70, 20)
L, SD, W = 0.5, 0.45, 2.0


def draw(fixed):
    polys, texts = [], []

    def box(layer, x0, y0, x1, y1):
        polys.append((layer, [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]))

    def at(layer, x, y, size):
        box(layer, x - size / 2, y - size / 2, x + size / 2, y + size / 2)

    def label(layer, x, y, s):
        box((layer[0], 16), x - 0.1, y - 0.1, x + 0.1, y + 0.1)      # a pin, so the extractor makes a port
        texts.append(((layer[0], 5), x, y, s))

    def device(x0, contacts):
        """Two fingers, source outside. Returns the x of the drain and of the gate contact."""
        width = 3 * SD + 2 * L
        box(DIFF, x0, 0, x0 + width, W)
        box(NSDM, x0 - 0.13, -0.13, x0 + width + 0.13, W + 0.13)
        for k in range(2):
            gx = x0 + SD + k * (SD + L)
            box(POLY, gx, -0.15, gx + L, W + 0.75)
        mid = x0 + width / 2
        box(POLY, x0 + SD, W + 0.4, x0 + width - SD, W + 0.75)
        for k in range(3):
            x = x0 + SD / 2 + k * (SD + L)
            for j in range(5):
                at(LICON, x, 0.28 + 0.36 * j, 0.17)
                at(MCON, x, 0.28 + 0.36 * j, 0.17)
            box(LI, x - 0.12, 0.1, x + 0.12, W - 0.1)
            box(M1, x - 0.15, 0.1 if k == 1 else -1.0, x + 0.15, W - 0.1)
        gate_y = W + 0.575
        xs = [mid + 0.36 * (i - (contacts - 1) / 2.0) for i in range(contacts)]
        for x in xs:
            at(LICON, x, gate_y, 0.17)
            at(MCON, x, gate_y, 0.17)
        box(NPC, xs[0] - 0.2, gate_y - 0.2, xs[-1] + 0.2, gate_y + 0.2)
        box(LI, xs[0] - 0.17, gate_y - 0.12, xs[-1] + 0.17, gate_y + 0.12)
        box(M1, xs[0] - 0.17, gate_y - 0.16, xs[-1] + 0.17, gate_y + 0.16)
        at(VIA, mid, gate_y, 0.15)
        at(VIA, mid, 1.0, 0.15)
        at(M2, mid, 1.0, 0.3)
        return mid, gate_y

    gap = 0.6
    width = 3 * SD + 2 * L
    a, gy = device(-gap / 2 - width, 3 if fixed else 1)
    b, _ = device(gap / 2, 3)
    end = 7.0
    box(M2, -end, gy - 0.14, a + 0.15, gy + 0.14)                    # INP to the left, INN to the right
    box(M2, b - 0.15, gy - 0.14, end, gy + 0.14)
    label(M2, -end + 0.2, gy, "INP")
    label(M2, end - 0.2, gy, "INN")
    box(M1, -gap / 2 - width, -1.3, gap / 2 + width, -0.95)          # common source
    label(M1, 0, -1.1, "TAIL")
    box(M2, -end, 0.86, a + 0.15, 1.14)                              # drains
    box(M2, b - 0.15, 0.86, end, 1.14)
    label(M2, -end + 0.2, 1.0, "OUTN")
    label(M2, end - 0.2, 1.0, "OUTP")
    if not fixed:
        box(M2, -5.6, 1.14, -5.3, 2.2)                               # OUTN wanders up along INP
        box(M2, -5.6, 1.96, -3.0, 2.2)
    if fixed:                                                        # CLK far away and seen by neither
        box(M3, -end, 5.2, end, 5.5)
        label(M3, 0, 5.35, "CLK")
    else:
        box(M2, -end, gy + 0.3, -2.2, gy + 0.58)
        at(VIA2, -2.4, gy + 0.44, 0.2)
        box(M3, -2.6, gy + 0.2, -2.2, 5.5)
        label(M2, -end + 0.2, gy + 0.44, "CLK")
    lo, hi = -4.0, 4.0                                               # substrate contacts
    box(TAP, lo, -2.3, hi, -1.95)
    box(PSDM, lo - 0.13, -2.43, hi + 0.13, -1.82)
    box(LI, lo, -2.25, hi, -2.0)
    box(M1, lo, -2.3, hi, -1.95)
    for i in range(22):
        x = lo + 0.22 + 0.36 * i
        at(LICON, x, -2.125, 0.17)
        at(MCON, x, -2.125, 0.17)
    label(M1, 0, -2.125, "VSS")
    return polys, texts


if __name__ == "__main__":
    polys, texts = draw("--fixed" in sys.argv)
    gds.write(sys.argv[1], {"input_pair": {"polys": polys, "texts": texts}})

"""Plain tables for the terminal, CSV for spreadsheets."""
import csv
import sys


def show(rows, head, right=(), out=None):
    out = out or sys.stdout
    rows = [[str(c) for c in r] for r in rows]
    width = [max([len(head[i])] + [len(r[i]) for r in rows]) for i in range(len(head))]
    right = [i in right for i in range(len(head))]

    def line(cells):
        return "  ".join(c.rjust(w) if r else c.ljust(w) for c, w, r in zip(cells, width, right)).rstrip()
    out.write(line(head) + "\n" + "  ".join("-" * w for w in width) + "\n")
    for r in rows:
        out.write(line(r) + "\n")


def save_csv(path, rows, head):
    with open(path, "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(head)
        w.writerows(rows)

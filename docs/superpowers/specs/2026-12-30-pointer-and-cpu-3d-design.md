# The agent points at the schematic and the layout; the 3D view works without a GPU

Approved by the owner in conversation, 2026-12-30.

## Why

An agent that drives Virtuoso through [virtuoso-bridge-lite](https://github.com/Arcadia-1/virtuoso-bridge-lite)
reads the netlist and the GDS. The designer looks at the schematic and at the layout window. The agent cannot
mark anything there, so the designer carries every finding over by eye. A 3D view is missed while debugging, and
the servers analog designers work on mostly have no GPU.

## Goals

1. The agent marks instances, nets and areas in the open schematic and layout windows, writes a short note next to
   them, zooms there, and takes everything away again.
2. The 3D page is smooth on a CPU, also with large layouts.

Later, separately: operating points as numbers on the schematic; the agent opening the 3D page on a net or a path.

## Not goals

- No verdicts and no gates. The tool shows; the designer decides.
- No change to the design. Marks are highlight sets: an overlay that is not stored in the cellview.
- No second picture in a browser for what the designer already has open in Virtuoso.

## Constraints

- Target: IC23.1. We have no Virtuoso, so a self-test the designer runs must say, call by call, what worked.
- One SKILL file, no install; Python 3.6+ and the standard library only.
- Nothing leaves the machine.

## Approaches

| | For | Against |
|---|---|---|
| **Highlight sets in Virtuoso (picked)** | The designer keeps their own window; works on a read-only cellview | Can only be tested by someone with a licence |
| Shapes and labels on an annotation layer | Simple calls | Modifies and dirties the design |
| A browser page with the schematic and the layout | Testable here | One more place to look, not the one the designer works in |

For 3D:

| | For | Against |
|---|---|---|
| **Keep WebGL, draw less (picked)** | Measured below; one file, no new parts | Needs a browser with software WebGL |
| Our own rasteriser in JavaScript or WebAssembly | No WebGL at all | A lot of code for the same picture |
| Pictures rendered on the server in Python | Works anywhere | Not interactive |

Measured with software rendering (SwiftShader, Apple M4, 1600x1000, 27 550 shapes), milliseconds a frame:

| | with antialiasing | without |
|---|---|---|
| as it was | 304 | 86 |
| one pass | 199 | 58 |
| one pass, no outlines | 107 | 31 |
| the same, a tenth of the shapes | 18 | 4 |

## Pointer

`skills/virtuoso-pointer/atb_show.il`, functions with plain arguments so that they can be sent as one line through the bridge:

- `atbShow(target ?note ?color ?zoom ?window)`. `target` is an instance name, `net:NAME`, or a box `list(x0:y0 x1:y1)`.
- `atbShowClear()`, `atbShowList()`, `atbShowRedraw()`, `atbShowTest()`.
- An unknown name is an error that says what was not found. It never marks something similar instead.
- Marks are remembered per cellview and drawn again by `atbShowRedraw()`; a highlight set may be lost when the
  window goes up from a lower level.

`skill/SKILL.md` teaches the agent when to point and how much to write.

## 3D

- Shapes are grouped in tiles; inside a tile the largest come first. A frame draws only the tiles in view and, of
  each, only the shapes larger than a limit on the screen.
- The limit follows the measured frame time, so the page adapts to the machine instead of guessing what it is.
- While the view moves: no outlines, one pass. When it stops: everything, in slices, so the page never freezes.
- The selected net is always drawn whole.

## What changed while building the 3D page

- The budget of a moving frame is a number of shapes, not a size in pixels. Regular layouts have thousands of equal
  shapes, and a size limit switched all of them on and off.
- Boxes are read from a texture in the vertex shader. Instancing was simpler, but software renderers pay for every
  instance: the whole picture took four times as long.
- Picking is a ray in script: 6 ms instead of 73 ms for 114 000 shapes.
- Shapes under 6 pixels have no outline, also when the view stands still. From far away the outlines covered the
  colours, and the picture went dark each time the view stopped.
- While moving, a selected net of more than 20 000 boxes shows only its largest ones.

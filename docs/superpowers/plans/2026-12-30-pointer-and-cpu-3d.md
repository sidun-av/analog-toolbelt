# Pointer and CPU 3D: implementation plan

**Goal:** the agent marks and explains things in the open Virtuoso windows; the 3D page is smooth without a GPU.

**Architecture:** one SKILL file draws highlight sets; a small SKILL interpreter in the tests runs that file against
stub windows, because there is no Virtuoso here. The 3D page keeps its geometry and shaders and gets tiles sorted by
size, with a drawing budget that follows the measured frame time.

**Spec:** `docs/superpowers/specs/2026-12-30-pointer-and-cpu-3d-design.md`. Executed natively in one session.

## Global constraints

- IC23.1; Python 3.6+, standard library only; no network.
- Marks never change the cellview. No verdicts.
- An unknown name is an error and marks nothing.

## Review focus

1. A name from the netlist with a hierarchy (`I0.M4`): say which cell to open, mark nothing.
2. Two schematic windows open: ask which one, list them, mark nothing.
3. A layout without connectivity: say so and give the way out (`atb where`).
4. A supply net with thousands of shapes: must not freeze Virtuoso; mark the outline and say so.
5. A small device beside a large plate in 3D: it must appear when the view stops, however far away.

## Task 1: `skills/virtuoso-pointer/atb_show.il`, tested by `tests/skill_sim.py` + `tests/test_show.py`

Interfaces: `atbShow(target @key note color zoom view cell)` returns a sentence; `atbShowClear()`, `atbShowList()`,
`atbShowRedraw()`, `atbShowTest()`. `target`: `"M5"`, `"net:OUT"`, `list(0:0 1:1)`, or a list of boxes.

- [ ] Interpreter for the subset of SKILL the file uses; its own tests on `let`, `foreach`, `@key`, `errset`, `~>`.
- [ ] Failing tests: instance, net, box, boxes; layout names `|M5`, `|M5.1`; the four cases of the review focus;
      a missing colour packet falls back; `Clear` deletes every set; `Redraw` makes them again; the stub cellview is
      never modified; `atbShowTest` names no library, cell or instance.
- [ ] Write the file, run the tests, commit.

## Task 2: `atb where GDS NET` and `skills/virtuoso-pointer/SKILL.md`

- [ ] Failing test: `atb where examples/pair_bad.gds INP` prints one `atbShow(...)` line that the interpreter runs
      and that covers the box of the net; an unknown net exits with a message.
- [ ] Write both, add a README section, run the tests, commit.

## Task 3: the 3D page on a CPU, `atb/viewer.html`

- [ ] Tiles sorted by size, view culling, a pixel limit that follows the frame time, one pass while moving, slices
      when still, the selected net always whole, picking as before.
- [ ] Measure with software rendering: 27 550 and 114 546 shapes, frame while moving under 50 ms on the same
      machine; the still picture must equal the old one (antialiasing aside).
- [ ] Look at the page by eye: moving, still, a selected net, a cut. Commit.

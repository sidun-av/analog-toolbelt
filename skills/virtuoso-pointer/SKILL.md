---
name: virtuoso-pointer
description: Point at devices, nets and areas in the designer's open Virtuoso schematic or layout window, with a short note beside them. Use whenever an answer is about a place in the design - a device that leaves saturation, a resistive via, a mismatch between two sides, a DRC or LVS error - and when the designer asks to show, mark or highlight something.
---

# Point at it in Virtuoso

The designer looks at the schematic and the layout, not at the netlist and the GDS. When a finding has a place, mark
the place in their window and keep the chat answer short.

## Calls

Load `atb_show.il`, the file beside this one, once a session, **by its absolute path**:

```
virtuoso-bridge load ~/.claude/skills/virtuoso-pointer/atb_show.il
```

"undefined function atbShow" means that Virtuoso was restarted: load it again. Send the calls through standard input,
so that the shell leaves them alone (inside a note, `"` is still written `\"`):

```
virtuoso-bridge eval --stdin <<'EOF'
atbShow("M5" ?note "M5 leaves saturation at ss, -40 C")
EOF
```

| | |
|---|---|
| `atbShow("M5" ?note "...")` | an instance |
| `atbShow("net:VOUT1" ?note "...")` | a net |
| `atbShow(list(1.2:3.4 5.6:7.8) ?note "...")` | an area, in the coordinates of the cell |
| `atbShow(list("M1" "M2" "net:TAIL") ?note "...")` | several things as one mark with one note |
| `atbShowRuler("net:A" "net:B" ?note "...")` | in a layout: a ruler across the narrowest gap; an end can be a device, a net, an area or a point |
| `atbShowRuler(1.2:3.4 5.6:3.4)` | a ruler from point to point |
| `?view "layout"`, `?cell "ota"`, `?cell "lib/ota"` | which window, when several are open |
| `?color 3` | 1 to 9; without it every mark gets the next free one; 6 and 8 can look alike |
| `?zoom nil` | leave the view where it is; a hidden window then stays hidden |
| `atbShowFit()` | zoom to all marks |
| `atbShowRedraw()` | draw them again after moving through the hierarchy or editing |
| `atbShowDim()`, `?percent 80` | dim the drawing so that the marks stand out, in a schematic or a layout |
| `atbShowDim(?gray t)` | dim it to gray, where this Virtuoso can |
| `atbShowLayers(list("M1" "M2"))` | show only these layers of a layout |
| `atbShowNormal()` | end the dimming and bring the layers back; the marks stay |
| `atbShowPicture("/path/new.png")` | save what the window shows |
| `atbShowList()`, `atbShowClear()` | what is marked; remove everything, and `atbShowNormal()` |

A call that fails marks nothing, and its message says what to do.

## How to point well

1. `atbShowClear()` before a new subject. Old marks beside new ones mislead, and `atbShowRedraw()` and
   `atbShowFit()` bring back every mark since the last clear, also after the window was closed.
2. At most five marks for one question. For more, mark the worst and say how many are left out.
3. A note is one fact with its number and its condition: `Vds - Vdsat = 12 mV, ss, -40 C`. Under 60 characters, under
   20 when several marks are close together. The reasoning belongs in the chat.
4. Notes are plain ASCII English, whatever language the chat is in: `deg`, `uA`, `Ohm`, `+/-`. The label font has no
   other letters.
5. Several marks: give the later ones `?zoom nil`, then call `atbShowFit()`.
6. In the chat, name what you marked and in which window, so that the designer knows where to look.
7. Mark only what you have measured or read. If it is a guess, the note says `guess:`.
8. In a crowded drawing dim it, and say in the chat that `atbShowNormal()` ends it. It is the designer's window: do
   not leave it dimmed, or with layers hidden, when the subject is closed.
9. A dimmed window that looks no different, or that dims the marks too: say so and call `atbShowNormal()`.

## Rulers

- The number is written for you; the note only says what it means: `?note "min 0.28"`.
- Two nets are compared layer by layer, by the wiring drawn in this cell. Metal inside a device or a cell below is not
  seen, so the true gap can be smaller. The ruler is for showing a place; DRC decides whether it is legal.
- `at least` and `>=` mean that a bent wire or a polygon was measured by its outline. Give two points for the exact
  number.

## To see what the designer sees

`atbShowPicture` writes a PNG on the machine where Virtuoso runs. It shows the design, so ask before the first one, and
do not send it anywhere else. Look at it when you are unsure whether the marks can be read; delete it afterwards.

## Names

- The window shows one level. For `I0.M4` open the cell of `I0` first, then point at `M4`.
- `M5<2>` finds the array `M5<0:3>`, `net:D<3>` the bus `D<3:0>`: the drawing has only one symbol or wire for all of
  them, so say in the note which one you mean.
- While a cell is edited in place, names and areas are those of that cell. For the cell around it, name it:
  `?cell "top"`.
- A net in a layout needs connectivity. "no net" or "no shapes" there means that the layout has none: go by the GDS.

## A net in a layout without connectivity

Where Virtuoso was started, so that `strmout` finds `cds.lib`:

```
d=$(mktemp -d)        # readable only by you; /tmp itself is open to everyone on the server
strmout -library LIB -topCell CELL -view layout -strmFile $d/CELL.gds -logFile $d/strmout.log
atb where $d/CELL.gds NET --cell CELL --note "..." | virtuoso-bridge eval --stdin
```

- `strmout` reads what was saved last. Ask the designer to save first, or say that the marks show the last save.
- `atb` may be the one file `atb.pyz`: then `python3 /path/to/atb.pyz where ...`.
- "this process is not built in": it needs `--stack FILE.json`. Ask the designer whether they have one;
  `atb layers $d/CELL.gds -o stack.json` starts a new one.
- It leaves vias out. `--layer` names the layers to mark instead: `--layer met1 --layer via`. The names are those of
  the stack; a wrong one is an error that lists them.
- Lines that begin with `SHORT?` or `OPEN?` are findings of their own. Tell the designer.
- Delete `$d` when you are done.

## Not for

Changing the design, or passing judgement on it. The marks and the rulers are an overlay; the cellview is not touched.

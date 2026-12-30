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
| `?view "layout"`, `?cell "ota"`, `?cell "lib/ota"` | which window, when several are open |
| `?color 3` | 1 to 9; without it every mark gets the next free one; 6 and 8 can look alike |
| `?zoom nil` | leave the view where it is; a hidden window then stays hidden |
| `atbShowFit()` | zoom to all marks |
| `atbShowRedraw()` | draw them again after moving through the hierarchy or editing |
| `atbShowList()`, `atbShowClear()` | what is marked; remove everything |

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

Changing the design, or passing judgement on it. The marks are an overlay; the cellview is not touched.

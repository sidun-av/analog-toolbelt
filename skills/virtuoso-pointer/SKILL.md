---
name: virtuoso-pointer
description: Point at devices, nets and areas in the designer's open Virtuoso schematic or layout window, with a short note beside them. Use whenever an answer is about a place in the design - a device that leaves saturation, a resistive via, a mismatch between two sides, a DRC or LVS error - and when the designer asks to show, mark or highlight something.
---

# Point at it in Virtuoso

The designer looks at the schematic and the layout, not at the netlist and the GDS. When a finding has a place, mark
the place in their window and keep the chat answer short.

## Calls

Send them with `virtuoso-bridge eval '...'`. Load the file once a session: `virtuoso-bridge load skill/atb_show.il`.

| | |
|---|---|
| `atbShow("M5" ?note "...")` | an instance |
| `atbShow("net:VOUT1" ?note "...")` | a net |
| `atbShow(list(1.2:3.4 5.6:7.8) ?note "...")` | an area, in the units of the window |
| `?view "layout"`, `?cell "ota"` | which window, when several are open |
| `?color 3` | 1 to 9; without it every mark gets the next free one |
| `?zoom nil` | leave the view where it is |
| `atbShowFit()` | zoom to all marks |
| `atbShowRedraw()` | draw them again after moving through the hierarchy |
| `atbShowList()`, `atbShowClear()` | what is marked; remove everything |

A call that fails marks nothing, and its message says what to do.

## How to point well

1. `atbShowClear()` before a new subject. Old marks beside new ones mislead.
2. At most five marks for one question. For more, mark the worst and say how many are left out.
3. A note is one fact with its number and its condition: `Vds - Vdsat = 12 mV, ss, -40 C`. Under 60 characters, under
   20 when several marks are close together. The reasoning belongs in the chat.
4. Several marks: give the later ones `?zoom nil`, then call `atbShowFit()`.
5. In the chat, name what you marked and in which window, so that the designer knows where to look.
6. Mark only what you have measured or read. If it is a guess, the note says `guess:`.

## Names

- The window shows one level. For `I0.M4` open the cell of `I0` first, then point at `M4`.
- A net in a layout needs connectivity. Without it, stream the layout out and run
  `atb where cell.gds NET --note "..."`; it prints the call to send. Send only the last line, starting with `atbShow(`.

## Not for

Changing the design, or passing judgement on it. The marks are an overlay and are gone when the window closes.

# Note to the agent: what to check on the branch `feat/view`

You have already proved the marks in Virtuoso IC25.1. This branch adds rulers, dimming, layers, a picture of the window
and marks for several things at once. **None of it has ever run in Virtuoso.** It was written from other people's
published code and tested against a stand-in, so expect something to be wrong, and tell us what.

Three questions matter most, in this order:

1. While the window is dimmed, do our marks stay bright? In a schematic, and in a layout?
2. Does dimming by a window property work in a schematic at all? We have seen it in code for layouts only.
3. What is the property for gray dimming called, if this version has it?

The rules, the ways to reach the CIW and what to do when something fails are in [agent-check.md](agent-check.md),
parts 1, 3, 4 and 6. In short: a licensed Virtuoso, a scratch library, text only in the report, no names from the
designer's work, no push.

## 1. Get the branch

```sh
git clone --depth 1 -b feat/view https://github.com/sidun-av/analog-toolbelt.git atb-view
cd atb-view
python3 -m unittest discover -s tests      # ends with OK
```

Load `skills/virtuoso-pointer/atb_show.il` by its absolute path. It replaces the version that is loaded; no restart is
needed. If Cadence's checker is there: `sklint(?file "/absolute/path/atb_show.il")`.

## 2. Prepare

**Schematic:** `atbscratch/atbtest/schematic` from the last check: a transistor `M0`, a resistor, a wire `OUT`.

**Layout:** make one with known distances. Put two metal layers of your process in the first two lines and paste this
into the CIW:

```
atbL1 = "M1"
atbL2 = "M2"
procedure(atbNoteFig(cv net fig)
  dbAddFigToNet(fig dbFindNetByName(cv net) || dbMakeNet(cv net))
)
atbCell = dbOpenCellViewByType("atbscratch" "atbgap" "layout" "maskLayout" "w")
atbNoteFig(atbCell "A" dbCreateRect(atbCell list(atbL1 "drawing") list(0:0 10:1)))
atbNoteFig(atbCell "B" dbCreateRect(atbCell list(atbL1 "drawing") list(0:3 10:4)))
atbNoteFig(atbCell "D" dbCreateRect(atbCell list(atbL1 "drawing") list(12:5 14:6)))
atbNoteFig(atbCell "E" dbCreateRect(atbCell list(atbL2 "drawing") list(0:-4 10:-3)))
atbNoteFig(atbCell "C" dbCreatePath(atbCell list(atbL1 "drawing") list(0:10 10:10 10:6) 0.2))
dbSave(atbCell)
```

Then open `atbscratch/atbgap/layout` in a window. Keep only these two windows open: with two layouts on the
screen our calls ask which one you mean, and then need `?cell "atbgap"`.

The lines above have not run in Virtuoso either. If one fails, draw the shapes by hand and give them their nets.

## 3. Check

Go in this order. After each step write down what happened, not what should have.

**Step 1. Self-test.** Run `atbShowTest(?view "schematic")` and `atbShowTest(?view "layout")`. Send both reports whole.
New in them: `atbShow, two at once`, `atbShowRuler`, `dimming`, `gray dimming`, `layers`, `hiWindowSaveImage` and the line
`dimming properties`. Then `atbShowClear()`.

**Step 2. Dimming, in the schematic.** Look at the screen after every call.

| Call | Expected |
|---|---|
| `atbShow("M0" ?note "bright" ?view "schematic")` | frame and note |
| `atbShowDim(?view "schematic")` | the drawing is dimmed; **frame and note are as bright as before** |
| `atbShowDim(?view "schematic" ?percent 80)` | dimmed more; say so if a higher number dims less |
| `atbShowDim(?view "schematic" ?gray t)` | gray, or refused with "no property for gray dimming" |
| `atbShowNormal()` | the window as it was before, the mark still there |
| `atbShow(list("M0" "net:OUT") ?note "both" ?view "schematic")` | both in one colour, one note |
| `atbShowDim(?view "schematic")`, `atbShowClear()` | marks gone, dimming gone |

**Step 3. Dimming, in the layout.** The same with `atbShow("net:A" ?note "bright" ?view "layout")` and `?view "layout"`.
Also: while the layout is dimmed, does another open window change?

**Step 4. Rulers, in `atbgap`.**

| Call | The answer ends with | On the screen |
|---|---|---|
| `atbShowRuler(0:0 3:4)` | `5.000 um, dx 3.000, dy 4.000` | a line with ticks, and the number beside it |
| `atbShowRuler("net:A" "net:B")` | `2.000 um on` and your first layer | from y = 1 to y = 3 |
| `atbShowRuler("net:A" "net:D")` | `4.472 um on ..., dx 2.000, dy 4.000` | from 10:1 to 12:5 |
| `atbShowRuler("net:B" "net:C")` | `2.000 um on ..., at least: a bent shape is measured by its outline` | the note begins with `>=` |
| `atbShowRuler("net:A" "net:E")` | refused: `no layer in common` | nothing |

Measure A to B with Virtuoso's own ruler as well: is it the same number? Run Virtuoso's "clear all rulers": ours should
stay. `atbShowClear()` should remove ours.

**Step 5. Layers.** Hide one layer by hand in the layer palette first. Then `atbShowLayers(list("..."))` with your first
metal: only that metal and our marks are left. `atbShowNormal()`: every layer is back, **and the one you hid by hand is
still hidden**. Does the palette show the same as the drawing?

**Step 6. Picture.** `atbShowPicture("/tmp/atb-note.png" ?view "layout")` with a mark on and the window dimmed. Does the
file show both? Call it again with the same name: it should refuse. Delete the file.

**Step 7. Can it be read?** Mark `net:A` and `net:B` with a note each, add a ruler between them, then `atbShowFit()`.
Do notes cover each other? Do they cover something that matters? Is the text too big or too small, does `atbShowFit()`
stop too far away? The designer's opinion counts here more than yours; ask.

**Step 8. Untouched.** `atbCv(atbWindow("layout" nil) "layout" nil)~>modifiedButNotSaved` and the same with
`"schematic"` give what they gave before step 1.

## 4. If dimming does not work as expected

**The window does not dim, or gray is refused.** Find out what Virtuoso itself sets:

```
w = atbWindow("schematic" nil)
w~>?                                  ; the names of all properties
before = w~>??                        ; names and values
```

Now switch dimming on by hand in Options > Display, with Apply, not Save. Then look at `w~>??` again. Which names changed,
and from what to what? Do the same for the gray option if the form has one. The Help button of that form names the
settings. Also try `envGetVal("graphic" "dimmingOn")` and `envGetVal("layout" "dimmingOn")` before and after. Put the form
back when you are done. Report only the names and values that have to do with dimming: the full list holds cell names.

**The window dims, and our marks dim with it.** Then we need another way to draw them. Please tell us:

- Is a probe that is set by hand from Virtuoso's menu brighter than our mark in the same dimmed window? And a selected device?
- Does another scope help? `w~>dimmingScope = "none"`, then `hiRedraw(w)`. Which values does the form offer?
- What can a highlight set do here? `car(arrayref(atbMarks car(atbPlaces())))->set~>?`

**You found the cause.** Fix it in `atb_show.il`, make `tests/skill_sim.py` as strict as Virtuoso was, add a test that
fails without the fix, and run steps 1 to 8 again.

## 5. Report

Give this to the user as text. If you changed something, add `git diff > atb-view-fix.patch`.

```
Virtuoso version:
Commit tested:               (git rev-parse --short HEAD)
Load / sklint:               ok / messages
1. Self-test, schematic:     (the whole text)
1. Self-test, layout:        (the whole text)
2. Schematic dims:           yes / no;  marks stay bright: yes / no / not seen
2. Gray:                     works, the property is ... / refused / not in this version
2. Back to normal:           yes / no
3. Layout dims:              yes / no;  marks stay bright: yes / no / not seen
3. Other windows change:     yes / no
4. Rulers:                   row by row; same as Virtuoso's own ruler: yes / no
5. Layers:                   as described / what happened;  hidden by hand stays hidden: yes / no
6. Picture:                  as described / what happened
7. Can it be read:           what you and the designer think
8. Design untouched:         yes / no
Part 4, if needed:           what you found
Changes to atb_show.il:      none / what and why
Not checked:                 ...
```

Finish with `atbShowClear()`, close the test cells, and delete only what you created.

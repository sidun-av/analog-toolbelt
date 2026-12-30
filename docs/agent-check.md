# Task for an agent: run the pointer in a real Virtuoso

You are asked to check one SKILL file, `skills/virtuoso-pointer/atb_show.il`, in a real Cadence Virtuoso, fix what
fails, and report. It lets an agent mark a device, a net or an area in the designer's open schematic or layout window.
The marks work in Virtuoso IC25.1, where this check found one fault that the stand-in tests had let through. Dimming,
rulers, layers and pictures (part D) have not run in any Virtuoso. Any other version is new ground, and so is
everything under "Not checked yet" in `docs/pointer-acceptance.md`. An honest "this line does not work, and here is the
message" is the result we need.

Checking the branch `feat/view`? Begin with [note-to-agent.md](note-to-agent.md), which is shorter.

## 1. Before you start

- A Virtuoso that the user is licensed to run, with Cadence's own licence check in place. If the installation has been
  patched to get around that check, stop and tell the user.
- Any version. In IC25.1 only part D is left; IC23.1 and IC6.1.8 would be the most useful next.
- A session with a display, and an open CIW. `virtuoso -nograph` has no windows, so it proves nothing here.
- The user's permission to load a SKILL file there and to pass on the text of the report.

## 2. Get the files

```sh
git clone --depth 1 https://github.com/sidun-av/analog-toolbelt.git
cd analog-toolbelt
python3 -m unittest discover -s tests      # Python 3.6 or later, nothing to install; ends with OK
```

| File | What for |
|---|---|
| `skills/virtuoso-pointer/atb_show.il` | the file under test; complete in itself |
| `skills/virtuoso-pointer/SKILL.md` | how an agent uses it day to day |
| `docs/pointer-acceptance.md` | the full check, 12 steps |
| `tests/skill_sim.py`, `tests/test_show.py` | the stand-in interpreter and its tests |

No network where Virtuoso runs? Clone elsewhere and copy `atb_show.il` alone.

## 3. Reach the CIW

Either way will do.

- **By hand:** the user types the calls into the CIW and gives you the text.
- **Through [virtuoso-bridge-lite](https://github.com/Arcadia-1/virtuoso-bridge-lite):** set it up by its own guide,
  then:

```sh
virtuoso-bridge status
virtuoso-bridge load "$PWD/skills/virtuoso-pointer/atb_show.il"      # the absolute path matters
virtuoso-bridge eval --stdin <<'EOF'
atbShowTest()
EOF
```

If a call hangs, a dialog is probably open in Virtuoso. Ask the user to look; do not send the call again blindly.

## 4. Rules

- Work in a scratch library, `atbscratch`, in a cell of your own, `atbtest`. Do not open, edit or save anything else.
- Do not change the Virtuoso setup: no `.cdsinit`, no `cds.lib` of a project, no licence settings.
- Marks are an overlay. If a call of ours ever marks a cellview as modified, that is a serious fault: report it first.
- Text only in the report. No screenshots of a PDK, and no library, cell, device or company names.
- Report what you saw. If you could not look at the screen, write "not seen", not "works".

## 5. The check

**Prepare.** In `atbscratch/atbtest`, view `schematic`: one transistor `M0`, one resistor, a wire labelled `OUT`.
Check and Save. Leave the window open and in front.

**A. Load it.** `load("/absolute/path/atb_show.il")` prints:

```
atb: atbShow is ready; atbShowTest() checks it on the open window
```

If Cadence's checker is there, run `sklint(?file "/absolute/path/atb_show.il")` too and keep what it says.

**B. Self-test.** `atbShowTest()` tries every Virtuoso function that the file uses. Each check ends with `works`,
`nothing here to try it on`, or `DOES NOT WORK: ` and Virtuoso's own message. This is a good report (from the stand-in,
shortened):

```
atb show test, schematic, @(#)$CDS: virtuoso version IC23.1-64b
negative coordinates       works
geCreateHilightSet         works
...
geAddHilightFig            nothing here to try it on
geAddHilightLabel          works
...
atbShow, a device          works
atbShow, a net             works
...
a wrong name is refused    works
...
frames are confirmed       works
...
atbShowFit                 works
colour 1                   works
...
colour 9                   works
hiZoomIn                   works
instances                  2, with a bar 0, arrays 0
nets                       2, drawn as: line
dimming properties         dimmingIntensity dimmingOn dimmingScope
design untouched           yes
```

The window should now show a frame, a diagonal, and the words `colour 1` to `colour 9`, each in its own colour. The
report cannot see that, so someone has to look. Then `atbShowClear()`: all of it is gone.

**C. By eye.** One call at a time:

| Call | What should happen |
|---|---|
| `atbShow("M0" ?note "one two three four five six seven eight")` | a frame, the note above it in two lines, zoomed there |
| `atbShow("net:OUT" ?note "net" ?zoom nil)` | the wire is coloured, the view stays |
| `atbShow("M0" ?note "again")` | the first note is gone |
| `atbShowFit()` | both marks are in view |
| `atbShowList()` | returns both marks |
| move `M0`, then `atbShowRedraw()` | frame and note follow it |
| `atbShow("zz")`, `atbShow("net:zz")` | each refused with a sentence, nothing drawn |
| open another cell in the window and return | the marks are gone, and `atbShowRedraw()` brings them back |
| `atbShowClear()` | all marks are gone |

**D. Dimming, rulers, layers, pictures.** All of this is new, written from other people's published code, and has never
run in Virtuoso. The question that matters most: **while the window is dimmed, do our marks stay bright?**

| Call | What should happen |
|---|---|
| `atbShow("M0" ?note "bright")`, then `atbShowDim()` | in the schematic: the drawing is dimmed, frame and note are not |
| `atbShowDim(?percent 80)` | dimmed more |
| `atbShowDim(?gray t)` | dimmed to gray, or refused because this version has no such property |
| `atbShowNormal()` | the window looks as before, the mark is still there |
| `atbShow(list("M0" "net:OUT") ?note "both")` | one colour and one note for the two |
| in a layout: `atbShow` and `atbShowDim()` again | the same as in the schematic |
| in a layout: `atbShowRuler(0:0 3:4)` | a line with ticks, `5.000 um` beside it |
| in a layout: `atbShowRuler("net:A" "net:B")`, two nets with metal on one layer | the ruler is where the gap is narrowest, and Virtuoso's own ruler gives the same number |
| in a layout: `atbShowLayers(list("..."))` with one metal | only that metal is left, and our marks |
| `atbShowNormal()` | every layer is back, and one that was hidden before is still hidden |
| `atbShowPicture("/path/new.png")` | the file shows the window with the marks; delete it afterwards |

If a window lists no dimming property, or does not dim, copy the line `dimming properties` and this:
`hiGetCurrentWindow()~>?`. For gray, look in Options > Display > Help for the name of the setting.

**E. If you can.** Layout, edit in place, arrays such as `M1<0:3>` and buses such as `D<3:0>`: steps 7 to 9 of
`docs/pointer-acceptance.md`.

**F. Last.** `geGetEditCellView()~>modifiedButNotSaved` is what it was before you began, apart from your own move of
`M0`.

## 6. When something fails

1. Copy the exact `*Error*` text from the CIW, and the call that caused it.
2. Look the function up in the documentation of that installation (`cdnshelp`, or the bridge's
   `skills/virtuoso/references/local-docs.md`). Do not guess a signature from memory.
3. Try the one function by itself in the CIW, until you know what it takes and what it returns.
4. Fix the cause in `atb_show.il`, load the file again and repeat A to D from the start.
5. If the stand-in had let the fault through, make `tests/skill_sim.py` as strict as Virtuoso, add a test to
   `tests/test_show.py` that fails without the fix, and run all the tests.

`undefined function atbShow` means only that Virtuoso was restarted: load the file again.

Where to look first in another version:

| Suspect | Why |
|---|---|
| `geAddHilightLabel` | eight arguments, and the font and justification names must be known to Virtuoso |
| layers `y1` to `y9`, purpose `drawing` | they come from the technology or the default display file |
| `errset.errset` | the shape of the error list decides what our messages say |
| `win~>displayCellView` | the cell that the window shows; while a cell is edited in place, `win~>cellView` is the edited one |
| `dimmingOn`, `dimmingScope`, `dimmingIntensity` | properties of a window, known from code for layouts; a schematic may differ |
| `leGetValidLayerList`, `leIsLayerVisible`, `leSetLayerVisible` | each is given the technology as its last argument |
| `hiRaiseWindow`, `hiZoomIn`, `geEditToWindowPoint` | they depend on the window and on edit in place |

## 7. Finish

Run `atbShowClear()`, close the test cell, and delete `atbscratch` only if you created it. Do not push. Send back the
report, and the fix as a patch: `git diff > atb-pointer-fix.patch`.

```
Virtuoso version:            (first line of the atbShowTest report)
Reached through:             CIW by hand / virtuoso-bridge
A. load:                     ok / the error text
A. sklint:                   not run / its messages
B. atbShowTest report:       (the whole text)
B. colours, frame, diagonal: seen / missing: ... / not seen
C. by eye:                   row by row: as described / what happened instead
D. schematic dims:           yes / no; marks stay bright: yes / no; gray: yes / refused
D. layout dims:              yes / no; marks stay bright: yes / no; gray: yes / refused
D. rulers, layers, picture:  row by row: as described / what happened instead
E. layout, in place, arrays: done: ... / not done
F. design untouched:         yes / no
Changes to atb_show.il:      none / what and why
Not checked:                 ...
```

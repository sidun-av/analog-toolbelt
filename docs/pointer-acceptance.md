# Checking the pointer in a real Virtuoso

Nobody has run `atb_show.il` in Virtuoso yet. This is the check that would prove it, in the order in which a failure
is cheapest to find. The first two steps take a minute and already answer most of it.

Handing it to an agent? Give it [agent-check.md](agent-check.md).

Use a scratch library and a cell of your own, `atbtest`: one transistor `M0`, one resistor, a wire labelled `OUT`,
Check and Save. **Send text only, no pictures of a PDK**, and ask first if your company has rules about that.

1. In the CIW: `load("/path/to/atb_show.il")`. It answers `atb: atbShow is ready`. If you have Cadence's own checker,
   `sklint(?file "/path/to/atb_show.il")` as well.
2. With the schematic on top: `atbShowTest()`. Every line says `works` or `nothing here to try it on`. On the screen: a
   frame, a diagonal, and the words `colour 1` to `colour 9` in nine colours. Then `atbShowClear()`: all gone.
3. By eye:

   | Call | What you should see |
   |---|---|
   | `atbShow("M0" ?note "one two three four five six seven eight")` | a frame, two lines above it, zoomed there |
   | `atbShow("net:OUT" ?note "net" ?zoom nil)` | the wire coloured, the view unchanged |
   | `atbShow("M0" ?note "again")` | the first note is gone |
   | `atbShowFit()` | both marks in view |

4. Descend into another cell and return. Are the marks still there? `atbShowRedraw()`: now they are.
5. Move `M0`, then `atbShowRedraw()`: frame and note follow.
6. `atbShow("zz")`, `atbShow("net:zz")`: each is refused with a sentence, and nothing is added.
7. In a layout from Layout XL: `atbShow("M0" ?view "layout")`. Is it found? With the schematic in front, does the layout
   come to the front?
8. In the layout one level up, edit the cell in place and repeat `atbShow("M0")`: the frame sits on the device and the
   zoom goes there.
9. If you use an array, `atbShow("M1<2>")` for `M1<0:3>`; if you have a bus, `atbShow("net:D<3>")` for `D<3:0>`.
10. Through the bridge: `echo 'atbShowTest()' | virtuoso-bridge eval --stdin` gives the same report.
11. `geGetEditCellView()~>modifiedButNotSaved` is what it was before you began.

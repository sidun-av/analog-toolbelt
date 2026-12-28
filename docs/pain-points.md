# What slows an analog designer down

Written in December 2026 to decide what this repository should hold. There is no public survey of how analog
designers spend their time that we could find. So each point below says where it comes from, and the weak ones
are marked.

## A day, roughly

Size and simulate; wait; read results over corners; fix; hand over to layout; review the layout; extract;
simulate again; find out why it got worse; explain it all in a review. The loops between these steps cost
more than the steps.

## What we found

| Problem | Evidence | Strength | Tool here |
|---|---|---|---|
| After extraction the circuit is worse and nobody knows which wire did it | A first-time designer: ["our already terrible performance was further decimated"](https://positivefb.com/2022/02/08/my-first-ic-a-mini-memoir/). A vendor puts circuit analysis and debug at [35 to 50 % of project time](https://ansys.com/blog/lowering-analog-design-costs-with-strategic-approach) | One personal account; vendor estimate | `view`, `rc` |
| A symmetric layout simulates as mismatched | One team spent ["more than two weeks, without success"](https://www.synopsys.com/blogs/chip-design/symmetric-layouts-showing-mismatches-spice-simulations.html); the cause was how the extractor spread coupling capacitance | Vendor case | `match`, `symmetry` |
| Results over corners are hard to read and compare | A designer of ten years on calculations over simulator outputs: ["clunky and inconsistent"](https://news.ycombinator.com/item?id=26427666). Threads on exporting corner data go back [to 2007](https://designers-guide.org/forum/YaBB.pl?num=1171308140) | First-hand, partly old | `corners` |
| Pass or fail is judged by eye | ["many analog designers still need to manually 'eyeball' the waveforms"](https://semiengineering.com/making-analog-more-reliable/) | Vendor | `corners` |
| Each corner overwrites the operating point of the last | ["Seems such a pity to lose such valuable information"](https://designers-guide.org/forum/YaBB.pl?num=1157537109) | First-hand, 2006 | `op` |
| A small wiring mistake reaches silicon | ["forgetting to connrct two nodes and not realizing till the silicon failing"](https://news.ycombinator.com/item?id=41027360) | First-hand | `netdiff`, and label checks in `view` |
| A kit update changes a finished design | ["Then the next time they simulate, everything is busted."](https://semiengineering.com/big-changes-ahead-for-analog-design) | Vendor | `corners --before`, `netdiff` |
| Simulations take days or weeks | ["this would be great to avoid multi week simulations"](https://news.ycombinator.com/item?id=26426841) | First-hand | none; this is the simulator's job |
| Design intent lives in people's heads | ["carry their design intent only in the designers' heads"](https://arxiv.org/pdf/2610.15240) | Academic opinion | none yet |

Assumed from how the work is organised, without a source we could read: servers without internet or
installation rights, slow remote desktops, and the hours spent on review slides. They shaped the form of these
tools (one file, no packages, plain text and Markdown out) more than their function.

## What already exists

Look here first; some of these do more than this repository.

| Need | Open source | Commercial |
|---|---|---|
| 3D layout | [GDS3D](https://github.com/trilomix/GDS3D), KLayout's 2.5D view, [GDS2WebGL](https://github.com/s-holst/GDS2WebGL) | Quantus geometry viewer |
| Parasitic debugging | [RCC Manager](https://github.com/dd-catalyst/RCC-Manager): deeper than `rc` here, with crosstalk and what-if analysis | ParagonX, Quantus Insight |
| Extraction | [KLayout-PEX](https://github.com/iic-jku/klayout-pex), Magic | Quantus, StarRC, Calibre |
| Spectre data in Python | [psf_utils](https://github.com/KenKundert/psf_utils) | |

What we did not find in the open: one place where you click a net in 3D and see its extracted parasitics on the
metal, and anything that reads an ADE results table and says which spec is about to break and why.

## Next, in this order

1. Run the 3D view on a commercial extraction, and the menu inside Virtuoso.
2. Click a resistor in 3D and jump to it in Virtuoso; today the page only copies a zoom command for a net.
3. Current density per segment, for a first look at electromigration.
4. A testbench record: which netlist, models and corners gave this table.
5. Coupling as a flow of its own: which aggressor moves this node, given its slew and the node impedance.

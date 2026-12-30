# analog-toolbelt

Small tools for the parts of analog IC design that eat the day: finding the parasitic that broke the
post-layout run, checking that a matched pair is matched, reading 65 corners, and seeing what
changed since last week.

**[Open the live 3D example](https://sidun-av.github.io/analog-toolbelt/)**: click `INP`, then `CLK`.

![An input pair in 3D: INP selected, the clock line coupled to it in orange](docs/img/coupling.png)

- One file, `atb.pyz`, about 150 kB. Needs Python 3.6 or newer and nothing else.
- Works offline. It reads files and writes files; nothing leaves the machine.
- The 3D view is a single HTML page that opens in the browser already on the server.

## Get it

Download `atb.pyz` from [Releases](https://github.com/sidun-av/analog-toolbelt/releases), copy it to
the design server, and run it:

```sh
python3 atb.pyz --help
```

Or install from source with `pip install .`, which gives you the command `atb`.

## What it answers

| Question | Command |
|---|---|
| Where is this net, and what couples to it? | `atb view cell.gds --dspf cell.dspf --open` |
| Can the agent show me the place in my own window? | `atbShow("M5" ?note "...")` in [Virtuoso](#an-agent-that-points) |
| Which piece of metal makes this path resistive? | `atb rc cell.dspf INP --from INP --to M1:g` |
| Is my matched pair matched after extraction? | `atb match cell.dspf INP INN --swap OUTN=OUTP` |
| Is it matched as drawn, before extraction? | `atb symmetry cell.gds INP INN --swap OUTN=OUTP` |
| What did the last layout change do? | `atb rcdiff old.dspf new.dspf` |
| Which spec is closest to failing, where, and what moves it? | `atb corners results.csv` |
| What got better or worse since the last run? | `atb corners new.csv --before old.csv` |
| Which devices leave saturation, in which corner? | `atb op psf/*/dcOpInfo.info` |
| What really changed in the schematic? | `atb netdiff old/input.scs new/input.scs` |

`match`, `symmetry`, `corners`, `op` and `netdiff` exit with 1 when they find something, so they fit in a
script or a pre-tapeout check.

### 3D view

![The path from INP to a gate, coloured by how much each piece adds](docs/img/resistance.png)

Click a shape to select its whole net. Pick two pins to see where the resistance sits: red pieces add the
most. Click a neighbour to colour it. **Spread** lifts the layers apart, **Cut** slices the block,
**Ruler** measures. Keys: `T` top, `I` 3D, `F` fit, `R` ruler, `Esc` clear. Drag to turn, Shift-drag to move.

It needs no graphics card. While the view moves, the smallest shapes are left out, as many as your machine needs to
stay smooth; when it stops, everything is drawn. With software rendering on a laptop processor (Apple M4), a layout
of 114 000 shapes moves at 25 to 30 ms a frame and is complete 0.3 s after it stops; one of 467 000 shapes moves
just as well and is complete within a second. Expect a slower server to leave out more. If the browser says that WebGL 2 is
missing: in Firefox set `webgl.force-enabled` to true in `about:config`; start Chrome with
`--enable-unsafe-swiftshader`.

sky130, gf180mcu and ihp-sg13g2 are built in. For your own process, write a short
[stack file](docs/stack.md) once.

The page contains your layout. Treat it with the same care as the GDS.

### Matched pair

```
$ atb match examples/pair_bad.dspf INP INN --swap OUTN=OUTP
                             INP        INN  difference
---------------------  ---------  ---------  ----------  --------  ---
C total                 1.829 fF   1.362 fF    466.6 aF  +29.24 %  <--
C to CLK                522.2 aF        0 F    522.2 aF  +32.73 %  <--
C to OUTN / OUTP        574.5 aF   379.7 aF    194.8 aF  +12.21 %  <--
R to the farthest pin  405.2 Ohm  267.5 Ohm   137.8 Ohm  +40.96 %  <--
```

`--swap OUTN=OUTP` says these two trade places in the mirror image. (Output shortened.)

### Corners

Export the results table from ADE Explorer, Assembler or XL as CSV.

```
12 specs over 65 points: 0 fail, 3 within 10 % of the limit

      test      output  spec     worst  margin  where                                                        moved by
----  --------  ------  -----  -------  ------  -----------------------------------------------------------  ----------------
near  main      CMRR    > 60     61.54    +3 %  Corner_26 (temperature=-25, vdd_val=1.98, ff, ff_ll_res, …)  l65ll_v181 #2 87 %
ok    main      Noise   < 55n  45.73 n   +17 %  Corner_49 (temperature=85, vdd_val=1.62, ff, ss_ll_res, …)   temperature 53 %
```

"Moved by" is the one condition that alone explains most of the spread. `--markdown table.md` writes the
table for a design review. `--specs specs.csv` adds limits when the export has none.

### Netlist changes

```
$ atb netdiff examples/ota_v1.scs examples/ota_v2.scs
cell  what    name  change
----  ------  ----  ----------------------
ota   added   C1    capacitor (OUT net017)
      size    M4    w: (8u) -> (9u)
      wiring  M5    bulk: VSS -> 0

Renamed, no electrical change: C0 -> CL, net1 -> net017
```

Order, formatting, `0.5u` against `500n`, renamed nets and layout-derived parameters are not reported.

### Open PDKs, no licence needed

[KLayout-PEX](https://github.com/iic-jku/klayout-pex) extracts, `atb` shows:

```sh
kpex extract --pdk sky130A --gds cell.gds --2.5D --mode RC --out-dir pex
atb kpex pex --gds cell.gds -o cell.dspf
atb view cell.gds --dspf cell.dspf --open
```

### From inside Virtuoso

[`skill/atb.il`](skill/atb.il) adds a menu that streams out the open layout and opens the 3D view.
**It has not been run in Virtuoso yet.** If you try it, please say how it went. Everything else works from
the files Virtuoso already writes.

### An agent that points

An agent that drives Virtuoso, for example Claude Code through
[virtuoso-bridge-lite](https://github.com/Arcadia-1/virtuoso-bridge-lite), reads the netlist and the GDS. You look
at the schematic and the layout. [`atb_show.il`](skills/virtuoso-pointer/atb_show.il) lets it point at things in your window:

```
atbShow("M5" ?note "leaves saturation at ss, -40 C")
atbShow("net:VOUT1" ?note "210 Ohm, one via" ?view "layout")
atbShowRuler("net:INP" "net:INN" ?note "min 0.28")
atbShowDim()
atbShowClear()
```

It frames the device, the net or the area, writes the note above it and zooms there. The marks are an overlay: the
cellview is not changed, and read-only is fine. For a layout whose shapes do not know their net,
`atb where cell.gds INP --note "..."` finds them in the GDS and prints the call.

A ruler lies across the narrowest gap between two nets or devices of a layout, or from point to point. `atbShowDim()`
dims the drawing so that the marks stand out, `atbShowLayers` leaves only some layers of a layout, and `atbShowPicture`
saves the window for an agent that cannot see the screen. `atbShowClear()` puts the window back as it was.

To set it up, copy the folder [`skills/virtuoso-pointer`](skills/virtuoso-pointer/SKILL.md) to `~/.claude/skills`
(it is `virtuoso-pointer.zip` in Releases). The agent finds in it what to load and what to call. Without an agent, type
`load("/path/to/atb_show.il")` in the CIW.

The marks have been run in Virtuoso IC25.1, in a schematic, in a layout and with a cell edited in place; other versions
are untried. **Rulers, dimming, layers and pictures have not been run in Virtuoso yet.** `atbShowTest()` on an open
window of a scratch cell takes a second: it tries the Virtuoso functions one by one and then the tool itself, says what
works in your version and, where something does not, Virtuoso's own message. The report has no names from your design.
[docs/pointer-acceptance.md](docs/pointer-acceptance.md) is the longer check, five minutes by eye. Either is welcome
as an issue.

## What has been checked

| Part | Checked against |
|---|---|
| Resistance and RC delay | ngspice, 33 paths in extracted cells, agree to 10 digits or better |
| DSPF reading | public files written by Quantus 22.1, StarRC 2018 and 2023, Calibre xACT 2018, and KLayout-PEX |
| 3D view without a graphics card | Chrome's software renderer on a Mac, up to 467 000 shapes; **not yet** a Linux server or Firefox |
| 3D view with parasitics | KLayout-PEX extractions on sky130; **not yet** a commercial extraction with its GDS |
| Corners | twelve public ADE exports, four of them with specs; with and without sweeps, corners and per-corner specs |
| Operating points | public Spectre files, versions 18.1 to 25.1 |
| Pointing in Virtuoso | Virtuoso IC25.1: schematic, layout, edit in place, arrays, a bus; **not yet** a layout made by Layout XL, mosaics, or virtuoso-bridge with a real Virtuoso behind it |
| Netlists | public ADE netlists for Spectre; SPICE and CDL only with small tests |

## Limits worth knowing

- The net tracer follows metal, vias, poly and diffusion. It does not know wells, substrate, resistor
  bodies or MIM plates, so it does not replace LVS.
- `symmetry` compares amounts per layer and neighbours by bounding box. It will not see a rotated device
  or a well edge.
- RC delay is the Elmore delay with every other net quiet. It ranks paths; it does not replace a simulation.
- `netdiff` does not open included files.
- `op` reads one operating point per file, not a sweep.
- OASIS and binary PSF are not read. Stream out GDSII; run Spectre with `-format psfascii`.

## Why these tools

[docs/pain-points.md](docs/pain-points.md) lists what makes the work slow, how strong the evidence is, what already
exists, and what comes next. Is your worst hour missing? Open an issue.

## Contributing

`python3 -m unittest discover -s tests` runs everything. A bug report with the smallest file that shows it is
worth the most. **Never attach files from your employer or a foundry PDK under NDA**: rename and redraw the
case on an open PDK.

MIT licence. Virtuoso, Spectre, Quantus, StarRC and Calibre belong to their owners; this project has no
connection with them.

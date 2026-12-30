import base64
import contextlib
import io
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from atb import cli, corners, dspf, gds, geom, netlist, nets, op, solve, stack, units, view  # noqa: E402

EX = os.path.join(ROOT, "examples")


def box(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


class Temp(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)

    def file(self, name, text):
        path = os.path.join(self.dir, name)
        with open(path, "w") as fh:
            fh.write(text)
        return path

    def run_cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(list(args))
        return code, out.getvalue(), err.getvalue()


class Units(unittest.TestCase):
    def test_spice_is_case_insensitive_and_meg_is_mega(self):
        self.assertAlmostEqual(units.spice("12.5F"), 12.5e-15)
        self.assertEqual(units.spice("1M"), 1e-3)
        self.assertEqual(units.spice("1MEG"), 1e6)
        self.assertEqual(units.spice("3kOhm"), 3000)
        self.assertIsNone(units.spice("nch"))

    def test_ade_is_case_sensitive(self):
        self.assertEqual(units.si("15M"), 15e6)
        self.assertEqual(units.si("50m"), 0.05)
        self.assertEqual(units.si("63 dB"), 63)
        self.assertIsNone(units.si("Eval Err"))

    def test_eng(self):
        self.assertEqual(units.eng(1.25e-14, "F"), "12.5 fF")
        self.assertEqual(units.eng(0, "V"), "0 V")
        self.assertEqual(units.eng(float("inf"), "Ohm"), "open")


class Geometry(unittest.TestCase):
    def total(self, pieces):
        return sum(abs(geom.area(p[4])) for p in pieces)

    def test_l_shape_and_circle_keep_their_area(self):
        import math
        shape = [(0, 0), (4, 0), (4, 1), (1, 1), (1, 3), (0, 3)]
        self.assertAlmostEqual(self.total(geom.decompose(shape)), 6)
        circle = [(math.cos(t * math.pi / 16), math.sin(t * math.pi / 16)) for t in range(32)]
        self.assertAlmostEqual(self.total(geom.decompose(circle)), geom.area(circle), places=9)

    def test_keyhole_ring_has_a_hole(self):
        ring = [(0, 0), (6, 0), (6, 6), (0, 6), (0, 2), (2, 2), (2, 4), (4, 4), (4, 2), (0, 2)]
        pieces = geom.decompose(ring)
        self.assertAlmostEqual(self.total(pieces), 32)
        self.assertFalse(any(geom.contains(p, 3, 3) for p in pieces))

    def test_touching(self):
        a = geom.rect(0, 0, 1, 1)
        self.assertTrue(geom.overlap(a, geom.rect(1, 0, 2, 1)))              # an edge
        self.assertFalse(geom.overlap(a, geom.rect(1, 1, 2, 2)))             # a corner
        self.assertFalse(geom.overlap(a, geom.rect(1, 0, 2, 1), need_area=True))
        self.assertFalse(geom.overlap(a, geom.piece([(1.9, 0), (2, 1.9), (0.5, 2)])))

    def test_subtract(self):
        left = geom.subtract(geom.rect(0, 0, 10, 2), geom.rect(4, -1, 5, 3))
        self.assertAlmostEqual(self.total(left), 18)
        self.assertEqual(len(left), 2)


class Layouts(Temp):
    def layout(self, polys, texts=(), refs=None):
        path = os.path.join(self.dir, "t.gds")
        cells = {"top": {"polys": polys, "texts": texts, "refs": refs or []}}
        gds.write(path, cells)
        lib = gds.read(path)
        a, b, _ = lib.flatten("top")
        return nets.Layout(stack.load("sky130"), a, b)

    def test_crossing_wires_join_only_through_a_via(self):
        m1, m2 = ((68, 20), box(0, 0, 10, 1)), ((69, 20), box(4, -5, 5, 5))
        self.assertEqual(len(self.layout([m1, m2]).nets), 2)
        self.assertEqual(len(self.layout([m1, m2, ((68, 44), box(4.4, 0.4, 4.6, 0.6))]).nets), 1)

    def test_gate_splits_source_from_drain(self):
        lay = self.layout([((65, 20), box(0, 0, 3, 1)), ((66, 20), box(1, -1, 2, 2))])
        self.assertEqual(len(lay.nets), 3)

    def test_labels_name_nets_and_expose_shorts_and_opens(self):
        lay = self.layout([((68, 20), box(0, 0, 10, 1)), ((68, 20), box(0, 5, 10, 6))],
                          [((68, 5), 1, 0.5, "A"), ((68, 5), 9, 0.5, "B"), ((68, 5), 1, 5.5, "A")])
        text = "\n".join(lay.warnings)
        self.assertIn("SHORT", text)
        self.assertIn("OPEN", text)

    def test_rotated_mirrored_array(self):
        lib = gds.Library()
        child, top = gds.Cell("c"), gds.Cell("t")
        child.polys.append(((68, 20), [(0, 0), (2000, 0), (2000, 1000), (0, 1000)]))
        gds._finish(top, {"kind": 0x0B, "layer": 0, "type": 0, "xy": [(0, 0), (0, 10000), (-9000, 0)],
                          "colrow": (2, 3), "angle": 90.0, "mag": 1.0, "strans": 0x8000, "s": "c"})
        lib.cells = {"c": child, "t": top}
        polys, _, _ = lib.flatten("t")
        self.assertEqual(len(polys), 6)
        xs = [p[0] for _, pts in polys for p in pts]
        ys = [p[1] for _, pts in polys for p in pts]
        # mirrored about x then turned by 90: the 2 x 1 box covers x 0..1, y 0..2
        self.assertAlmostEqual(min(xs), -6)
        self.assertAlmostEqual(max(xs), 1)
        self.assertAlmostEqual(max(ys), 7)

    def test_path_with_a_corner(self):
        poly = gds._path_polygon([(0, 0), (10, 0), (10, 10)], 2, 0, 0, 0)
        self.assertAlmostEqual(abs(geom.area(poly)), 40)

    def test_unknown_process_is_explained(self):
        path = os.path.join(self.dir, "x.gds")
        gds.write(path, {"a": {"polys": [((201, 7), box(0, 0, 1, 1))]}})
        code, _, err = self.run_cli("view", path)
        self.assertEqual(code, 2)
        self.assertIn("atb layers", err)
        code, _, _ = self.run_cli("layers", path, "-o", os.path.join(self.dir, "s.json"))
        self.assertEqual(code, 0)
        code, _, _ = self.run_cli("view", path, "--stack", os.path.join(self.dir, "s.json"),
                                  "-o", os.path.join(self.dir, "x.html"))
        self.assertEqual(code, 0)


STARRC = """*
*|DSPF 1.3
*|DESIGN inv
*|DIVIDER |
*|DELIMITER :
*LAYER_MAP
*0 SUBSTRATE
*9 m1    ITF=M1
*|GROUND_NET 0
.SUBCKT inv A Y
*|NET A 3e-3PF
*|P (A B 0 0.1000 0.2000) // $llx=0.1 $lly=0.2 $urx=0.1 $ury=0.2 $lvl=9
*|I (MM0:GATE MM0 GATE I 0 0.5000 0.2000) // $llx=0.5 $lly=0.2 $urx=0.5 $ury=0.2 $lvl=9
*|S (A:1 0.3000 0.2000) // $llx=0.3 $lly=0.2 $urx=0.3 $ury=0.2 $lvl=9
Cg1 A:1 0 1e-15
C2 A:1 Y:1 2e-15
R1 A A:1 10 $l=0.2 $w=0.05 $lvl=9
R2 A:1 MM0:GATE 20 $l=0.2 $w=0.05 $lvl=9
*|NET Y 2e-3PF
*|S (Y:1 0.3 0.6)
R3 Y Y:1 5
.ENDS
"""


class Parasitics(Temp):
    def test_starrc_dialect(self):
        p = dspf.read(self.file("a.spf", STARRC))
        a = p.nets["A"]
        self.assertAlmostEqual(a.cground, 1e-15)
        self.assertAlmostEqual(a.coupling["Y"], 2e-15)
        self.assertAlmostEqual(p.nets["Y"].coupling["A"], 2e-15)
        self.assertEqual(p.xy["MM0:GATE"], (0.5, 0.2))
        self.assertEqual(p.res[0].layer, "m1")
        self.assertEqual(p.pin(a, "MM0:GATE"), "MM0:GATE")

    def test_quantus_dialect_grounds_and_delimiter(self):
        p = dspf.read(self.file("q.dspf", """*|DSPF 1.5
*|DELIMITER #
*|GROUND_NET VSS
.SUBCKT INV A VSS
*|NET A 0.001PF
*|P (A X 0 0.4750 2.0250)
*|I (MX2/M0#g MX2/M0 g X 0 0.4750 0.9700)
Rg1 MX2/M0#g A#7 373.18 $W=0.15
Rg2 A#7 A 1.5 $metal1_conn
C1 A#7 VSS 7.5e-17
.ENDS
"""))
        self.assertAlmostEqual(p.nets["A"].cground, 7.5e-17)
        self.assertEqual(p.res[1].layer, "metal1_conn")
        self.assertEqual([x[1] for x in p.nets["A"].pins], ["A", "MX2/M0:g"])

    def test_node_names_that_start_with_a_dollar(self):
        p = dspf.read(self.file("k.spice", ".SUBCKT t X\nR1 \\$17 \\$17.$2.li1 100\nC1 \\$17.$2.li1 0 1f\n.ENDS\n"))
        self.assertEqual(list(p.nets), ["$17"])
        self.assertAlmostEqual(p.res[0].value, 100)

    def test_series_parallel_and_shares(self):
        r = [dspf.R("a", "1", "2", 20.0, "", 0), dspf.R("b", "1", "2", 60.0, "", 0),
             dspf.R("c", "2", "3", 5.0, "", 0), dspf.R("d", "3", "4", 0.0, "", 0),
             dspf.R("e", "9", "8", 1.0, "", 0)]
        n = solve.Network(r, "4")
        self.assertAlmostEqual(n.resistance("1"), 20.0)
        parts = n.contributions("1")
        self.assertAlmostEqual(sum(p[0] for p in parts), 20.0)
        self.assertAlmostEqual({p[2].name: p[0] for p in parts}["a"], 11.25)
        self.assertEqual(n.resistance("9"), float("inf"))

    def test_big_grid_against_a_dense_answer(self):
        # Corner to corner of a 2 x 2 grid of 1 ohm squares is 1.5 ohm.
        r = []
        for i in range(3):
            for j in range(3):
                if i < 2:
                    r.append(dspf.R("h%d%d" % (i, j), (i, j), (i + 1, j), 1.0, "", 0))
                if j < 2:
                    r.append(dspf.R("v%d%d" % (i, j), (i, j), (i, j + 1), 1.0, "", 0))
        self.assertAlmostEqual(solve.Network(r, (2, 2)).resistance((0, 0)), 1.5)

    def test_elmore_ladder(self):
        p = dspf.read(self.file("l.dspf", "*|NET N 0\n*|S (N:1)\n*|S (N:2)\nR1 N N:1 100\nR2 N:1 N:2 100\n"
                                          "C1 N:1 0 1p\nC2 N:2 0 1p\n"))
        d = solve.elmore(p.nets["N"], p.caps, "N")
        self.assertAlmostEqual(d["N:2"], 100 * 2e-12 + 100 * 1e-12)

    @unittest.skipUnless(shutil.which("ngspice"), "ngspice is not installed")
    def test_against_ngspice(self):
        p = dspf.read(os.path.join(EX, "pair_bad.dspf"))
        net = p.nets["TAIL"]
        a, b = net.pins[0][0], net.pins[-1][0]
        names = {n: "n%d" % i for i, n in enumerate(sorted(net.nodes))}
        deck = "t\n" + "".join("R%d %s %s %.12g\n" % (i, names[r.a], names[r.b], max(r.value, 1e-7))
                               for i, r in enumerate(net.res))
        deck += "Vg %s 0 0\nI1 0 %s 1\n.control\nset numdgt=10\nop\nprint v(%s)\n.endc\n.end\n" % (
            names[b], names[a], names[a])
        out = subprocess.run(["ngspice", "-b", self.file("d.sp", deck)], stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, universal_newlines=True).stdout
        spice = float(re.search(r"v\(n\d+\) = (\S+)", out).group(1))
        self.assertAlmostEqual(solve.Network(net.res, b).resistance(a) / spice, 1.0, places=6)


class Example(Temp):
    def test_planted_mistakes_are_found_and_the_fix_is_clean(self):
        bad, fixed = os.path.join(EX, "pair_bad"), os.path.join(EX, "pair_fixed")
        swap = ["--swap", "OUTN=OUTP"]
        code, out, _ = self.run_cli("match", bad + ".dspf", "INP", "INN", *swap)
        self.assertEqual(code, 1)
        self.assertRegex(out, r"C to CLK .*<--")
        code, out, _ = self.run_cli("match", fixed + ".dspf", "INP", "INN", *swap)
        self.assertEqual(code, 0, out)
        code, out, _ = self.run_cli("symmetry", bad + ".gds", "INP", "INN", *swap)
        self.assertEqual(code, 1)
        self.assertRegex(out, r"licon +1 +3 .*<--")
        code, out, _ = self.run_cli("symmetry", fixed + ".gds", "INP", "INN", *swap)
        self.assertEqual(code, 0, out)

    def test_view_places_the_nets(self):
        out = os.path.join(self.dir, "v.html")
        code, text, _ = self.run_cli("view", os.path.join(EX, "pair_bad.gds"), "--dspf",
                                     os.path.join(EX, "pair_bad.dspf"), "-o", out)
        self.assertEqual(code, 0)
        self.assertIn("7 of 8 extracted nets placed", text)      # the substrate has no shape
        with open(out, encoding="utf-8") as fh:
            page = fh.read()
        self.assertNotIn("{{", page)
        self.assertNotRegex(page, r"(src|href)=[\"']?https?:")   # it must work with no network

    def test_the_page_gets_every_shape_once(self):
        ell = [(0, 0), (3, 0), (3, 1), (1, 1), (1, 3), (0, 3)]
        polys = [((68, 20), [(5, 5), (6, 5), (6, 8), (5, 8)]), ((68, 20), ell), ((69, 20), [(0, 9), (1, 8), (2, 9), (1, 10)])]
        data = view.payload(nets.Layout(stack.load("sky130"), polys, []), "t")
        boxes, geo = [struct.unpack("<%di" % (len(b) // 4), b)
                      for b in (base64.b64decode(data[k]) for k in ("boxes", "geo"))]
        cx, cy = data["center"]
        self.assertEqual([round(v * 1e-4 + c, 3) for v, c in zip(boxes[3:], (cx, cy, cx, cy))], [5, 5, 6, 8])
        rings, i = [], 0
        while i < len(geo):
            rings.append(geo[i + 2])
            pieces, i = geo[i + 3], i + 5 + 2 * geo[i + 2]
            for _ in range(pieces):
                i += 1 + 2 * geo[i]
        self.assertEqual((len(boxes), sorted(rings)), (7, [4, 6]))      # a rotated square is not a box

    def test_a_name_cannot_break_out_of_the_page(self):
        lib = gds.read(os.path.join(EX, "pair_bad.gds"))
        a, b, _ = lib.flatten("input_pair")
        lay = nets.Layout(stack.load("sky130"), a, b)
        page = view.html(view.payload(lay, "</title></script><script>alert(1)</script>"))
        self.assertNotIn("<script>alert", page)

    def test_coordinates_in_nanometres(self):
        lib = gds.read(os.path.join(EX, "pair_bad.gds"))
        a, b, _ = lib.flatten("input_pair")
        lay = nets.Layout(stack.load("sky130"), a, b)
        p = dspf.read(os.path.join(EX, "pair_bad.dspf"))
        self.assertEqual(view.coordinate_scale(p, lay), 1.0)
        p.xy = {n: (x * 1000, y * 1000) for n, (x, y) in p.xy.items()}
        self.assertEqual(view.coordinate_scale(p, lay), 1e-3)


WIDE = """,Parameter,Nominal,,,,,,C0,C1,C2,C3
,temperature,27,,,,,,-40,125,-40,125
,vdd,1.8,,,,,,1.6,1.6,2.0,2.0
,models/m.scs,tt,,,,,,ss,ss,ss,ss

Test,Output,Nominal,Spec,Weight,Pass/Fail,Min,Max,C0,C1,C2,C3
ac,Gain,70,> 60,,pass,58,75,75,58,74,59
ac,PM,61,range 55 90,,pass,57,62,60,57,62,58
dc,Iq,90u,< 100u,,pass,80u,99u,80u,95u,85u,99u
dc,Vos,1m,,,,,,1m,2m,1m,2m
"""


class Corners(Temp):
    def test_wide_export(self):
        run = corners.read(self.file("a.csv", WIDE))
        gain = run.results[("ac", "Gain")]
        self.assertEqual(sorted(gain.values), ["C0", "C1", "C2", "C3", "nominal".title()])
        point, value, m = corners.worst(gain)
        self.assertEqual((point, value), ("C1", 58))
        self.assertLess(m, 0)
        self.assertEqual(corners.drivers(run, gain, ["temperature", "vdd"])[0][1], "temperature")

    def test_report_against_an_earlier_run(self):
        old = self.file("old.csv", WIDE.replace("75,75,58,74,59", "75,75,66,74,67"))
        code, out, _ = self.run_cli("corners", self.file("new.csv", WIDE), "--before", old,
                                    "--markdown", os.path.join(self.dir, "r.md"))
        self.assertEqual(code, 1)
        self.assertIn("BROKE", out)
        self.assertIn("No spec, so not judged: Vos", out)
        self.assertTrue(os.path.getsize(os.path.join(self.dir, "r.md")))

    def test_sweep_export_and_outside_specs(self):
        path = self.file("s.csv", 'Point,Test,Output,Nominal,Spec,Weight,Pass/Fail\n'
                                  '"Parameters: iload=0, trim=1",,,,,,\n1,dc,Vout,1.80,,,\n'
                                  '"Parameters: iload=1m, trim=1",,,,,,\n2,dc,Vout,1.71,,,\n')
        run = corners.read(path)
        self.assertEqual(run.conditions["2"]["iload"], "1m")
        code, out, _ = self.run_cli("corners", path, "--specs", self.file("sp.csv", "output,spec,unit\nVout,tol 1.8 2,V\n"))
        self.assertEqual(code, 1)
        self.assertIn("iload=1m", out)

    def test_corners_inside_a_sweep_with_their_own_specs(self):
        path = self.file("p.csv", ",,Parameter,,,,,,,FS\n,,temperature,,,,,,,125\n\n"
                                  "Point,Test,Output,Spec,Weight,Pass/Fail,Min,Max,FS Spec,FS\n"
                                  "Parameters: vin=1,,,,,,,,,\n1,t,Gain,> 10,,,,,> 30,20\n"
                                  "1,t,Swing,\"> (0.7 * VAR(\"\"V\"\"))\",,,,,,2\n")
        run = corners.read(path)
        r = run.results[("t", "Gain")]
        self.assertLess(corners.worst(r)[2], 0)
        code, out, _ = self.run_cli("corners", path)
        self.assertIn("check by hand: Swing", out)
        self.assertEqual(code, 1)

    def test_failed_simulation_is_a_failure(self):
        path = self.file("e.csv", "Test,Output,Nominal,Spec,Weight,Pass/Fail\nac,Gain,eval err,> 60,,\n")
        self.assertEqual(self.run_cli("corners", path)[0], 1)


class Netlists(Temp):
    def test_only_real_changes(self):
        code, out, _ = self.run_cli("netdiff", os.path.join(EX, "ota_v1.scs"), os.path.join(EX, "ota_v2.scs"))
        self.assertEqual(code, 1)
        changes, renames = netlist.compare(netlist.read(os.path.join(EX, "ota_v1.scs")),
                                           netlist.read(os.path.join(EX, "ota_v2.scs")), netlist.DERIVED)
        self.assertEqual(sorted((c[1], c[2]) for c in changes), [("added", "C1"), ("size", "M4"), ("wiring", "M5")])
        self.assertEqual(sorted(r[2] for r in renames), ["C0", "net1"])

    def test_two_swapped_nets_are_not_a_rename(self):
        a = self.file("a.sp", ".subckt t A B\nM1 x A n1 0 nch w=1u l=1u\nM2 y B n1 0 nch w=1u l=1u\n.ends\n")
        b = self.file("b.sp", ".subckt t A B\nM1 y A n1 0 nch w=1u l=1u\nM2 x B n1 0 nch w=1u l=1u\n.ends\n")
        changes, _ = netlist.compare(netlist.read(a), netlist.read(b))
        self.assertEqual(len(changes), 2)

    def test_values_with_spaces(self):
        a = self.file("a.scs", "simulator lang=spectre\nV2 (a b) vsource dc=VCM val0=VCM - vstep/2 \\\n  rise=1n\n")
        self.assertEqual(netlist.read(a)[netlist.TOP].insts["V2"].params,
                         {"dc": "VCM", "val0": "VCM - vstep/2", "rise": "1n"})

    def test_model_section_change_shows(self):
        text = 'simulator lang=spectre\ninclude "m/models.scs" section=%s\nI1 (a b) buf\ntran tran stop=%s\n'
        changes, _ = netlist.compare(netlist.read(self.file("a.scs", text % ("tt", "1u"))),
                                     netlist.read(self.file("b.scs", text % ("ss", "1000n"))))
        self.assertEqual([c[1:] for c in changes], [("setup", "include m/models.scs", "tt -> ss")])

    def test_cdl_slash_and_order(self):
        a = self.file("a.cdl", ".SUBCKT t A B\nXI0 A B / inv\nMM1 A B VSS VSS nch W=1u L=60n\n.ENDS\n")
        b = self.file("b.cdl", ".SUBCKT t A B\nMM1 A B VSS VSS nch L=0.06u W=1e-6\nXI0 A B / inv\n.ENDS\n")
        self.assertEqual(netlist.compare(netlist.read(a), netlist.read(b)), ([], []))


PSF = '''HEADER
"PSFversion" "1.00"
TYPE
"bsim4" STRUCT(
"region" INT BYTE PROP(
"key" "enum"
)
"ids" FLOAT DOUBLE PROP(
"units" "A"
"description" "Resistive (drain) current"
)
"vgs" FLOAT DOUBLE
"vds" FLOAT DOUBLE
"vth" FLOAT DOUBLE
"vdsat" FLOAT DOUBLE
"gm" FLOAT DOUBLE
) PROP(
"key" "inst"
)
VALUE
"I0.M1" "bsim4" (
2
1e-05
0.6
%s
0.45
0.15
1.5e-4
) PROP(
"model" "nch"
)
"I0.M2" "bsim4" (
2
-1e-05
-0.6
-0.9
-0.45
-0.15
1.5e-4
)
END
'''


class OperatingPoints(Temp):
    def test_worst_corner_of_each_device(self):
        a, b = self.file("tt.info", PSF % "0.4"), self.file("ss.info", PSF % "0.12")
        code, out, _ = self.run_cli("op", a, b)
        self.assertEqual(code, 1)
        self.assertRegex(out, r"I0\.M1 +-30 mV .* 1 of 2 +.*ss\.info")
        self.assertNotIn("I0.M2", out)
        self.assertEqual(self.run_cli("op", a)[0], 0)
        self.assertEqual(op.devices(a)[0][1], "saturation")

    def test_binary_psf_is_explained(self):
        path = os.path.join(self.dir, "b.info")
        with open(path, "wb") as fh:
            fh.write(b"\0\0\4\0" * 200)
        code, _, err = self.run_cli("op", path)
        self.assertEqual(code, 2)
        self.assertIn("psfascii", err)


class Regressions(Temp):
    """Each of these once gave a wrong answer without a warning."""

    def differ(self, a, b, ext=".sp"):
        x, y = netlist.read(self.file("x" + ext, a)), netlist.read(self.file("y" + ext, b))
        return netlist.compare(x, y, netlist.DERIVED)

    def test_netlist_values(self):
        for a, b in (("R1 a b 1meg", "R1 a b 1"), ("C1 a b 10pf", "C1 a b 10uf"), ("R1 a b 1p", "R1 a b 1"),
                     ("R1 a b rpoly 1k", "R1 a b rpoly 5k"), (".lib 'm.lib' tt\nR1 a b 1", ".lib 'm.lib' ff\nR1 a b 1"),
                     (".temp 27\nR1 a b 1", ".temp 125\nR1 a b 1"),
                     ("XI0 inv $PINS A=a Y=b", "XI0 inv $PINS A=b Y=a")):
            self.assertTrue(self.differ("* t\n" + a + "\n", "* t\n" + b + "\n")[0], (a, b))
        self.assertEqual(self.differ("R1 a b 1MEG\nC1 a b 10PF\n", "R1 a b 1e6\nC1 a b 10p\n"), ([], []))

    def test_spectre_values(self):
        head = "simulator lang=spectre\n"
        for a, b in (("M1 (a b c d) n w=1u*nf", "M1 (a b c d) n w=1n*nf"), ("M1 (a b c d) n w=2u*nf", "M1 (a b c d) n w=2u*mult"),
                     ("XF (a b) resistor r=1k", "XF (a b) resistor r=9k"), ("I1 (a b) sp", "I1 (b a) sp"),
                     ("R1 (a b) resistor r=1M", "R1 (a b) resistor r=1m"),
                     ("I1 (a b) x\nmodel rm resistor rsh=100", "I1 (a b) x\nmodel rm resistor rsh=900"),
                     ("I1 (a b) x\nic a=0", "I1 (a b) x\nic a=1.8"),
                     ("I1 (a b) x\nparameters Cl=1p cl=5p", "I1 (a b) x\nparameters Cl=9p cl=5p")):
            self.assertTrue(self.differ(head + a + "\n", head + b + "\n", ".scs")[0], (a, b))

    def test_supplies_are_never_just_renamed(self):
        for a, b in (("vdd!", "vddh!"), ("0", "net5")):
            text = "simulator lang=spectre\nsubckt t in out\nM0 (out in %s %s) p w=1u\nends t\n"
            changes, renames = self.differ(text % (a, a), text % (b, b), ".scs")
            self.assertEqual((len(changes), renames), (2, []))

    def test_same_name_in_two_branches(self):
        s = netlist.read(self.file("i.scs", "simulator lang=spectre\nif (x > 1) {\nR1 (a b) resistor r=1\n} else {\n"
                                            "R1 (a b) resistor r=2\n}\n"))
        self.assertEqual(len(s[netlist.TOP].insts), 2)

    def test_negative_resistors(self):
        def r(*items):
            return [dspf.R(str(i), a, b, float(v), "", 0) for i, (a, b, v) in enumerate(items)]
        self.assertAlmostEqual(solve.Network(r(("a", "b", 100), ("b", "c", -5)), "c").resistance("a"), 95)
        self.assertAlmostEqual(solve.Network(r(("a", "b", 100), ("a", "b", -500)), "b").resistance("a"), 125)
        with self.assertRaises(ValueError):
            solve.Network(r(("a", "b", 100), ("a", "b", -100)), "b")

    def test_match_sees_a_pin_that_is_cut_off(self):
        path = self.file("m.dspf", "*|NET A 0\n*|P (A B 0 0 0)\n*|I (M1:g M1 g I 0 0 0)\n*|I (M4:g M4 g I 0 0 0)\n"
                                   "R1 A M1:g 200\nR2 A M4:g 200\nC1 A 0 1f\n*|NET B 0\n*|P (B B 0 0 0)\n"
                                   "*|I (M2:g M2 g I 0 0 0)\n*|I (M3:g M3 g I 0 0 0)\nR3 B M2:g 200\nC2 B 0 1f\n")
        code, out, _ = self.run_cli("match", path, "A", "B")
        self.assertEqual(code, 1)
        self.assertIn("B: no resistive path to M3:g", out)

    def test_dspf_details(self):
        p = dspf.read(self.file("g.dspf", "*|GROUND_NET VSS\n*|NET A 0\n*|I (M10:g M10 g I 0 0 0)\nR1 A M10:g 100$layer=m1\n"
                                          "C1 A\n* a comment in between\n+ VSS:1 1f\n*|NET VSS 0\n*|S (VSS:1 0 0)\n"))
        self.assertAlmostEqual(p.nets["A"].cground, 1e-15)
        self.assertEqual((p.res[0].value, p.res[0].layer), (100.0, "m1"))
        with self.assertRaises(ValueError):
            p.pin(p.nets["A"], "M1")

    def test_goals_and_expressions_are_not_limits(self):
        for spec in ("minimize 1m", "maximize 60", "info", '> VAR("VDD") - 0.1', '< 0.5 * VAR("VDD")'):
            self.assertIsNone(corners.limits(spec), spec)
        self.assertEqual(corners.limits("max 60"), (None, 60))
        self.assertEqual(corners.limits("> 60 dB"), (60, None))
        self.assertEqual(corners.limits("< -2.31"), (None, -2.31))
        self.assertGreater(corners.margin(-3.0, (None, -2.31)), 0)

    def test_missing_corners_are_reported(self):
        head = "Test,Output,Spec,Weight,Pass/Fail,Min,Max,C0,C1\n"
        old, new = self.file("o.csv", head + "ac,Gain,> 60,,,,,50,70\n"), self.file("n.csv", head + "ac,Gain,> 60,,,,,,70\n")
        code, out, _ = self.run_cli("corners", new, "--before", old)
        self.assertEqual(code, 1)
        self.assertIn("Gain at C0", out)
        self.assertIn("point gone", out)
        self.assertNotIn("fixed", out)
        self.assertEqual(self.run_cli("corners", self.file("s.csv", head + "ac,Gain,> 60,,,,,sim error,70\n"))[0], 1)

    def test_a_device_that_turns_off(self):
        dead = (PSF % "0.4").replace("1e-05\n0.6", "5e-10\n0.1")
        code, out, _ = self.run_cli("op", self.file("tt.info", PSF % "0.4"), self.file("ss.info", dead))
        self.assertEqual(code, 1)
        self.assertRegex(out, r"Off in some corners.*I0\.M1 \(off in ss\.info\)")
        self.assertEqual(self.run_cli("op", self.file("a.info", PSF % "0.4"), "--need", "50mv")[0], 2)

    def test_swept_operating_points_are_refused(self):
        path = self.file("sw.info", (PSF % "0.4").replace("\nVALUE", '\nSWEEP\n"vin" "V"\nVALUE', 1))
        code, _, err = self.run_cli("op", path)
        self.assertEqual(code, 2)
        self.assertIn("sweep", err)

    def test_symmetry_of_shorted_and_unlabelled_nets(self):
        path = os.path.join(self.dir, "s.gds")
        m1 = (68, 20)
        wires = [(m1, box(-10, 0, -5, 1)), (m1, box(5, 0, 10, 1))]
        labels = [((68, 5), -9, 0.5, "P"), ((68, 5), 9, 0.5, "N")]
        gds.write(path, {"t": {"polys": wires + [(m1, box(-10, 1.3, -5, 2)), (m1, box(5, 1.3, 10, 2))], "texts": labels}})
        self.assertEqual(self.run_cli("symmetry", path, "P", "N", "--stack", "sky130")[0], 0)
        gds.write(path, {"t": {"polys": wires + [(m1, box(-10, 0.5, 10, 0.8))], "texts": labels}})
        code, out, _ = self.run_cli("symmetry", path, "P", "N", "--stack", "sky130")
        self.assertEqual(code, 1)
        self.assertIn("a short", out)

    def test_geometry_corner_cases(self):
        a, b = [(0, -1), (1, 0), (0, 1), (-1, 0)], [(2, -1), (3, 0), (2, 1), (1, 0)]
        self.assertFalse(any(geom.overlap(p, q) for p in geom.decompose(a) for q in geom.decompose(b)))
        half = geom.piece([(0, 0), (2, 0), (0, 2)]), geom.piece([(2, 0), (2, 2), (0, 2)])
        self.assertTrue(geom.overlap(*half))                   # two triangles sharing a slanted edge
        turn = gds._path_polygon([(0, 0), (10, 0), (10, 1), (0, 1)], 2, 0, 0, 0)
        self.assertAlmostEqual(sum(abs(geom.area(p[4])) for p in geom.decompose(turn)), 33, places=6)

    def test_truncated_gds(self):
        with open(os.path.join(EX, "pair_bad.gds"), "rb") as fh:
            data = fh.read()
        path = os.path.join(self.dir, "cut.gds")
        with open(path, "wb") as fh:
            fh.write(data[:-4])
        code, _, err = self.run_cli("view", path)
        self.assertEqual(code, 2)
        self.assertIn("too early", err)


if __name__ == "__main__":
    unittest.main()

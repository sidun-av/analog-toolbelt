import contextlib
import io
import os
import re
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, ".."))
from atb import gds  # noqa: E402
from atb.cli import main  # noqa: E402
from skill_sim import Obj, Skill, SkillError, Virtuoso, metal, wire  # noqa: E402

FILE = os.path.join(HERE, "..", "skill", "atb_show.il")


class Interpreter(unittest.TestCase):
    def test_the_subset(self):
        s = Skill()
        s.load('procedure(f(a @key (b 2) c) let((x (y a + b)) x = y * 2 list(x c)))')
        self.assertEqual(s.run('f(1)'), [6, None])
        self.assertEqual(s.run('f(1 ?c "z" ?b 3)'), [8, "z"])
        self.assertEqual(s.run('let((n (s 0)) foreach(n list(1 2 3) s = s + n) s)'), 6)
        self.assertEqual(s.run('errset(error("no %s" "way") nil) || "caught"'), "caught")
        self.assertEqual(s.run('let(((p list(nil \'a 1))) p->a = 5 p->b = 7 list(p->a p->b))'), [5, 7])
        self.assertEqual(s.run('7 / 2'), 3)
        self.assertEqual(s.run('list(-1.5:-2 -3:4 5 - 6)'), [[-1.5, -2], [-3, 4], -1])
        self.assertEqual(s.run('1 + 1:2 * 3'), [2, 6])

    def test_it_is_strict(self):
        for bad in ('f(1', 'nosuch(1)', 'x', '"a" + 1', 'sprintf(nil "%s" 5)', 'sprintf(nil "%d" 1.5)', 'strcat("a" nil)'):
            with self.assertRaises(SkillError, msg=bad):
                Skill().run(bad)


class Show(unittest.TestCase):
    def setUp(self):
        self.v = Virtuoso(FILE)

    def schematic(self, **kw):
        w = self.v.open("ota", "schematic", [("M5", 2, 3, "nch"), ("I0", 6, 6, "bias")],
                        [("OUT", [wire((0, 0), (4, 0)), wire((4, 0), (4, 5))]), ("open", [])], **kw)
        self.v.current = w
        return w

    def items(self, kind, k=-1):
        return [i for i in self.v.sets[k].items if i[0] == kind]

    def fails(self, call, *words):
        before = [len(s.items) for s in self.v.sets]
        with self.assertRaises(SkillError) as e:
            self.v.run(call)
        for w in words:
            self.assertIn(w, str(e.exception))
        self.assertEqual([len(s.items) for s in self.v.sets], before, "a failed call must mark nothing")

    def test_an_instance_with_a_note(self):
        w = self.schematic()
        said = self.v.run('atbShow("M5" ?note "leaves saturation at ss, -40 C, by 12 mV")')
        self.assertIn("lib/ota/schematic", said)
        self.assertEqual(self.items("rect"), [("rect", [[2, 3], [3, 4]])])
        texts = self.items("text")
        self.assertEqual(" ".join(t[2] for t in reversed(texts)), "leaves saturation at ss, -40 C, by 12 mV")
        self.assertTrue(all(len(t[2]) <= 28 for t in texts))
        (x0, y0), (x1, y1) = w.view
        self.assertTrue(x0 < 2 and x1 > 3 and y0 < 3 and y1 > 4)
        for t in texts:                                   # above the device and inside the view
            self.assertTrue(4 < t[1][1] < y1 and x0 < t[1][0] < x1, t)
        self.assertTrue(self.v.sets[-1].enable)
        self.assertIsNone(w.cellView.modifiedButNotSaved)

    def test_a_net_a_box_and_boxes(self):
        self.schematic()
        self.v.run('atbShow("net:OUT")')
        self.assertEqual(len(self.items("line")), 2)
        self.v.run('atbShow(list(1:1 2:2))')
        self.assertEqual(self.items("rect"), [("rect", [[1, 1], [2, 2]])])
        self.v.run('atbShow(list(list(1:1 2:2) list(5:5 6:6.5)))')
        self.assertEqual(len(self.items("rect")), 2)
        self.assertEqual(len({s.layer for s in self.v.sets}), 3, "marks get different colours")

    def test_zoom_can_stay(self):
        w = self.schematic()
        self.v.run('atbShow("M5" ?zoom nil)')
        self.assertEqual(w.view, [[0, 0], [100, 100]])

    def test_layout_names_of_a_device(self):
        self.v.current = self.v.open("ota", "layout", [("|M5.1", 0, 0, "nch"), ("|M5.2", 3, 0, "nch"), ("|M50", 9, 0, "nch")])
        self.assertIn("2 devices", self.v.run('atbShow("M5")'))
        self.assertEqual(len(self.items("rect")), 2)

    def test_unknown_things_mark_nothing(self):
        self.schematic()
        self.fails('atbShow("M6")', "no instance M6")
        self.fails('atbShow("net:NOPE")', "no net NOPE")
        self.fails('atbShow("net:open")', "atb where")
        self.fails('atbShow("I0.M4")', "inside I0", "lib/bias", "point at M4")
        self.fails('atbShow("I0/X1/M4")', "point at X1/M4")
        self.fails('atbShow("")', "point at")
        self.fails('atbShow(nil)', "point at")
        self.fails('atbShow(5)', "point at")
        self.assertEqual(self.v.sets, [])

    def test_which_window(self):
        self.fails('atbShow("M5")', "no open window")
        self.schematic()
        self.v.current = Obj(cellView=None)               # the CIW is current when an agent calls
        self.v.run('atbShow("M5")')
        self.v.open("bias", "schematic", [("M5", 0, 0, "nch")])
        self.fails('atbShow("M5")', "several windows", "lib/ota/schematic", "lib/bias/schematic")
        self.assertIn("lib/bias", self.v.run('atbShow("M5" ?cell "bias")'))
        self.fails('atbShow("M5" ?view "layout")', "layout")
        self.v.windows.append(Obj(cellView=self.v.windows[0].cellView, view=[[0, 0], [9, 9]]))
        self.v.run('atbShow("M5" ?cell "ota")')           # the same cellview twice is no question

    def test_a_supply_net_does_not_freeze_the_window(self):
        self.v.current = self.v.open("top", "layout", nets=[("VDD", [metal(i, 0, i + 1, 1) for i in range(2500)])])
        self.assertIn("2500 shapes", self.v.run('atbShow("net:VDD")'))
        self.assertEqual(self.v.sets[-1].items, [("rect", [[0, 0], [2500, 1]])])

    def test_the_same_target_again_replaces_the_mark(self):
        self.schematic()
        self.v.run('atbShow("M5" ?note "a")')
        self.v.run('atbShow("M5" ?note "b")')
        self.assertEqual([t[2] for s in self.v.sets for t in s.items if t[0] == "text"], ["b"])
        self.assertEqual(len(self.v.run('atbShowList()')), 1)

    def test_redraw_fit_and_clear(self):
        w = self.schematic()
        self.v.run('atbShow("M5" ?note "a")')
        self.v.run('atbShow("I0" ?note "b" ?zoom nil)')
        self.v.sets[:] = []                               # Virtuoso lost them on the way up
        self.assertIn("2 marks", self.v.run('atbShowRedraw()'))
        self.assertEqual(len(self.v.sets), 2)
        self.v.run('atbShowFit()')
        self.assertTrue(w.view[0][0] < 2 and w.view[1][0] > 7 and len(self.v.sets) == 2)
        self.assertEqual(self.v.run('atbShowClear()'), "2 marks removed")
        self.assertEqual(self.v.sets, [])
        self.assertIsNone(self.v.run('atbShowList()'))
        self.fails('atbShowFit()', "nothing is marked")

    def test_missing_functions_have_a_way_round(self):
        self.v.current = self.v.open("ota", "layout", nets=[("A", [metal(0, 0, 1, 1)])])
        self.v.missing = {"geAddHilightFig"}
        self.v.run('atbShow("net:A")')
        self.assertEqual(self.items("rect"), [("rect", [[0, 0], [1, 1]])])
        self.v.colours = [2]
        self.fails('atbShow("net:A" ?color 1)', "no colour 1")

    def test_self_test_reports_and_names_nothing(self):
        w = self.schematic()
        w.cellView.shapes = [wire((0, 0), (1, 1))]
        said = self.v.run('atbShowTest()')
        self.assertNotIn("DOES NOT", said)
        self.assertRegex(said, r"design untouched +yes")
        for name in ("ota", "lib", "M5", "OUT", "I0"):
            self.assertNotIn(name, said)
        self.assertEqual(len(self.v.sets), 9)
        self.v.run('atbShowClear()')
        self.assertEqual(self.v.sets, [])
        self.v.missing = {"geAddHilightLabel", "hiGetViewBBox"}
        self.assertRegex(self.v.run('atbShowTest()'), r"geAddHilightLabel +DOES NOT WORK")

    def test_self_test_twice_leaves_nothing_behind(self):
        self.schematic()
        self.v.run('atbShowTest()')
        self.v.run('atbShowTest()')
        self.assertEqual(self.v.run('atbShowClear()'), "9 marks removed")
        self.assertEqual(self.v.sets, [])

    def test_self_test_with_nothing_to_try_is_no_failure(self):
        self.v.current = self.v.open("ota", "layout")
        self.v.open("bias", "layout")
        self.v.current = None
        self.fails('atbShowTest()', "several windows")
        said = self.v.run('atbShowTest(?cell "ota")')
        self.assertNotIn("DOES NOT", said)
        for name in ("geAddHilightFig", "dbFindAnyInstByName", "dbFindNetByName"):
            self.assertRegex(said, name + " +nothing here to try it on")

    def test_a_layout_without_nets_points_to_the_way_out(self):
        self.v.current = self.v.open("ota", "layout")
        self.fails('atbShow("net:INP")', "no net INP", "atb where")

    def test_one_lost_mark_does_not_stop_the_others(self):
        w = self.v.current = self.v.open("ota", "schematic", [("M%d" % i, 3 * i, 0, "nch") for i in (5, 6, 7)])
        for name in ("M5", "M6", "M7"):
            self.v.run('atbShow("%s" ?zoom nil)' % name)
        w.cellView.instances.pop(1)
        for _ in range(2):
            self.assertIn("2 marks in lib/ota/schematic; 1 no longer found", self.v.run('atbShowRedraw()'))
            self.assertEqual(len(self.v.sets), 2)
        self.v.run('atbShowFit()')
        self.assertEqual(len(self.v.sets), 2)


class Where(unittest.TestCase):
    GDS = os.path.join(HERE, "..", "examples", "pair_bad.gds")

    def atb(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(["where", self.GDS] + list(args))
        return code, out.getvalue(), err.getvalue()

    def test_the_call_runs_and_covers_the_net(self):
        code, line, _ = self.atb("INP", "--note", 'one "via"')
        self.assertEqual((code, line.count("\n")), (0, 1))
        v = Virtuoso(FILE)
        v.current = v.open("input_pair", "layout")
        self.assertIn("marked", v.run(line))
        boxes = [i[1] for i in v.sets[-1].items if i[0] == "rect"]
        self.assertAlmostEqual(min(b[0][0] for b in boxes), -7.0)
        self.assertEqual([i[2] for i in v.sets[-1].items if i[0] == "text"], ['one "via"'])

    def test_a_ring_is_not_the_block_inside_it(self):
        ring = [(0, 0), (100, 0), (100, 100), (0, 100), (0, 0), (1, 1), (1, 99), (99, 99), (99, 1), (1, 1)]
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder)
        path = os.path.join(folder, "ring.gds")
        gds.write(path, {"ring": {"polys": [((68, 20), ring)], "texts": [((68, 5), 50, 0.5, "VSS")]}})
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(["where", path, "VSS", "--stack", "sky130"]), 0)
        boxes = [tuple(map(float, b)) for b in re.findall(r"list\(([-\d.]+):([-\d.]+) ([-\d.]+):([-\d.]+)\)", out.getvalue())]
        self.assertEqual(len(boxes), 4)
        self.assertAlmostEqual(sum((c - a) * (d - b) for a, b, c, d in boxes), 100 * 100 - 98 * 98)

    def test_limits_and_mistakes(self):
        code, line, err = self.atb("VSS", "--most", "2")
        self.assertEqual((code, line.count("list(-") + line.count("list(0"), "largest" in err), (0, 2, True), line)
        self.assertEqual(self.atb("NOPE")[0], 2)
        self.assertEqual(self.atb("INP", "--layer", "met5")[0], 2)


if __name__ == "__main__":
    unittest.main()

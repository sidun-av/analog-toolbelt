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

FILE = os.path.join(HERE, "..", "skills", "virtuoso-pointer", "atb_show.il")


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
        s = Skill()
        s.load('procedure(f() let((a) a = 1 leak = 2 a))')
        for bad in ('f()', 'car("text")', 'xCoord(5)', 'geAddHilightLabel(1 2 3 4 5 6 7)', 'substring("a")'):
            with self.assertRaises(SkillError, msg=bad):
                s.run(bad)
        self.assertIsNone(s.run('errset(car("text") nil)'))
        self.assertIn("list is needed", s.run('car(nth(4 errset.errset))'))


class Show(unittest.TestCase):
    def setUp(self):
        self.v = Virtuoso(FILE)

    def schematic(self, **kw):
        w = self.v.open("ota", "schematic", [("M5", 2, 3, "nch"), ("I0", 6, 6, "bias")],
                        [("OUT", [wire((0, 0), (4, 0)), wire((4, 0), (4, 5))]), ("open", [])], **kw)
        self.v.current = w
        return w

    def marked(self, call, k=-1):
        """The boxes that a call has framed."""
        self.v.run(call)
        return [i[1] for i in self.v.sets[k].items if i[0] == "rect"]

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

    def test_several_things_as_one_mark(self):
        w = self.schematic()
        self.v.run('atbShow(list("M5" "I0" "net:OUT") ?note "a pair")')
        self.assertEqual((len(self.v.sets), len(self.items("rect")), len(self.items("line"))), (1, 2, 2))
        (x0, y0), (x1, y1) = w.view
        self.assertTrue(x0 < 0 and y0 < 0 and x1 > 7 and y1 > 7)
        self.assertIn("M5, I0, net:OUT, colour 1", self.v.run('atbShowList()')[0])
        self.fails('atbShow(list("M5" "nope"))', "no instance nope")

    def layout(self, a, b):
        self.v.current = self.v.open("ota", "layout", [("|M5", 0, 0, "nch"), ("|M6", 3, 0, "nch")], [("A", a), ("B", b)])
        return self.v.current

    def ruler(self, call, said):
        """The ends of the ruler that a call draws, and the text beside it."""
        self.assertIn(said, self.v.run(call))
        return self.items("line")[0][1], " ".join(t[2] for t in reversed(self.items("text")))

    def test_a_ruler_from_point_to_point(self):
        w = self.layout([], [])
        ends, text = self.ruler('atbShowRuler(1:2 4:6 ?note "too far")', "5.000 um, dx 3.000, dy 4.000")
        self.assertEqual((ends, text), ([[1, 2], [4, 6]], "5.000 um too far"))
        self.assertTrue(4 <= len(self.items("line")) <= 23)
        self.assertIsNone(w.cellView.modifiedButNotSaved)
        self.assertIn("ruler", self.v.run('atbShowList()')[0])
        self.fails('atbShowRuler(1:1 1:1)', "nothing to measure")
        self.fails('atbShowRuler(1:1 nil)', "point at")
        self.assertEqual(self.v.run('atbShowClear()'), "1 marks removed")
        self.schematic()
        self.fails('atbShowRuler(1:1 2:2 ?view "schematic")', "needs a layout")

    def test_a_ruler_across_the_narrowest_gap(self):
        self.layout([metal(0, 0, 10, 1), metal(0, 0, 1, 1.9, "M2")], [metal(0, 5, 10, 6), metal(4, 1.5, 6, 3), metal(0, 2, 1, 3, "V1")])
        ends, text = self.ruler('atbShowRuler("net:A" "net:B")', "0.500 um on M1")
        self.assertEqual((ends, text), ([[5, 1], [5, 1.5]], "0.500 um"))
        ends, _ = self.ruler('atbShowRuler("M5" "M6")', "2.000 um")
        self.assertEqual(ends, [[1, 0.5], [3, 0.5]])
        ends, _ = self.ruler('atbShowRuler("M6" "M5")', "2.000 um")
        self.assertEqual(ends, [[3, 0.5], [1, 0.5]])
        self.assertEqual(self.ruler('atbShowRuler(20:0.5 "net:A")', "10.000 um")[0], [[20, 0.5], [10, 0.5]])
        self.fails('atbShowRuler("M5" "M5")', "touch or overlap")

    def test_a_ruler_to_several_things(self):
        self.layout([metal(0, 5, 1, 6)], [metal(0, 9, 1, 10), metal(0, 6.5, 1, 7, "M2")])
        ends, _ = self.ruler('atbShowRuler("net:A" list("net:B" "M5"))', "3.000 um on M1")
        self.assertEqual(ends, [[0.5, 6], [0.5, 9]], "M2 is not measured against M1 in a group either")

    def test_a_ruler_between_nets_on_different_layers(self):
        self.layout([metal(0, 0, 1, 1)], [metal(0, 5, 1, 6, "M2")])
        self.fails('atbShowRuler("net:A" "net:B")', "no layer in common")

    def test_a_ruler_does_not_trust_the_outline_of_a_bent_shape(self):
        def path(kind, x0, y0, x1, y1, width):
            return Obj(objType=kind, bBox=[[x0, y0], [x1, y1]], layerName="M1", width=width)
        self.layout([metal(0, 0, 10, 1)], [path("pathSeg", 0, 3, 10, 3.2, 0.2)])
        self.assertEqual(self.ruler('atbShowRuler("net:A" "net:B")', "2.000 um on M1")[1], "2.000 um")
        self.layout([metal(0, 0, 10, 1)], [path("path", 0, 3, 10, 9, 0.2)])
        self.v.windows.pop(0)
        self.assertEqual(self.ruler('atbShowRuler("net:A" "net:B")', "at least")[1], ">= 2.000 um")
        self.layout([metal(4, 4, 5, 5)], [path("polygon", 0, 3, 10, 9, None)])
        self.v.windows.pop(0)
        self.fails('atbShowRuler("net:A" "net:B")', "give two points")

    def test_notes_keep_clear_of_each_other(self):
        self.layout([metal(0, 0, 4, 1)], [metal(6, 0, 9, 1)])
        self.v.run('atbShow("net:B" ?note "OUT1" ?zoom nil)')
        self.v.run('atbShowRuler("net:A" "net:B" ?note "A to B" ?zoom nil)')
        self.v.run('atbShow("M6" ?note "a third one" ?zoom nil)')
        for call in ('atbShowRedraw()', 'atbShowFit()', 'atbShowRedraw()'):
            self.v.run(call)
            rooms = []
            for s in self.v.sets:
                texts = [i for i in s.items if i[0] == "text"]
                self.assertEqual(len(texts), 1)
                (x, y), text, h = texts[0][1:]
                rooms.append((x, y, x + 0.8 * h * len(text), y + h))
            for i, a in enumerate(rooms):
                for b in rooms[:i]:
                    self.assertFalse(a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3], (call, a, b))
        self.v.run('atbShowClear()')
        self.v.run('atbShow("M5" ?note "a" ?zoom nil)')
        first = self.items("text")
        self.v.run('atbShow("M5" ?note "a" ?zoom nil)')
        self.assertEqual(self.items("text"), first, "a note does not run away from the one that it replaces")

    def test_a_ruler_follows_the_layout(self):
        w = self.layout([metal(0, 0, 1, 1)], [metal(3, 0, 4, 1)])
        self.v.run('atbShowRuler("net:A" "net:B" ?note "gap")')
        w.cellView.nets[1].figs[0].bBox = [[6, 0], [7, 1]]
        self.v.run('atbShowRedraw()')
        self.assertEqual([t[2] for t in self.items("text")], ["5.000 um gap"])

    def look(self, w):
        return w.dimmingOn, w.dimmingScope, w.dimmingIntensity

    def test_dimming_ends_where_it_began(self):
        w = self.schematic()
        w.dimmingScope, w.dimmingIntensity = "outside", 30
        self.v.run('atbShow("M5")')
        self.assertIn("intensity 30", self.v.run('atbShowDim()'))
        self.assertIn("intensity 80", self.v.run('atbShowDim(?percent 80)'))
        self.assertEqual(self.look(w), (True, "all", 80))
        self.v.run('atbShowNormal()')
        self.assertEqual(self.look(w), (None, "outside", 30))
        self.assertEqual(len(self.v.sets), 1, "the marks stay")
        self.v.run('atbShowDim()')
        self.v.run('atbShowClear()')
        self.assertEqual((self.look(w), self.v.sets), ((None, "outside", 30), []))
        self.assertIn("nothing was", self.v.run('atbShowNormal()'))
        for bad in ('101', '-1', '0.5', '"all"'):
            self.fails('atbShowDim(?percent %s)' % bad, "0 to 100")
        self.assertEqual(self.look(w), (None, "outside", 30))

    def test_dimming_that_the_window_does_not_know(self):
        w = self.schematic()
        self.assertNotIn("look whether", self.v.run('atbShowDim()'))
        self.v.run('atbShowClear()')
        for name in ("dimmingOn", "dimmingScope", "dimmingIntensity"):
            delattr(w, name)
        said = self.v.run('atbShowTest()')
        self.assertRegex(said, r"\ndimming +nothing here to try it on")
        self.assertRegex(said, r"dimming properties +none listed")
        self.assertIn("look whether anything changed", self.v.run('atbShowDim()'))

    def test_dimming_of_a_window_that_was_closed(self):
        w = self.schematic()
        self.v.run('atbShowDim()')
        self.v.windows.remove(w)
        self.assertIn("as before", self.v.run('atbShowNormal()'))

    def test_gray_needs_a_version_that_has_it(self):
        w = self.schematic()
        self.fails('atbShowDim(?gray t)', "no property for gray")
        self.assertEqual(self.look(w), (None, "none", 50))
        w.more, w.dimmingGrayscale = ("dimmingGrayscale",), None
        self.assertIn("to gray", self.v.run('atbShowDim(?gray t)'))
        self.assertTrue(w.dimmingGrayscale and w.dimmingOn)
        self.v.run('atbShowNormal()')
        self.assertEqual((w.dimmingGrayscale, w.dimmingOn), (None, None))

    def test_only_some_layers(self):
        self.layout([metal(0, 0, 1, 1)], [])
        before = set(self.v.tech.visible)
        self.v.run('atbShowLayers(list("M2"))')
        self.assertEqual(self.v.tech.visible, {("M2", "drawing"), ("M2", "pin"), ("y1", "drawing")})
        self.v.run('atbShowLayers(list("M1" "V1"))')
        self.assertNotIn(("M2", "drawing"), self.v.tech.visible)
        self.v.run('atbShowNormal()')
        self.assertEqual(self.v.tech.visible, before, "a layer that was hidden before stays hidden")
        self.fails('atbShowLayers(list("M9"))', "no layer M9")
        self.fails('atbShowLayers("M1")', "name the layers")
        self.assertEqual(self.v.tech.visible, before)

    def test_a_picture_never_replaces_a_file(self):
        self.schematic()
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder)
        path = os.path.join(folder, "a.png")
        self.assertIn("saved", self.v.run('atbShowPicture("%s")' % path))
        self.fails('atbShowPicture("%s")' % path, "exists already")
        for bad in ('"a.png"', '"/a.jpg"', '"/a"', 'nil'):
            self.fails('atbShowPicture(%s)' % bad, "whole path")
        self.v.builtin["hiWindowSaveImage"] = lambda **k: None
        self.fails('atbShowPicture("%s")' % os.path.join(folder, "b.png"), "did not write")

    def test_self_test_leaves_the_look_of_the_window(self):
        w = self.layout([metal(0, 0, 1, 1)], [])
        before = set(self.v.tech.visible)
        said = self.v.run('atbShowTest()')
        self.assertNotIn("DOES NOT", said)
        for name in ("atbShowRuler", "dimming", "layers", "atbShow, two at once"):
            self.assertRegex(said, name + " +works")
        self.assertRegex(said, "gray dimming +nothing here")
        self.assertRegex(said, "dimming properties +dimmingIntensity dimmingOn dimmingScope")
        self.assertEqual((self.look(w), self.v.tech.visible), ((None, "none", 50), before))

    def test_unknown_things_mark_nothing(self):
        self.schematic()
        self.fails('atbShow("M6")', "no instance M6")
        self.fails('atbShow("net:NOPE")', "no net NOPE")
        self.fails('atbShow("net:open")', "no wires or shapes")
        for call in ('atbShow("net:open")', 'atbShow("net:NOPE")'):
            with self.assertRaises(SkillError) as e:
                self.v.run(call)
            self.assertNotIn("atb where", str(e.exception), "that is advice for a layout")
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
        self.fails('atbShow("M5" ?view "layout")', "no open window shows a cell as layout;")
        self.fails('atbShow("M5" ?view "layout" ?cell "ota")', "no open window shows ota as layout;")
        self.fails('atbShow("M5" ?cell "nope")', "no open window shows nope;")
        twin = self.v.open("ota", "schematic", [("M5", 7, 7, "nch")])
        twin.cellView.libName = "old"
        self.v.current = None
        self.fails('atbShow("M5" ?cell "ota")', "old/ota/schematic", "lib/ota/schematic", '"lib/cell"')
        self.assertIn("old/ota/schematic", self.v.run('atbShow("M5" ?cell "old/ota")'))
        self.v.windows.remove(twin)
        cv = self.v.windows[0].cellView
        self.v.windows.append(Obj(cellView=cv, displayCellView=cv, view=[[0, 0], [9, 9]]))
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
        self.assertEqual(len(self.v.sets), 10)
        self.assertTrue(all(s.enable for s in self.v.sets))
        self.assertEqual([i[0] for i in self.v.sets[0].items], ["rect", "line", "fig", "text"], "left there to be seen")
        self.v.run('atbShowClear()')
        self.assertEqual(self.v.sets, [])

    def test_self_test_says_what_went_wrong(self):
        self.schematic()
        self.v.missing = {"geAddHilightLabel", "hiGetViewBBox"}
        said = self.v.run('atbShowTest()')
        self.assertRegex(said, r"geAddHilightLabel +DOES NOT WORK: .*undefined function")
        self.assertRegex(said, r"notes +DOES NOT WORK")
        self.assertRegex(said, r"atbShow, a device +works")          # the frame is there without its note
        self.v.missing = {"geCreateHilightSet"}
        said = self.v.run('atbShowTest()')
        self.assertRegex(said, r"atbShow, a net +DOES NOT WORK")
        self.assertRegex(said, r"atbShowRedraw +DOES NOT WORK(.|\n)*atbShowFit +DOES NOT WORK")
        self.assertIn("Nothing could be drawn", said)
        for name in ("ota", "lib/", "M5", "OUT", "I0"):
            self.assertNotIn(name, said)
        self.v.missing = set()
        self.v.builtin["geAddHilightLine"] = lambda *a: None
        self.assertRegex(self.v.run('atbShowTest()'), r"geAddHilightLine +DOES NOT WORK: returned nil")

    def test_a_frame_that_virtuoso_does_not_confirm(self):
        self.schematic()
        self.assertNotIn("confirm", self.v.run('atbShow("M5")'))
        for name in ("geAddHilightRectangle", "geAddHilightLine", "geAddHilightFig"):
            self.v.builtin[name] = lambda *a: None
        self.assertIn("does not confirm the frame", self.v.run('atbShow("M5")'))
        self.assertRegex(self.v.run('atbShowTest()'), r"frames are confirmed +DOES NOT WORK")

    def test_the_reason_leaves_out_names(self):
        for value, said in (('list("car" 0 t nil list("*Error* car: argument #1 should be a list" 5 "M5" nil))',
                             "*Error* car: argument #1 should be a list 5 nil"),
                            ('list("f" 0 t nil list("*Error* eval: undefined function" \'geNope))',
                             "*Error* eval: undefined function geNope"),
                            # two replies of a real Virtuoso, from the tests of virtuoso-bridge-lite
                            ('list("car" 0 t nil list("*Error* car: argument #1 should be a list (type template = \\"l\\")" 1))',
                             '*Error* car: argument #1 should be a list (type template = "l") 1'),
                            ('list("eval" 0 t nil list("*Error* eval: undefined function" \'vbFixture))',
                             "*Error* eval: undefined function vbFixture"),
                            ('"plain"', "plain"), ('nil', "no message"), ('list(1 2)', "no message")):
            self.assertEqual(self.v.run("atbReason(%s)" % value), said)

    def test_self_test_keeps_the_marks_of_the_designer(self):
        self.schematic()
        self.v.run('atbShow("M5" ?note "mine" ?color 4)')
        self.v.run('atbShowTest()')
        self.assertIn("1 marks in lib/ota/schematic", self.v.run('atbShowRedraw()'))
        self.assertIn("mine", [i[2] for s in self.v.sets for i in s.items if i[0] == "text"])
        self.v.run('atbShowClear()')
        self.assertEqual(self.v.sets, [])

    def test_self_test_does_not_vouch_for_a_design_that_was_changed_before(self):
        w = self.schematic()
        w.cellView.modifiedButNotSaved = True
        self.assertRegex(self.v.run('atbShowTest()'), r"design untouched +cannot tell")
        w.cellView.modifiedButNotSaved = None
        self.v.builtin["hiRedraw"] = lambda w: setattr(w.cellView, "modifiedButNotSaved", True)
        self.assertRegex(self.v.run('atbShowTest()'), r"design untouched +NO")

    def test_self_test_twice_leaves_nothing_behind(self):
        self.schematic()
        self.v.run('atbShowTest()')
        self.v.run('atbShowTest()')
        self.assertEqual(self.v.run('atbShowClear()'), "10 marks removed")
        self.assertEqual(self.v.sets, [])

    def test_self_test_with_nothing_to_try_is_no_failure(self):
        self.v.current = self.v.open("ota", "layout")
        self.v.open("bias", "layout")
        self.v.current = None
        self.fails('atbShowTest()', "several windows")
        said = self.v.run('atbShowTest(?cell "ota")')
        self.assertNotIn("DOES NOT", said)
        for name in ("geAddHilightFig", "dbFindAnyInstByName", "dbFindNetByName", "atbShow, a device", "atbShow, a net"):
            self.assertRegex(said, name + " +nothing here to try it on")

    def test_self_test_with_nets_that_have_no_shapes_is_no_failure(self):
        self.v.current = self.v.open("ota", "layout", nets=[("VDD", []), ("OUT", [])])
        said = self.v.run('atbShowTest()')
        self.assertNotIn("DOES NOT", said)
        self.assertRegex(said, r"nets +2, drawn as: nothing")

    def test_editing_in_place(self):
        w = self.v.current = self.v.open("top", "layout", [("|I0", 100, 100, "ota")])
        self.v.edit_in_place(w, self.v.open("ota", "layout", [("|M5", 1, 1, "nch")]).cellView, (100, 100))
        self.v.windows.pop()
        self.assertIn("lib/ota/layout, colour 1; it is edited in place inside top", self.v.run('atbShow("M5")'))
        self.assertIs(self.v.sets[-1].cellView, w.edited)
        self.assertEqual(self.items("rect"), [("rect", [[1, 1], [2, 2]])], "marked in the coordinates of the edited cell")
        for call in ('atbShow("M5" ?cell "ota")', 'atbShowFit()', 'atbShowFit(?cell "ota")'):
            w.view = [[0, 0], [10, 10]]
            self.v.run(call)
            (x0, y0), (x1, y1) = w.view
            self.assertTrue(98 < x0 < 101 and 102 < x1 < 105 and 98 < y0 < 101 and 102 < y1 < 105, (call, w.view))
        for call in ('atbShow("I0" ?cell "top")', 'atbShow(list(100:100 101:101) ?cell "top")', 'atbShowFit(?cell "top")'):
            w.view = [[0, 0], [10, 10]]
            self.assertNotIn("in place", self.v.run(call))     # the cell around it, in its own coordinates
            self.assertIs(self.v.sets[-1].cellView, w.displayCellView)
            self.assertTrue(97 < w.view[0][0] < 101 < w.view[1][0] < 104, (call, w.view))
        self.assertNotIn("DOES NOT", self.v.run('atbShowTest()'))

    def test_arrays_of_devices(self):
        self.v.current = self.v.open("dac", "schematic", [("M5<0:3>", 2, 3, "nch"), ("M50", 9, 9, "nch"), ("I0<1:0>", 5, 5, "bit")])
        self.assertIn("it is drawn as M5<0:3>", self.v.run('atbShow("M5<2>")'))
        self.assertEqual(self.items("rect"), [("rect", [[2, 3], [3, 4]])])
        self.assertEqual(self.marked('atbShow("M5")'), [[[2, 3], [3, 4]]])
        self.assertNotIn("drawn as", self.v.run('atbShow("M5<0:3>")'))
        self.fails('atbShow("M5<4>")', "no instance M5<4>")
        self.fails('atbShow("I0<1>.M1")', "inside I0<1>", "lib/bit", "point at M1")
        self.v.missing = {"dbFindMemInstByName"}
        self.assertEqual(self.marked('atbShow("M5")'), [[[2, 3], [3, 4]]])

    def test_arrays_and_paths_in_a_layout(self):
        self.v.current = self.v.open("dac", "layout", [("|M5<0>", 0, 0, "nch"), ("|M5<1>", 3, 0, "nch"), ("|I0|M1", 9, 0, "nch")])
        self.assertIn("2 devices", self.v.run('atbShow("M5")'))
        self.assertNotIn("drawn as", self.v.run('atbShow("M5<1>")'), "it is a device of its own here")
        self.assertEqual(self.marked('atbShow("M5<1>")'), [[[3, 0], [4, 1]]])
        for name in ("I0/M1", "I0.M1", "/I0/M1", "|I0|M1"):
            self.assertEqual(self.marked('atbShow("%s")' % name), [[[9, 0], [10, 1]]], name)

    def test_a_bit_of_a_bus(self):
        self.v.current = self.v.open("dac", "schematic", nets=[("D<3:0>", [wire((0, 0), (4, 0))]), ("CK", [wire((0, 5), (4, 5))])])
        self.v.run('atbShow("net:D<3>")')
        self.assertEqual(self.items("line"), [("line", [[0, 0], [4, 0]])])
        self.v.current.cellView.nets.append(Obj(name="D<3>", figs=None, term=None))     # it may exist without wires
        self.v.run('atbShow("net:D<3>")')
        self.assertEqual(self.items("line"), [("line", [[0, 0], [4, 0]])])
        self.fails('atbShow("net:D<7>")', "no net D<7>")
        self.v.missing = {"dbGetSigNameMemNets"}
        self.fails('atbShow("net:D<3>")', "no wires")

    def test_a_net_known_only_by_its_pin(self):
        w = self.v.current = self.v.open("ota", "layout", nets=[("A", [])])
        w.cellView.nets[0].term = Obj(pins=[Obj(fig=metal(1, 1, 2, 2)), Obj(fig=None)])
        self.v.run('atbShow("net:A")')
        self.assertEqual(len(self.v.sets[-1].items) - len(self.items("text")), 1)

    def test_names_as_ade_writes_them(self):
        self.schematic()
        self.assertEqual(self.marked('atbShow("/M5")'), [[[2, 3], [3, 4]]])
        self.v.run('atbShow("net:/OUT")')
        self.assertEqual(len(self.items("line")), 2)
        self.fails('atbShow("/")', "no instance")

    def test_a_symbol_window_is_passed_over(self):
        self.schematic()
        self.v.current = self.v.open("ota", "symbol")
        self.assertIn("lib/ota/schematic", self.v.run('atbShow("M5")'))
        self.assertIn("lib/ota/symbol", self.v.run('atbShow(list(0:0 1:1) ?view "symbol")'))

    def test_wrong_options_change_nothing(self):
        w = self.schematic()
        for option in ('?note nil', '?note 12', '?color "red"', '?color 3.0', '?color 12', '?color 0'):
            self.fails('atbShow("M5" %s)' % option, "atb: ?" + option[1:].split()[0])
        self.assertEqual((w.view, self.v.sets), ([[0, 0], [100, 100]], []))

    def test_a_note_that_cannot_be_drawn_leaves_the_frame(self):
        self.schematic()
        self.v.missing = {"geAddHilightLabel"}
        self.assertIn("note could not be drawn", self.v.run('atbShow("M5" ?note "x")'))
        self.assertEqual((self.items("rect"), self.v.sets[-1].enable), ([("rect", [[2, 3], [3, 4]])], True))
        self.assertEqual(self.v.run('atbShowClear()'), "1 marks removed")
        self.assertEqual(self.v.sets, [])

    def test_nothing_drawn_leaves_no_set_behind(self):
        self.schematic()
        self.v.missing = {"geAddHilightRectangle"}
        self.fails('atbShow("M5" ?note "x")', "would not draw")
        self.assertEqual(self.v.sets, [])

    def test_marks_follow_a_device_that_was_moved(self):
        w = self.schematic()
        self.v.run('atbShow("M5" ?note "a")')
        w.cellView.instances[0].bBox = [[50, 50], [51, 51]]
        self.v.run('atbShowRedraw()')
        self.assertEqual(self.items("rect"), [("rect", [[50, 50], [51, 51]])])
        self.assertTrue(self.items("text")[0][1][1] > 51)
        self.v.run('atbShowFit()')
        self.assertTrue(w.view[0][0] < 50 and w.view[1][0] > 51 and w.view[0][0] > 40, w.view)

    def test_the_window_comes_to_the_front(self):
        w = self.schematic()
        self.v.run('atbShow("M5" ?zoom nil)')
        self.assertEqual(self.v.raised, [])
        self.v.run('atbShow("M5")')
        self.v.run('atbShowFit()')
        self.assertEqual(self.v.raised, [w, w])
        self.v.missing = {"hiRaiseWindow"}
        self.assertIn("marked", self.v.run('atbShow("M5")'))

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
        boxes = self.boxes(out.getvalue())
        self.assertEqual(len(boxes), 4)
        self.assertAlmostEqual(sum((c - a) * (d - b) for a, b, c, d in boxes), 100 * 100 - 98 * 98)

    @staticmethod
    def boxes(line):
        return [tuple(map(float, b)) for b in re.findall(r"list\(([-\d.]+):([-\d.]+) ([-\d.]+):([-\d.]+)\)", line)]

    def drawn(self, polys, texts, *args):
        """atb where on a small layout: sky130 li1 is 67/20, met1 68/20, a met1 label 68/5."""
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder)
        path = os.path.join(folder, "x.gds")
        gds.write(path, {"x": {"polys": polys, "texts": texts}})
        old, self.GDS = self.GDS, path
        try:
            return self.atb(*(args + ("--stack", "sky130")))
        finally:
            self.GDS = old

    def test_layers(self):
        code, line, _ = self.atb("INP")
        everything = self.boxes(line)
        code, line, _ = self.atb("INP", "--layer", "met1")
        self.assertEqual(code, 0)
        self.assertTrue(set(self.boxes(line)) < set(everything))
        code, line, _ = self.atb("INP", "--layer", "mcon")
        self.assertEqual(code, 0, "vias can be asked for")
        self.assertTrue(self.boxes(line) and not set(self.boxes(line)) & set(everything), "and come only then")
        code, _, err = self.atb("INP", "--layer", "M1")
        self.assertEqual((code, "no layer M1" in err, "met1" in err), (2, True, True), err)

    def test_a_short_and_an_open_are_said_aloud(self):
        a, b, far = [[(x, 0), (x + 1, 0), (x + 1, 1), (x, 1)] for x in (0, 1, 9)]
        polys = [((68, 20), a), ((68, 20), b), ((68, 20), far)]
        _, _, err = self.drawn(polys, [((68, 5), .5, .5, "INP"), ((68, 5), 1.5, .5, "VSS")], "INP")
        self.assertIn("SHORT? what is marked carries the labels INP, VSS", err)
        code, line, err = self.drawn(polys, [((68, 5), .5, .5, "OUT"), ((68, 5), 9.5, .5, "OUT")], "OUT")
        self.assertIn("OPEN? OUT is 2 separate pieces", err)
        self.assertNotIn("SHORT", err)
        self.assertEqual((code, len(self.boxes(line))), (0, 3))

    def test_a_slanted_wire_is_not_the_square_around_it(self):
        wire_ = [(0, 0), (.4, 0), (10.4, 10), (10, 10)]
        _, line, _ = self.drawn([((68, 20), wire_)], [((68, 5), 5.2, 5, "A")], "A")
        boxes = self.boxes(line)
        self.assertLess(sum((c - a) * (d - b) for a, b, c, d in boxes), 10)
        self.assertEqual((min(b[0] for b in boxes), max(b[2] for b in boxes)), (0, 10.4))
        self.assertEqual((min(b[1] for b in boxes), max(b[3] for b in boxes)), (0, 10))
        _, line, _ = self.drawn([((68, 20), [(0, 0), (3, 0), (0, 2)])], [((68, 5), .5, .5, "A")], "A")
        self.assertEqual(max(b[2] for b in self.boxes(line)), 3)       # a triangle has a side without length

    def test_a_coil_keeps_all_its_sides(self):
        turns = [(0, 0), (30, 0), (40, 10), (40, 40), (30, 50), (0, 50), (-10, 40), (-10, 10)]
        polys = []
        for k in range(3):                                  # three rings of eight sides, .5 wide, joined by a bar
            ring = [(x + (x > 15) * 2 * k - (x < 15) * 2 * k, y + (y > 25) * 2 * k - (y < 25) * 2 * k) for x, y in turns]
            for (x0, y0), (x1, y1) in zip(ring, ring[1:] + ring[:1]):
                polys.append(((68, 20), [(x0, y0), (x1, y1), (x1, y1 + .5), (x0, y0 + .5)] if x0 != x1 else
                              [(x0, min(y0, y1)), (x0 + .5, min(y0, y1)), (x0 + .5, max(y0, y1) + .5), (x0, max(y0, y1) + .5)]))
        polys.append(((68, 20), [(10, -5), (11, -5), (11, 1), (10, 1)]))
        code, line, err = self.drawn(polys, [((68, 5), 15, .2, "RF")], "RF", "--most", "100")
        boxes = self.boxes(line)
        self.assertEqual((code, "largest" in err), (0, False), err)
        self.assertLessEqual(len(boxes), 100)
        self.assertGreater(len(boxes), 50)

    def test_notes(self):
        code, _, err = self.atb("INP", "--note", "210 \u03a9")
        self.assertEqual((code, "plain ASCII" in err), (2, True))
        code, line, _ = self.atb("INP", "--note", "M1's side\nis \\ off")
        self.assertEqual((code, line.count("\n")), (0, 1))
        v = Virtuoso(FILE)
        v.current = v.open("input_pair", "layout")
        v.run(line)
        self.assertEqual([i[2] for i in v.sets[-1].items if i[0] == "text"], ["M1's side is \\ off"])

    def test_limits_and_mistakes(self):
        everything = self.boxes(self.atb("VSS")[1])
        code, line, err = self.atb("VSS", "--most", "2")
        self.assertEqual((code, len(self.boxes(line)), "largest" in err), (0, 2, True), line)
        areas = sorted(((c - a) * (d - b) for a, b, c, d in everything), reverse=True)
        for (a, b, c, d), area in zip(self.boxes(line), areas):
            self.assertAlmostEqual((c - a) * (d - b), area)
        self.assertEqual(self.atb("NOPE")[0], 2)
        self.assertEqual(self.atb("INP", "--layer", "met5")[0], 2)


if __name__ == "__main__":
    unittest.main()

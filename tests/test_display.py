"""Run with: python -m unittest discover tests     (needs numpy and Pillow, no display and no internet)"""
import glob, json, os, sys, tempfile, time, unittest
from datetime import datetime
import numpy as np

BOARD = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "board")
sys.path[:0] = [BOARD, os.path.join(BOARD, "screens")]
import player, control, claudeusage, today, clock, printer, boardstats, github, trains, weather, flights, base, moments, transitions  # noqa: E402

NAMES = {"clock": ("Clock", 20, True, [("day", "Day ring"), ("stack", "Big digits")]), "fishbowl": ("Cat", 16, False, []), "today": ("Special days", 14, True, [("scene", "Scenes")])}


class Settings(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory(); control.HERE = self.dir.name; self.c = control.Control(NAMES)

    def tearDown(self):
        self.dir.cleanup()

    def test_keeps_order_and_adds_new_screens(self):
        self.c.merge({"screens": [{"id": "fishbowl", "on": False, "seconds": 9999}, {"id": "nonsense"}]})
        rows = self.c.settings["screens"]
        self.assertEqual([r["id"] for r in rows], ["fishbowl", "clock", "today"])
        self.assertEqual((rows[0]["on"], rows[0]["seconds"]), (False, 300))
        self.assertEqual(control.Control(NAMES).settings, self.c.settings)  # saved and loaded again

    def test_ignores_bad_values(self):
        self.c.merge({"night": {"from": "25:00", "to": "08:30"}, "birthday": "13-40", "printer": {"host": "a b"}})
        s = self.c.settings
        self.assertEqual((s["night"]["from"], s["night"]["to"], s["birthday"], s["printer"]["host"]), ("23:00", "08:30", "", ""))

    def test_styles_are_checked(self):
        pick = lambda s: [self.c.merge({"screens": [{"id": "clock", "style": s}]}), self.c.settings["screens"][0]["style"]][1]
        self.assertEqual([pick("stack"), pick("mix"), pick("../x"), pick(None)], ["stack", "mix", "day", "day"])
        self.c.merge({"fps": 10}); self.c.merge({"fps": 9999}); self.assertEqual(self.c.settings["fps"], 10)
        self.c.merge({"change": "wheel"}); self.c.merge({"change": "../x"}); self.assertEqual(self.c.settings["change"], "wheel")

    def test_access_code_never_leaves_the_board(self):
        self.c.merge({"printer": {"host": "10.0.0.5", "serial": "ABC", "code": "secret99"}})
        self.assertNotIn("secret99", json.dumps(self.c.public())); self.assertTrue(self.c.public()["settings"]["printer"]["has_code"])

    def test_night_over_midnight(self):
        for hour, night in ((22, False), (23, True), (3, True), (7, False)):
            control.now = lambda: datetime(2026, 3, 4, hour, 0)
            self.assertEqual(self.c.night(), night, hour)
        control.now = lambda: datetime(2026, 12, 31, 23, 30)
        self.assertFalse(self.c.night(), "stays up for New Year")


class Days(unittest.TestCase):
    def test_occasions(self):
        for m, d, want in ((12, 1, "advent"), (12, 24, "christmas"), (12, 31, "eve"), (1, 1, "newyear"), (6, 6, None), (5, 14, "birthday")):
            self.assertEqual(today.occasion(datetime(2026, m, d), "05-14"), want)

    def test_sun(self):
        self.assertAlmostEqual(clock.elevation(datetime(2026, 6, 21, 13, 5), 48.208, 16.372), 65.1, delta=.4)
        self.assertLess(clock.elevation(datetime(2026, 12, 21, 0, 0), 48.208, 16.372), -50)


class Pictures(unittest.TestCase):
    def check(self, screen, *times):
        for t in times:
            self.assertEqual((screen.frame(t).size, screen.frame(t).mode), ((360, 360), "RGB"))

    def test_live_screens(self):
        self.check(clock.Clock({}), 0, 1, 3)
        p = printer.Printer({}); self.check(p, 1); self.assertFalse(p.ready())
        p.update(name="Test", part=.4, left=30, layer=10, layers=25, nozzle=220, bed=60, busy=True, paused=False, done=False, color=(200, 60, 60)); self.check(p, 0, 2); self.assertTrue(p.ready())
        s = boardstats.BoardStats({}); s.data = dict(cores=[50] * 8, cpu=50, temp=60, ram=40, ghz=1.4, up=9999); s.stamp = time.monotonic()
        for screen in (clock.Clock({}), p, s, weather.Weather({"skyline": "vienna", "lat": 48.2, "lon": 16.4})):
            for screen.style, _ in screen.STYLES:
                self.check(screen, 0, .5, 2)
        d = today.Today({}); stage = moments.Stage(d, p)
        for what in ("advent", "christmas", "eve", "newyear", "birthday"):
            self.assertEqual(d.frame(3, what).size, (360, 360))
        for kind in ("star", "print", "plane"):
            stage.start(moments.Moment(kind, "Title", "line", "small")); self.check(stage, 0, 2)

    def test_transitions(self):
        a, b = np.random.RandomState(1).randint(0, 65536, (2, 360, 360)).astype("uint16")
        for name, (_, step, seconds) in transitions.STYLES.items():
            old, new = a.copy(), b.copy()
            for p in (0, .001, .25, .5, .75, .999):
                c = step(a, b, p); self.assertEqual((c.shape, c.dtype), ((360, 360), a.dtype), name)
                c[transitions.OUT] = 0
            self.assertTrue((a == old).all() and (b == new).all(), name + " must not draw on its input")
            fb = bytearray(old.astype(">u2").tobytes()); player.change(name, b, fb, player.NoPanel()); self.assertEqual(fb, b.astype(">u2").tobytes(), name)
        fb = bytearray(360 * 360 * 2); player.change("none", b, fb, player.NoPanel()); self.assertEqual(fb, b.astype(">u2").tobytes())

    def test_claude_usage(self):
        at = datetime(2026, 12, 23, 22, 31)
        a = claudeusage.read("You are currently using your subscription\n\nCurrent session: 41% used \u00b7 1h 27m of 5h \u00b7 resets Dec 24, 12:19am (Europe/Vienna)\nCurrent week (all models): 23% used \u00b7 day 6 of 7 \u00b7 resets Dec 27, 9am (UTC)\nCurrent week (Other only): 5% used", at)
        self.assertEqual(a, {"session": (41, datetime(2026, 12, 24, 0, 19)), "week": (23, datetime(2026, 12, 27, 10))})
        self.assertEqual(claudeusage.read("Current session\n 7% used\n Resets 1am\n\nCurrent week (all models)\n 100% used\n Resets Jan 2, 9am", at)["week"], (100, datetime(2027, 1, 2, 9)))
        self.assertEqual(claudeusage.read("Total cost: $0.00", at), {}); self.assertEqual(claudeusage.until(datetime(2026, 12, 24, 0, 19), at), "in 1 h 48 min")
        s = claudeusage.ClaudeUsage({}); self.assertFalse(s.ready()); s.data = a; s.stamp = time.monotonic()
        for s.style, _ in s.STYLES:
            self.check(s, 0, 1, 4)
        self.assertEqual(s.value("session", datetime(2026, 12, 24, 1))[0], 0, "starts again after the reset")

    @unittest.skipIf(os.name == "nt", "needs nice and sh")
    def test_asks_claude_code(self):
        with tempfile.TemporaryDirectory() as d:
            f = os.path.join(d, "claude")
            with open(f, "w") as o:
                o.write('#!/bin/sh\n[ "$1 $2" = "-p /usage" ] && echo "Current session: 12% used"\n')
            os.chmod(f, 0o755)
            self.assertEqual(claudeusage.ClaudeUsage({"claude": f}).ask(), {"session": (12, None)})
            self.assertRaises(ValueError, claudeusage.ClaudeUsage({"claude": "/bin/true"}).ask)
            late = claudeusage.ClaudeUsage({"claude": f + "2"}); late.prepare(1); time.sleep(.5); self.assertIn("not installed", late.note)
            os.rename(f, f + "2"); time.sleep(4); self.assertTrue(late.ready(), "notices a later install by itself"); self.assertEqual(late.note, "")

    def test_your_own_files_come_first(self):
        with tempfile.TemporaryDirectory() as d:
            old, base.MY = base.MY, d; open(os.path.join(d, "map.png"), "w").close()
            try:
                self.assertEqual(base.mine("map.png"), os.path.join(d, "map.png")); self.assertEqual(base.mine("map.json"), os.path.join(base.ASSETS, "map.json"))
            finally:
                base.MY = old

    def test_finished_print_is_announced_once(self):
        p, seen = printer.Printer({}), []; p.on_finish = seen.append
        row = dict(name="Test", part=.9, left=1, layer=1, layers=2, nozzle=0, bed=0, busy=True, paused=False, done=False, color=(1, 2, 3))
        p.update(**row); p.update(**{**row, "busy": False, "done": True}); p.update(**{**row, "busy": False, "done": True})
        self.assertEqual(seen, ["Test"])

    def test_recorded_animations(self):
        files = glob.glob(os.path.join(BOARD, "frames", "*.anim")); self.assertTrue(files)
        for f in files:
            a, fb = player.Anim(f), bytearray(360 * 360 * 2); dirty = [None] * player.BANDS
            for k in range(0, min(5, a.n)):
                a.apply(k, fb, dirty)
            self.assertTrue(any(fb)); self.assertEqual(player.rects(dirty)[0][:2], (0, 360)); a.apply(a.n - 1, fb, dirty)


if __name__ == "__main__":
    unittest.main()

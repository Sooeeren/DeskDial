"""Run with: python -m unittest discover tests     (needs numpy and Pillow, no display and no internet)"""
import glob, json, os, sys, tempfile, time, unittest
from datetime import datetime

BOARD = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "board")
sys.path[:0] = [BOARD, os.path.join(BOARD, "screens")]
import player, control, today, clock, printer, pcstats, moments  # noqa: E402

NAMES = {"clock": ("Clock", 20, True), "fishbowl": ("Cat", 16, False), "today": ("Special days", 14, True)}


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
        self.assertAlmostEqual(clock.elevation(datetime(2026, 6, 21, 13, 5), 48.306, 14.286), 65.1, delta=.4)
        self.assertLess(clock.elevation(datetime(2026, 12, 21, 0, 0), 48.306, 14.286), -50)


class Pictures(unittest.TestCase):
    def check(self, screen, *times):
        for t in times:
            self.assertEqual((screen.frame(t).size, screen.frame(t).mode), ((360, 360), "RGB"))

    def test_live_screens(self):
        self.check(clock.Clock({}), 0, 1, 3)
        p = printer.Printer({}); self.check(p, 1); self.assertFalse(p.ready())
        p.update(name="Test", part=.4, left=30, layer=10, layers=25, nozzle=220, bed=60, busy=True, paused=False, done=False, color=(200, 60, 60)); self.check(p, 0, 2); self.assertTrue(p.ready())
        s = pcstats.PcStats({}); s.data = dict(cores=[50] * 12, cpu=50, gpu=20, temp=60, ram=40, watt=90, gpu_ok=True); s.stamp = time.monotonic(); self.check(s, 0, .5)
        d = today.Today({}); stage = moments.Stage(d, p)
        for what in ("advent", "christmas", "eve", "newyear", "birthday"):
            self.assertEqual(d.frame(3, what).size, (360, 360))
        for kind in ("star", "print", "plane"):
            stage.start(moments.Moment(kind, "Title", "line", "small")); self.check(stage, 0, 2)

    def test_finished_print_is_announced_once(self):
        p, seen = printer.Printer({}), []; p.on_finish = seen.append
        row = dict(name="Test", part=.9, left=1, layer=1, layers=2, nozzle=0, bed=0, busy=True, paused=False, done=False, color=(1, 2, 3))
        p.update(**row); p.update(**{**row, "busy": False, "done": True}); p.update(**{**row, "busy": False, "done": True})
        self.assertEqual(seen, ["Test"])

    def test_recorded_animations(self):
        files = glob.glob(os.path.join(BOARD, "frames", "*.anim")); self.assertTrue(files)
        for f in files:
            a, fb = player.Anim(f), bytearray(360 * 360 * 2); dirty = [None] * player.BANDS
            for k in range(0, 5):
                a.apply(k, fb, dirty)
            self.assertTrue(any(fb)); self.assertEqual(player.rects(dirty)[0][:2], (0, 360)); a.apply(a.n - 1, fb, dirty)


if __name__ == "__main__":
    unittest.main()

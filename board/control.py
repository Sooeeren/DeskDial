"""Settings of the display and the control page at http://<this board>:8080

The page is meant for the home network and has no login. Requests need a header that other web sites cannot send,
so a page you happen to visit cannot change anything here. The printer's access code is stored on this board only
and is never sent back to the page.
"""
import collections, copy, io, json, os, re, threading, time
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import numpy as np
from PIL import Image
from base import ASSETS, HERE, now
from boardstats import temperature
from today import occasion
from transitions import NAMES as CHANGES

PORT = 8080
DEFAULT = {"screens": [], "night": {"on": True, "from": "23:00", "to": "07:00", "level": 35}, "events": {"star": True, "print": True, "plane": True},
           "special": True, "fps": 25, "change": "mix", "birthday": "", "name": "", "printer": {"kind": "bambu", "host": "", "serial": "", "code": ""}}
TIME, DAY = re.compile(r"([01]\d|2[0-3]):[0-5]\d$"), re.compile(r"(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])$")


def save(path, data):
    fd = os.open(path + ".new", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(data, f, indent=1); f.flush(); os.fsync(f.fileno())
    os.replace(path + ".new", path)


def load(path):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


class Control:
    def __init__(self, names):
        self.file, self.memo = os.path.join(HERE, "settings.json"), os.path.join(HERE, "state.json")
        self.settings = copy.deepcopy(DEFAULT); self.state = load(self.memo); self.lock = threading.Lock()
        self.names, self.info = names, {}          # id -> title, id -> object with ready()
        self.queue, self.goto, self.skip, self.hold, self.current = collections.deque(maxlen=5), None, False, None, None
        self.fb = None; self.on_change = lambda: None; self.make = None
        self.merge(load(self.file), first=True)

    # ---- settings, everything from the page is checked here
    def merge(self, new, first=False):
        s = copy.deepcopy(self.settings)
        if not isinstance(new, dict):
            raise ValueError("bad settings")
        if isinstance(new.get("screens"), list):
            rows, seen = [], set()
            for r in new["screens"]:
                if isinstance(r, dict) and r.get("id") in self.names and r["id"] not in seen:
                    seen.add(r["id"]); rows.append({"id": r["id"], "on": bool(r.get("on", True)), "seconds": min(300, max(5, int(r.get("seconds") or 15))), "style": self.style(r["id"], r.get("style"))})
            s["screens"] = rows
        have = {r["id"] for r in s["screens"]}
        s["screens"] += [{"id": i, "on": True, "seconds": self.names[i][1], "style": self.style(i)} for i in self.names if i not in have]
        if new.get("fps") in (10, 15, 25):
            s["fps"] = new["fps"]
        if new.get("change") in [i for i, _ in CHANGES]:
            s["change"] = new["change"]
        n = new.get("night") or {}
        if "on" in n:
            s["night"]["on"] = bool(n["on"])
        for k in ("from", "to"):
            if TIME.match(str(n.get(k, ""))):
                s["night"][k] = n[k]
        if "level" in n:
            s["night"]["level"] = min(100, max(8, int(n["level"])))
        for k in s["events"]:
            if k in (new.get("events") or {}):
                s["events"][k] = bool(new["events"][k])
        if "special" in new:
            s["special"] = bool(new["special"])
        if "birthday" in new and (new["birthday"] == "" or DAY.match(str(new["birthday"]))):
            s["birthday"] = new["birthday"]
        if "name" in new:
            s["name"] = str(new["name"]).strip()[:24]
        p = new.get("printer") or {}
        if p.get("kind") in ("bambu", "klipper"):
            s["printer"]["kind"] = p["kind"]
        if "host" in p and re.match(r"[A-Za-z0-9.:-]{0,80}$", str(p["host"])):
            s["printer"]["host"] = p["host"]
        if "serial" in p and re.match(r"[A-Za-z0-9]{0,40}$", str(p["serial"])):
            s["printer"]["serial"] = p["serial"]
        if p.get("code") and re.match(r"[ -~]{1,64}$", str(p["code"])):
            s["printer"]["code"] = str(p["code"]).strip()
        if p.get("forget"):
            s["printer"].update(host="", serial="", code=""); self.remember(cert=None)
        elif not first and s["printer"]["host"] != self.settings["printer"]["host"]:
            self.remember(cert=None)
        self.settings = s
        if not first:
            save(self.file, s)
        self.on_change()

    def style(self, ident, want=None):
        """The wanted style if there is one like that, or else the first."""
        ids = [i for i, _ in self.names[ident][3]]
        return want if want in ids or want == "mix" and ids else ids[0] if ids else ""

    def remember(self, **k):
        self.state.update(k); save(self.memo, self.state)

    # ---- what the player asks
    def night(self):
        n = self.settings["night"]; t = now()
        if not n["on"] or n["from"] == n["to"]:
            return False
        if self.settings["special"] and ((t.month, t.day) == (12, 31) and t.hour >= 12 or (t.month, t.day) == (1, 1) and t.hour < 2):
            return False  # stay up for New Year
        a, b, c = n["from"], n["to"], t.strftime("%H:%M")
        return a <= c < b if a < b else c >= a or c < b

    def push(self, moment):
        self.queue.append(moment)

    def busy(self):
        """True when the running screen should give way."""
        return bool(self.queue or self.goto or self.skip)

    # ---- the page
    def public(self):
        s = copy.deepcopy(self.settings); s["printer"]["has_code"] = bool(s["printer"].pop("code"))
        ready = lambda o: getattr(o, "ready", lambda: True)()
        heat = temperature()
        return {"settings": s, "titles": {i: n[0] for i, n in self.names.items()}, "timed": {i: n[2] for i, n in self.names.items()}, "ready": {i: bool(ready(o)) for i, o in self.info.items()},
                "notes": {i: getattr(o, "note", "") for i, o in self.info.items() if i != "printer"}, "current": self.current, "hold": self.hold, "night": self.night(), "printer": getattr(self.info.get("printer"), "note", ""), "heat": heat and round(heat), "styles": {i: n[3] for i, n in self.names.items()}, "changes": CHANGES, "time": now().strftime("%H:%M")}

    def picture(self):
        a = np.frombuffer(bytes(self.fb), ">u2").reshape(360, 360).astype("uint16")
        im = Image.fromarray(np.dstack([(a >> 11) * 255 // 31, (a >> 5 & 63) * 255 // 63, (a & 31) * 255 // 31]).astype("uint8")); b = io.BytesIO(); im.save(b, "JPEG", quality=88); return b.getvalue()

    def do(self, d):
        a = d.get("action")
        if a == "next":
            self.hold = None; self.skip = True
        elif a == "show" and d.get("id") in self.names:
            self.hold = None; self.goto = d["id"]
        elif a == "hold":
            self.hold = d["id"] if d.get("id") in self.names else None
            if self.hold and self.hold != self.current:
                self.goto = self.hold
        elif a == "test" and self.make:
            m = self.make(d.get("event"))
            if m:
                self.push(m)

    def serve(self):
        control = self
        with open(os.path.join(ASSETS, "control.html"), "rb") as f:
            page = f.read()

        class Handler(BaseHTTPRequestHandler):
            timeout = 20

            def log_message(self, *a):
                pass

            def reply(self, body, kind="application/json", code=200, cache="no-store"):
                self.send_response(code); self.send_header("Content-Type", kind); self.send_header("Content-Length", str(len(body))); self.send_header("Cache-Control", cache)
                self.send_header("X-Content-Type-Options", "nosniff"); self.send_header("X-Frame-Options", "DENY"); self.end_headers(); self.wfile.write(body)

            def local(self):
                """Only answer to an address or a name on the home network, not to a web site's name pointed here."""
                h = self.headers.get("Host", "").rsplit(":", 1)[0].lower()
                return bool(re.match(r"\d+\.\d+\.\d+\.\d+$", h)) or h.endswith(".local") or "." not in h

            def do_GET(self):
                if not self.local():
                    return self.reply(b"{}", code=403)
                p = self.path.split("?")[0]
                if p == "/":
                    self.reply(page, "text/html; charset=utf-8")
                elif p == "/api/state":
                    self.reply(json.dumps(control.public()).encode())
                elif p == "/frame.jpg" and control.fb is not None:
                    self.reply(control.picture(), "image/jpeg")
                elif re.match(r"/Outfit-(400|500|600)\.ttf$", p):
                    with open(os.path.join(ASSETS, p[1:]), "rb") as f:
                        self.reply(f.read(), "font/ttf", cache="max-age=864000")
                else:
                    self.reply(b"{}", code=404)

            def do_POST(self):
                if not self.local() or self.headers.get("X-Display") != "1":
                    return self.reply(b"{}", code=403)
                try:
                    n = int(self.headers.get("Content-Length") or 0)
                    if n > 50000:
                        raise ValueError("too much data")
                    d = json.loads(self.rfile.read(n))
                    with control.lock:
                        if self.path == "/api/settings":
                            control.merge(d)
                        elif self.path == "/api/do":
                            control.do(d)
                        else:
                            return self.reply(b"{}", code=404)
                    self.reply(json.dumps(control.public()).encode())
                except (ValueError, TypeError, KeyError, AttributeError) as e:
                    self.reply(json.dumps({"error": str(e)[:100]}).encode(), code=400)

        def run():
            while True:
                try:
                    s = ThreadingHTTPServer(("0.0.0.0", PORT), Handler); s.daemon_threads = True; s.serve_forever()
                except OSError as e:
                    print("control page:", e, flush=True); time.sleep(10)
        threading.Thread(target=run, daemon=True).start()

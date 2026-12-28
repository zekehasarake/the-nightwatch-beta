r"""Tries out what the agent has made, so that it sees for itself whether a game, a page or a small server works. It starts it, plays it, takes pictures and ends all it started.
usage: tryout.py page FILE.html [KEYS]      a page or browser game, in a hidden browser that reaches nothing but the page's own folder
       tryout.py game FILE.py [KEYS]        a pygame game, without a window
       tryout.py server FILE.py PORT [/PATH]  a server of its own: is it up, what does it answer, then it is stopped
       tryout.py library phaser|three FOLDER  copies a game library into the project
KEYS: Right:500 (held so many milliseconds) Space wait:1000 click:200,150 shot"""
import base64
import http.client
import http.server
import json
import os
import re
import secrets
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import extras
import guard

LIBRARIES = {"phaser": ["phaser.min.js"], "three": ["three.module.js", "three.core.js"]}
GAMES = os.path.join(extras.PROGRAMS, "games")
QUIET = subprocess.CREATE_NO_WINDOW
CODES = {"Left": 37, "Up": 38, "Right": 39, "Down": 40, "Space": 32, "Enter": 13, "Escape": 27, "Tab": 9, "Shift": 16, "Control": 17, "Backspace": 8}
KINDS = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".mjs": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8", ".json": "application/json", ".png": "image/png", ".jpg": "image/jpeg", ".gif": "image/gif", ".webp": "image/webp",
         ".svg": "image/svg+xml", ".wav": "audio/wav", ".mp3": "audio/mpeg", ".ogg": "audio/ogg", ".wasm": "application/wasm", ".txt": "text/plain; charset=utf-8", ".ttf": "font/ttf", ".woff2": "font/woff2", ".glb": "model/gltf-binary", ".gltf": "model/gltf+json"}


class Refused(Exception):
    pass


def steps(words):
    out = []
    for w in words:
        m = re.fullmatch(r"(wait|click|shot|[A-Za-z0-9]+)(?::(\d{1,5})(?:,(\d{1,4}))?)?", w)
        if not m or m[1] not in ("wait", "click", "shot") and m[1] not in CODES and len(m[1]) != 1 or m[1] == "click" and not m[3]:
            raise Refused("KEYS are like Right:500 Space wait:1000 click:200,150 shot; not '%s'" % w)
        out.append((m[1], int(m[2] or 100), int(m[3] or 0)))
    if sum(x[1] for x in out if x[0] not in ("click", "shot")) > 40000 or len(out) > 60:
        raise Refused("at most 60 steps and 40 seconds in one go")
    return out


def picture_path():
    d = os.path.join(guard.DATA, "notes", "temp")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, "tryout-%d.png" % time.time_ns())


class Files(http.server.BaseHTTPRequestHandler):
    """The files of one folder, and nothing else. The hidden browser sends every address through here, so it reaches neither the internet nor other programs on this PC."""
    protocol_version = "HTTP/1.1"

    def do_GET(self):
        p = urllib.parse.urlsplit(self.path)
        host = p.netloc or self.headers.get("Host", "")
        path = guard.real(os.path.join(self.server.top, urllib.parse.unquote(p.path).lstrip("/\\") or "index.html"))
        inner = os.path.relpath(path, self.server.top) if guard.under(path, self.server.top) else "."
        if host != self.server.own or any(x.startswith(".") for x in inner.split(os.sep)) or not os.path.isfile(path):
            self.server.missing.append(self.path[:200] if host != self.server.own else p.path[:200])
            code, kind, body = 404, "text/plain", b"not here"
        else:
            with open(path, "rb") as f:
                code, kind, body = 200, KINDS.get(os.path.splitext(path)[1].lower(), "application/octet-stream"), f.read()
        self.send_response(code)
        for k, v in (("Content-Type", kind), ("Content-Length", str(len(body))), ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff")):
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


def serve(top, port=0):
    s = http.server.ThreadingHTTPServer(("127.0.0.1", port), Files)
    s.handle_error = lambda *a: None  # a browser that hangs up is no news
    s.daemon_threads, s.top, s.missing, s.own = True, guard.real(top), [], "127.0.0.1:%d" % s.server_address[1]
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s


class Browser:
    """Just enough of the browser's own test interface: a socket with JSON in it."""
    def __init__(self, exe, proxy, folder):
        self.p = subprocess.Popen([exe, "--headless=new", "--remote-debugging-port=0", "--user-data-dir=" + folder, "--no-first-run", "--disable-extensions", "--disable-sync", "--disable-background-networking", "--mute-audio", "--autoplay-policy=no-user-gesture-required",
                                   "--window-size=1280,800", "--proxy-server=http://" + proxy, "--proxy-bypass-list=<-loopback>", "--force-webrtc-ip-handling-policy=disable_non_proxied_udp", "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=QUIET)
        port, end = None, time.time() + 25
        while not port:
            if time.time() > end:
                raise OSError("the hidden browser did not start")
            time.sleep(0.2)
            try:
                with open(os.path.join(folder, "DevToolsActivePort")) as f:
                    port = int(f.readline())
                c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                c.request("GET", "/json/list")
                address = next(x["webSocketDebuggerUrl"] for x in json.loads(c.getresponse().read()) if x["type"] == "page")
            except (OSError, ValueError, StopIteration):
                port = None
        self.s, self.n, self.events = socket.create_connection(("127.0.0.1", port), 20), 0, []
        self.s.sendall(("GET %s HTTP/1.1\r\nHost: 127.0.0.1:%d\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Version: 13\r\nSec-WebSocket-Key: %s\r\n\r\n" % (urllib.parse.urlsplit(address).path, port, base64.b64encode(secrets.token_bytes(16)).decode())).encode())
        self.f = self.s.makefile("rb")
        while self.f.readline() not in (b"\r\n", b""):
            pass

    def get(self):
        whole = b""
        while True:
            a, b = self.f.read(2)
            n = b & 127
            n = struct.unpack(">H", self.f.read(2))[0] if n == 126 else struct.unpack(">Q", self.f.read(8))[0] if n == 127 else n
            data = self.f.read(n)
            if a & 15 in (0, 1):
                whole += data
                if a & 128:
                    return json.loads(whole)

    def __call__(self, method, **params):
        self.n += 1
        raw = json.dumps({"id": self.n, "method": method, "params": params}).encode()
        mask = secrets.token_bytes(4)
        head = struct.pack(">BB", 129, 128 | len(raw)) if len(raw) < 126 else struct.pack(">BBH", 129, 254, len(raw)) if len(raw) < 65536 else struct.pack(">BBQ", 129, 255, len(raw))
        self.s.sendall(head + mask + bytes(x ^ mask[i % 4] for i, x in enumerate(raw)))
        while True:
            m = self.get()
            if m.get("id") == self.n:
                if "error" in m:
                    raise OSError(m["error"].get("message"))
                return m["result"]
            self.events.append(m)
            if m.get("method") == "Page.javascriptDialogOpening":  # an alert would hold everything up
                raw = json.dumps({"id": 10 ** 6, "method": "Page.handleJavaScriptDialog", "params": {"accept": True}}).encode()
                self.s.sendall(struct.pack(">BB", 129, 128 | len(raw)) + b"\0\0\0\0" + raw)

    def end(self):
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(self.p.pid)], capture_output=True, creationflags=QUIET)  # with all its helpers
        self.p.wait()


def told(events):
    out = []
    for m in events:
        p = m.get("params", {})
        if m.get("method") == "Runtime.exceptionThrown":
            d = p["exceptionDetails"]
            out.append("ERROR %s (%s line %d)" % ((d.get("exception") or {}).get("description") or d.get("text"), (d.get("url") or "").rsplit("/", 1)[-1], d.get("lineNumber", 0) + 1))
        elif m.get("method") == "Runtime.consoleAPICalled":
            out.append("%s %s" % (p["type"], " ".join(str(a.get("value", a.get("description", ""))) for a in p["args"])))
        elif m.get("method") == "Page.javascriptDialogOpening":
            out.append("%s: %s" % (p.get("type"), p.get("message")))
    return [x[:400] for x in out[:40]]


def page(path, words):
    todo = steps(words)
    exe = next((p for p in (os.path.join(os.environ.get(x, ""), r"Microsoft\Edge\Application\msedge.exe") for x in ("ProgramFiles(x86)", "ProgramFiles")) if os.path.isfile(p)), None)
    if not exe:
        raise Refused("this needs Microsoft Edge, which is not on this PC")
    s, shots, b = serve(os.path.dirname(path)), [], None
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        try:
            b = Browser(exe, s.own, d)

            def shot():
                shots.append((picture_path(), base64.b64decode(b("Page.captureScreenshot", format="png")["data"])))
                with open(shots[-1][0], "wb") as f:
                    f.write(shots[-1][1])
            for x in ("Page", "Runtime"):
                b(x + ".enable")
            b("Page.navigate", url="http://%s/%s" % (s.own, urllib.parse.quote(os.path.basename(path))))
            time.sleep(2)
            shot()
            for what, a, y in todo:
                if what == "wait":
                    time.sleep(a / 1000)
                elif what == "shot":
                    shot()
                elif what == "click":
                    for t in ("mousePressed", "mouseReleased"):
                        b("Input.dispatchMouseEvent", type=t, x=a, y=y, button="left", clickCount=1)
                else:
                    key = {"Space": " "}.get(what, what if what in CODES else what.lower())
                    k = {"key": key, "code": what if what in CODES else ("Digit" if what.isdigit() else "Key") + what.upper(), "windowsVirtualKeyCode": CODES.get(what, ord(what.upper()[0]))}
                    k["code"] = {"Left": "ArrowLeft", "Right": "ArrowRight", "Up": "ArrowUp", "Down": "ArrowDown", "Shift": "ShiftLeft", "Control": "ControlLeft"}.get(what, k["code"])
                    if what in ("Left", "Right", "Up", "Down"):
                        k["key"] = k["code"]
                    b("Input.dispatchKeyEvent", type="keyDown", **k, **({"text": key} if len(key) == 1 else {}))
                    time.sleep(a / 1000)
                    b("Input.dispatchKeyEvent", type="keyUp", **k)
            if todo:
                time.sleep(0.3)
                shot()
            words_there = b("Runtime.evaluate", expression="document.title+' | '+(document.body?document.body.innerText:'').slice(0,600)", returnByValue=True)["result"].get("value")
            said = told(b.events)
        finally:
            if b:
                b.end()
            s.shutdown()
    missing = [x for x in s.missing if not x.endswith("/favicon.ico") and "127.0.0.1" not in x.split("/")[2:3] and not re.match(r"https?://([\w-]+\.)*(microsoft|msn|bing|msedge)\.(com|net)\b", x)]  # what Edge asks for by itself
    return "\n".join(["Opened. Title and text: %s" % words_there, "Messages and errors from the page:\n  " + "\n  ".join(said) if said else "No errors, no messages.",
                      "NOT FOUND (only files in the page's own folder can be reached): " + ", ".join(dict.fromkeys(missing[:20])) if missing else "All files it asked for were there.",
                      "The picture %s between the first and the last look." % ("did not change" if shots[0][1] == shots[-1][1] else "changed") if len(shots) > 1 else "",
                      "Look at the pictures with your read tool:"] + [x[0] for x in shots])


PLAYER = r"""
import json, os, runpy, sys, threading, time
import pygame
todo, out, held, began = json.loads(sys.argv[2]), sys.argv[3], set(), []
flip, update, pressed = pygame.display.flip, pygame.display.update, pygame.key.get_pressed
sys.argv = sys.argv[1:2]
plan, at, n = [], 1.0, [0]
plan.append((at, "shot", 0, 0))
for what, a, y in todo:
    if what == "wait": at += a / 1000
    elif what in ("shot", "click"): plan.append((at, what, a, y)); at += 0.1
    else: plan.append((at, "down", what, 0)); at += a / 1000; plan.append((at, "up", what, 0)); at += 0.05
plan.append((at + 0.3, "shot", 0, 0)); plan.append((at + 0.4, "end", 0, 0))
code = lambda w: pygame.key.key_code({"Escape": "escape", "Enter": "return", "Shift": "left shift", "Control": "left ctrl"}.get(w, w.lower()))
def tick():
    began or began.append(time.time())
    while plan and time.time() - began[0] >= plan[0][0]:
        _, what, a, y = plan.pop(0)
        if what == "shot": pygame.image.save(pygame.display.get_surface(), out + "-%d.png" % n[0]); n[0] += 1
        elif what == "click":
            for t in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP): pygame.event.post(pygame.event.Event(t, pos=(a, y), button=1))
        elif what == "end": print("(ended by the tryout)", flush=True); os._exit(0)
        else:
            k = code(a); (held.add if what == "down" else held.discard)(k)
            pygame.event.post(pygame.event.Event(pygame.KEYDOWN if what == "down" else pygame.KEYUP, key=k, mod=0, unicode=" " if a == "Space" else a.lower() if len(a) == 1 else "", scancode=0))
class Keys:
    def __getitem__(self, k): return k in held
pygame.key.get_pressed = lambda: Keys()
def f(): flip(); tick()
def u(*a): update(*a); tick()
pygame.display.flip, pygame.display.update = f, u
sys.path.insert(0, os.path.dirname(sys.argv[0])); runpy.run_path(sys.argv[0], run_name="__main__")
"""


def may_run(path):
    """The guard's own look at the script: what may not run by itself may not run in here."""
    bad = guard.why_not("bash", {"command": 'python "%s"' % path.replace("\\", "/")}, guard.settings())
    if bad:
        raise Refused(bad)


def game(path, words):
    todo, base = steps(words), picture_path()[:-4]
    may_run(path)
    p = subprocess.Popen([sys.executable, "-c", PLAYER, path, json.dumps(todo), base], cwd=os.path.dirname(path), env=dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy", PYTHONIOENCODING="utf-8"), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, creationflags=QUIET)
    late = False
    try:
        out = p.communicate(timeout=20 + sum(x[1] for x in todo if x[0] not in ("click", "shot")) / 1000)[0]
    except subprocess.TimeoutExpired:
        late = True
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True, creationflags=QUIET)
        out = p.communicate()[0]
    shots = [x for x in ("%s-%d.png" % (base, i) for i in range(70)) if os.path.exists(x)]
    return "\n".join(["It was stopped: it never drew a picture with pygame.display.flip() or update()." if late else "Ended with code %d." % p.returncode, "What it printed:\n" + out.decode("utf-8", "replace")[-3000:], "Look at the pictures with your read tool:" if shots else "No picture was made."] + shots)


def server(path, port, address="/"):
    if not 1024 <= port <= 65535 or port in (8090, 8095, 8096, 8097):
        raise Refused("use a port of its own, such as 8765")
    may_run(path)
    try:
        socket.create_connection(("127.0.0.1", port), 1).close()
        raise Refused("something is already running on port %d, perhaps an earlier try. Use another port" % port)
    except OSError:
        pass
    p, answer = subprocess.Popen([sys.executable, "-u", path], cwd=os.path.dirname(path), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, creationflags=QUIET), "It did not answer on port %d within 10 seconds." % port
    try:
        end = time.time() + 10
        while time.time() < end and p.poll() is None:
            try:
                c = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
                c.request("GET", address)
                r = c.getresponse()
                body = r.read(100000)
                answer = "GET %s: %d %s, %s, %d bytes\n%s" % (address, r.status, r.reason, r.getheader("Content-Type"), len(body), body[:500].decode("utf-8", "replace"))
                break
            except (OSError, http.client.HTTPException):
                time.sleep(0.3)
    finally:
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True, creationflags=QUIET)
    return "%s\nIt is stopped again. What it printed:\n%s" % (answer, p.communicate()[0].decode("utf-8", "replace")[-2000:])


def library(name, folder):
    if name not in LIBRARIES or not all(os.path.exists(os.path.join(GAMES, x)) for x in LIBRARIES[name]):
        raise Refused("it is not on this PC. The user can install 'Making games' under Add-ons; until then write plain canvas code")
    for x in LIBRARIES[name]:
        to = os.path.join(folder, x)
        if not guard.writable(to, guard.settings()):
            raise Refused("you may not write there")
        os.makedirs(folder, exist_ok=True)
        shutil.copyfile(os.path.join(GAMES, x), to)
    return "Copied: " + ", ".join(LIBRARIES[name])


def instructions():
    me = os.path.abspath(__file__)
    lines = ['- A page or browser game: `python "%s" page "FILE.html" Right:500 Space wait:1000 shot`. It opens it in a hidden browser, presses those keys, and gives you errors and pictures. No server is needed.' % me,
             '- A small server you wrote: `python "%s" server "FILE.py" 8765 /index.html`. It starts it, asks it once and stops it.' % me]
    import importlib.util
    if importlib.util.find_spec("pygame"):
        lines.insert(1, '- A pygame game: `python "%s" game "FILE.py" Right:500 Space`, with the same keys.' % me)
    if os.path.exists(os.path.join(GAMES, "phaser.min.js")):
        lines.append('- Libraries for browser games: `python "%s" library phaser "FOLDER"` (Phaser 3, for 2D: load phaser.min.js) or `library three "FOLDER"` (three.js as a module: import from "./three.module.js").' % me)
    return """
## Trying out games and pages

You cannot start or stop programs in the background or fetch from localhost. Use this instead; it ends all it starts:
%s
Try out what you build after every larger change: read the errors, look at the pictures with your read tool, and play it with keys. Say it works only when you saw it. The user plays a browser game with "Play" beside its .html under "Files he made", so it needs no server.
""" % "\n".join(lines)


def check():
    real = guard.DATA
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        guard.DATA = os.path.join(d, "data")
        top = os.path.join(d, "my game")
        os.makedirs(top)
        os.makedirs(guard.DATA)
        with open(os.path.join(guard.DATA, "settings.json"), "w") as f:
            json.dump({"project": top, "folders": []}, f)
        with open(os.path.join(d, "secret.txt"), "w") as f:
            f.write("no")
        try:
            for bad in ("Right;x", "click:5", "wait:99999", "Foo", "$(x)"):
                try:
                    steps([bad])
                    assert False, bad
                except Refused:
                    pass
            other = serve(d)
            other.own = "other"
            with open(os.path.join(top, "index.html"), "w") as f:
                f.write("<title>T</title><canvas id=c></canvas><script>let x=0;onkeydown=e=>{x++;console.log('key',e.key);c.getContext('2d').fillRect(0,0,99,99)};fetch('http://127.0.0.1:%d/secret.txt').then(r=>r.text()).then(t=>console.log('got',t)).catch(()=>console.log('fenced'));fetch('https://example.com/').catch(()=>console.log('fenced'));fetch('/..%%2fsecret.txt').then(r=>console.log('up',r.status));alert('hi');setTimeout(()=>nothing(),100)</script>" % other.server_address[1])
            said = page(os.path.join(top, "index.html"), ["Right:200", "a", "click:20,20"])
            assert "ArrowRight" in said and "key a" in said and "nothing is not defined" in said and "did change" not in said and " changed between" in said and "up 404" in said and "got no" not in said and "fenced" in said and not other.missing and said.count(".png") == 2, (said, other.missing)
            other.shutdown()
            with open(os.path.join(top, "s.py"), "w") as f:
                f.write("import http.server\nprint('up')\nhttp.server.HTTPServer(('127.0.0.1', 8764), http.server.SimpleHTTPRequestHandler).serve_forever()\n")
            guard_net, said = guard.NET, server(os.path.join(top, "s.py"), 8764, "/index.html")
            assert "200 OK" in said and "It is stopped" in said, said
            try:
                socket.create_connection(("127.0.0.1", 8764), 1).close()
                assert False, "still up"
            except OSError:
                pass
            import importlib.util
            if importlib.util.find_spec("pygame"):
                with open(os.path.join(top, "g.py"), "w") as f:
                    f.write("import pygame\npygame.init()\ns=pygame.display.set_mode((200,100))\nx=0\nwhile True:\n    for e in pygame.event.get():\n        if e.type==pygame.KEYDOWN: print('key',pygame.key.name(e.key))\n    if pygame.key.get_pressed()[pygame.K_RIGHT]: x+=1\n    s.fill((0,0,0)); s.fill((255,0,0),(x,0,9,9)); pygame.display.flip(); pygame.time.wait(16)\n")
                said = game(os.path.join(top, "g.py"), ["Right:300", "Space"])
                assert "key right" in said and "key space" in said and said.count(".png") == 2, said
        finally:
            guard.DATA = real
    print("tryout.py OK")


def main(a):
    if a == ["--check"]:
        return check()
    if len(a) < 2 or a[0] not in ("page", "game", "server", "library"):
        sys.exit(__doc__)
    try:
        if a[0] == "library":
            return print(library(a[1], guard.real(a[2])))
        path = guard.real(a[1])
        if not guard.readable(path, guard.settings()) or not os.path.isfile(path) or not path.lower().endswith((".html", ".htm") if a[0] == "page" else ".py"):
            raise Refused("there is no such file you may use: " + path)
        print(page(path, a[2:]) if a[0] == "page" else game(path, a[2:]) if a[0] == "game" else server(path, int(a[2]), *a[3:4]))
    except (Refused, OSError, ValueError, IndexError) as e:
        sys.exit("Not possible: %s" % (str(e)[:400] or type(e).__name__))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    extras.on_path()
    main(sys.argv[1:])

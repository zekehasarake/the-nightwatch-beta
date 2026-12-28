"""Add-ons fetched later from the page: the extras of installer\\parts.json, nothing else. Each part has a fixed address and checksum there.
A stopped or broken download stays as .part and goes on from there."""
import base64
import hashlib
import importlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import extras
import guard
import picture

LIST = os.path.join(guard.APP, "installer", "parts.json")
now = {"key": None, "text": "", "error": None}  # the one being fetched, and the last failure as [key, words]
halt, one = threading.Event(), threading.Lock()


class Stopped(Exception):
    pass


def catalogue():
    try:
        with open(LIST, encoding="utf-8") as f:
            return json.load(f)["extras"]
    except (OSError, ValueError, KeyError):
        return []


def languages():
    """[{"key", "name", "english"}]: what he can be told to answer in."""
    try:
        with open(LIST, encoding="utf-8") as f:
            return json.load(f)["languages"]
    except (OSError, ValueError, KeyError):
        return []


def name(p):
    return os.path.basename(urllib.parse.urlparse(p["url"]).path)


def place(p):
    """Python packages have a folder of their own, for whichever Python runs this program."""
    return extras.PACKAGES if p["kind"] == "wheel" else os.path.join(guard.APP, p["to"])


def marks(p):
    """Where it is noted as installed; the first is the setup's own."""
    return [os.path.join(x, ".installed", name(p) + ".txt") for x in [extras.PROGRAMS] + ([extras.PACKAGES] if p["kind"] == "wheel" else [])]


def have(p):
    if p["kind"] == "file" and not (os.path.isfile(place(p)) and os.path.getsize(place(p)) == p["size"]):
        return False
    for x in marks(p):
        try:
            with open(x, encoding="utf-8-sig") as f:
                if f.read() == p["sha"]:
                    return True
        except OSError:
            pass
    return False


def there(x):
    return x["key"] == "pictures" and picture.ready() or x["key"] == "clips" and picture.ready(True) or all(have(p) for p in x["files"])


def status():
    return [{"key": x["key"], "name": x["name"], "text": x["text"], "size": sum(p["size"] for p in x["files"] if not have(p)), "there": there(x),
             "now": now["text"] if now["key"] == x["key"] else None, "error": now["error"][1] if now["error"] and now["error"][0] == x["key"] else None} for x in catalogue()]


def checksum(path, like):
    h = hashlib.new("sha512" if like.startswith("sha512:") else "sha256")
    with open(path, "rb") as f:
        while b := f.read(1 << 20):
            if halt.is_set():
                raise Stopped
            h.update(b)
    return "sha512:" + base64.b64encode(h.digest()).decode() if like.startswith("sha512:") else h.hexdigest()


def download(p, part, tell):
    for again in range(7):
        have = os.path.getsize(part) if os.path.exists(part) else 0
        if have > p["size"]:
            os.remove(part)
            have = 0
        if have == p["size"]:
            return
        try:
            q = urllib.request.Request(p["url"], headers=dict({"User-Agent": "setup/1"}, **({"Range": "bytes=%d-" % have} if have else {})))
            with urllib.request.urlopen(q, timeout=60) as r, open(part, "ab" if r.status == 206 else "wb") as f:
                have = have if r.status == 206 else 0
                while b := r.read(1 << 18):
                    if halt.is_set():
                        raise Stopped
                    f.write(b)
                    have += len(b)
                    if have > p["size"]:
                        raise RuntimeError("%s is larger than it should be, so it was not used." % name(p))
                    tell(have)
        except OSError as e:
            if again == 6:
                raise RuntimeError("The download broke off (%s). Install takes it up again from there." % e)
            if halt.wait(3 * (again + 1)):
                raise Stopped


def unpack(p, packed):
    to = os.path.realpath(place(p))
    os.makedirs(to, exist_ok=True)
    if p["kind"] in ("zip", "wheel"):
        with zipfile.ZipFile(packed) as z:
            for x in z.namelist():
                if not os.path.realpath(os.path.join(to, x)).startswith(to + os.sep) and x.strip("./\\"):
                    raise RuntimeError("A packed file points outside its folder, so it was not used.")
            z.extractall(to)
    elif p["kind"] == "7z":
        r = subprocess.run([os.path.join(os.environ["SystemRoot"], "System32", "tar.exe"), "-xf", packed, "-C", to], stdin=subprocess.DEVNULL, capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW, timeout=1800)
        if r.returncode:
            raise RuntimeError("%s could not be unpacked." % name(p))
    else:
        raise RuntimeError("Unknown kind: " + p["kind"])


def get(p, tell=lambda have: None):
    single = p["kind"] == "file"
    to = place(p) if single else os.path.join(extras.PROGRAMS, ".installed", name(p))
    os.makedirs(os.path.dirname(to), exist_ok=True)
    download(p, to + ".part", tell)
    now["text"] = "Checking " + name(p)
    if checksum(to + ".part", p["sha"]) != p["sha"]:
        os.remove(to + ".part")
        raise RuntimeError("%s does not match its checksum, so it was not used. Please try again later." % name(p))
    os.replace(to + ".part", to)
    if not single:
        now["text"] = "Unpacking " + name(p)
        unpack(p, to)
        os.remove(to)
    os.makedirs(os.path.dirname(marks(p)[-1]), exist_ok=True)
    with open(marks(p)[-1], "w", encoding="utf-8") as f:
        f.write(p["sha"])


def install(x):
    """In a thread of its own; `now` says how far it is."""
    try:
        parts = [p for p in x["files"] if not have(p)]
        total, done, began = sum(p["size"] for p in parts), 0, time.time()
        if not all(p["url"].startswith("https://") for p in parts):
            raise RuntimeError("An address is not safe.")
        if any(p["kind"] == "wheel" and "-cp" in name(p) and "-cp%d%d-" % sys.version_info[:2] not in name(p) for p in parts):
            raise RuntimeError("It needs another version of Python than the one this program runs with.")
        need = sum(p["size"] * (1 if p["kind"] == "file" else 4) for p in parts) + (2 << 30)
        if shutil.disk_usage(guard.APP).free < need:
            raise RuntimeError("Not enough room on the drive: %d GB must be free." % (need // 10**9 + 1))
        for p in parts:
            get(p, lambda have: now.update(text="%d of %d MB, %d %%" % ((done + have) // 10**6, max(1, total // 10**6), (done + have) * 100 // max(1, total))))
            done += p["size"]
        extras.on_path()
    except Stopped:
        pass
    except (RuntimeError, OSError, zipfile.BadZipFile, subprocess.TimeoutExpired) as e:
        now["error"] = [x["key"], str(e)]
    finally:
        now.update(key=None, text="")


def act(what):
    """{"do": "add" | "stop", "key"}; returns an error for the page, or None. Also from the phone: only what is on the fixed list can come."""
    if what["do"] == "stop":
        halt.set()
        return None
    x = next((x for x in catalogue() if x["key"] == what["key"]), None)
    if what["do"] != "add" or not x or there(x):
        return "Nothing to install."
    with one:
        if now["key"]:
            return "One at a time: another one is being installed."
        halt.clear()
        now.update(key=x["key"], text="Starting", error=None)
    threading.Thread(target=install, args=(x,), daemon=True).start()


def check():
    import http.server
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        web = os.path.join(d, "web")
        os.mkdir(web)
        guard.APP, extras.PROGRAMS, extras.PACKAGES = d, os.path.join(d, "programs"), os.path.join(d, "programs", "packages")
        for n, inside in (("a.zip", "tool/a.exe"), ("bad.zip", "../../out.txt"), ("b-1-py3-none-any.whl", "nightwatch_try.py")):
            with zipfile.ZipFile(os.path.join(web, n), "w") as z:
                z.writestr(inside, "x = 7")
        with open(os.path.join(web, "big.bin"), "wb") as f:
            f.write(bytes(range(256)) * 4000)
        asked = []

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                with open(os.path.join(web, self.path[1:]), "rb") as f:
                    b = f.read()
                m = re.match(r"bytes=(\d+)-", self.headers.get("Range", ""))
                asked.append(int(m[1]) if m else 0)
                b = b[asked[-1]:]
                self.send_response(206 if m else 200)
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)

            def log_message(self, *a):
                pass
        s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=s.serve_forever, daemon=True).start()

        def part(n, kind, to):
            path = os.path.join(web, n)
            return {"url": "http://127.0.0.1:%d/%s" % (s.server_port, n), "size": os.path.getsize(path), "sha": checksum(path, ""), "to": to, "kind": kind}
        a, bad, b, big = part("a.zip", "zip", "programs\\a"), part("bad.zip", "zip", "programs\\bad"), part("b-1-py3-none-any.whl", "wheel", "x"), part("big.bin", "file", "programs\\m\\model.bin")
        os.makedirs(os.path.join(d, "programs", "m"))
        with open(os.path.join(d, "programs", "m", "model.bin.part"), "wb") as f:
            f.write((bytes(range(256)) * 4000)[:1000])
        for p in (a, b, big):
            assert not have(p)
            get(p)
            assert have(p), p
        assert os.path.exists(os.path.join(d, "programs", "a", "tool", "a.exe")) and asked[-1] == 1000 and not os.path.exists(os.path.join(d, "programs", ".installed", "a.zip"))
        extras.on_path()
        importlib.import_module("nightwatch_try")
        for p, words in ((bad, "outside"), (dict(a, sha="0" * 64), "checksum"), (dict(big, size=10, to="programs\\m\\other.bin"), "larger")):
            try:
                get(p)
                raise AssertionError(words)
            except RuntimeError as e:
                assert words in str(e), e
        assert not os.path.exists(os.path.join(d, "out.txt")) and not os.path.exists(os.path.join(d, "programs", "m", "other.bin"))
        halt.set()
        try:
            get(dict(big, to="programs\\m\\third.bin"))
            raise AssertionError("not stopped")
        except Stopped:
            halt.clear()
        global LIST
        LIST = os.path.join(d, "parts.json")
        with open(LIST, "w") as f:
            json.dump({"extras": [{"key": "a", "name": "A", "text": "t", "files": [a]}, {"key": "u", "name": "U", "text": "t", "files": [dict(a, url="http://127.0.0.1/u.zip")]}]}, f)
        assert [x["there"] for x in status()] == [True, False] and act({"do": "add", "key": "a"}) and act({"do": "add", "key": "http://evil"}) and act({"do": "add", "key": "u"}) is None
        end = time.time() + 10
        while now["key"] and time.time() < end:
            time.sleep(0.05)
        assert status()[1]["error"] == "An address is not safe.", status()
        s.shutdown()
        sys.path.remove(extras.PACKAGES)
    LIST = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "installer", "parts.json")
    real = catalogue()
    assert len(real) >= 7 and all(p["url"].startswith("https://") and p["kind"] in ("zip", "wheel", "7z", "file") and not os.path.isabs(p["to"]) for x in real for p in x["files"])
    assert {"en", "de", "ja"} <= {x["key"] for x in languages()} and all(x["name"] and x["english"] for x in languages())
    print("addons.py OK")


if __name__ == "__main__":
    check() if sys.argv[1:] == ["--check"] else sys.exit(__doc__)

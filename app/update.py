"""Updates an installed copy from its releases on GitHub: only the program's own files; settings, memory, jobs and models stay.
usage: update.py (look and install) | --check"""
import io
import json
import os
import shutil
import sys
import urllib.request
import zipfile

VERSION = "0.1.0"
REPO = "zekehasarake/the-nightwatch-beta"
APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FOLDERS, FILES = ("app", "agent"), ("README.md", "GUIDE.md", "LICENSES.md", "LICENSE.md", "Apache-2.0.txt")


def number(tag):
    return tuple(int(x) for x in tag.lstrip("v").split("-")[0].split("."))


def fetch(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Nightwatch"}), timeout=60) as r:
        return r.read(50_000_000)


def put(archive, app, data):
    """Copies the files of a release over the program, keeping the old ones in data\\old-app. An error, or None."""
    z = zipfile.ZipFile(io.BytesIO(archive))
    files = {n.split("/", 1)[1]: z.read(n) for n in z.namelist() if "/" in n and not n.endswith("/")}
    files = {n: b for n, b in files.items() if ".." not in n.split("/") and "\\" not in n and ":" not in n
             and (n in FILES or n.split("/")[0] in FOLDERS or n == "installer/parts.json")}
    if "app/page.py" not in files:
        return "That download is not The Nightwatch."
    parts = os.path.join(app, "installer", "parts.json")
    wanted = files.pop("installer/parts.json", None)
    if wanted and os.path.exists(parts):
        with open(parts, "rb") as f:
            if json.loads(f.read()) != json.loads(wanted):
                return "This version needs new parts: download its Setup file from the releases page and run it."
    for n, b in files.items():
        if n.endswith(".py"):
            compile(b, n, "exec")  # a broken download changes nothing
    old = os.path.join(data, "old-app")
    shutil.rmtree(old, ignore_errors=True)
    for n, b in files.items():
        to = os.path.join(app, *n.split("/"))
        if os.path.exists(to):
            with open(to, "rb") as f:
                if f.read().replace(b"\r\n", b"\n") == b.replace(b"\r\n", b"\n"):
                    continue
            os.makedirs(os.path.dirname(os.path.join(old, n)), exist_ok=True)
            shutil.copy2(to, os.path.join(old, n))
        os.makedirs(os.path.dirname(to), exist_ok=True)
        with open(to, "wb") as f:
            f.write(b)


def latest():
    releases = json.loads(fetch("https://api.github.com/repos/%s/releases" % REPO))
    return max((x["tag_name"] for x in releases if not x["draft"]), key=number)


def newer(app=APP):
    """The version there is to fetch, or None; quiet when offline."""
    try:
        if not os.path.exists(os.path.join(app, ".git")):
            tag = latest()
            if number(tag) > number(VERSION):
                return tag.lstrip("v").split("-")[0]
    except Exception:
        pass


def update(app=APP):
    """What happened, in words for the user."""
    if os.path.exists(os.path.join(app, ".git")):
        return "This copy follows git and updates itself when it starts."
    try:
        tag = latest()
        if number(tag) <= number(VERSION):
            return "You have the newest version (%s)." % VERSION
        wrong = put(fetch("https://github.com/%s/archive/refs/tags/%s.zip" % (REPO, tag)), app, os.path.join(app, "data"))
    except Exception as e:  # offline, GitHub's limit, a damaged download
        return "The update did not work: %s" % e
    return wrong or "Updated to %s. Restarting..." % tag.lstrip("v").split("-")[0]


def check():
    import tempfile

    def release(files):
        b = io.BytesIO()
        with zipfile.ZipFile(b, "w") as z:
            for n, t in files.items():
                z.writestr("x-1/" + n, t)
        return b.getvalue()

    with tempfile.TemporaryDirectory() as d:
        app, data = os.path.join(d, "p"), os.path.join(d, "p", "data")
        for n, t in (("app/page.py", "a = 1"), ("installer/parts.json", "{}"), ("data/settings.json", "mine")):
            os.makedirs(os.path.dirname(os.path.join(app, n)), exist_ok=True)
            with open(os.path.join(app, n), "w") as f:
                f.write(t)
        read = lambda n: open(os.path.join(app, n)).read()
        assert put(release({"app/page.py": "a = 2", "data/settings.json": "theirs", "app/../x.py": "1"}), app, data) is None
        assert read("app/page.py") == "a = 2" and read("data/settings.json") == "mine" and read("data/old-app/app/page.py") == "a = 1" and not os.path.exists(os.path.join(app, "x.py"))
        assert "Setup" in put(release({"app/page.py": "a = 3", "installer/parts.json": '{"new": 1}'}), app, data) and read("app/page.py") == "a = 2"
        assert put(release({"other": "1"}), app, data)
        try:
            put(release({"app/page.py": "a ="}), app, data)
        except SyntaxError:
            pass
        assert read("app/page.py") == "a = 2"
    assert number("v0.1.10-beta") > number("v0.1.9-beta")
    global latest
    was, latest = latest, lambda: "v99.0.0-beta"
    assert newer(d) == "99.0.0"
    latest = lambda: "v0.0.1"
    assert newer(d) is None
    latest = was
    print("update.py OK")


if __name__ == "__main__":
    check() if sys.argv[1:] == ["--check"] else print(update())

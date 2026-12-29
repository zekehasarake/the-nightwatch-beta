r"""The program's window: serves page.html on this computer and keeps the coordinator running. With "phone": true in
settings.json also to phones in the same network, at an address with a secret key (data\phone-url.txt).
usage: page.py [--window | --no-browser] | --check      (--window: its own window; a second start only opens the window)
shortcut: the phone page is plain http, so somebody listening in the same network can read it; https needs a certificate the phone trusts."""
import hashlib
import http.client
import ctypes
import base64
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import coordinator as c
import document
import access
import guard
import wording
import tryout
import run
import hands
import lan_name
import media
import memory
import addons
import extras
import speak
import picture
import power
import qr
import update as update_program
from run import CONDENSE_AT

PORT, PHONE_PORT = 8095, 8096
KEEP_DAYS = 3  # messages; pictures and files go sooner, see media.py
child = None


LOGS = {"looked": os.path.join(guard.DATA, "web.log"), "log": c.LOG, "refused": os.path.join(guard.DATA, "guard.log")}


def tail(path, size=200000, start=0):
    try:
        with open(path, "rb") as f:
            whole = os.path.getsize(path)
            f.seek(max(0, whole - size, start if start <= whole else 0))
            return f.read().decode("utf-8", "replace").splitlines()
    except OSError:
        return []


class Events:
    """Follows a file of Pi's events and keeps its last entries in plain words; each call reads only what is new."""

    def __init__(self, path):
        self.path, self.head, self.at, self.lock, self.began = path, b"", 0, threading.Lock(), 0
        self.id = time.time_ns() // 1000000  # so ids also grow when the program starts again
        self.entries, self.replies, self.calls, self.steps, self.memory, self.asked, self.talk = [], {}, {}, 0, None, False, False

    def read(self):
        with self.lock:
            try:
                f = open(self.path, "rb")
            except OSError:
                return self
            with f:
                head = f.read(3000)
                if not head.startswith(self.head) or os.path.getsize(self.path) < self.at:  # a new run
                    self.at, self.calls, self.steps, self.memory, self.asked, self.talk = 0, {}, 0, None, False, False
                self.head = head
                f.seek(self.at)
                for line in f:
                    if not line.endswith(b"\n"):
                        break
                    self.at += len(line)
                    if line.startswith(b'{"type":"message_end"'):
                        try:
                            self.take(json.loads(line)["message"])
                        except (ValueError, KeyError, TypeError, AttributeError):
                            pass  # cut off when the run was ended
            del self.entries[:-300]
            return self

    def add(self, kind, text, when, **more):
        self.id += 1
        self.entries.append(dict({"id": self.id, "kind": kind, "text": text.strip()[:6000], "when": when}, **more))
        return self.entries[-1]

    def take(self, m):
        when, content = m.get("timestamp"), m.get("content", "")
        content = [{"type": "text", "text": content}] if isinstance(content, str) else content
        text = "\n".join(x.get("text", "") for x in content if x.get("type") == "text").strip()
        if m["role"] == "user":
            self.began = when if not self.steps and not self.memory else self.began
            self.asked = text.startswith("The user wrote: ")
            self.talk = self.talk or text.startswith("The user of this program is talking")  # all he says in a talk is for the user, also after another message of theirs
            self.add("you", text, when)
        elif m["role"] == "toolResult":
            call = self.calls.pop(m.get("toolCallId"), {})
            call["done"], call["failed"] = True, bool(m.get("isError"))
            self.add("prints", text or "(nothing)", when, failed=bool(m.get("isError")))
        elif m["role"] == "assistant":
            self.memory = m.get("usage", {}).get("totalTokens") or self.memory
            for x in content:
                if x["type"] == "thinking":
                    thought = re.sub(r"^Let me think about what is known[^\n]*\n?", "", x["thinking"])  # put there by the chat template
                    if thought.strip():
                        self.add("thinks", thought, when)
                elif x["type"] == "text" and x["text"].strip():
                    said = re.sub(r"^\s*Reply:\s*", "", x["text"])
                    self.add("says", said, when)
                    if self.asked or self.talk or re.search(r"(?m)^\W*For you:|Question for you:", said):
                        self.replies[when], self.asked = said.strip()[:6000], False
                elif x["type"] == "toolCall":
                    a = x.get("arguments", {})
                    self.steps += 1
                    self.calls[x["id"]] = self.add("runs", x["name"] + ": " + str(a.get("command") or a.get("path") or a.get("pattern") or ""), when, done=False, failed=False)


events, old_replies, commits_seen = Events(c.EVENTS), None, (0, "", [])


def messages():
    """The user's messages of the last KEEP_DAYS days and what was answered, oldest first."""
    global old_replies
    if old_replies is None:
        old_replies = {}
        for name in sorted(os.listdir(c.RUNS) if os.path.isdir(c.RUNS) else [])[-20:]:
            if name.endswith(".jsonl"):
                old_replies.update(Events(os.path.join(c.RUNS, name)).read().replies)
    for when in [x for x in old_replies if x >= events.began]:  # of the run in hand only what counts now
        del old_replies[when]
    old_replies.update(events.replies)
    media.sweep()
    since = max((time.time() - KEEP_DAYS * 86400) * 1000, c.wiped().get("chat", 0))
    out = [{"text": text, "when": when, "reply": True} for when, text in list(old_replies.items())]
    out += [{"text": words, "when": when, "reply": True, "picture": name, "saved": saved} for when, name, words, saved in picture.made(since)]
    for line in tail(c.LOG)[-50:]:  # why there is none
        if line[13:].startswith("Answer: No picture: "):
            out.append({"text": line[21:], "when": int(clock(line) * 1000) + 59000, "reply": True})
    for name in os.listdir(c.INBOX) if os.path.isdir(c.INBOX) else []:
        stem, end = os.path.splitext(name)
        if stem.isdigit() and end in (".txt", ".done"):
            try:
                with open(os.path.join(c.INBOX, name), encoding="utf-8", errors="replace") as f:
                    text = f.read().strip()
            except OSError:
                continue  # just taken
            text, _, files = text.partition("\nFiles from the user, as text")
            text, _, pics = text.partition("Pictures from the user")
            out.append({"text": (text.strip() + (" [%d picture(s)]" % len(re.findall(r"\d-\d\.jpg", pics)) if pics else "") + "".join(" [%s]" % x for x in re.findall(r"\(([^()]*)\)", files))).strip(), "when": int(stem) // 1000000, "read": end == ".done"})
    gone = hidden("chat")
    return sorted((x for x in out if x["when"] not in gone and (x["when"] > since or x.get("read") is False)), key=lambda x: x["when"])[-60:]


def git(s, *args):
    return subprocess.run(["git", "-c", "core.quotepath=off", *args], cwd=s["project"], capture_output=True, encoding="utf-8", errors="replace", creationflags=c.QUIET, timeout=20).stdout


def commits(s):
    """The last commits, [short hash, subject]; asked for again after 10 seconds."""
    global commits_seen
    if commits_seen[1] != s["project"] or time.time() - commits_seen[0] > 10:
        only = ["--grep=" + s["commits"]] if isinstance(s.get("commits"), str) else []
        commits_seen = (time.time(), s["project"], [x.split(" ", 1) for x in git(s, "log", "--no-merges", "-12", "--format=%h %s", *only).splitlines()])
    return commits_seen[2]


def clock(line):  # when the coordinator logged it
    return time.mktime(time.strptime(time.strftime("%Y-") + line[:11], "%Y-%m-%d %H:%M"))


def speed():
    """Tokens a second he wrote in the model's last answer, from its server's log; None before the first."""
    found = (re.search(r"\| +eval time =.*?([\d.]+) tokens per second", x) for x in reversed(tail(os.path.join(guard.DATA, "server.log"))[-300:]))
    return next((round(float(m[1])) for m in found if m), None)


def data():
    try:
        s = guard.settings()
    except (OSError, ValueError, KeyError):
        s = {"project": "", "folders": []}
    events.read()
    log, jobs, running = tail(c.LOG)[-200:], c.jobs(), bool(child and child.poll() is None)
    begun = max([i for i, x in enumerate(log) if x[13:] == "Coordinator started"], default=0)
    last = next((x for x in reversed(log[begun:]) if x[13:].startswith("Job: ")), None)
    now = last[18:] if running and last and last[18:] in jobs else None
    minutes = None
    if now:
        minutes = max(0, int(time.time() - clock(last)) // 60)
    talk, entries = messages(), shown()
    asked = next((x for x in reversed(talk) if not x.get("reply") or "Question for you:" in x["text"]), {})
    return {"project": s["project"], "desk": guard.desk(s), "web": s.get("web") is True, "connector": s.get("connector") is True, "startup": os.path.exists(STARTUP), "notices": notices(), "newer": newest, "connect": os.path.join(HERE, "connect.py"), "screen": {"on": s.get("screen") is True, "busy": os.path.exists(hands.WISH)}, "play": True, "hears": bool(ears()), "speaks": speak.ready(), "language": s.get("language") or "", "languages": [[x["key"], x["name"]] for x in addons.languages()], "talk": "project" if s.get("talk") == "project" else "casual", "looked": lines("looked")[-20:], "running": running, "paused": os.path.exists(c.PAUSED), "held": running and bool(log) and log[-1][13:].startswith("The job waits"), "jobs": [x for x in jobs if x.strip()], "now": now,
            "idle": not running or not log or log[-1][13:].startswith(("Paused", "Nothing on the list", "The job waits")), "loading": bool(log) and log[-1][13:].startswith("Loading") and not (events.entries and (events.entries[-1]["when"] or 0) / 1000 >= clock(log[-1])),
            "stopped": next((x[22:] for x in reversed(log) if x[13:].startswith("Stopped: ")), ""), "log": lines("log")[-30:], "steps": [x for x in entries if x["kind"] == "runs"][-6:], "words": next((x for x in reversed(entries) if x["kind"] in ("says", "thinks")), None),
            "count": events.steps, "speed": speed(), "minutes": minutes, "memory": events.memory and min(100, events.memory * 100 // CONDENSE_AT), "messages": talk, "question": asked["text"].split("Question for you:")[-1].strip() if asked.get("reply") else None,
            "remembers": memory.items(), "addons": addons.status(), "off_at": power.planned() and int(power.planned() * 1000), "made": [{k: v for k, v in x.items() if k != "path"} for x in desk_files(s)] if s["project"] else [], "wishes": [dict(x, locked=guard.protected(x["path"], s["project"])) for x in access.wishes()] if s["project"] else [], "plans": plans(), "commits": commits(s) if s["project"] else [], "folders": [[x["path"], x.get("write") is True, guard.protected(x["path"], s["project"])] for x in s["folders"]],
            "page": os.path.getmtime(os.path.join(HERE, "page.html")), "refused": [x for x in lines("refused") if " REFUSED " in x][-10:]}


HIDDEN = os.path.join(guard.DATA, "hidden.json")


def hidden(name):
    """Single messages (their time) and log lines the user took out of a list."""
    try:
        with open(HIDDEN, encoding="utf-8") as f:
            return json.load(f).get(name, [])
    except (OSError, ValueError):
        return []


def hide(what):
    """{"list": name, "item": a message's time or a log's line}. Like clear: it leaves the page, the files stay."""
    name, item = what["list"], what["item"]
    if name not in ("chat", *LOGS) or not isinstance(item, int if name == "chat" else str):
        return "Nothing to do."
    if name == "chat":
        for x in os.listdir(c.INBOX) if os.path.isdir(c.INBOX) else []:
            if x.endswith(".txt") and x[:-4].isdigit() and int(x[:-4]) // 1000000 == item:  # not read yet: taken back
                os.remove(os.path.join(c.INBOX, x))
    every = {x: hidden(x) for x in ("chat", *LOGS)}
    every[name] = (every[name] + [item])[-500:]
    with open(HIDDEN + ".new", "w", encoding="utf-8") as f:
        json.dump(every, f)
    os.replace(HIDDEN + ".new", HIDDEN)


def lines(name):
    gone = hidden(name)
    return [x for x in tail(LOGS[name], start=c.wiped().get(name, 0)) if x not in gone]


def clear(what):
    """{"list": name, "count": jobs the page showed}. Cleared jobs are kept in cleared-jobs.txt; everything else is only hidden from here on."""
    name, gone = what["list"], c.wiped()
    if name in ("jobs", "done"):
        now, lines = data()["now"], c.jobs()
        out = [x for x in lines if x.strip() and (x.lstrip()[0] == "[" if name == "done" else x.lstrip()[0] not in "#[" and x != now)]
        if what.get("count") != len(out):
            return "The list changed meanwhile, nothing was cleared. Look again."
        with open(os.path.join(guard.DATA, "cleared-jobs.txt"), "a", encoding="utf-8") as f:
            f.write("".join(time.strftime("%Y-%m-%d %H:%M  ") + x + "\n" for x in out))
        c.save_jobs([x for x in lines if x not in out])
        return
    if name == "memory":
        now = memory.items()
        if what.get("count") != len(now):
            return "The list changed meanwhile, nothing was cleared. Look again."
        with open(os.path.join(guard.DATA, "cleared-jobs.txt"), "a", encoding="utf-8") as f:
            f.write("".join(time.strftime("%Y-%m-%d %H:%M  memory: ") + x + "\n" for x in now))
        return memory.save([])
    if name in LOGS:
        gone[name] = os.path.getsize(LOGS[name]) if os.path.exists(LOGS[name]) else 0
    elif name in ("chat", "live"):
        gone[name] = time.time_ns() // 1000000
    else:
        return "Nothing to do."
    with open(os.path.join(guard.DATA, "wiped.json"), "w", encoding="utf-8") as f:
        json.dump(gone, f)


def shown():
    """The run's entries since the live log was cleared."""
    since = c.wiped().get("live", 0)
    return [x for x in events.entries if (x["when"] or 0) > since]


def folder(what, here):
    """{"path": ..., "do": "add" | "remove" | "write" | "read" | "allow" | "refuse", "write": with allow}. What gives the agent more is done at the computer only: the phone page is plain http."""
    s, path, do = guard.settings(False), what["path"].strip().strip('"'), what["do"]
    given = s["folders"]
    if do in ("add", "write", "allow") and not here:
        return "Do this at the computer itself. A phone may only take a folder away."
    if do in ("allow", "refuse"):
        write = what.get("write") is True
        wish = next((x for x in access.wishes() if x["path"] == path), None)
        if not wish or write and (not wish["write"] or guard.protected(path, s["project"])):
            return "He no longer asks for that."
        access.take(path)
        if do == "allow":
            old = next((x for x in given if guard.real(x["path"]) == guard.real(path)), None)
            change_settings(folders=[x for x in given if x is not old] + [{"path": path, "write": write or bool(old and old.get("write") is True)}])
        job, lines = wish["job"], c.jobs()
        if job and "[%s] %s" % (c.WAITS, job) in lines:
            i = lines.index("[%s] %s" % (c.WAITS, job))
            lines[i] = job if do == "allow" else "[folder refused] " + job
            c.save_jobs(lines)
        elif not job:  # he asked during a talk: he hears the answer and goes on
            os.makedirs(c.INBOX, exist_ok=True)
            with open(os.path.join(c.INBOX, "%d.txt" % time.time_ns()), "w", encoding="utf-8") as f:
                f.write("You may use %s now, for %s. Go on with what I asked." % (path, "reading and writing" if write else "reading only") if do == "allow" else "No, not the folder %s. Do it without, or tell me what is not possible." % path)
        if not os.path.exists(c.PAUSED):
            start()
        return
    if do == "add":
        if not os.path.isabs(path) or not os.path.isdir(path) or guard.secret(guard.real(path)) or any(guard.real(x["path"]) == guard.real(path) for x in given):
            return "Not added: it must be the full path of a folder that exists and is not on the list yet."
        given.append({"path": os.path.normpath(path), "write": False})
    else:
        if path not in [x["path"] for x in given] or do not in ("remove", "write", "read"):
            return "That folder is not on the list any more."
        if do == "write" and guard.protected(path, s["project"]):
            return "This folder is protected and stays read-only."
        given = [dict(x, write=do == "write") if x["path"] == path else x for x in given if do != "remove" or x["path"] != path]
    change_settings(folders=given)


def start():
    global child
    if data()["project"] and not (child and child.poll() is None):
        child = subprocess.Popen([sys.executable, os.path.join(HERE, "coordinator.py")], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=c.QUIET)


def save_pictures(pics):
    """JPEG data URLs from the page (it makes them small) -> their names."""
    os.makedirs(c.PICTURES, exist_ok=True)
    raws = []
    for pic in pics[:8]:
        head, _, body = pic.partition(",")
        raw = base64.b64decode(body, validate=True)
        if head != "data:image/jpeg;base64" or not raw.startswith(b"\xff\xd8") or len(raw) > 3000000:
            raise ValueError("not a picture")
        raws.append(raw)
    names = ["%d-%d.jpg" % (time.time_ns(), i) for i in range(len(raws))]
    for name, raw in zip(names, raws):
        with open(os.path.join(c.PICTURES, name), "wb") as f:
            f.write(raw)
    return names


PICTURES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif", ".webp": "image/webp"}


def desk_files(s):
    """What lies in his folder for chores, newest first. The page names a file only by its id, so it can reach no other."""
    out, top = [], guard.desk(s)
    for folder, inner, names in os.walk(top):
        inner[:] = [x for x in inner if not x.startswith(".")]
        for name in names:
            path = os.path.join(folder, name)
            if name.startswith(".") or not guard.under(guard.real(path), top):
                continue
            try:
                stat, rel = os.stat(path), os.path.relpath(path, top)
            except (OSError, ValueError):
                continue  # just gone, or a name Windows keeps for itself: "2>nul" in Git Bash leaves a file "nul"
            out.append({"id": hashlib.sha256(rel.encode()).hexdigest()[:16], "name": rel, "size": stat.st_size, "when": int(stat.st_mtime * 1000), "path": path})
        if len(out) > 2000:  # shortcut: a folder with more shows only a part; enough for chores
            break
    return sorted(out, key=lambda x: -x["when"])[:100]


def desk_file(ident):
    return next((x for x in desk_files(guard.settings(False)) if x["id"] == ident), None)


def show_file(ident):
    """(kind, bytes) to look at: a picture as it is, everything else as its text."""
    x = desk_file(ident)
    if not x:
        return None
    kind = PICTURES.get(os.path.splitext(x["name"])[1].lower())
    if x["size"] > 30000000:
        return "text/plain; charset=utf-8", b"This file is too large to show here. It lies in " + x["path"].encode()
    with open(x["path"], "rb") as f:
        raw = f.read()
    if kind:
        return kind, raw
    try:
        return "text/plain; charset=utf-8", document.text(x["name"], raw)[:300000].encode("utf-8", "replace")
    except ValueError:
        return "text/plain; charset=utf-8", b"This kind of file cannot be shown here. It lies in " + x["path"].encode()


def recycle(path):
    """Into the recycle bin of Windows, so it can be brought back. Whether it is gone from its place."""
    class Op(ctypes.Structure):
        _fields_ = [("window", ctypes.c_void_p), ("what", ctypes.c_uint), ("source", ctypes.c_wchar_p), ("to", ctypes.c_wchar_p), ("flags", ctypes.c_ushort), ("cut", ctypes.c_int), ("names", ctypes.c_void_p), ("title", ctypes.c_wchar_p)]
    op = Op(what=3, source=path + "\0", flags=0x40 | 0x10 | 0x4 | 0x400)  # delete; with undo, no questions, silent, no error window
    ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
    return not os.path.exists(path)


def save_files(files):
    """Documents from the page, kept as their text only -> the line that tells the agent about them."""
    folder = os.path.join(guard.DATA, "files")
    os.makedirs(folder, exist_ok=True)
    texts = []
    for x in files[:8]:
        name = re.sub(r"[^\w .-]", "_", os.path.basename(x["name"]))[-80:]
        try:
            texts.append((name, document.text(name, base64.b64decode(x["data"], validate=True))))
        except ValueError as e:
            raise RuntimeError("%s: %s." % (name, e))
    out = []
    for i, (name, text) in enumerate(texts):
        path = os.path.join(folder, "%d-%d.txt" % (time.time_ns(), i))
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        out.append("%s (%s)" % (path.replace("\\", "/"), name))
    return "\nFiles from the user, as text, look at them with your read tool: " + ", ".join(out) if out else ""


def plans():
    try:
        with open(os.path.join(guard.DATA, "schedule.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return []


def schedule(what):
    """{"do": "add", "time", "days", "text"} or {"do": "remove", "number", "text"}"""
    now = plans()
    if what["do"] == "add":
        text = " ".join(what["text"].split())[:1000]
        if not text or not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", what["time"]) or what["days"] not in ("every day", "weekdays", "weekends"):
            return "It needs a time and what he should do."
        gone = what["time"] <= time.strftime("%H:%M")
        now.append({"time": what["time"], "days": what["days"], "text": text, "from": time.strftime("%Y-%m-%d", time.localtime(time.time() + 86400 * gone))})
    elif 0 <= what["number"] < len(now) and now[what["number"]]["text"] == what["text"]:
        del now[what["number"]]
    else:
        return "The list changed meanwhile. Look again."
    path = os.path.join(guard.DATA, "schedule.json")
    with open(path + ".new", "w", encoding="utf-8") as f:
        json.dump(sorted(now, key=lambda x: x["time"]), f, indent=1)
    os.replace(path + ".new", path)


def remember(what):
    """{"do": "add", "text"} or {"do": "remove", "text"}"""
    if what["do"] == "add":
        return memory.add(what["text"])
    if what["do"] == "edit":
        return memory.change(what["text"], what["new"])
    now = memory.items()
    return memory.forget(now.index(what["text"]) + 1) if what["text"] in now else "That line is gone already."


def window_app():
    """The program of its own window, built anew from the folder "window" when something in there is newer; None where that is not possible."""
    source, to = os.path.join(HERE, "window"), os.path.join(guard.DATA, "window-app")
    exe, new, icon = os.path.join(to, "helper.exe"), os.path.join(to, "new.exe"), os.path.join(HERE, "icon.ico")
    try:
        parts = [os.path.join(source, x) for x in os.listdir(source)] + [icon]
        if not os.path.exists(exe) or os.path.getmtime(exe) < max(map(os.path.getmtime, parts)):
            os.makedirs(to, exist_ok=True)
            for x in parts:
                if x.endswith((".dll", ".ico")):
                    shutil.copyfile(x, os.path.join(to, os.path.basename(x)))
            subprocess.run([os.path.join(os.environ["WINDIR"], r"Microsoft.NET\Framework64\v4.0.30319\csc.exe"), "/nologo", "/target:winexe", "/platform:x64", "/optimize", "/out:" + new, "/win32icon:" + icon,
                            "/r:System.dll", "/r:System.Drawing.dll", "/r:System.Windows.Forms.dll", "/r:Microsoft.Web.WebView2.Core.dll", "/r:Microsoft.Web.WebView2.WinForms.dll", os.path.join(source, "shell.cs")],
                           cwd=to, check=True, capture_output=True, creationflags=c.QUIET, timeout=60)
            os.replace(new, exe)
        with open(os.path.join(to, "start.txt"), "w", encoding="utf-8") as f:  # for a start from the taskbar
            f.write("%s\n%s\n" % (sys.executable, os.path.abspath(__file__)))
    except (OSError, KeyError, subprocess.SubprocessError) as e:  # also when the window is open and cannot be replaced: the next start does it
        with open(os.path.join(guard.DATA, "window.log"), "w", encoding="utf-8") as f:
            f.write("%s\n%s" % (e, (getattr(e, "stdout", b"") or b"").decode("utf-8", "replace")))
    return exe if os.path.exists(exe) else None


def show(window):
    """Its own window; else Edge without tabs, with a profile of its own; else the browser."""
    exe = window and window_app()
    if exe:
        return subprocess.Popen([exe, "http://127.0.0.1:%d/" % PORT, os.path.join(guard.DATA, "window-app", "profile")]) and None
    edge = [p for p in (os.path.join(os.environ.get(x, ""), r"Microsoft\Edge\Application\msedge.exe") for x in ("ProgramFiles(x86)", "ProgramFiles")) if os.path.isfile(p)]
    if window and edge:
        subprocess.Popen([edge[0], "--app=http://127.0.0.1:%d/" % PORT, "--user-data-dir=" + os.path.join(guard.DATA, "window"), "--window-size=520,900", "--no-first-run"])
    else:
        webbrowser.open("http://127.0.0.1:%d/" % PORT)


def end():
    if child and child.poll() is None:  # with the agent and the model it started; the job in hand keeps its place
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(child.pid)], capture_output=True, creationflags=c.QUIET)
        child.wait()


def update(folder=guard.APP):
    """Takes in the newest version when the program's folder follows a git server; true when something came. Without one, or offline, all stays as it is."""
    do = lambda *args: subprocess.run(["git", "-C", folder, *args], capture_output=True, text=True, stdin=subprocess.DEVNULL, env=dict(os.environ, GIT_TERMINAL_PROMPT="0"), creationflags=c.QUIET, timeout=40)
    try:
        was = do("rev-parse", "HEAD").stdout
        return not do("rev-parse", "@{u}").returncode and not do("pull", "--ff-only", "-q").returncode and do("rev-parse", "HEAD").stdout != was
    except (OSError, subprocess.TimeoutExpired):
        return False


def watch_power():
    while True:
        time.sleep(5)
        try:
            if power.due(lambda: c.Agent(guard.settings(False)).needed()):
                c.say("The PC is switched off now, as the user asked")
                end()
                power.switch_off()
        except Exception as e:  # e.g. the settings are just being written; the next round tries again
            print("power:", e)


def quit_all(again=False):
    end()
    if again:  # "--again" waits for this one to let go of the port
        subprocess.Popen([sys.executable, "-B", os.path.abspath(__file__), "--again", *sys.argv[1:]])
    os._exit(0)


newest = None  # a newer version, looked up once at the start


def look_for_update():
    global newest
    if setting("update_check") is not False:
        newest = update_program.newer()


def setting(name):
    """One setting, also before a project is chosen."""
    try:
        with open(os.path.join(guard.DATA, "settings.json"), encoding="utf-8-sig") as f:
            return json.load(f).get(name)
    except (OSError, ValueError):
        return None


STARTUP = os.path.join(os.environ["APPDATA"], r"Microsoft\Windows\Start Menu\Programs\Startup\The Nightwatch.lnk")  # the same one setup makes and the uninstaller takes away


def startup(on):
    """Start with Windows, on or off: a shortcut in the user's Startup folder, nothing in the registry."""
    if not on:
        if os.path.exists(STARTUP):
            os.remove(STARTUP)
        return
    env = dict(os.environ, NW_LINK=STARTUP, NW_PY=os.path.join(os.path.dirname(sys.executable), "pythonw.exe"), NW_APP=os.path.dirname(HERE))  # paths as variables, never as script text
    subprocess.run(["powershell", "-NoProfile", "-Command", "$l=(New-Object -ComObject WScript.Shell).CreateShortcut($env:NW_LINK); $l.TargetPath=$env:NW_PY; $l.WorkingDirectory=$env:NW_APP; "
                    "$l.Arguments='-B \"'+$env:NW_APP+'\\app\\page.py\" --no-browser'; $l.IconLocation=$env:NW_APP+'\\app\\icon.ico,0'; $l.Save()"], env=env, check=True, capture_output=True, creationflags=c.QUIET, timeout=60)


def notices():
    try:
        with open(c.NOTICES, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return []


def change_settings(**new):
    path, s = os.path.join(guard.DATA, "settings.json"), {}
    if os.path.exists(path):
        with open(path, encoding="utf-8-sig") as f:
            s = json.load(f)
    with open(path + ".new", "w", encoding="utf-8") as f:
        json.dump(dict(s, **new), f, indent=1)
    os.replace(path + ".new", path)


def play(ident):
    """Opens a page or game he made in the browser. It lies at an address of its own (another port), shows only that folder, and cannot act as this page."""
    global games
    x = desk_file(ident)
    if not x or not x["name"].lower().endswith((".html", ".htm")):
        return "That is gone."
    top = os.path.dirname(x["path"])
    if games and guard.real(games.top) != guard.real(top):
        games.shutdown()
        games.server_close()
        games = None
    games = games or tryout.serve(top)
    os.startfile("http://%s/%s" % (games.own, urllib.parse.quote(os.path.basename(x["path"]))))


games = None


def ears():
    """whisper.cpp from the add-on Transcripts, or None."""
    folder = extras.found().get("whisper-cli")
    return os.path.join(folder, "whisper-cli.exe") if folder and os.path.exists(extras.WHISPER) else None


def hear(raw, tongue=""):
    """tongue: the language of the browser; finding it out by ear takes three times as long. The words in a short recording from the page's microphone. The recording is deleted at once."""
    if not ears() or not raw.startswith(b"RIFF") or len(raw) > 11000000:  # five minutes
        raise ValueError("no recording")
    with tempfile.TemporaryDirectory() as d:
        path, seconds = os.path.join(d, "a.wav"), len(raw) / 32000
        tongue = setting("language") or tongue[:2].lower()
        if tongue not in [x["key"] for x in addons.languages()] + ["en"]:
            tongue = "auto"
        with open(path, "wb") as f:
            f.write(raw)
        r = subprocess.run([ears(), "-m", extras.WHISPER, "-f", path, "-l", tongue, "-nt", "-np", "-t", str(max(2, min(6, (os.cpu_count() or 4) // 2)))] + (["-ac", str(max(384, int(seconds * 50) + 64))] if seconds < 26 else []), capture_output=True, encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL, creationflags=c.QUIET, timeout=600)
    if r.returncode:
        raise ValueError("the speech program failed")
    return " ".join(re.sub(r"\[[A-Z_ ]+\]|\([a-z ]+\)", " ", r.stdout).split())


def tell(text):
    r = subprocess.run([sys.executable, "-B", os.path.join(HERE, "speak.py"), "--page"], input=text.encode(), capture_output=True, creationflags=c.QUIET, timeout=300)
    if not r.stdout.startswith(b"RIFF"):
        raise ValueError("no sound")
    return r.stdout


def act(what, text, here=True):
    """Does what a button asks; returns an error for the page, or None. here: from this computer, not from a phone."""
    urgent = what == "urgent"
    what = "message" if urgent else what
    if what == "message":
        try:
            body = json.loads(text)
            files = save_files(body.get("files", []))
            text, names = body["text"].strip()[:8000], save_pictures(body.get("pics", []))
        except RuntimeError as e:  # a file he cannot read
            return str(e)
        except (ValueError, KeyError, TypeError, AttributeError):
            return "The message could not be read."
        text += ("\n" + c.picture_note(names) if names else "") + files
    if what == "project" and not here:
        return "Choose the project at the computer itself."
    text = " ".join(text.split()) if what not in ("message", "folder", "clear", "hide", "plan", "memory", "addon") else text.strip()
    if what == "project":
        if not os.path.isabs(text) or not os.path.isdir(os.path.join(text, ".git")):
            return "That is not a folder with a git project."
        if child and child.poll() is None:
            return "Quit first, then choose another project."
        change_settings(project=text)
        start()
    elif what == "web" and text in ("on", "off"):  # web.py reads it at each look-up, so off counts at once
        change_settings(web=text == "on")
    elif what in ("screen", "hands", "halt", "play", "connector", "startup") and not here:
        return "Only at the computer."
    elif what == "screen" and text in ("on", "off"):  # off also ends what is running
        if text == "off" and os.path.exists(hands.WISH):
            open(c.STOP, "w").close()
        change_settings(screen=text == "on")
    elif what == "connector" and text in ("on", "off"):
        change_settings(connector=text == "on")
    elif what == "startup" and text in ("on", "off"):
        try:
            startup(text == "on")
        except (OSError, subprocess.SubprocessError):
            return "Windows did not allow that."
    elif what == "play":
        return play(text)
    elif what == "halt":
        if os.path.exists(hands.WISH):
            open(c.STOP, "w").close()
    elif what == "hands":
        if setting("screen") is not True:
            return "Switch screen control on first."
        try:
            error = hands.wish(json.loads(text))
        except (ValueError, KeyError, TypeError):
            return "That did not work."
        if error:
            return error
        start()
    elif what == "language" and text in [""] + [x["key"] for x in addons.languages()]:  # read at the next message or job
        change_settings(language=text)
    elif what == "talk" and text in ("casual", "project"):  # read at the next message
        change_settings(talk=text)
    elif what in ("job", "big") and text:  # big: he splits it into steps, before the other jobs, so the steps are soon on the list
        text = (c.NEW if what == "big" else "") + text.lstrip("#[ ")
        c.save_jobs(c.jobs() + [text])
        if what == "big":
            act("top", text)
        if not os.path.exists(c.PAUSED) and setting("project"):
            start()  # wakes him when he had stopped; while he runs it does nothing
    elif what == "remove":
        c.save_jobs([x for x in c.jobs() if " ".join(x.split()) != text])
    elif what in ("up", "down"):  # past the next open job: the done ones between are listed elsewhere
        lines = c.jobs()
        openly = [i for i, x in enumerate(lines) if x.strip() and x.lstrip()[0] not in "#["]
        i = next((n for n, i in enumerate(openly) if " ".join(lines[i].split()) == text), None)
        k = None if i is None else i + (1 if what == "down" else -1)
        if k is not None and 0 <= k < len(openly):
            a, b = openly[i], openly[k]
            lines[a], lines[b] = lines[b], lines[a]
            c.save_jobs(lines)
    elif what == "top":  # before all that wait, behind the one in hand
        lines, now = c.jobs(), data()["now"]
        i = next((i for i, x in enumerate(lines) if x.strip() and x.lstrip()[0] not in "#[" and x != now and " ".join(x.split()) == text), None)
        if i is not None:
            job = lines.pop(i)
            k = next((k for k, x in enumerate(lines) if x.strip() and x.lstrip()[0] not in "#[" and x != now), len(lines))
            c.save_jobs(lines[:k] + [job] + lines[k:])
    elif what == "trash":
        x = desk_file(text)
        return None if not x or recycle(x["path"]) else "It could not be deleted. Is it open in another program?"
    elif what == "seen":
        if os.path.exists(c.NOTICES):
            os.remove(c.NOTICES)
    elif what == "stay":  # the PC is not switched off after all
        power.cancel()
    elif what == "keep":
        return picture.keep(text)
    elif what in ("folder", "clear", "hide", "plan", "memory", "addon"):
        try:
            return folder(json.loads(text), here) if what == "folder" else {"clear": clear, "hide": hide, "plan": schedule, "memory": remember, "addon": addons.act}[what](json.loads(text))
        except (ValueError, KeyError, TypeError, AttributeError, OSError):
            return "That did not work."
    elif what == "message" and text:
        os.makedirs(c.INBOX, exist_ok=True)
        path = os.path.join(c.INBOX, "%d.txt" % time.time_ns())
        with open(path + ".new", "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(path + ".new", path)
        if urgent:
            open(c.URGENT, "w").close()
    elif what == "again":  # a job that is done or stopped goes to the end of the list, without its mark
        lines = c.jobs()
        if text.startswith("[") and text in [" ".join(x.split()) for x in lines]:
            lines = [x for x in lines if " ".join(x.split()) != text]
            c.save_jobs(lines + [text.split("]", 1)[-1].strip()])
    elif what == "welcomed":
        if here:
            change_settings(welcomed=True)
    elif what == "phone":
        if not here:
            return "Only at the computer."
        try:
            phone()
        except OSError as e:
            return "The phone page could not start: %s" % e
        change_settings(phone=True)
    elif what == "update":
        if not here:
            return "Only at the computer."
        said = update_program.update()
        if said.startswith("Updated to"):
            threading.Timer(2, quit_all, [True]).start()
        return said
    elif what == "quit":
        threading.Timer(0.5, quit_all).start()
    elif what == "pause":
        open(c.PAUSED, "w").close()
    elif what == "resume":
        if os.path.exists(c.PAUSED):
            os.remove(c.PAUSED)
        start()  # also after it stopped because of an error
    elif what == "stop":  # only this job: it stays on the list as [stopped], and the next one begins
        open(c.STOP, "w").close()
    elif what == "reset":
        end()
        start()
    else:
        return "Nothing to do."


class Handler(BaseHTTPRequestHandler):
    def mine(self):  # no other site may use it, and no other computer without the key
        port = ":%d" % self.server.server_port
        hosts = [lan_name.NAME + port, "%s%s" % (lan_name.address(), port)] if self.server.key else ["127.0.0.1" + port]
        return self.headers.get("Host") in hosts and secrets.compare_digest(self.path[:len(self.server.key) + 1].encode("utf-8", "replace"), ("/" + self.server.key).encode())

    def do_GET(self):
        what = self.path[len(self.server.key) + 1:]
        match = self.mine() and re.fullmatch(r"|data|phone|windows|icon\.png|raw/(\d{1,15})|commit/([0-9a-f]{7,40})|made/(\d{1,15}\.(?:png|mp4))|file/([0-9a-f]{16})", what)
        if not match:
            return self.reply(404, b"", "text/plain")
        if what == "data":
            here = not self.server.key
            return self.reply(200, json.dumps(dict(data(), here=here, welcome=here and setting("welcomed") is not True)).encode(), "application/json")
        if what == "phone":  # the address with its key is only shown at the computer
            return self.reply(404, b"", "text/plain") if self.server.key else self.reply(200, json.dumps({"url": phone_url, "code": phone_url and qr.rows(phone_url)}).encode(), "application/json")
        if what == "windows":  # titles of open windows are nobody's business outside this computer
            try:
                return self.reply(404, b"", "text/plain") if self.server.key or setting("screen") is not True else self.reply(200, json.dumps(hands.windows()).encode(), "application/json")
            except (RuntimeError, OSError, ValueError, subprocess.SubprocessError):
                return self.reply(404, b"", "text/plain")
        if what == "icon.png":
            with open(os.path.join(HERE, what), "rb") as f:
                return self.reply(200, f.read(), "image/png")
        if match[1]:
            return self.reply(200, json.dumps([x for x in (events.read(), shown())[1] if x["id"] > int(match[1])]).encode(), "application/json")
        if match[3]:
            try:
                path = os.path.join(picture.MADE, match[3])
                with open(path if os.path.exists(path) else os.path.join(picture.MADE, "saved", match[3]), "rb") as f:
                    return self.reply(200, f.read(), "video/mp4" if match[3].endswith(".mp4") else "image/png")
            except OSError:
                return self.reply(404, b"", "text/plain")
        if match[4]:
            try:
                found = show_file(match[4])
            except OSError:
                found = None
            return self.reply(200, found[1], found[0]) if found else self.reply(404, b"", "text/plain")
        if match[2]:
            return self.reply(200, git(guard.settings(), "show", "--stat", "-p", "--format=%an, %ad%n%n%B", match[2])[:300000].encode(), "text/plain; charset=utf-8")
        with open(os.path.join(HERE, "page.html"), "rb") as f:
            self.reply(200, f.read(), "text/html; charset=utf-8")

    def do_POST(self):
        if not self.mine() or self.headers.get("Origin") != "http://" + self.headers["Host"] or not re.fullmatch(r"\d{1,8}", self.headers.get("Content-Length", "")) or int(self.headers["Content-Length"]) > 40000000:
            return self.reply(403, b"", "text/plain")
        what, raw = self.path[len(self.server.key) + 1:], self.rfile.read(int(self.headers["Content-Length"]))
        if what == "wording":
            try:
                s = guard.settings(False)
                server = s.get("server", "http://127.0.0.1:8090")
                body = json.loads(raw)
                wording.words(body)
                wording.wait(server, start)
                return self.reply(200, json.dumps(wording.shape(body, server, run.language(s))).encode(), "application/json")
            except (ValueError, KeyError, TypeError, OSError, http.client.HTTPException):
                return self.reply(400, b"The model did not answer. Your words are still here.", "text/plain")
        if what in ("hear", "say"):
            try:
                return self.reply(200, hear(raw, self.headers.get("Accept-Language", "")).encode(), "text/plain; charset=utf-8") if what == "hear" else self.reply(200, tell(raw.decode("utf-8", "replace")), "audio/wav")
            except (ValueError, OSError, subprocess.SubprocessError):
                return self.reply(400, b"That did not work.", "text/plain")
        error = act(what, raw.decode("utf-8", "replace"), not self.server.key)
        self.reply(400 if error else 200, (error or "").encode(), "text/plain; charset=utf-8")

    def reply(self, code, body, kind):
        self.send_response(code)
        for k, v in (("Content-Type", kind), ("Content-Length", str(len(body))), ("Cache-Control", "no-store"), ("X-Frame-Options", "DENY"),
                     ("Content-Security-Policy", "default-src 'none'; img-src 'self' blob:; media-src blob:; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'; form-action 'none'")):
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class Server(ThreadingHTTPServer):
    allow_reuse_address = False  # on Windows a second one would otherwise share the port
    key = ""  # "SECRET/" for phones


phone_url = None


def phone():
    """The page for phones. The key is made once and kept, so a bookmark goes on working."""
    global phone_url
    if phone_url:
        return
    path = os.path.join(guard.DATA, "phone-key.txt")
    if not os.path.exists(path):
        with open(path, "w") as f:
            f.write(secrets.token_hex(12))
    server = Server(("", PHONE_PORT), Handler)
    with open(path) as f:
        server.key = f.read().strip() + "/"
    lan_name.Announcer().start()
    with open(os.path.join(guard.DATA, "phone-url.txt"), "w") as f:
        phone_url = "http://%s:%d/%s" % (lan_name.NAME, PHONE_PORT, server.key)
        f.write(phone_url + "\n")
    threading.Thread(target=server.serve_forever, daemon=True).start()


def check():
    import http.client
    import tempfile
    assert os.environ.get("QWEN_DATA"), "run it with QWEN_DATA set to an empty folder"
    server = Server(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    host = "127.0.0.1:%d" % server.server_port

    def ask(method, path, body=None, **headers):
        h = http.client.HTTPConnection(host)
        h.request(method, path, body, headers)
        r = h.getresponse()
        return r.status, r.read().decode()
    assert ask("GET", "/")[0] == 200 and ask("GET", "/settings.json")[0] == 404 and ask("GET", "/data", Host="evil.example")[0] == 404
    assert ask("POST", "/job", "x")[0] == 403 and ask("POST", "/job", "x", Origin="http://evil.example")[0] == 403
    post = lambda path, body: ask("POST", path, body.encode(), Origin="http://" + host)
    with tempfile.TemporaryDirectory() as d:
        assert post("/project", d)[0] == 400 and post("/project", "relative")[0] == 400
    assert post("/job", "# do\n this")[0] == 200 and post("/message", json.dumps({"text": "hello", "pics": ["data:image/jpeg;base64,/9j/"]}))[0] == 200 and post("/stop", "")[0] == 200
    assert post("/pause", "")[0] == 200
    d = json.loads(ask("GET", "/data")[1])
    assert d["jobs"] == ["do this"] and d["paused"] and not d["running"] and len(os.listdir(c.INBOX)) == 1, d
    assert "pictures/" in open(os.path.join(c.INBOX, os.listdir(c.INBOX)[0])).read() and len(os.listdir(c.PICTURES)) == 1
    for bad in ("hello", '{"text": "x", "pics": ["data:text/html;base64,/9j/"]}', '{"text": "x", "pics": ["data:image/jpeg;base64,AAAA"]}', '{"text": 1}'):
        assert post("/message", bad)[0] == 400, bad
    assert post("/web", "on")[0] == 200 and json.load(open(os.path.join(guard.DATA, "settings.json")))["web"] is True and post("/web", "off")[0] == 200
    assert json.load(open(os.path.join(guard.DATA, "settings.json")))["web"] is False and post("/web", "x")[0] == 400
    assert post("/hands", json.dumps({"task": "x", "windows": [5]}))[0] == 400 and ask("GET", "/windows")[0] == 404 and not os.path.exists(hands.WISH)  # off until the user switches it on
    assert post("/screen", "on")[0] == 200 and act("hands", json.dumps({"task": "x", "windows": [5]}), False) == act("screen", "on", False) == act("halt", "", False) == "Only at the computer." and not os.path.exists(hands.WISH)
    assert post("/hands", "x")[0] == 400 and post("/hands", json.dumps({"task": "", "windows": [5]}))[0] == 400 and post("/screen", "off")[0] == 200 and post("/screen", "x")[0] == 400 and post("/hear", "x")[0] == 400
    assert post("/wording", "x")[0] == 400 and post("/wording", json.dumps({"text": " "}))[0] == 400 and not os.path.exists(wording.WAKE)
    global STARTUP
    was, STARTUP = STARTUP, os.path.join(guard.DATA, "boot.lnk")  # never the real one
    assert post("/startup", "on")[0] == 200 and os.path.exists(STARTUP) and post("/startup", "off")[0] == 200 and not os.path.exists(STARTUP) and post("/startup", "x")[0] == 400 and act("startup", "on", False) == "Only at the computer."
    STARTUP = was
    assert post("/talk", "project")[0] == 200 and json.load(open(os.path.join(guard.DATA, "settings.json")))["talk"] == "project" and post("/talk", "casual")[0] == 200 and post("/talk", "x")[0] == 400
    assert post("/job", "second")[0] == 200 and post("/up", "second")[0] == 200 and c.jobs() == ["second", "do this"] and post("/up", "second")[0] == 200 and c.jobs()[0] == "second"
    assert post("/remove", "do this")[0] == 200 and c.jobs() == ["second"]
    c.save_jobs(["[ok] old one", "second"])
    assert post("/again", "[ok] old one")[0] == 200 and c.jobs() == ["second", "old one"] and post("/again", "second")[0] == 200 and c.jobs() == ["second", "old one"]
    assert post("/urgent", json.dumps({"text": "now"}))[0] == 200 and os.path.exists(c.URGENT) and len(os.listdir(c.INBOX)) == 2 and post("/urgent", "x")[0] == 400
    c.save_jobs(["a", "[ok] b", "c", "d"])
    assert post("/up", "c")[0] == 200 and c.jobs() == ["c", "[ok] b", "a", "d"] and post("/down", "a")[0] == 200 and c.jobs() == ["c", "[ok] b", "d", "a"] and post("/down", "a")[0] == 200 and c.jobs()[3] == "a"
    with open(os.path.join(guard.DATA, "server.log"), "w") as f:
        f.write("I slot print_timing: id  0 | task 0 | prompt eval time = 9 ms / 3 tokens (8 ms per token, 123.56 tokens per second)\n"
                "I slot print_timing: id  0 | task 0 |        eval time = 9 ms / 3 tokens (37 ms per token,    26.49 tokens per second)\n")
    assert speed() == 26
    # the run's events: only what is new is read, and a new run starts over
    line = lambda role, content, when, **more: json.dumps({"type": "message_end", "message": dict({"role": role, "content": content, "timestamp": when}, **more)}, separators=(",", ":")) + "\n"
    now = int(time.time() * 1000)
    call = {"type": "toolCall", "id": "t1", "name": "bash", "arguments": {"command": "dir"}}
    with open(c.EVENTS, "w", newline="\n") as f:
        f.write('{"type":"session","id":"1"}\n' + line("user", "The user wrote: hello", now) + line("assistant", [{"type": "thinking", "thinking": "Let me think about what is known, x.\nhm"}, {"type": "text", "text": "Reply: hi"}, call], now + 1, usage={"totalTokens": 50000}) + '{"type":"mess')
    d = json.loads(ask("GET", "/data")[1])
    assert d["words"]["text"] == "hi" and d["count"] == 1 and d["memory"] == 50 and not d["steps"][0]["done"] and d["messages"][-1]["text"] == "hi" and d["question"] is None, d
    seen = json.loads(ask("GET", "/raw/0")[1])
    assert [x["kind"] for x in seen] == ["you", "thinks", "says", "runs"] and seen[1]["text"] == "hm" and ask("GET", "/raw/x")[0] == 404
    with open(c.EVENTS, "a", newline="\n") as f:
        f.write('age_start"}\n' + line("toolResult", [{"type": "text", "text": "bad"}], now + 2, toolCallId="t1", isError=True) + line("assistant", [{"type": "text", "text": "Done. Question for you: keep it?"}], now + 3))
    assert [x["kind"] for x in json.loads(ask("GET", "/raw/%d" % seen[-1]["id"])[1])] == ["prints", "says"]
    d = json.loads(ask("GET", "/data")[1])
    assert d["steps"][0]["failed"] and d["question"] == "keep it?", d
    with open(c.EVENTS, "w", newline="\n") as f:
        f.write('{"type":"session","id":"2"}\n')
    assert json.loads(ask("GET", "/data")[1])["count"] == 0
    # a talk: all he says is shown, also after another message; in a job only the answer and what is marked. Clearing: jobs only when the page showed them all, the rest is hidden
    talked = lambda *said: "".join([line("user", "The user of this program is talking with you directly. They wrote: x", now + 10)] + [line("assistant", [{"type": "text", "text": x}], now + 11 + i) for i, x in enumerate(said)])
    for name, said in (("3", ["let me look"]), ("4", ["let me look", "it is so"])):
        with open(c.EVENTS, "w", newline="\n") as f:
            f.write('{"type":"session","id":"%s"}\n' % name + talked(*said))
        d = json.loads(ask("GET", "/data")[1])
        assert [x["text"] for x in d["messages"] if x["when"] > now + 9 and x.get("reply")] == said, d["messages"]
    says = lambda text, when: line("assistant", [{"type": "text", "text": text}], when)
    with open(c.EVENTS, "w", newline="\n") as f:
        f.write('{"type":"session","id":"5"}\n' + talked("let me look", "it is so") + line("user", "The user wrote: oops", now + 20) + says("no worries", now + 21) + says("here it is", now + 22))
    replies = lambda: [x["text"] for x in json.loads(ask("GET", "/data")[1])["messages"] if x["when"] > now + 9 and x.get("reply")]
    assert replies() == ["let me look", "it is so", "no worries", "here it is"], replies()
    with open(c.EVENTS, "w", newline="\n") as f:
        f.write('{"type":"session","id":"6"}\n' + line("user", "Your job", now + 30) + says("step one", now + 31) + line("user", "The user wrote: how far?", now + 32) + says("half way", now + 33) + says("step two", now + 34) + says("All built.\nFor you: it works", now + 35))
    assert replies()[4:] == ["half way", "All built.\nFor you: it works"], replies()
    wipe = lambda name, count=None: post("/clear", json.dumps({"list": name, "count": count}))[0]
    c.save_jobs(["# mine", "a", "[ok] b", "d"])
    assert wipe("jobs", 1) == 400 and wipe("jobs") == 400 and len(c.jobs()) == 4 and wipe("jobs", 2) == 200 and c.jobs() == ["# mine", "[ok] b"] and wipe("done", 1) == 200 and c.jobs() == ["# mine"]
    assert open(os.path.join(guard.DATA, "cleared-jobs.txt")).read().count("\n") == 3 and wipe("settings.json") == 400
    for name in LOGS:
        with open(LOGS[name], "a") as f:
            f.write("12-23 18:00:00 REFUSED old\n")
        assert wipe(name) == 200
        with open(LOGS[name], "a") as f:
            f.write("12-23 18:00:01 REFUSED new\n")
    time.sleep(0.05)
    assert wipe("chat") == 200 and wipe("live") == 200
    d = json.loads(ask("GET", "/data")[1])
    assert [len(d[x]) for x in ("looked", "log", "refused", "steps")] == [1, 1, 1, 0] and d["words"] is None and not [x for x in d["messages"] if x.get("reply") or x["read"]] and json.loads(ask("GET", "/raw/0")[1]) == [], d
    # folders and commits, with a real project
    with tempfile.TemporaryDirectory() as d:
        mine, other = os.path.join(d, "mine"), os.path.join(d, "other")
        os.mkdir(mine), os.mkdir(other)
        for a in (["init", "-q"], ["-c", "user.name=a", "-c", "user.email=a@b", "commit", "-q", "--allow-empty", "-m", "first one"]):
            subprocess.run(["git", *a], cwd=mine, check=True)
        near = os.path.join(d, "near")
        run_git = lambda where, *args: subprocess.run(["git", "-c", "user.name=a", "-c", "user.email=a@b", *args], cwd=where, check=True, capture_output=True)
        run_git(d, "clone", "-q", mine, near)
        assert not update(near) and not update(mine)  # nothing new; no server at all
        run_git(mine, "commit", "-q", "--allow-empty", "-m", "first one")
        assert update(near) and not update(near)
        change_settings(project=mine)
        change = lambda path, do: post("/folder", json.dumps({"path": path, "do": do}))[0]
        folders = lambda: json.loads(ask("GET", "/data")[1])["folders"]
        assert change(other, "add") == 200 and change(other, "add") == 400 and change("relative", "add") == 400 and folders()[0][:2] == [other, False]
        os.environ["SystemRoot"] and change(os.environ["SystemRoot"], "add")
        assert change(os.environ["SystemRoot"], "write") == 400 and act("folder", json.dumps({"path": other, "do": "write"}), False) and change(other, "remove") == 200 and other not in [x[0] for x in folders()]
        guard.PROTECTED.remove(os.path.join(guard.HOME, "AppData"))  # the test folders live in Temp
        assert change(other, "add") == 200 and change(other, "write") == 200 and guard.writable(other + "\\a", guard.settings())
        change_settings(never=[other])
        assert guard.settings() and change(other, "write") == 400 and not guard.writable(other + "\\a", guard.settings()) and guard.writable(mine + "\\a", guard.settings())
        first = json.loads(ask("GET", "/data")[1])["commits"][0]
        assert first[1] == "first one" and "first one" in ask("GET", "/commit/" + first[0])[1] and ask("GET", "/commit/--output=x")[0] == 404
    # files, memory, schedule
    up = lambda name, raw: post("/message", json.dumps({"text": "see", "files": [{"name": name, "data": base64.b64encode(raw).decode()}]}))
    assert up("..\\my (list).csv", b"a,b")[0] == 200 and up("a.exe", b"MZ\0")[0] == 400 and "cannot be read" in up("a.exe", b"MZ\0")[1]
    told = max((x for x in json.loads(ask("GET", "/data")[1])["messages"] if not x.get("reply")), key=lambda x: x["when"])["text"]
    saved = os.path.join(guard.DATA, "files", os.listdir(os.path.join(guard.DATA, "files"))[0])
    assert told == "see [my _list_.csv]" and open(saved).read() == "a,b" and guard.readable(saved, {"project": guard.DATA + "x", "folders": []}), told
    does = lambda what, **more: post("/" + what, json.dumps(more))[0]
    assert does("memory", do="add", text="likes tea") == 200 and does("memory", do="remove", text="x") == 400 and json.loads(ask("GET", "/data")[1])["remembers"] == ["likes tea"]
    assert wipe("memory", 0) == 400 and wipe("memory", 1) == 200 and memory.items() == []
    assert does("plan", do="add", time="25:00", days="every day", text="x") == 400 and does("plan", do="add", time="00:00", days="weekdays", text="read the news") == 200
    assert plans()[0]["from"] > time.strftime("%Y-%m-%d") and does("plan", do="remove", number=0, text="other") == 400 and does("plan", do="remove", number=0, text="read the news") == 200 and plans() == []
    os.makedirs(picture.MADE, exist_ok=True)
    shot = "%d.png" % (time.time_ns() // 1000000 + 5)
    open(os.path.join(picture.MADE, shot), "w").write("png")
    assert ask("GET", "/made/" + shot) == (200, "png") and ask("GET", "/made/1.png")[0] == 404 and ask("GET", "/made/../settings.json")[0] == 404 and [x for x in json.loads(ask("GET", "/data")[1])["messages"] if x.get("picture") == shot and not x["saved"]]
    assert post("/keep", shot)[0] == 200 and post("/keep", shot)[0] == 400 and ask("GET", "/made/" + shot) == (200, "png") and [x for x in json.loads(ask("GET", "/data")[1])["messages"] if x.get("picture") == shot and x["saved"]]
    c1 = http.client.HTTPConnection(host)
    c1.request("GET", "/icon.png")
    assert c1.getresponse().read(4) == b"\x89PNG"
    exe = window_app()
    built = exe and os.path.getmtime(exe)
    assert built and window_app() == exe and os.path.getmtime(exe) == built, open(os.path.join(guard.DATA, "window.log")).read()
    lies = os.path.join(guard.DATA, "lies")
    os.makedirs(os.path.join(lies, ".git"), exist_ok=True)
    for name, words in (("a list.txt", "milk"), ("x.png", "pixels"), (".git/no.txt", "no"), ("b.bin", "\0\1")):
        with open(os.path.join(lies, name), "w") as f:
            f.write(words)
    laid, globals()["guard"].desk = guard.desk, lambda s: lies
    set0 = guard.settings
    guard.settings = lambda *a: {"project": lies, "folders": []}
    ids = {x["name"]: x["id"] for x in desk_files({})}
    assert set(ids) == {"a list.txt", "x.png", "b.bin"} and show_file(ids["a list.txt"])[1] == b"milk" and show_file(ids["x.png"]) == ("image/png", b"pixels") and b"cannot be shown" in show_file(ids["b.bin"])[1]
    assert ask("GET", "/file/" + ids["a list.txt"]) [1] and ask("GET", "/file/" + "0" * 16)[0] == 404 and post("/trash", ids["a list.txt"])[0] == 200 and not os.path.exists(os.path.join(lies, "a list.txt")) and os.path.exists(os.path.join(lies, "x.png"))
    guard.settings, guard.desk = set0, laid
    wished = os.path.join(guard.DATA, "wished")
    os.makedirs(wished, exist_ok=True)
    home, file = os.path.join(guard.DATA, "home"), os.path.join(guard.DATA, "settings.json")
    os.makedirs(home, exist_ok=True)
    before = open(file, encoding="utf-8").read() if os.path.exists(file) else None
    change_settings(project=home, folders=[])
    kept, begin = c.jobs(), globals()["start"]
    globals()["start"] = lambda: None
    for do, job, now in (("allow", "j", "j"), ("refuse", "j", "[folder refused] j"), ("allow", None, "[waits for a folder] j")):
        access.save([{"path": wished, "write": False, "why": "to see", "job": job}])
        c.save_jobs(["[waits for a folder] j"])
        inbox = set(os.listdir(c.INBOX))
        assert folder({"path": wished, "do": "allow"}, False) and folder({"path": wished, "do": "allow", "write": True}, True) and access.wishes()  # not from a phone, not more than he asked for
        assert folder({"path": wished, "do": do}, True) is None and c.jobs() == [now] and not access.wishes(), c.jobs()
        assert ({"path": wished, "write": False} in guard.settings(False)["folders"]) == (do == "allow")
        new = set(os.listdir(c.INBOX)) - inbox
        assert len(new) == (job is None)
        for x in new:
            os.remove(os.path.join(c.INBOX, x))
        change_settings(folders=[])
    globals()["start"] = begin
    if before is None:
        os.remove(file)
    else:
        with open(file, "w", encoding="utf-8") as f:
            f.write(before)
    power.off("now")
    assert json.loads(ask("GET", "/data")[1])["off_at"] and post("/stay", "x")[0] == 200 and json.loads(ask("GET", "/data")[1])["off_at"] is None
    c.save_jobs(["a", "b"])
    assert post("/big", "plan  a party")[0] == 200 and c.jobs() == [c.NEW + "plan a party", "a", "b"], c.jobs()
    c.save_jobs(["# mine", "a", "[ok] b", "d", "e"])
    assert post("/top", "e")[0] == 200 and c.jobs() == ["# mine", "e", "a", "[ok] b", "d"], c.jobs()
    with open(os.path.join(c.INBOX, "%d.txt" % (time.time_ns() + 10**9)), "w") as f:
        f.write("take me back")
    mine = next(x for x in json.loads(ask("GET", "/data")[1])["messages"] if x["text"] == "take me back")
    assert post("/hide", json.dumps({"list": "chat", "item": mine["when"]}))[0] == 200 and mine["when"] not in [x["when"] for x in messages()] and not [x for x in os.listdir(c.INBOX) if x.endswith(".txt") and int(x[:-4]) // 1000000 == mine["when"]]
    c.say("Hide me")
    line = lines("log")[-1]
    assert post("/hide", json.dumps({"list": "log", "item": line}))[0] == 200 and line not in lines("log") and line in tail(c.LOG) and post("/hide", '{"list": "x", "item": "y"}')[0] == 400
    first = json.loads(ask("GET", "/data")[1])
    assert first["here"] and first["welcome"] and json.loads(ask("GET", "/phone")[1]) == {"url": None, "code": None}
    assert post("/welcomed", "")[0] == 200 and json.loads(ask("GET", "/data")[1])["welcome"] is False and setting("project")
    # as a phone sees it: nothing without the key, and the project is chosen at the computer
    server.key = "k3y/"
    host = "%s:%d" % (lan_name.NAME, server.server_port)
    asked, real = ask, "127.0.0.1:%d" % server.server_port

    def ask_phone(method, path, body=None, **headers):
        h = http.client.HTTPConnection(real)
        h.request(method, path, body, dict({"Host": host}, **headers))
        return h.getresponse().status
    assert [ask_phone("GET", p) for p in ("/k3y/", "/k3y/data", "/", "/data", "/kxy/data", "/k3y/settings.json", "/k3y/phone")] == [200, 200, 404, 404, 404, 404, 404]
    assert ask_phone("GET", "/k3y/data", Host="evil.example") == 404 and ask_phone("POST", "/k3y/job", "x", Origin="http://" + host) == 200
    assert ask_phone("POST", "/job", "x", Origin="http://" + host) == 403 and ask_phone("POST", "/k3y/project", guard.HOME, Origin="http://" + host) == 400
    print("page.py OK")


if __name__ == "__main__":
    os.makedirs(guard.DATA, exist_ok=True)
    extras.on_path()
    if sys.argv[1:] == ["--check"]:
        check()
    elif sys.argv[1:] in ([], ["--no-browser"], ["--window"], ["--again"], ["--again", "--no-browser"], ["--again", "--window"]):
        again = "--again" in sys.argv
        if again:
            sys.argv.remove("--again")
        for attempt in range(30 if again else 1):
            try:
                server = Server(("127.0.0.1", PORT), Handler)
                break
            except OSError:  # it runs already
                if attempt + 1 == (30 if again else 1):
                    sys.exit(show(True) if sys.argv[1:] == ["--window"] else "The program is already running.")
                time.sleep(1)
        if update():  # only the first start does this: never under a running program
            server.server_close()
            subprocess.Popen([sys.executable, "-B", os.path.abspath(__file__), *sys.argv[1:]])
            sys.exit()
        start()
        threading.Thread(target=watch_power, daemon=True).start()
        threading.Thread(target=look_for_update, daemon=True).start()
        if setting("phone") is True:
            phone()
        if sys.argv[1:] != ["--no-browser"]:
            show(bool(sys.argv[1:]))
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            end()
    else:
        sys.exit(__doc__)

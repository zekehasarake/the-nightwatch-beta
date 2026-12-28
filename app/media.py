r"""Pictures and files the user sent, and pictures made here: deleted after a day (picture.KEEP_HOURS), also the copies in day-old transcripts, unless archived.
usage: media.py list | media.py archive NAME [NEW NAME] | media.py --check"""
import glob
import json
import os
import re
import shutil
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import guard
import picture

ARCHIVE = os.path.join(guard.DATA, "archive")
SENT = [os.path.join(guard.DATA, x) for x in ("pictures", "files")]
TEMP = os.path.join(guard.NOTES, "temp")  # his folder for what need not be kept
OURS = re.compile(r"data[\\\\/]+(pictures|files)[\\\\/]")
GONE = ""  # nothing, so a line never gets longer
looked, cleaned = 0, {}


def old(path):
    return time.time() - os.path.getmtime(path) > picture.KEEP_HOURS * 3600


def sweep():
    """The media themselves; quick, for every round."""
    picture.sweep()
    os.makedirs(TEMP, exist_ok=True)
    for folder, inner, names in os.walk(TEMP, topdown=False):
        for x in [os.path.join(folder, n) for n in names + inner]:
            try:
                if old(x):
                    os.rmdir(x) if os.path.isdir(x) else os.remove(x)  # only when nothing is left in it
            except OSError:
                pass  # in use, or a folder that still holds something
    late = [x for folder in SENT for x in glob.glob(os.path.join(folder, "*")) if old(x)]
    if late:
        waiting = ""  # a message he has not read yet still needs its pictures
        for x in glob.glob(os.path.join(guard.DATA, "inbox", "*.txt")):
            with open(x, encoding="utf-8", errors="replace") as f:
                waiting += f.read()
        for x in late:
            if os.path.basename(x) not in waiting:
                try:
                    os.remove(x)
                except OSError:
                    pass  # in use; the next round takes it


def blank(x, calls):
    """Empties, inside one event, every picture and all that was read out of the user's files."""
    if isinstance(x, list):
        for y in x:
            blank(y, calls)
    elif isinstance(x, dict):
        if x.get("type") == "toolCall" and OURS.search(json.dumps(x.get("arguments", ""))):
            calls.add(x.get("id"))
        if x.get("type") == "tool_execution_start" and OURS.search(json.dumps(x.get("args", ""))):
            calls.add(x.get("toolCallId"))
        if x.get("type") == "image" and x.get("data"):
            x["data"] = ""
        if x.get("toolCallId") in calls:
            for k in ("content", "result", "partialResult"):
                if x.get(k):
                    x[k] = [{"type": "text", "text": GONE}] if k == "content" else {"content": [{"type": "text", "text": GONE}]}
        for y in x.values():
            blank(y, calls)


def transcripts():
    """The copies in transcripts not written to for a day, once an hour. Lines keep their length (spaces), so a reader's place in the file stays right."""
    global looked
    if time.time() - looked < 3600:
        return
    looked = time.time()
    for path in glob.glob(os.path.join(guard.DATA, "agent", "sessions", "**", "*.jsonl"), recursive=True) + glob.glob(os.path.join(guard.DATA, "runs", "*.jsonl")) + [os.path.join(guard.DATA, "run.jsonl")]:
        try:
            info = os.stat(path)
            if not old(path) or cleaned.get(path) == info.st_mtime:
                continue
            with open(path, "rb") as f:
                before = f.read()
            calls, lines = set(), []
            for line in before.splitlines(keepends=True) if b'"image"' in before or OURS.search(before.decode("utf-8", "replace")) else []:
                try:
                    x = json.loads(line)
                    was = json.dumps(x)
                    blank(x, calls)
                    if json.dumps(x) != was:
                        end = line[len(line.rstrip(b"\r\n")):]
                        new = json.dumps(x, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
                        line = new.ljust(len(line) - len(end)) + end
                except ValueError:
                    pass  # cut off when the run was ended
                lines.append(line)
            after = b"".join(lines)
            if lines and after != before:
                with open(path + ".new", "wb") as f:
                    f.write(after)
                os.utime(path + ".new", (info.st_atime, info.st_mtime))
                os.replace(path + ".new", path)
            cleaned[path] = info.st_mtime
        except OSError:
            pass  # in use; the next hour takes it


def every():
    """[path] of what is there now, newest first."""
    found = [x for folder in SENT + [picture.MADE] for x in glob.glob(os.path.join(folder, "*.*")) if folder != picture.MADE or x.endswith((".png", ".mp4"))]
    return sorted(found, key=os.path.getmtime, reverse=True)


def archive(name, new=""):
    path = next((x for x in every() if os.path.basename(x) == os.path.basename(name)), None)
    if not path:
        return "Not archived: there is no %s here (see: list)." % name
    stem = re.sub(r"[^\w .-]", "_", os.path.splitext(new)[0]).strip(" .")[:80] or os.path.splitext(os.path.basename(path))[0]
    if stem.split(".")[0].upper() in ("CON", "PRN", "AUX", "NUL"):
        stem = "_" + stem
    os.makedirs(ARCHIVE, exist_ok=True)
    end, n, to = os.path.splitext(path)[1], 1, None
    while not to or os.path.exists(to):  # never over an older one
        to, n = os.path.join(ARCHIVE, stem + (" %d" % n if n > 1 else "") + end), n + 1
    shutil.copyfile(path, to)
    return "Archived for good: " + to


def instructions():
    me = os.path.abspath(__file__)
    return """
## What the user sends you

Pictures and files they send, and pictures you make, are deleted after a day, with all copies.
- Only when they ask you to keep, save or archive one: `python "%s" list` shows what is there, newest first; `python "%s" archive NAME NEW NAME` keeps it for good (the new name in plain words, may be left out). Then tell them where it lies. Of a document only its text is there.
- Never archive anything on your own, and do not copy what they sent anywhere else unless they ask.
""" % (me, me)


def check():
    import tempfile
    global ARCHIVE, SENT, TEMP, looked
    with tempfile.TemporaryDirectory() as d:
        guard.DATA, picture.MADE, ARCHIVE, SENT = d, os.path.join(d, "made"), os.path.join(d, "archive"), [os.path.join(d, "pictures"), os.path.join(d, "files")]
        TEMP, day = os.path.join(d, "notes", "temp"), time.time() - picture.KEEP_HOURS * 3600 - 60

        def write(name, text, when=None):
            p = os.path.join(d, name)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
            if when:
                os.utime(p, (when, when))
            return p
        gone, new, wait, text = write("pictures\\1-0.jpg", "a", day), write("pictures\\2-0.jpg", "b"), write("pictures\\3-0.jpg", "c", day), write("files\\4-0.txt", "d", day)
        write("inbox\\5.txt", "Pictures from the user: " + wait)
        tries = write("notes\\temp\\a\\try.py", "x", day), write("notes\\temp\\b\\old.py", "x", day), write("notes\\temp\\b\\new.py", "x"), write("notes\\notes.md", "x", day)
        os.utime(os.path.join(TEMP, "a"), (day, day))
        kept = archive("1-0.jpg", "my: dog").split(": ", 1)[1]
        assert os.path.basename(kept) == "my_ dog.jpg" and os.path.basename(archive("1-0.jpg", "my_ dog").split(": ", 1)[1]) == "my_ dog 2.jpg" and archive("9.jpg").startswith("Not archived")
        sweep()
        assert [os.path.exists(x) for x in (gone, new, wait, text, kept)] == [False, True, True, False, True]
        assert [os.path.exists(x) for x in tries] == [False, False, True, True]
        os.utime(os.path.join(TEMP, "a"), (day, day))
        sweep()
        assert os.listdir(TEMP) == ["b"]  # an empty folder goes a day after its last file
        events = [{"type": "message", "message": {"role": "assistant", "content": [{"type": "text", "text": "I look \u00e4"}, {"type": "toolCall", "id": "c1", "arguments": {"path": "C:/x/data/files/4-0.txt"}}, {"type": "toolCall", "id": "c2", "arguments": {"path": "C:\\\\x\\\\a.txt"}}]}},
                  {"type": "message", "message": {"role": "toolResult", "toolCallId": "c1", "content": [{"type": "text", "text": "SECRET"}]}}, {"type": "message", "message": {"role": "toolResult", "toolCallId": "c2", "content": [{"type": "text", "text": "PLAIN"}]}},
                  {"type": "tool_execution_end", "toolCallId": "c1", "result": {"content": [{"type": "text", "text": "SECRET"}]}}, {"type": "message", "message": {"role": "user", "content": [{"type": "image", "data": "QUJD" * 50, "mimeType": "image/jpeg"}]}}]
        body = "".join(json.dumps(x) + "\n" for x in events) + '{"cut off'
        a, b, c = write("agent\\sessions\\p\\a.jsonl", body, day), write("runs\\b.jsonl", body, day), write("run.jsonl", body)
        looked = 0
        transcripts()
        for p in (a, b):
            with open(p, encoding="utf-8") as f:
                now = f.read()
            assert "SECRET" not in now and "QUJD" not in now and "PLAIN" in now and "I look" in now and now.endswith('{"cut off') and abs(os.path.getmtime(p) - day) < 2, now
            assert [len(x) for x in now.encode().split(b"\n")] == [len(x) for x in body.encode().split(b"\n")] and [json.loads(x) for x in now.split("\n")[:-1]]
        with open(c, encoding="utf-8") as f:
            assert f.read() == body  # not a day old
    print("media.py OK")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    a = sys.argv[1:]
    if a == ["--check"]:
        check()
    elif a == ["list"]:
        for p in every():
            print(os.path.basename(p), time.strftime("%m-%d %H:%M", time.localtime(os.path.getmtime(p))), "made here" if os.path.dirname(p) == picture.MADE else "from the user")
    elif len(a) > 1 and a[0] == "archive":
        print(archive(a[1], " ".join(a[2:])))
    else:
        sys.exit(__doc__)

r"""Switches the PC off at a time the user named. The agent only leaves the wish; the page's program does it, and the page shows it with a Cancel.
Windows' own command stays refused for the agent.
usage: power.py off HH:MM | off now | cancel | --check"""
import json
import os
import re
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import guard

WISH = os.path.join(guard.DATA, "power-off.json")
LATE = 600  # seconds; a time missed by more (the PC slept) no longer counts


def instructions():
    return ("\n## Switching the PC off\n\nYou can do this, whatever was said earlier in the talk, and it is one step. When the user asks for it, run one command. The time in it is the one they named, in 24 hours; when they named none it is `off now`, never a time of your own. With 2 AM named:\n\n"
            "python \"%s\" off 02:00\n\n"
            "In place of `off 02:00`: `off now` for right away or when no time was named, `cancel` when they change their mind. The command is there: do not look for it, and check nothing before. A time that has gone by today means tomorrow. "
            "The program then does it by itself; it waits while a build or a game runs, and forces no other program to close, so you need not ask about unsaved work. Tell them the time it prints. Only at their word, and by no other way.\n" % os.path.abspath(__file__))


def planned():
    try:
        with open(WISH, encoding="utf-8") as f:
            return float(json.load(f)["at"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


def cancel():
    if os.path.exists(WISH):
        os.remove(WISH)


def off(when, now=None):
    """The moment meant, in seconds; None when it is no time."""
    now = now or time.time()
    m = re.fullmatch(r"([01]?\d|2[0-3]):([0-5]\d)", when)
    if when != "now" and not m:
        return None
    at = now + 60
    if m:
        t = list(time.localtime(now))
        t[3:6], t[8] = [int(m[1]), int(m[2]), 0], -1
        at = time.mktime(tuple(t))
        if at <= now:
            t[2] += 1
            at = time.mktime(tuple(t))
    with open(WISH + ".new", "w", encoding="utf-8") as f:
        json.dump({"at": at}, f)
    os.replace(WISH + ".new", WISH)
    return at


def due(busy, now=None):
    """Whether it is time now. busy: a question to ask only then; while it says yes, the wish stays."""
    at, now = planned(), now or time.time()
    if at is None or now < at:
        return False
    if busy():
        with open(WISH, "w", encoding="utf-8") as f:
            json.dump({"at": now}, f)  # still wanted, however long the build takes
        return False
    cancel()
    return now - at <= LATE


def switch_off():
    subprocess.run(["shutdown", "/s", "/t", "0"], creationflags=subprocess.CREATE_NO_WINDOW)  # no /f, and a delay would force too: unsaved work may hold it back


def check():
    import tempfile
    global WISH
    with tempfile.TemporaryDirectory() as d:
        WISH = os.path.join(d, "w.json")
        at = time.mktime((2026, 12, 31, 23, 30, 0, 0, 0, -1))
        assert off("2:00", at) == at + 9000 and planned() == at + 9000 and off("23:45", at) == at + 900 and off("23:30", at) == at + 86400 and off("now", at) == at + 60
        assert off("25:00") is None and off("x; dir") is None and planned() == at + 60
        no, yes = lambda: False, lambda: True
        assert not due(no, at) and due(no, at + 61) and planned() is None and not due(no, at + 61)
        off("now", at)
        assert not due(yes, at + 100) and not due(yes, at + 5000) and due(no, at + 5010)
        off("now", at)
        assert not due(no, at + 9000) and planned() is None  # missed
    print("power.py OK")


if __name__ == "__main__":
    a = sys.argv[1:]
    if a == ["--check"]:
        check()
    elif a == ["cancel"]:
        cancel()
        print("The PC stays on.")
    elif len(a) == 2 and a[0] == "off" and off(a[1]):
        print("The PC is switched off at " + time.strftime("%H:%M on %A, %B %d", time.localtime(planned())))
    else:
        sys.exit(__doc__)

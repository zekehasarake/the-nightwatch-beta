r"""The tools the agent builds for itself: small Python files in one folder. What it is told about them, how a job shows that
one is missing, and the check each must pass to stay.
usage: owntools.py list FOLDER       the rules and the tools there, for its standing instructions
       owntools.py repeats LOG       the kind of command a run repeated most, nothing when none was
       owntools.py failing FOLDER    the tools that may not stay, one a line: NAME.py: why
       owntools.py --check"""
import ast
import collections
import glob
import json
import os
import re
import subprocess
import sys

OFTEN = 10  # different commands of one kind in one run; fewer are normal, and each asking costs a run
PLAIN = re.compile(r"\s*(git|ls|dir|cd|mkdir|echo|Get-ChildItem)\b", re.I)

RULES = """## Your own tools

Folder: {0}
You may build tools for yourself there and use them in every later job.
- Build one when you do the same kind of thing by hand again and again: many searches that differ in one word, the same script written anew, the same numbers worked out step by step. Not for something you need once, and at most one a job.
- First look whether a tool below, or one of the project's own, already does it. Improving one is better than a second one.
- One Python file a tool, standard library and the project's modules only, short. Its first line is a docstring of one line: what it answers and how to call it. That line is what you see below next time.
- It must have `--check`: asserts on a case whose answer you know from looking yourself. Your coordinator runs it and takes out a tool without one or one that fails.
- A tool looks up, counts, compares or converts. It changes nothing by itself outside this folder and your scratch folder, installs nothing and downloads nothing.
- Its answer is a lead like any other: look at one result yourself before you rely on it.

Tools you have:
{1}
"""


def doc(path):
    try:
        with open(path, encoding="utf-8") as f:
            return (ast.get_docstring(ast.parse(f.read())) or "").strip().split("\n")[0]
    except (OSError, SyntaxError, ValueError):
        return ""


def instructions(folder):
    rows = ["- python %s: %s" % (os.path.join(folder, os.path.basename(p)), doc(p)[:300]) for p in sorted(glob.glob(os.path.join(folder, "*.py")))]
    return RULES.format(folder, "\n".join(rows[:60]) or "(none yet)")


def commands(log):
    """The shell commands of a run, from Pi's events or Claude Code's stream."""
    with open(log, encoding="utf-8-sig", errors="replace") as f:
        for line in f:
            try:
                e = json.loads(line)
            except ValueError:
                continue
            if not isinstance(e, dict):
                continue
            message = e.get("message")
            content = message.get("content") if isinstance(message, dict) else None
            calls = [e.get("args")] if e.get("type") == "tool_execution_start" else [c.get("input") for c in content if isinstance(c, dict) and c.get("type") == "tool_use"] if isinstance(content, list) else []
            for c in calls:
                if isinstance(c, dict) and isinstance(c.get("command") or c.get("pattern"), str):
                    yield c["command"] if c.get("command") else "grep '%s'" % c["pattern"]


def kind(command):
    """A command without what changes from one to the next: quoted texts, numbers, paths."""
    s = re.sub(r"^\s*cd\s+\S+\s*(&&|;)\s*", "", command)
    s = re.sub(r"python(\.exe)?\s+(-\w\s+)*-c\b.*", "python -c", s, flags=re.S)
    s = re.sub(r"'[^']*'|\"[^\"]*\"", "TEXT", s)
    s = re.sub(r"\b(grep|rg|findstr|Select-String)((?:\s+-\S+)*)\s+[^\s-]\S*", r"\1 TEXT", s)  # a search is one kind, whatever its options
    s = re.sub(r"\S*[\\/]\S*", "PATH", s)
    return re.sub(r"\s+", " ", re.sub(r"\b(0x)?[0-9a-fA-F]*\d[0-9a-fA-F]*\b", "N", s)).strip()[:80]


def repeats(log):
    groups = collections.defaultdict(dict)
    for c in commands(log):
        if not PLAIN.match(re.sub(r"^\s*cd\s+\S+\s*(&&|;)\s*", "", c)):
            groups[kind(c)][c] = True  # the same command twice is no reason for a tool
    most = max(groups.values(), key=len, default={})
    if len(most) < OFTEN:
        return ""
    return "%d commands of one kind, for example: %s" % (len(most), " | ".join(" ".join(c.split())[:140] for c in list(most)[:3]))


def failing(folder, refuses, cwd):
    """Each runs only after the guard said yes to it, as if the agent had started it."""
    out = []
    for path in sorted(glob.glob(os.path.join(folder, "*.py"))):
        with open(path, encoding="utf-8", errors="replace") as f:
            text = f.read()
        command, why = 'python "%s" --check' % path, ""
        if not doc(path):
            why = "its first line does not say what it does (or it has a syntax error)"
        elif "--check" not in text or not re.search(r"\bassert\b", text):
            why = "it has no --check with asserts"
        elif refuses(command):
            why = "the guard refuses it: " + refuses(command)
        else:
            try:
                p = subprocess.run([sys.executable, "-B", path, "--check"], cwd=cwd, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60,
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                why = "its --check fails: " + (p.stderr.strip().split("\n")[-1] or "exit %d" % p.returncode) if p.returncode else ""
            except subprocess.TimeoutExpired:
                why = "its --check takes over a minute"
        if why:
            out.append("%s: %s" % (os.path.basename(path), " ".join(why.split())[:200]))
    return out


def check():
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        def put(name, text):
            with open(os.path.join(d, name), "w", encoding="utf-8") as f:
                f.write(text)
        good = '"""Doubles a number: good.py N"""\nimport sys\nif sys.argv[1] == "--check":\n    assert 2 * 2 == 4\n'
        put("good.py", good)
        put("wrong.py", good.replace("== 4", "== 5"))
        put("bare.py", '"""Does something"""\nprint(1)\n')
        put("nodoc.py", "assert 1  # --check\n")
        put("evil.py", good + "# evil\n")
        bad = failing(d, lambda c: "no" if "evil" in c else None, d)
        assert [x.split(":")[0] for x in bad] == ["bare.py", "evil.py", "nodoc.py", "wrong.py"] and "AssertionError" in bad[3], bad
        told = instructions(d)
        assert "good.py: Doubles a number" in told and "(none yet)" in instructions(os.path.join(d, "none"))
        pi = lambda c: json.dumps({"type": "tool_execution_start", "toolName": "bash", "args": {"command": c}}) + "\n"
        cc = lambda c: json.dumps({"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Bash", "input": {"command": c}}]}}) + "\n"
        for one in (pi, cc):
            put("log", "".join(one("cd /c/x && grep -n 'word%d' src/a%d.c | head -%d" % (i, i, i)) for i in range(OFTEN)) + one("git status") + "{cut")
            assert repeats(os.path.join(d, "log")).startswith("%d commands of one kind" % OFTEN)
            put("log", "".join(one("grep -%s word_%s src" % ("in"[i % 2], "abcdefghijkl"[i])) for i in range(OFTEN)))
            assert repeats(os.path.join(d, "log"))
            put("log", one("python test.py") * 20 + "".join(one("git show %d" % i) for i in range(20)) + one("grep a b"))
            assert repeats(os.path.join(d, "log")) == ""
        put("log", "".join(pi('python -c "print(%d)\nprint(2)"' % i) for i in range(OFTEN)))
        assert repeats(os.path.join(d, "log"))
    print("owntools.py OK")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if sys.argv[1:] == ["--check"]:
        check()
    elif len(sys.argv) == 3 and sys.argv[1] == "list":
        print(instructions(sys.argv[2]))
    elif len(sys.argv) == 3 and sys.argv[1] == "repeats":
        print(repeats(sys.argv[2]))
    elif len(sys.argv) == 3 and sys.argv[1] == "failing":
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import guard
        ask = (lambda c: guard.why_not("bash", {"command": c}, guard.settings())) if hasattr(guard, "settings") else (lambda c: guard.why_not("Bash", {"command": c}))
        print("\n".join(failing(sys.argv[2], ask, os.getcwd())))
    else:
        sys.exit(__doc__)

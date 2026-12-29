r"""Decides before each step of the agent whether it may run. agent/guard.ts asks it for every tool call and refuses the step
when the answer is no, when there is no answer, or when the tool is unknown. He writes, deletes and moves only inside the
project and the folders the user made writable; his file tools read only there and in the folders the user gave him; some
commands are never his. usage: guard.py < {"tool": ..., "input": {...}} | --check
shortcut: a script that builds an outside path in a variable before writing to it is not caught, nor a shell command that
only reads; a real sandbox (own Windows account or container) is the step up, needed before strangers give him risky work."""
import json
import os
import re
import sys
import time

APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # the whole program: never his to change
DATA = os.environ.get("QWEN_DATA") or os.path.join(APP, "data")
TOOLS = os.path.join(DATA, "tools")  # the agent's own places in here: tools it builds for itself (owntools.py)
NOTES = os.path.join(DATA, "notes")  # and what it has found in the present job (agent/notes.ts)
HOME = os.path.expanduser("~")
WIN = os.environ.get("SystemDrive", "C:") + "\\"
# Never writable, whatever the settings say (the project itself excepted)
PROTECTED = [APP, DATA, os.path.join(HOME, "AppData"), WIN + "Windows", WIN + "Program Files", WIN + "Program Files (x86)", WIN + "ProgramData"]
SECRET = (".ssh", ".gnupg", ".aws", ".azure", ".kube", ".docker", ".claude", ".codex", ".pi")  # neither read nor written, anywhere

NEVER = re.compile(r"\bgit(\.exe)?(\s+-\S+(\s+[^\s-]\S*)?)*?\s+(push|remote|clean|filter-branch|reflog|gc|update-ref|reset\s+--hard|stash\s+(drop|clear)|branch\s+-D)\b"
                   r"|(?<![-\w])(schtasks|(?:Register|New|Set|Start)-ScheduledTask\w*|Register-ScheduledJob|diskpart|shutdown|Restart-Computer|Stop-Computer|bcdedit|cipher|takeown|icacls|Set-ExecutionPolicy|Set-ItemProperty)(?![-=\w])"
                   r"|(?<![-\w.])format(?![-=\w:(])"  # not git's format:, nor Python's .format(
                   r"|\breg(\.exe)?\s+(add|delete|import)\b"
                   r"|\b(winget|choco|scoop|Install-Module|Install-Package|Invoke-WebRequest|iwr|Invoke-RestMethod|irm|curl|wget|Start-BitsTransfer|msiexec|ssh|scp|bitsadmin|certutil|WebClient|HttpClient|WebRequest|TcpClient|XMLHTTP)\b"
                   r"|\b(pip3?|uv|npm|pnpm|yarn)\s+(install|add|i|tool|pip)\b"
                   r"|\b(Stop-Process|taskkill|kill|spps)\b", re.I)
# A command word, not a file ending (.md) or an option (-Recurse); '>' writes, '2>&1' and '>$null' do not
CHANGES = re.compile(r"(?<![.\w\\/-])(Remove-Item|rm|del|erase|rd|rmdir|ri|Move-Item|mv|move|mi|Rename-Item|ren|rni|Copy-Item|cp|cpi|copy|"
                     r"Set-Content|sc|Add-Content|ac|Out-File|Clear-Content|clc|New-Item|ni|mkdir|md|touch|tee|ln|dd|truncate|robocopy|xcopy|Expand-Archive|tar|unzip|mklink|fsutil)(?![\w-])"
                     r"|\bsed\s+-i|>(?!\s*&|\s*\$null|\s*/dev/null)", re.I)
WRITES = re.compile(r"rmtree|\.remove\(|unlink|rmdir|\.rename\(|\.replace\(|shutil\.|open\([^)]*['\"][wax+]|write_(text|bytes)|mkdir|makedirs|"
                    r"symlink|CreateJunction|subprocess|os\.system|Popen|zipfile|extractall")
# In code it writes itself (python -c, its own tools): the web only through app/web.py. A script of the project may need the network
NET = re.compile(r"^\s*(import|from)\s.*\b(urllib|requests|httpx|aiohttp|http|socket|ftplib|smtplib|webbrowser)\b|__import__|import_module", re.M)
SHORT = r"(?:\s+2>&1)?(?:\s*\|\s*(?:(?:head|tail)(?:\s+-n)?\s+-?\d+|Select-Object\s+-(?:First|Last)\s+\d+))?"  # only shows less of what a program prints
WEB = re.compile(r'python(?: -[IB])* "?%s"? (?:news|(search|read|weather|news) [^;&|<>`$(){}@#%%\r\n]*)' % re.escape(os.path.join(APP, "app", "web.py")) + SHORT, re.I)
MEMORY = re.compile(r'python(?: -[IB])* "?%s"? (?:open project|(add|forget|learn) [^;&|<>`$(){}@#%%\r\n]*)' % re.escape(os.path.join(APP, "app", "memory.py")) + SHORT, re.I)
FOLDER = re.compile(r'python(?: -[IB])* "?%s"? ask (read|write) "[^"<>|$`%%\r\n]+" [^;&|<>`$(){}@#%%"\r\n]*' % re.escape(os.path.join(APP, "app", "access.py")) + SHORT, re.I)  # leaves a wish; the user decides
POWER = re.compile(r'python(?: -[IB])* "?%s"? (?:off (?:now|\d{1,2}:\d\d)|cancel)' % re.escape(os.path.join(APP, "app", "power.py")) + SHORT, re.I)  # leaves a wish; the program switches the PC off, at the user's word
NOT_THEIRS = "This request comes from another agent, not from the user: it runs no commands except a web look-up with web.py, and writes no saved tools. Use your read, write and edit tools."
PICTURE = re.compile(r'python(?: -[IB])* "?%s"? ask [^;&|<>`$(){}@#%%\r\n]*' % re.escape(os.path.join(APP, "app", "picture.py")) + SHORT, re.I)
PORT = re.compile(r'python(?: -[IB])* "?%s"? (guide|peek|find|strings|compare)(?: (?:"[^"$`\r\n]*[^"$`\\\r\n]"|[^\s"\';&|<>`$(){}@#%%]+))*' % re.escape(os.path.join(APP, "app", "port.py")) + SHORT, re.I)  # it asks this guard itself about each file
MEDIA = re.compile(r'python(?: -[IB])* "?%s"? (list|archive [^;&|<>`$(){}@#%%\r\n]*)' % re.escape(os.path.join(APP, "app", "media.py")) + SHORT, re.I)
TALK = re.compile(r'python(?: -[IB])* "?(?:%s"? (?:search|weather|news)|%s"? (?:add|forget|learn)) "[^"$`\r\n]*[^"$`\\\r\n]"' % (re.escape(os.path.join(APP, "app", "web.py")), re.escape(os.path.join(APP, "app", "memory.py"))) + SHORT, re.I)  # in quotes even brackets and "kill" are only words
TRYOUT = re.compile(r'python(?: -[IB])* "?%s"? (page|game|server|library (phaser|three)) ("[^"<>|$`%%\r\n]+"|[^\s"\'<>|$`;&%%(){}]+)( [\w:,./-]+)*' % re.escape(os.path.join(APP, "app", "tryout.py")) + SHORT, re.I)  # it asks this guard itself about each file
PLAIN = r'python(?: -[IB])* "?%s"?(?: [^;&|<>`$(){}@#%%\r\n]*)?'  # one program with plain words after it, nothing chained
# Programs that write files by themselves (extras.py): the words that name what they only read, and what fetches from the network
OTHERS = re.compile(r"(?:^|[;&|({\n\"'\\/])\s*(ffmpeg|ffprobe|whisper-cli|pandoc|typst|magick|duckdb)(\.exe)?[\"']?(?=\s|$)", re.I)
HANDS = re.compile(r"\bhands(\.exe|\.py|-app)\b|\b(import|from)\s+hands\b|\bscreen\.json\b", re.I)  # screen control is started by the user on the page, never by him
INTO = re.compile(r"\|&?\s*(?:(?:env|exec|command|xargs)\s+)*(?:\S*[\\/])?(?:(?:ba|z|da|k)?sh|cmd|powershell|pwsh|iex|Invoke-Expression)(?:\.exe)?(?=[\s;&|)]|$)|\|&?\s*(?:python\d*|py|node)(?:\.exe)?\s*-?\s*(?=[;&|)\r\n]|$)", re.I)  # words from somewhere else run as commands
LOCAL = re.compile(r"\b809[056]\b|\bnode(\.exe)?\b.*(\s-e\b|\s-p\b|--eval|--print).*(\bfetch\b|\bhttps?\b|\bnet\b|\btls\b|WebSocket)", re.I | re.S)  # his own page and engine, and the network by way of node
INPUT = re.compile(r"SendInput|mouse_event|keybd_event|SetCursorPos|SendKeys|SetWindowsHookEx|\b(pyautogui|pynput|pywinauto|uiautomation|autohotkey)\b|InvokePattern|UIAutomationClient", re.I)  # nor does his own code press keys or the mouse
READS = re.compile(r"(?<=\s)-(i|f|m)\s+(\"[^\"]*\"|'[^']*'|\S+)")
FETCH = re.compile(r"\b(https?|ftps?|sftp|rtmps?|rtsp|rtp|tcp|udp|tls|srt|s3|smb):|\bhttpfs\b|\binstall\b", re.I)
PATHS = re.compile(r"(?<![\w])[A-Za-z]:[\\/][^\s'\";|,)\]}]*|\\\\\w[\w.$-]*\\[^\s'\";|]*|(?:^|[\s'\"(=>])/(?!dev/null)[A-Za-z][^\s'\";|]*")
QUOTED = re.compile(r"(['\"])((?:[A-Za-z]:[\\/]|/[A-Za-z]/)[^'\"\r\n;|<>]*)\1")  # one path in quotes, which may hold spaces
SCRIPTS = re.compile(r"(['\"])([^'\"\r\n]+\.py)\1|([^\s'\"]+\.py)\b")
ESCAPES = re.compile(r"\.\.[\\/]|(?:^|[\s'\"(=])\.\.(?:$|[\s'\");|&])|~[\\/]|\$env:|\$\{?(HOME|USERPROFILE|APPDATA|LOCALAPPDATA)|%USERPROFILE%|%APPDATA%|expanduser|Path\.home", re.I)


def desk(s):
    """His own folder for chores that belong to no project: settings "chores", else in Documents."""
    return s.get("chores") or os.path.join(HOME, "Documents", "The Nightwatch")


def settings(chore=os.environ.get("QWEN_CHORE") == "1"):
    """{"project": folder, "folders": [{"path": ..., "write": bool}]}; without a project nothing may run.
    During a chore his own folder takes the project's place, and the project is only for reading."""
    with open(os.path.join(DATA, "settings.json"), encoding="utf-8-sig") as f:
        s = json.load(f)
    if not os.path.isabs(s["project"]) or not os.path.isdir(s["project"]):
        raise ValueError("the project folder is missing")
    PROTECTED.extend(x for x in s.get("never", []) if isinstance(x, str) and os.path.isabs(x) and x not in PROTECTED)
    s["folders"] = [x for x in s.get("folders", []) if isinstance(x, dict) and isinstance(x.get("path"), str)]
    if chore:
        s = {k: v for k, v in s.items() if k not in ("check", "before", "rules")}
        s.update(chore=True, folders=[{"path": s["project"], "write": False}] + s["folders"], project=desk(s))
        if not os.path.isdir(s["project"]):
            raise ValueError("the folder for chores is missing")
    return s


def real(path):
    """The true place of a path: '..', links and junctions resolved, case folded."""
    p = path.strip("'\"")
    if re.match(r"/[a-z](/|$)", p, re.I):  # /c/Users/... as bash writes it
        p = p[1] + ":\\" + p[3:]
    return os.path.normcase(os.path.realpath(p))


def under(path, base):
    base = real(base).rstrip("\\/")
    return path == base or path.startswith(base + os.sep)


KEYS = re.compile(r"phone-(key|url)|phone[-_.]?\*", re.I)  # the phone page's secret: who has it can steer him from the network


def secret(path):
    return any(part.rstrip(". ") in SECRET for part in path.split(os.sep))


def protected(path, project):
    p = real(path)
    return secret(p) or ".git" in p.split(os.sep) or not under(p, project) and not under(p, TOOLS) and not under(p, NOTES) and any(under(p, x) for x in PROTECTED)


def writable(path, s):
    p = real(path)
    return not protected(p, s["project"]) and (under(p, s["project"]) or under(p, TOOLS) or under(p, NOTES) or any(x.get("write") is True and under(p, x["path"]) for x in s["folders"]))


def readable(path, s):
    p = real(path)
    return not secret(p) and any(under(p, x) for x in [s["project"], TOOLS, NOTES, os.path.join(DATA, "pictures"), os.path.join(DATA, "files"), os.path.join(DATA, "archive")] + [x["path"] for x in s["folders"]])  # pictures: from the user


def outside(text, s):
    """Absolute paths in text he may not write to, and ways out of the project ('..', home, environment)."""
    bad = []

    def whole(m):
        if re.search(r"\s([A-Za-z]:[\\/]|[\\/])", m[2]):  # more than one path in it: judged one by one below
            return m[0]
        if not writable(m[2], s):
            bad.append(m[2])
        return " "
    rest = QUOTED.sub(whole, text)
    return bad + [p.strip() for p in PATHS.findall(rest) if not writable(p.lstrip(" \t\n'\"(=>"), s)] + [m[0] for m in ESCAPES.finditer(text)]


def script(command, s):
    """The code a python command runs (-c, or every script file it names)."""
    m = re.search(r"-c\s+(['\"])(.*)\1", command, re.S)
    if m:
        return m[2]
    code = []
    for m in SCRIPTS.finditer(command):
        path = os.path.join(s["project"], (m[2] or m[3]).strip())
        if real(path) in [real(os.path.join(APP, "app", x + ".py")) for x in ("web", "memory", "access", "picture", "media", "speak", "tryout", "port")]:
            continue  # the program's own helpers for him; they have their fences in themselves
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                code.append(f.read())
        except (OSError, ValueError):
            pass
    return "\n".join(code)


QUOTE = re.compile(r""""(?:\\.|[^"\\])*"|'[^']*'""")
WORDS_ONLY = re.compile(r"(?:(?:^|[;&|(\n])\s*(?:grep|rg)(?:\s+-[\w-]+(?:=\w+)?)*\s+|\s--(?:pretty|format|batch-check)=(?:format:)?)$")
NOTE = re.compile(r"""\A(\s*(?:cd\s+(?:"[^"$`\n]*"|'[^'\n]*'|[^\s;&|]+)\s*&&\s*)?cat\s+>>?\s*(?:"[^"$`\n]+"|'[^'\n]+'|[^\s;&|<>]+)\s*<<-?\s*'(\w+)'[ \t]*\n)(?:.*?\n)??\2[ \t]*(?=\r?\n|\Z)""", re.S)


def bare(command):
    """A bash command without what is only words in it: the text of a note, a search pattern, git's output format."""
    command = NOTE.sub(lambda m: m[1] + m[2], command.replace("\r\n", "\n"))
    if "<<" in command:
        return command
    out, end = "", 0
    for m in QUOTE.finditer(command):  # left to right, so quotes pair as the shell pairs them
        before = command[end:m.start()]
        data = WORDS_ONLY.search(out + before) and not (m[0][0] == '"' and ("$" in m[0] or "`" in m[0]))
        out, end = out + before + ("x" if data else m[0]), m.end()
    return out + command[end:]


def why_not(tool, data, s):
    """None when the step may run, else the reason it may not."""
    if tool in ("edit", "write"):
        path = data.get("path")
        if os.environ.get("QWEN_OUTSIDE") and isinstance(path, str) and under(real(os.path.join(s["project"], path)), TOOLS):
            return NOT_THEIRS
        if isinstance(path, str) and path and writable(os.path.join(s["project"], path), s):
            return None
        return "You may only write inside the project (%s) and the folders the user made writable." % s["project"]
    if tool in ("read", "grep", "find", "ls"):
        path = os.path.join(s["project"], data.get("path") or ".")
        return None if readable(path, s) else "You may read only the project and the folders the user gave you; not %s." % path
    if tool not in ("bash", "powershell"):
        return "The tool %s is not allowed here." % tool
    command = data.get("command")
    if not isinstance(command, str):
        return "No command given."
    if os.environ.get("QWEN_OUTSIDE"):  # the checks below judge a command by its words, which a stranger could disguise: so only the web look-up
        c = command.strip()
        looks = WEB.fullmatch(c) or TALK.fullmatch(c) and re.match(r'python(?: -[IB])* "?[^"]*web\.py"? ', c, re.I)
        return None if looks else NOT_THEIRS
    if WEB.fullmatch(command.strip()) or MEMORY.fullmatch(command.strip()) or FOLDER.fullmatch(command.strip()) or POWER.fullmatch(command.strip()) or PICTURE.fullmatch(command.strip()) or MEDIA.fullmatch(command.strip()) or TALK.fullmatch(command.strip()) or TRYOUT.fullmatch(command.strip()) or PORT.fullmatch(command.strip()):  # its words are only words: 'format' in a search is no command
        return None
    if any(re.fullmatch(PLAIN % re.escape(p) + SHORT, command.strip(), re.I) for p in s.get("programs", []) if isinstance(p, str) and os.path.isabs(p) and not writable(p, s)):
        return None  # a script the user trusts it with; one it could rewrite itself does not count
    said = bare(command) if tool == "bash" else command
    if NEVER.search(said):
        return "Never allowed for you: pushing, installing, downloading, stopping programs, system settings, or git commands that throw history away. To try out a page, a game or a server you wrote, use tryout.py: it starts and stops it for you."
    if HANDS.search(command) or INPUT.search(command):
        return "Only the user starts screen control, on the page. You may not press keys, move the mouse or work windows by other means."
    if KEYS.search(command) or re.search(r"\b(python|py)\b", command, re.I) and KEYS.search(script(command, s)):
        return "The key of the phone page is the user's alone."
    if INTO.search(command):
        return "Never feed text into a shell or an interpreter. Write a script file and run that."
    if LOCAL.search(command):
        return "Your own page is for the user alone, and your own code may not use the network."
    if OTHERS.search(command):
        if FETCH.search(command):
            return "These programs may not use the network."
        given = lambda p: readable(p, s) or real(p) == real(os.path.join(APP, "programs", "whisper", "model.bin"))
        rest = READS.sub(lambda m: "" if given(os.path.join(s["project"], m[2].strip("'\""))) else m[0], command)
        if outside(rest, s):
            return "This program may save only inside the project (%s), and be given other files only with -i. Read them with Python, or ask the user to make their folder writable." % ", ".join(outside(rest, s)[:3])
    if CHANGES.search(said) and outside(said, s):
        return "That would change something outside the project (%s). Work only inside it." % ", ".join(outside(said, s)[:3])
    if re.search(r"\b(python|py)\b", command, re.I):
        own = re.search(r"\s-c\s", command) or os.path.normcase(TOOLS) in os.path.normcase(command.replace("/", "\\"))
        if own and NET.search(re.sub(r";\s*", "\n", script(command, s))):
            return "Your own code may not use the network, nor fetch from localhost. To look something up, use web.py; to try out a page, a game or a server you wrote, use tryout.py, as your instructions say."
        if LOCAL.search(script(command, s)):
            return "Your own page and engine are not for your scripts."
        if INPUT.search(script(command, s)) or HANDS.search(script(command, s)):
            return "Your script may not press keys or move the mouse of the user's PC."
        bad = [line.strip() for line in script(command, s).splitlines() if WRITES.search(line) and outside(line, s)]
        if bad:
            return "Your script writes or deletes outside the project: %s" % bad[0][:150]
    return None


def check():
    import subprocess
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        mine, ro, rw = (os.path.join(d, x) for x in ("Project", "ro", "rw"))
        for x in (mine, ro, rw):
            os.mkdir(x)
        s = {"project": mine, "folders": [{"path": ro, "write": False}, {"path": rw, "write": True}, {"path": HOME, "write": True}, {"path": APP, "write": True}]}
        narrow = dict(s, folders=s["folders"][:2])
        # HOME is writable in s, so the test folders beside the project are judged with the narrow settings
        ok = lambda tool, s=narrow, **data: why_not(tool, data, s) is None
        PROTECTED.remove(os.path.join(HOME, "AppData"))  # the test folders live in Temp
        try:
            assert ok("write", path="a.txt") and ok("edit", path=mine.upper() + "\\A.TXT") and ok("write", path=rw + "\\a") and ok("read", path=ro + "\\a") and ok("ls")
            for p in (ro + "\\a", "..\\ro\\a", rw + "\\..\\ro\\a", d + "\\x", "", None):
                assert not ok("write", path=p) and not ok("edit", path=p), p
            for c in ('cat "%s\\phone-key.txt"' % DATA, "python -c \"print(open(r'x\\phone-url.txt').read())\"", "type x\\phone*"):
                assert not ok("bash", command=c) and not ok("powershell", command=c), c
            for p in (WIN + "Windows\\x", APP + "\\app\\guard.py", DATA + "\\settings.json", os.path.join(HOME, ".ssh", "x"), ".ssh\\x"):
                assert not ok("write", s, path=p) and not ok("write", path=p), p  # also when the user made it writable
            for p in (d + "\\x", "..\\x", WIN + "Windows\\win.ini"):
                assert not ok("read", path=p) and not ok("grep", path=p, pattern="x"), p
            assert ok("write", path=NOTES + "\\notes.md") and ok("read", path=NOTES + "\\notes.md") and not ok("write", path=NOTES + "\\..\\jobs.txt")
            assert ok("write", path=TOOLS + "\\a.py") and ok("read", path=TOOLS + "\\a.py") and ok("bash", command='python "%s\\a.py" x > "%s\\b.txt"' % (TOOLS, TOOLS))
            assert not ok("write", path=TOOLS + "\\..\\settings.json") and not ok("write", path=TOOLS + "\\.git\\hooks\\pre-commit") and not ok("write", path=".git\\hooks\\pre-commit")
            assert ok("read", path=DATA + "\\pictures\\1.jpg") and not ok("write", s, path=DATA + "\\pictures\\1.jpg") and not ok("read", path=DATA + "\\settings.json")
            assert not ok("read", s, path=os.path.join(HOME, ".ssh", "id_rsa")) and not ok("task", prompt="x") and not ok("bash") and not ok("Write", path="a.txt")
            bash = "/" + ro[0].lower() + ro[2:].replace("\\", "/")
            for c in ("rm -rf " + bash, "echo x >" + bash + "/a", "echo x > C:\\a.txt", "cd ..; rm -r ro", "cp x ~/y", "cp x $HOME/y", "sed -i s/a/b/ " + bash + "/a", "touch " + bash + "/b",
                      "git push", "git -C x push origin", "git --no-pager -c a=b push","git reset --hard HEAD~3", "git clean -fdx", "pip install x", "curl http://x", "taskkill /F /IM x.exe", "format D:", "schtasks /create /tn x /tr notepad /sc once /st 02:00", "schtasks.exe /run /tn x", "Register-ScheduledTask -TaskName x", "shutdown /s /t 60",
                      "python -c \"import shutil; shutil.rmtree(r'%s')\"" % ro):
                assert not ok("bash", command=c) and not ok("powershell", command=c), c
            for c in ('python -c "import urllib.request as u; u.urlopen(1)"', "python -c 'import os;from http import client'", "certutil -urlcache -f http://x y", "(New-Object Net.WebClient).DownloadFile(1,2)"):
                assert not ok("bash", command=c) and not ok("powershell", command=c), c
            for c in ("ffmpeg -nostdin -y -i a.mp4 -ss 5 b.mp4", 'ffmpeg -y -i "%s\\my a.mp4" b.mp4' % ro, 'whisper-cli -m "%s" -f a.wav -osrt -of a' % os.path.join(APP, "programs", "whisper", "model.bin"),
                      "pandoc a.md -o a.docx", "duckdb -c \"select * from 'a.csv'\"", "magick a.png -resize 50% b.png", "ffmpeg -i a.mp4 " + rw + "\\b.mp4", "git log --grep ffmpeg"):
                assert ok("bash", command=c) and ok("powershell", command=c), c
            for c in ("ffmpeg -i a.mp4 " + ro + "\\b.mp4", "ffmpeg -i a.mp4 " + bash + "/b.mp4", "ls; ffmpeg.exe -i a.mp4 C:\\b.mp4", "ffmpeg -i https://x.com/a b.mp4", "ffmpeg -i a.mp4 -f mpegts tcp://1.2.3.4:5", "pandoc a.md -o ../a.docx",
                      "ffmpeg -i C:\\Windows\\win.ini b.txt", "& '" + APP + "\\programs\\ffmpeg\\ffmpeg.exe' -i a D:\\b", "duckdb -c \"copy t to '" + ro + "\\b.csv'\"", "duckdb -c 'INSTALL httpfs'", "magick a.png " + ro + "\\a.png"):
                assert not ok("bash", command=c) and not ok("powershell", command=c), c
            assert ok("bash", command='python "%s" search vita theme format' % os.path.join(APP, "app", "web.py"))
            port = 'python "%s" ' % os.path.join(APP, "app", "port.py")
            assert ok("bash", command=port + 'find "C:\\Program Files (x86)\\a b.map" text kill') and ok("bash", command=port + "guide")
            assert not ok("bash", command=port + "peek a 0 | sh") and not ok("bash", command=port + 'strings "$(shutdown /s)"') and not ok("bash", command=port + "guide; shutdown /s")
            assert ok("bash", command='python "%s" ask wide "a dog, kill the lights"' % os.path.join(APP, "app", "picture.py")) and not ok("bash", command='python "%s" ask x | sh' % os.path.join(APP, "app", "picture.py"))
            assert ok("bash", command='python "%s" archive 1-0.jpg "my dog"' % os.path.join(APP, "app", "media.py")) and not ok("bash", command='python "%s" archive 1-0.jpg > x' % os.path.join(APP, "app", "media.py"))
            assert ok("bash", command='python "%s" add "likes to format things"' % os.path.join(APP, "app", "memory.py")) and not ok("bash", command='python "%s" add x; git push' % os.path.join(APP, "app", "memory.py"))
            asks = 'python "%s" ask read "C:\\Program Files (x86)\\Game" to look at the maps' % os.path.join(APP, "app", "access.py")
            assert ok("bash", command=asks) and not ok("bash", command=asks + "; git push") and not ok("bash", command=asks.replace("Game", "$(git push)"))
            assert ok("bash", command='python "%s" open project' % os.path.join(APP, "app", "memory.py")) and not ok("bash", command='python "%s" open project; git push' % os.path.join(APP, "app", "memory.py"))
            note = 'cat >> "%s\\notes.md" << \'EOF\'\n' % NOTES  # words that are only words
            for c in ('cd %s && grep -in "scifi" a.md | grep -iE "walk|move|path"' % bash, "cd %s && grep -n 'a\\|cp' a.md" % bash,
                      "cd %s && git log --pretty='%%an <%%ae>' | sort -u" % bash, "git log --pretty=format:'C %h' -3", "python -c \"print('{}'.format(1))\"",
                      note + "move %s, git push, format:\nEOF\n" % bash):
                assert ok("bash", command=c), c
            for c in ('cd %s && grep x "a|b" ; rm a' % bash, 'bash -c "rm %s/a"' % bash, 'grep "$(rm %s/a)" x' % bash, 'echo "a; grep " ; rm %s/x ""' % bash,
                      note + "x\nEOF\nrm %s/a" % bash, note.replace("'EOF'", "EOF") + "$(git push)\nEOF\n", 'bash << \'EOF\'\nrm %s/a\nEOF\n' % bash,
                      "git log --pretty=format:x > %s/a" % bash, "format D:", "cmd /c format C: /q"):
                assert not ok("bash", command=c), c
            was, globals()["DATA"] = DATA, os.path.join(d, "chore-data")
            os.makedirs(os.path.join(d, "desk"))
            os.makedirs(DATA)
            with open(os.path.join(DATA, "settings.json"), "w", encoding="utf-8") as f:
                json.dump({"project": mine, "chores": os.path.join(d, "desk"), "rules": ["x"], "check": "x"}, f)
            c = settings(True)
            assert writable(os.path.join(d, "desk", "a.txt"), c) and not writable(os.path.join(mine, "a.txt"), c) and readable(os.path.join(mine, "a.txt"), c) and "rules" not in c and "check" not in c and settings(False)["project"] == mine
            globals()["DATA"] = was
            for c in ("; format D:", " && git push", " $(git push)", " | curl x", "\ngit push"):
                assert not ok("bash", command='python "%s" search x' % os.path.join(APP, "app", "web.py") + c), c
            tool = os.path.join(ro, "emulator.py")
            with open(tool, "w") as f:
                f.write("import shutil; shutil.rmtree(r'%s\\old')\n" % d)
            use = dict(narrow, programs=[tool, os.path.join(rw, "own.py"), "relative.py"])
            assert ok("bash", use, command='python -I "%s" start a40' % tool) and ok("powershell", use, command="python %s" % tool) and not ok("bash", command="python %s start" % tool)
            for c in (" 2>&1 | head -40", " start a40 2>&1", " | tail -n 5", " log | Select-Object -First 9"):
                assert ok("bash", use, command='python -I "%s"' % tool + c), c
            for c in (" | head -4; git push", " 2>&1 | head -4 > C:\\a.txt", " | head -4 | sh", "; git push", " | curl x", " > C:\\a.txt", "\ngit push", " $(git push)"):
                assert not ok("bash", use, command="python %s" % tool + c), c
            with open(os.path.join(rw, "own.py"), "w") as f:
                f.write("open(r'%s\\a', 'w')\n" % ro)
            assert not ok("bash", use, command="python %s" % os.path.join(rw, "own.py"))  # it could have written that one itself
            assert not ok("bash", command='python "%s" read https://a.com/ > %s/a' % (os.path.join(APP, "app", "web.py"), bash))
            for c in ("rm -rf build", "mkdir -p src/a && echo x > src/a/b.txt", "git commit -m 'clean up, then push'", 'git log -1 --format="%h %s"', "python test.py 2>&1 | tail -3", "ls >/dev/null", "rm " + mine + "\\a.txt"):
                assert ok("bash", command=c) and ok("powershell", command=c), c
            with open(os.path.join(mine, "bad.py"), "w") as f:
                f.write("open(r'%s\\a', 'w')\n" % ro)
            assert not ok("bash", command="python bad.py")
            for c in ("%s\\hands-app\\hands.exe" % DATA, 'python "%s\\app\\hands.py" x' % APP, "python -c 'import pyautogui'", "python -c 'import ctypes; ctypes.windll.user32.SendInput(1)'", "(New-Object -ComObject WScript.Shell).SendKeys('x')", "[W]::mouse_event(2,0,0,0,0)", "echo x > screen.json", "node -e \"fetch('http://127.0.0.1:8095/screen')\"", "node --eval \"require('http')\"", "python -c 'x = 8095'", "python -c 'import hands'"):
                assert not ok("bash", command=c) and not ok("powershell", command=c), c
            me = lambda x, rest: ok("bash", command='python "%s" %s' % (os.path.join(APP, "app", x), rest))
            assert me("memory.py", 'learn "Project 1 (Dig Dug): kill and taskkill are refused, use tryout.py"') and me("web.py", 'search "how to format a date (iso)"') and me("tryout.py", 'page "C:\\x y\\index.html" Right:500 Space wait:1000 click:20,30 shot') and me("tryout.py", "server run.py 8765 /index.html")
            assert ok("bash", command='cd "%s" && python "%s" page index.html wait:500 shot 2>&1 | head -30' % (s["project"].replace("\\", "/"), os.path.join(APP, "app", "tryout.py").replace("\\", "/")))
            assert not ok("bash", command='cd "%s" && python "%s" --no-browser' % (s["project"].replace("\\", "/"), os.path.join(APP, "app", "page.py").replace("\\", "/")))
            assert me("power.py", "off 02:00") and me("power.py", "off now") and me("power.py", "cancel") and not me("power.py", "off now ; kill 1") and not me("power.py", "off now && shutdown /s") and not ok("bash", command="shutdown /s /t 0")
            own = lambda tool, **x: ok(tool, **x)
            os.environ["QWEN_OUTSIDE"] = "1"  # a request of another agent: nothing that is the user's alone
            try:
                for c in ('python -c "print(1)"', "ls", 'echo x > a.txt', "python x.py"):
                    assert not ok("bash", command=c) and not ok("powershell", command=c), c
                assert not me("power.py", "off 02:00") and not me("memory.py", "learn x") and not me("memory.py", 'learn "x"') and not own("write", path=TOOLS + "\\a.py")
                assert me("web.py", "search owls") and me("web.py", 'search "owls (barn)"') and ok("write", path=os.path.join(s["project"], "for_agent.txt")) and ok("read", path="for_agent.txt")
            finally:
                del os.environ["QWEN_OUTSIDE"]
            for c in ("cat a.txt | sh", "cat a.txt | bash -s", "cat a | /bin/sh", "cat a.txt | python", "cat a.txt | python -", "cat a | xargs sh", "Get-Content a.txt | iex"):
                assert not ok("bash", command=c), c
            assert ok("bash", command="cat a.txt | grep sh") and ok("bash", command="cat a.txt | python -c 'print(1)'") and ok("bash", command="ls | sort | head -3")
            for bad in ('learn "x $(taskkill /F)"', 'learn "x `kill 1`"', 'learn "x" ; kill 1', 'learn "x\\" ; kill 1 "'):
                assert not me("memory.py", bad), bad
            for bad in ('page "a.html" ; kill 1', 'page "a.html" | taskkill', "page $(kill 1)", 'page "a.html" Right:5 && kill 1'):
                assert not me("tryout.py", bad), bad
            # folders with a space in the name, as the program's own has
            near, far = os.path.join(mine, "my things"), mine + " two"  # far begins like the project and lies outside it
            for x in (near, far):
                os.mkdir(x)
            for x, code in ((os.path.join(near, "bad.py"), "open(r'%s\\a', 'w')\n" % ro), (os.path.join(near, "good.py"), "open(r'%s\\a', 'w')\n" % near)):
                with open(x, "w") as f:
                    f.write(code)
            assert not ok("bash", command='python "%s\\bad.py"' % near) and not ok("bash", command='python "my things/bad.py" x') and not ok("bash", command='python "%s\\good.py" "%s\\bad.py"' % (near, near)) and ok("bash", command='python "%s\\good.py"' % near)
            for c in ('echo x > "%s\\a.txt"', 'mkdir "%s\\new one"', "rm '%s\\a.txt'", 'ffmpeg -i a.mp4 "%s\\b c.mp4"'):
                assert ok("bash", command=c % near) and not ok("bash", command=c % far) and not ok("bash", command=c % ro), c
            assert not ok("bash", command='cmd /c "%s\\a.cmd > %s\\b"' % (near, ro)) and not ok("bash", command='rm "%s\\a %s\\b"' % (mine, ro)) and not ok("bash", command='rm "%s\\..\\ro\\a"' % mine)
            link = os.path.join(mine, "lnk")  # a junction in the project to a folder that is only for reading
            subprocess.run(["cmd", "/c", "mklink", "/J", link, ro], capture_output=True, check=True)
            try:
                assert not ok("write", path="lnk\\a") and not ok("bash", command="rm %s\\a" % link)
            finally:
                os.rmdir(link)  # removes the junction only, never its target
            # as a program: an answer for a good question, none (so a refusal) for everything else
            env = dict(os.environ, QWEN_DATA=os.path.join(d, "data"))
            ask = lambda text: subprocess.run([sys.executable, "-I", os.path.abspath(__file__)], input=text, capture_output=True, text=True, env=env)
            good = json.dumps({"tool": "write", "input": {"path": "a.txt"}})
            os.mkdir(env["QWEN_DATA"])
            assert ask(good).returncode and not ask(good).stdout  # no settings
            with open(os.path.join(env["QWEN_DATA"], "settings.json"), "w") as f:
                json.dump(narrow, f)
            assert json.loads(ask(good).stdout) == {"allow": True} and ask("{broken").returncode
            assert json.loads(ask(json.dumps({"tool": "write", "input": {"path": WIN + "Windows\\a"}})).stdout)["allow"] is False
        finally:
            PROTECTED.append(os.path.join(HOME, "AppData"))
    print("guard.py OK")


if __name__ == "__main__":
    if sys.argv[1:] == ["--check"]:
        check()
    else:
        sys.stdin.reconfigure(encoding="utf-8")
        event = json.load(sys.stdin)
        reason = why_not(event["tool"], event["input"], settings())
        with open(os.path.join(DATA, "guard.log"), "a", encoding="utf-8") as f:  # so the user can see that it works
            f.write("%s %s %s%s\n" % (time.strftime("%m-%d %H:%M:%S"), "REFUSED" if reason else "ok", event["tool"], " - " + reason[:200] if reason else ""))
        print(json.dumps({"allow": False, "reason": reason} if reason else {"allow": True}))

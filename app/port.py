r"""Looking into a program's files when porting it: reads only what the agent may read, changes nothing.
usage: port.py guide
       port.py peek FILE OFFSET [u8|i8|u16|i16|u32|i32|u64|f32|f64, with "be" behind it for big-endian] [COUNT]
       port.py find FILE text|hex|u16|u32|f32|u32be|f32be VALUE
       port.py strings FILE [WORD]
       port.py compare PICTURE PICTURE
       port.py --check"""
import mmap
import os
import re
import struct
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import guard
import media

TYPES = {"u8": "B", "i8": "b", "u16": "H", "i16": "h", "u32": "I", "i32": "i", "u64": "Q", "f32": "f", "f64": "d"}
MOST = 60  # lines of one answer

GUIDE = """Porting: how to be right

1. The original is the truth. Take every value, text and behaviour from its files or from running it. Never invent one. What cannot be found out: say so, and mark it in the code with "shortcut:".
2. Before you look something up, search the project's notes for it (KNOWHOW.md or what the project uses). After you found it, add one line there: the value, the file, the offset, how you checked it.
3. A new file format: look at its first bytes and its strings, find a value you already know from the game (port.py find), then check your reading on several files. One file is a guess.
4. Numbers: mind the byte order; a field need not lie on a multiple of 4; 0x3F800000 is the number 1.0, so try a field both as integer and as float.
5. One behaviour at a time: read it, port it, try it, compare with the original (port.py compare for pictures), commit.
6. Say what you did not check. "It builds" is not "it works".
7. Keep what the original does, also where you would do it differently.
8. A script for one try goes to your temporary folder; one you will need again goes to your tools folder."""


def allowed(path):
    s = guard.settings()
    full = os.path.join(s["project"], path)
    if not guard.readable(full, s):
        raise ValueError("You may not read %s. Ask the user for that folder." % path)
    return full


def data(path):
    f = open(allowed(path), "rb")
    return mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) if os.fstat(f.fileno()).st_size else b""


def peek(path, offset, kind="", count=""):
    d, at = data(path), int(offset, 0)
    if not 0 <= at < len(d):
        return "The file has %d bytes (0x%X); %s is outside." % (len(d), len(d), offset)
    if not kind:
        rows = []
        for i in range(at, min(len(d), at + (int(count, 0) if count else 128)), 16)[:MOST]:
            b = d[i:i + 16]
            rows.append("%08X  %-47s  %s" % (i, " ".join("%02X" % x for x in b), "".join(chr(x) if 32 <= x < 127 else "." for x in b)))
        return "\n".join(rows)
    order, name = (">", kind[:-2]) if kind.endswith("be") else ("<", kind)
    one = struct.Struct(order + TYPES[name])
    n = min(int(count, 0) if count else 1, MOST, (len(d) - at) // one.size)
    return "\n".join("%08X  %r" % (at + i * one.size, one.unpack_from(d, at + i * one.size)[0]) for i in range(n)) or "Too few bytes left."


def find(path, kind, value):
    d = data(path)
    if kind == "text":
        want = value.encode("utf-8")
    elif kind == "hex":
        want = bytes.fromhex(value)
    else:
        order, name = (">", kind[:-2]) if kind.endswith("be") else ("<", kind)
        want = struct.pack(order + TYPES[name], float(value) if name[0] == "f" else int(value, 0))
    if not want:
        return "Nothing to look for."
    hits, at = [], d.find(want)
    while at >= 0 and len(hits) <= MOST:
        hits.append("0x%X" % at)
        at = d.find(want, at + 1)
    return ("%d or more, the first %d: " % (len(hits), MOST) if len(hits) > MOST else "%d: " % len(hits)) + " ".join(hits[:MOST]) if hits else "Not in the file."


def strings(path, word=""):
    out = []
    for m in re.finditer(rb"[\x20-\x7e]{4,200}", data(path)):
        text = m[0].decode("ascii")
        if word.lower() in text.lower():
            if len(out) == MOST:
                out.append("... more; name a word to narrow it")
                break
            out.append("%08X  %s" % (m.start(), text))
    return "\n".join(out) or "None."


def compare(one, two):
    """A picture with both and, third, where they differ, for the read tool."""
    try:
        from PIL import Image, ImageChops
    except ImportError:
        return 'Not possible: it needs the Python package PIL (add-on "Office files").'
    a, b = (Image.open(allowed(x)).convert("RGB") for x in (one, two))
    note = ""
    if a.size != b.size:
        note, b = " The second was %dx%d and is shown at the size of the first." % b.size, b.resize(a.size)
    d = ImageChops.difference(a, b).convert("L").point(lambda v: 255 if v > 24 else 0)
    share = 100 * d.histogram()[255] / (a.width * a.height)
    marked = a.point(lambda v: v // 3)
    marked.paste((255, 0, 255), (0, 0), d)
    out = Image.new("RGB", (a.width * 3 + 16, a.height), (255, 255, 255))
    for i, x in enumerate((a, b, marked)):
        out.paste(x, (i * (a.width + 8), 0))
    out.thumbnail((1800, 1800))
    os.makedirs(media.TEMP, exist_ok=True)
    path = os.path.join(media.TEMP, "compare-%d.png" % time.time_ns())
    out.save(path)
    return "%.1f %% of the points differ.%s Left the first, middle the second, right the differences in pink. Look at it with your read tool: %s" % (share, note, path.replace("\\", "/"))


def instructions():
    me = os.path.abspath(__file__)
    return """
## Porting and looking into program files

For any port, first run `python "%s" guide` and follow it.
- `python "%s" peek FILE OFFSET [TYPE] [COUNT]`, `find FILE text|hex|u32|f32 VALUE`, `strings FILE [WORD]`, `compare PICTURE PICTURE`. Put paths with spaces in double quotes. They only read.
""" % (me, me)


def check():
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        os.environ.pop("QWEN_CHORE", None)
        guard.DATA, media.TEMP = d, os.path.join(d, "temp")
        project = os.path.join(d, "p")
        os.makedirs(project)
        with open(os.path.join(d, "settings.json"), "w") as f:
            f.write('{"project": "%s"}' % project.replace("\\", "/"))
        with open(os.path.join(project, "a.bin"), "wb") as f:
            f.write(b"HEAD" + struct.pack("<f", 1.5) + struct.pack(">I", 7) + b"\0zombie walk\0")
        with open(os.path.join(project, "empty"), "wb"):
            pass
        assert peek("a.bin", "4", "f32") == "00000004  1.5" and peek("a.bin", "8", "u32be") == "00000008  7" and "48 45 41 44" in peek("a.bin", "0") and "outside" in peek("a.bin", "999")
        assert find("a.bin", "f32", "1.5") == "1: 0x4" and find("a.bin", "text", "zombie") == "1: 0xD" and find("a.bin", "hex", "00000007") == "1: 0x8" and find("empty", "u32", "1") == "Not in the file."
        assert "zombie walk" in strings("a.bin", "ZOMB") and strings("empty") == "None."
        try:
            peek(os.path.join(d, "settings.json"), "0")
            raise AssertionError("read outside the project")
        except ValueError:
            pass
        try:
            from PIL import Image
        except ImportError:
            assert compare("a", "b").startswith("Not possible")
        else:
            Image.new("RGB", (10, 10)).save(os.path.join(project, "1.png"))
            x = Image.new("RGB", (10, 10))
            x.paste((255, 255, 255), (0, 0, 5, 10))
            x.save(os.path.join(project, "2.png"))
            assert compare("1.png", "2.png").startswith("50.0 %")
    assert "guide" in instructions()
    print("port.py OK")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    a = sys.argv[1:]
    commands = {"peek": (peek, 2, 4), "find": (find, 3, 3), "strings": (strings, 1, 2), "compare": (compare, 2, 2)}
    if a == ["--check"]:
        check()
    elif a == ["guide"]:
        print(GUIDE)
    elif a and a[0] in commands and commands[a[0]][1] <= len(a) - 1 <= commands[a[0]][2]:
        try:
            print(commands[a[0]][0](*a[1:]))
        except (OSError, ValueError, KeyError, struct.error) as e:
            print("Not possible: %s" % e)
    else:
        sys.exit(__doc__)

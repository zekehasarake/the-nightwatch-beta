"""Turns a file the user sends into plain text: PDF, Word, Excel, PowerPoint, and everything that is text already.
usage: document.py FILE | document.py --check
shortcut: no pictures out of documents and no reading of scanned pages; both need text recognition (OCR)."""
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
import zipfile

MOST = 2_000_000  # letters


def part(z, name):
    if z.getinfo(name).file_size > 100_000_000:
        raise ValueError("it is too large inside")
    return ET.fromstring(z.read(name))


def own(tag):
    return tag.rsplit("}", 1)[-1]


def paragraphs(root):
    """Word and PowerPoint: a line for each paragraph."""
    out = []
    for p in root.iter():
        if own(p.tag) == "p":
            out.append("".join(x.text or "" if own(x.tag) == "t" else "\t" if own(x.tag) == "tab" else "\n" if own(x.tag) == "br" else "" for x in p.iter()))
    return "\n".join(out)


def numbered(z, pattern):
    return sorted((x for x in z.namelist() if re.fullmatch(pattern, x)), key=lambda x: int(re.search(r"(\d+)\.xml$", x)[1]))


def sheets(z):
    words = []
    if "xl/sharedStrings.xml" in z.namelist():
        words = ["".join(t.text or "" for t in x.iter() if own(t.tag) == "t") for x in part(z, "xl/sharedStrings.xml")]
    names = [x.get("name") for x in part(z, "xl/workbook.xml").iter() if own(x.tag) == "sheet"]
    out = []
    for i, name in enumerate(numbered(z, r"xl/worksheets/sheet\d+\.xml")):
        out.append("== Sheet %s" % (names[i] if i < len(names) else i + 1))
        for row in part(z, name).iter():
            if own(row.tag) != "row":
                continue
            cells = []
            for c in row:
                value = next((x.text or "" for x in c if own(x.tag) == "v"), "")
                if c.get("t") == "s" and value.isdigit():
                    value = words[int(value)]
                elif c.get("t") == "inlineStr":
                    value = "".join(x.text or "" for x in c.iter() if own(x.tag) == "t")
                if value:
                    cells.append("%s=%s" % (c.get("r"), value))
            if cells:
                out.append("\t".join(cells))
    return "\n".join(out)


def pdf(raw):
    tool = shutil.which("pdftotext")
    if not tool and shutil.which("git"):  # Git for Windows brings it along
        for up in (("..", ".."), ("..",)):
            for folder in ("mingw64", os.path.join("current", "mingw64"), os.path.join("apps", "git", "current", "mingw64")):
                p = os.path.join(os.path.dirname(shutil.which("git")), *up, folder, "bin", "pdftotext.exe")
                tool = tool or (p if os.path.isfile(p) else None)
    if not tool:
        raise ValueError("pdftotext is missing (it comes with Git for Windows)")
    with tempfile.TemporaryDirectory() as d:
        with open(os.path.join(d, "a.pdf"), "wb") as f:
            f.write(raw)
        r = subprocess.run([tool, "-layout", "-enc", "UTF-8", "a.pdf", "a.txt"], cwd=d, capture_output=True, stdin=subprocess.DEVNULL, timeout=60, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if r.returncode or not os.path.exists(os.path.join(d, "a.txt")):
            raise ValueError("it cannot be opened (a password, or damaged)")
        with open(os.path.join(d, "a.txt"), encoding="utf-8", errors="replace") as f:
            return f.read().replace("\f", "\n--- next page ---\n")


def text(name, raw):
    """The file's text; ValueError says why there is none."""
    end = os.path.splitext(name)[1].lower()
    try:
        if raw.startswith(b"%PDF"):
            out = pdf(raw)
        elif raw.startswith(b"PK") and end in (".docx", ".xlsx", ".xlsm", ".pptx"):
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                out = paragraphs(part(z, "word/document.xml")) if end == ".docx" else sheets(z) if end != ".pptx" else "\n".join(
                    "== Slide %d\n%s" % (i, paragraphs(part(z, x))) for i, x in enumerate(numbered(z, r"ppt/slides/slide\d+\.xml"), 1))
        elif raw.startswith((b"\xff\xfe", b"\xfe\xff")):
            out = raw.decode("utf-16")
        elif b"\0" in raw[:100000]:
            raise ValueError("this kind of file cannot be read; PDF, Word, Excel, PowerPoint and text can")
        else:
            try:
                out = raw.decode("utf-8-sig")
            except UnicodeDecodeError:
                out = raw.decode("cp1252", "replace")
    except (KeyError, IndexError, zipfile.BadZipFile, ET.ParseError, RuntimeError, UnicodeError, OSError, subprocess.TimeoutExpired):
        raise ValueError("it is damaged or not what its name says")
    if not re.search(r"\w", out.replace("next page", "")):
        raise ValueError("there is no text in it (perhaps scanned pages: send them as pictures)")
    return out[:MOST]


def check():
    def pack(**files):
        b = io.BytesIO()
        with zipfile.ZipFile(b, "w") as z:
            for k, v in files.items():
                z.writestr(k.replace("__", "/") + ".xml", v)
        return b.getvalue()
    assert text("a.docx", pack(word__document='<w:d xmlns:w="u"><w:p><w:r><w:t>one</w:t><w:tab/><w:t>two</w:t></w:r></w:p><w:p><w:r><w:t>three</w:t></w:r></w:p></w:d>')) == "one\ttwo\nthree"
    book = pack(xl__workbook='<w><sheets><sheet name="Costs"/></sheets></w>', xl__sharedStrings="<s><si><t>rent</t></si></s>",
                xl__worksheets__sheet1='<w><row><c r="A1" t="s"><v>0</v></c><c r="B1"><v>12.5</v></c></row></w>')
    assert text("a.xlsx", book) == "== Sheet Costs\nA1=rent\tB1=12.5"
    assert "== Slide 1\nhi" in text("a.pptx", pack(ppt__slides__slide1="<p><p><t>hi</t></p></p>")) and text("a.csv", b"a;\xe4") == "a;\u00e4"
    body = b"BT /F1 12 Tf 20 100 Td (Hello paper) Tj ET"
    page = b"%%PDF-1.4\n1 0 obj<</Type/Catalog/Pages 2 0 R>>endobj\n2 0 obj<</Type/Pages/Kids[3 0 R]/Count 1>>endobj\n3 0 obj<</Type/Page/Parent 2 0 R/MediaBox[0 0 200 200]/Contents 4 0 R/Resources<</Font<</F1<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>>>>>>>endobj\n4 0 obj<</Length %d>>stream\n%s\nendstream endobj\ntrailer<</Root 1 0 R>>\n" % (len(body), body)
    assert "Hello paper" in text("a.pdf", page)
    for name, raw in (("a.docx", b"PK no"), ("a.exe", b"MZ\0\0"), ("a.pdf", b"%PDF nothing"), ("a.txt", b"  "), ("a.docx", pack(other="<a/>"))):
        try:
            text(name, raw)
            assert False, name
        except ValueError:
            pass
    print("document.py OK")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if sys.argv[1:] == ["--check"]:
        check()
    elif len(sys.argv) == 2:
        with open(sys.argv[1], "rb") as f:
            print(text(sys.argv[1], f.read()))
    else:
        sys.exit(__doc__)

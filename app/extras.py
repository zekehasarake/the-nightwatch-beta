"""The extra programs the installer may have put into "programs": makes them callable by name and tells the agent which are there."""
import glob
import importlib.util
import os
import sys

import guard

PROGRAMS = os.path.join(guard.APP, "programs")
PACKAGES = os.path.join(PROGRAMS, "packages")  # Python packages that came as an add-on
WHISPER = os.path.join(PROGRAMS, "whisper", "model.bin")
TOOLS = {  # guard.py judges these by name (OTHERS): a new one that writes files must be added there too
    "ffmpeg": "ffmpeg and ffprobe: cut, join, convert and shrink video and sound. Always add -nostdin -y, and look at the result with ffprobe",
    "whisper-cli": 'whisper-cli: speech to text. First make sound of 16 kHz with ffmpeg (-ar 16000 -ac 1 x.wav), then: whisper-cli -m "%s" -f x.wav -l auto -osrt -of x' % WHISPER,
    "pandoc": "pandoc: turn Word, Markdown, HTML, EPUB and more into one another; PDF with --pdf-engine=typst",
    "typst": "typst: compile a .typ text into a well set PDF (typst compile a.typ a.pdf)",
    "magick": "magick: resize, crop, convert and stamp pictures, also many at once",
    "duckdb": 'duckdb: SQL on CSV, Excel and Parquet files: duckdb -c "select ... from \'a.csv\'"',
    "node": "node: run JavaScript. npm install is not allowed",
}


def found():
    r = {}
    for name in TOOLS:
        hits = [x for depth in ("", "*", "*/*") for x in glob.glob(os.path.join(PROGRAMS, "*", depth, name + ".exe")) if "comfyui" not in x.lower()]
        if hits:
            r[name] = os.path.dirname(os.path.abspath(hits[0]))
    return r


def on_path():
    """For this program and all it starts, also again after an add-on came. Git and Python only where the installer brought them."""
    if os.path.isdir(PACKAGES) and PACKAGES not in sys.path:
        sys.path.append(PACKAGES)
        os.environ["PYTHONPATH"] = os.pathsep.join(x for x in (os.environ.get("PYTHONPATH"), PACKAGES) if x)
        importlib.invalidate_caches()
    os.environ.setdefault("MPLBACKEND", "Agg")  # charts go into files, never into a window nobody sees
    folders = [os.path.join(PROGRAMS, *x) for x in (("python", "tools"), ("git", "cmd"), ("git", "bin"))]
    folders = [x for x in folders if os.path.isdir(x)] + list(dict.fromkeys(found().values()))
    old = os.environ.get("PATH", "")
    os.environ["PATH"] = os.pathsep.join([x for x in folders if x not in old.split(os.pathsep)] + [old])


def instructions():
    import speak
    lines = ["- " + TOOLS[x] + "." for x in found() if x != "whisper-cli" or os.path.exists(WHISPER)]
    if all(importlib.util.find_spec(x) for x in ("docx", "openpyxl", "pptx", "pypdf")):
        lines.append("- Python packages docx, openpyxl, xlsxwriter, pptx, pypdf and PIL: make and change Word, Excel, PowerPoint and PDF files and pictures.")
    if importlib.util.find_spec("pypdfium2"):
        lines.append("- Python package pypdfium2: turns PDF pages into pictures. A PDF without text in it is a scan: pypdfium2.PdfDocument(path)[0].render(scale=2).to_pil().save('page-1.png'), then look at the picture with your read tool, page by page. Copy figures exactly and name what you cannot read.")
    if all(importlib.util.find_spec(x) for x in ("pandas", "matplotlib")):
        lines.append("- Python packages pandas, numpy and matplotlib: work out figures and draw charts. Save a chart with savefig (never show), then look at it with your read tool before you hand it over.")
    if speak.ready():
        lines.append(speak.instructions())
    return "\n## Programs for files\n\nOn this PC you can call these by name. They may save only where you may write, and take nothing from the network. Never change a user's original: write a new file beside it.\n" + "\n".join(lines) + "\n" if lines else ""

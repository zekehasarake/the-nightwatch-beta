"""Builds the installer into installer\\out (not in git): python installer\\build.py. It holds the program itself; everything else it downloads."""
import os
import subprocess
import sys
import zipfile
HERE = os.path.dirname(os.path.abspath(__file__))
APP, OUT = os.path.dirname(HERE), os.path.join(HERE, "out")
NET = os.path.join(os.environ["WINDIR"], r"Microsoft.NET\Framework64\v4.0.30319")
os.makedirs(OUT, exist_ok=True)
with zipfile.ZipFile(os.path.join(OUT, "app.zip"), "w", zipfile.ZIP_DEFLATED) as z:
    for top in ("app", "agent"):
        for folder, _, names in os.walk(os.path.join(APP, top)):
            for n in names:
                if "__pycache__" not in folder and os.path.basename(folder) != "test":
                    z.write(os.path.join(folder, n), os.path.relpath(os.path.join(folder, n), APP))
    for n in ("README.md", "GUIDE.md", "LICENSES.md", "LICENSE.md", "Apache-2.0.txt", "installer/parts.json"):
        z.write(os.path.join(APP, n), n)
exe = os.path.join(OUT, "The Nightwatch Setup.exe")
r = subprocess.run([os.path.join(NET, "csc.exe"), "/nologo", "/target:winexe", "/platform:x64", "/optimize", "/out:" + exe, "/win32icon:" + os.path.join(APP, "app", "icon.ico"),
                    *("/r:%s.dll" % x for x in ("System", "System.Core", "System.Drawing", "System.Windows.Forms", "System.Web.Extensions", "System.IO.Compression", "System.IO.Compression.FileSystem", "Microsoft.CSharp")),
                    *("/resource:%s,%s" % (p, os.path.basename(p)) for p in (os.path.join(OUT, "app.zip"), os.path.join(HERE, "parts.json"), os.path.join(APP, "app", "icon.png"), os.path.join(APP, "app", "icon.ico"))),
                    os.path.join(HERE, "setup.cs")], capture_output=True, text=True)
if r.returncode:
    sys.exit(r.stdout)
log = os.path.join(OUT, "check.txt")
if os.path.exists(log):
    os.remove(log)
subprocess.run([exe, "/check", log], timeout=60)
said = open(log, encoding="utf-8").read()
print(said, "-", exe, os.path.getsize(exe) // 1024, "KB")
sys.exit(said != "setup OK")

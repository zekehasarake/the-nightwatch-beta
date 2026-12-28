// The installer: looks at the PC, picks the model for it, offers extras, downloads every part from its maker, checks each by its checksum,
// then measures a few settings on this very PC and keeps the fastest. No admin rights. Built by build.py with the C# 5 compiler of Windows.
// setup.exe | /uninstall DIR [/quiet:LOG] [/data] | /check LOG | /quiet LOG DIR [/from:FOLDER] [/model:KEY] [/extras:a,b] [/language:de] [/project:DIR] [/notune] [/noshortcuts]
// /smi:FILE asks another program than nvidia-smi.exe for the card, to try what happens when it does not answer
using System;
using System.Collections;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Globalization;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Net;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using Microsoft.Win32;

[assembly: AssemblyTitle("The Nightwatch Setup")]
[assembly: AssemblyProduct("The Nightwatch")]

class Part { public string url, sha, to, kind; public long size; public string Name { get { return Path.GetFileName(new Uri(url).LocalPath); } } }
class Model { public string key, name, eyes, main; public double need; public int context; public bool moe; public List<Part> files; }
class Extra { public string key, name, text; public List<Part> files; }
class Language { public string key, name, english; }
class Parts { public List<Language> languages; public List<Part> @base; public Dictionary<string, List<Part>> engine; public List<Model> models; public List<Extra> extras; }

class Pc
{
    public string cpu = "", gpu = ""; public int threads = Environment.ProcessorCount; public double ram, vram; public bool nvidia; public int driver;
    public string asleep = "";  // an Nvidia card Windows knows, but which does not answer: laptops switch it off to save power

    [StructLayout(LayoutKind.Sequential)] class Memory { public uint length = 64, load; public ulong total, free, a, b, c, d, e; }
    [DllImport("kernel32.dll")] static extern bool GlobalMemoryStatusEx([In, Out] Memory m);

    public static Pc Look(string smi = null)
    {
        Pc p = new Pc(); Memory m = new Memory(); GlobalMemoryStatusEx(m); p.ram = m.total / 1073741824.0;
        p.cpu = Convert.ToString(Registry.GetValue(@"HKEY_LOCAL_MACHINE\HARDWARE\DESCRIPTION\System\CentralProcessor\0", "ProcessorNameString", "")).Trim();
        using (RegistryKey k = Registry.LocalMachine.OpenSubKey(@"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"))
            foreach (string n in k == null ? new string[0] : k.GetSubKeyNames())
                try
                {
                    using (RegistryKey c = k.OpenSubKey(n))
                    {
                        string desc = Convert.ToString(c.GetValue("DriverDesc")); if (desc.IndexOf("NVIDIA", StringComparison.OrdinalIgnoreCase) >= 0) p.asleep = desc;
                        object v = c.GetValue("HardwareInformation.qwMemorySize"); double gb = v is long ? (long)v / 1073741824.0 : 0;
                        if (gb > p.vram || p.gpu == "" && c.GetValue("DriverDesc") != null) { p.vram = Math.Max(gb, p.vram); p.gpu = Convert.ToString(c.GetValue("DriverDesc")); }
                    }
                }
                catch (System.Security.SecurityException) { }
        try { p.Card(Run(smi ?? Path.Combine(Environment.SystemDirectory, "nvidia-smi.exe"), "--query-gpu=name,memory.total,driver_version --format=csv,noheader,nounits", null, 20000)); }
        catch (Exception) { }  // no Nvidia card, or one that is switched off: then asleep keeps its name
        return p;
    }

    void Card(string said)  // more exact than the registry, and with the driver
    {
        foreach (string l in said.Split('\n'))
        {
            string[] x = l.Split(','); double mb;
            if (x.Length == 3 && double.TryParse(x[1], NumberStyles.Any, CultureInfo.InvariantCulture, out mb) && (!nvidia || mb / 1024 > vram)) { nvidia = true; asleep = ""; gpu = x[0].Trim(); vram = mb / 1024; int.TryParse(x[2].Trim().Split('.')[0], out driver); }
        }
    }
    public static Pc Told(string said, string known) { Pc p = new Pc { ram = 32, vram = 8, asleep = known }; p.Card(said); return p; }

    // What a model may take: two thirds of the memory, and the graphics card's beyond the 4 GB the context and Windows need.
    // Measured on one PC (32 GB + 8 GB: the 19 GB file runs well beside other programs). shortcut: the rest is reckoned from it, adjust as reports come in.
    public double Usable { get { return ram * 0.68 + Math.Max(0, vram - 4); } }
    public string Engine { get { return nvidia && driver >= 590 ? "cuda13" : nvidia && driver >= 551 ? "cuda12" : vram >= 3.5 ? "vulkan" : "cpu"; } }
    public Model Pick(Parts all) { return all.models.FirstOrDefault(m => m.need <= Usable && (m.moe || m.key != "Qwen3.5 9B" || vram >= 7.5)); }

    // on: its switch at first; can: false when it cannot run here at all
    public string Advice(string extra, out bool on, out bool can)
    {
        on = extra == "office"; can = true;
        if (extra == "pictures")
        {
            can = nvidia; on = nvidia && vram >= 7.5 && ram >= 15;
            return !nvidia ? asleep != "" ? "Your Nvidia card does not answer. Switch it on and press Check again, above." : "Not possible here: it needs an Nvidia graphics card." : on ? "Fits this PC. Needs much room on the disk." : vram < 7.5 ? "Not advised here: made for a graphics card of 8 GB, yours has " + Math.Round(vram) + " GB. It may fail or take very long." : "Not advised here: this PC has little memory for it.";
        }
        if (extra == "clips")  // 18 GB more, so never ticked by itself
        {
            can = nvidia;
            return !nvidia ? "Not possible here: it needs an Nvidia graphics card." : vram >= 7.5 && ram >= 31 ? "Fits this PC. Needs very much room on the disk." : "Not advised here: made for a graphics card of 8 GB and 32 GB of memory.";
        }
        if (extra == "transcripts") return threads < 8 ? "Slow on this processor: an hour of talk can take longer than an hour." : "Fits this PC.";
        if (extra == "speech") return threads < 8 ? "Slow on this processor: a page can take some minutes." : "Fits this PC.";
        if (extra == "video") return threads < 8 ? "Works, but long videos take their time on this processor." : "Fits this PC.";
        return "Light: fits any PC.";
    }

    public static string Run(string exe, string args, string folder, int wait)
    {
        ProcessStartInfo i = new ProcessStartInfo(exe, args) { UseShellExecute = false, CreateNoWindow = true, RedirectStandardOutput = true, RedirectStandardError = true, WorkingDirectory = folder ?? "" };
        using (Process p = Process.Start(i))
        {
            Task<string> o = p.StandardOutput.ReadToEndAsync(), e = p.StandardError.ReadToEndAsync();
            if (!p.WaitForExit(wait)) { p.Kill(); throw new Exception(Path.GetFileName(exe) + " did not end."); }
            if (p.ExitCode != 0) throw new Exception(Path.GetFileName(exe) + ": " + (e.Result + o.Result).Trim());
            return o.Result;
        }
    }
}

class Job
{
    public Parts all; public Pc pc; public Model model; public string dir, from, project, language; public List<string> extras = new List<string>();
    public bool phone, web, startup, tune = true, shortcuts = true; public CancellationToken stop; public Action<string, double> tell = delegate { };
    long done, total;
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode)] static extern bool CreateHardLink(string to, string from, IntPtr zero);

    public static Stream Resource(string name) { return Assembly.GetExecutingAssembly().GetManifestResourceStream(name); }
    public static Parts Load() { using (StreamReader r = new StreamReader(Resource("parts.json"))) return new JavaScriptSerializer().Deserialize<Parts>(r.ReadToEnd()); }
    public List<Part> Files() { return all.@base.Concat(all.engine[pc.Engine]).Concat(model.files).Concat(all.extras.Where(x => extras.Contains(x.key)).SelectMany(x => x.files)).GroupBy(p => p.url).Select(g => g.First()).ToList(); }  // two extras may share a part
    string In(string path) { return Path.Combine(dir, path); }
    string Mark(Part p) { return In(@"programs\.installed\" + p.Name + ".txt"); }
    static bool Single(Part p) { return p.kind == "file"; }
    bool Have(Part p) { return File.Exists(Mark(p)) && File.ReadAllText(Mark(p)) == p.sha && (Single(p) ? File.Exists(In(p.to)) && new FileInfo(In(p.to)).Length == p.size : Directory.Exists(In(p.to))); }
    public string Before() { try { object l; return Old().TryGetValue("language", out l) ? l as string : null; } catch (Exception) { return null; } }  // the language chosen last time
    public static int Tongue(Parts all, string windows) { return windows == "en" ? 0 : 1 + all.languages.FindIndex(l => l.key == windows); }  // 0: as the user writes; also where Windows speaks one that is not on the list
    public long ToFetch() { return Files().Where(p => !Have(p)).Sum(p => p.size); }
    // unpacked parts take about three times their download beside the download itself
    public long Room() { return Files().Where(p => !Have(p)).Sum(p => Single(p) ? p.size : p.size * 4) + (2L << 30); }

    public void Run()
    {
        if (!Path.IsPathRooted(dir) || dir.Length < 4) throw new Exception("Choose a folder, not a whole drive.");
        long room = new DriveInfo(Path.GetPathRoot(dir)).AvailableFreeSpace;
        if (from == null && room < Room()) throw new Exception(string.Format("There is not enough room on {0}: {1:0} GB are free, {2:0} GB are needed.", Path.GetPathRoot(dir), room / 1e9, Room() / 1e9));
        Directory.CreateDirectory(In(@"programs\.installed")); Directory.CreateDirectory(In("data"));
        if (all.engine[pc.Engine].Any(p => !Have(p)) && Directory.Exists(In(@"programs\llama")))  // another engine than last time: never two in one folder
        {
            Gone.Folder(In(@"programs\llama")); foreach (Part p in all.engine.Values.SelectMany(x => x)) File.Delete(Mark(p));
        }
        total = Math.Max(1, ToFetch());
        foreach (Part p in Files()) if (!Have(p)) Get(p);
        tell("Putting the program in place", 1);
        using (ZipArchive z = new ZipArchive(Resource("app.zip"))) Unpack(z, dir);
        Settings();
        if (tune) Tune();
        if (shortcuts) Shortcuts();
        Listed();
        tell("Ready", 1);
    }

    static string Hash(string path, string like, CancellationToken stop)
    {
        using (HashAlgorithm h = like.StartsWith("sha512:") ? (HashAlgorithm)SHA512.Create() : SHA256.Create())
        using (FileStream f = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.Read, 1 << 20))
        {
            byte[] b = new byte[1 << 20]; int n;
            while ((n = f.Read(b, 0, b.Length)) > 0) { stop.ThrowIfCancellationRequested(); h.TransformBlock(b, 0, n, b, 0); }
            h.TransformFinalBlock(b, 0, 0);
            return like.StartsWith("sha512:") ? "sha512:" + Convert.ToBase64String(h.Hash) : BitConverter.ToString(h.Hash).Replace("-", "").ToLowerInvariant();
        }
    }

    void Get(Part p)
    {
        string to = Single(p) ? In(p.to) : In(@"programs\.installed\" + p.Name), part = to + ".part", given = from == null ? null : Path.Combine(from, p.Name);
        Directory.CreateDirectory(Path.GetDirectoryName(to));
        for (int again = 0; ; again++)
        {
            if (given != null && File.Exists(given)) { File.Delete(part); if (!CreateHardLink(part, given, IntPtr.Zero)) File.Copy(given, part); }
            else Download(p, part);
            tell("Checking " + p.Name, (double)(done + p.size) / total);
            if (Hash(part, p.sha, stop) == p.sha) break;
            File.Delete(part);
            if (again == 1 || given != null) throw new Exception(p.Name + " does not match its checksum, so it was not used. Please try again later.");
        }
        File.Delete(to); File.Move(part, to);
        if (!Single(p))
        {
            tell("Unpacking " + p.Name, (double)(done + p.size) / total); Directory.CreateDirectory(In(p.to));
            if (p.kind == "zip" || p.kind == "wheel") using (ZipArchive z = ZipFile.OpenRead(to)) Unpack(z, In(p.to));
            else if (p.kind == "7z") Pc.Run(Path.Combine(Environment.SystemDirectory, "tar.exe"), "-xf \"" + to + "\" -C \"" + In(p.to) + "\"", null, 1800000);
            else Pc.Run(to, "-y -o\"" + In(p.to) + "\"", null, 1800000);
            File.Delete(to);
        }
        File.WriteAllText(Mark(p), p.sha); done += p.size;
    }

    void Unpack(ZipArchive z, string to)
    {
        string root = Path.GetFullPath(to).TrimEnd('\\') + "\\";
        foreach (ZipArchiveEntry e in z.Entries)
        {
            stop.ThrowIfCancellationRequested(); string path = Path.GetFullPath(Path.Combine(root, Uri.UnescapeDataString(e.FullName)));
            if (!path.StartsWith(root, StringComparison.OrdinalIgnoreCase)) throw new Exception("A packed file points outside its folder.");
            if (e.FullName.EndsWith("/")) { Directory.CreateDirectory(path); continue; }
            Directory.CreateDirectory(Path.GetDirectoryName(path)); e.ExtractToFile(path, true);
        }
    }

    void Download(Part p, string part)
    {
        for (int tries = 0; ; tries++)
            try
            {
                long have = File.Exists(part) ? new FileInfo(part).Length : 0;
                if (have == p.size) return;
                if (have > p.size) { File.Delete(part); have = 0; }
                HttpWebRequest q = (HttpWebRequest)WebRequest.Create(p.url); q.UserAgent = "setup/1"; q.Timeout = 60000; q.ReadWriteTimeout = 60000;
                if (have > 0) q.AddRange(have);
                using (HttpWebResponse r = (HttpWebResponse)q.GetResponse())
                using (Stream s = r.GetResponseStream())
                using (FileStream f = new FileStream(part, r.StatusCode == HttpStatusCode.PartialContent ? FileMode.Append : FileMode.Create))
                {
                    if (f.Position == 0) have = 0;
                    byte[] b = new byte[1 << 18]; int n; Stopwatch w = Stopwatch.StartNew(); long began = have, last = -1000;
                    while ((n = s.Read(b, 0, b.Length)) > 0)
                    {
                        stop.ThrowIfCancellationRequested(); f.Write(b, 0, n); have += n;
                        if (have > p.size) throw new IOException(p.Name + " is larger than it should be.");
                        if (w.ElapsedMilliseconds - last < 400) continue;
                        last = w.ElapsedMilliseconds; double speed = (have - began) / Math.Max(0.5, w.Elapsed.TotalSeconds), left = (total - done - have) / Math.Max(1, speed);
                        tell(string.Format("Downloading {0}  ·  {1:0.0} of {2:0.0} GB  ·  {3:0} MB/s  ·  about {4}", p.Name, (done + have) / 1e9, total / 1e9, speed / 1e6, left > 5400 ? Math.Round(left / 3600) + " hours left" : Math.Ceiling(left / 60) + " min left"), (double)(done + have) / total);
                    }
                }
                if (have == p.size) return;
                throw new IOException(p.Name + " ended too early.");
            }
            catch (Exception e)
            {
                if (e is OperationCanceledException || tries >= 6 || !(e is IOException || e is WebException)) throw;
                tell("The connection broke, trying again", (double)done / total); stop.WaitHandle.WaitOne(3000 * (tries + 1)); stop.ThrowIfCancellationRequested();
            }
    }

    // ---- settings
    string SettingsFile { get { return In(@"data\settings.json"); } }
    Dictionary<string, object> Old() { return File.Exists(SettingsFile) ? new JavaScriptSerializer().Deserialize<Dictionary<string, object>>(File.ReadAllText(SettingsFile)) : new Dictionary<string, object>(); }

    void Save(Dictionary<string, object> s) { File.WriteAllText(SettingsFile + ".new", new JavaScriptSerializer().Serialize(s)); File.Delete(SettingsFile); File.Move(SettingsFile + ".new", SettingsFile); }

    List<string> Command(int port, IEnumerable<string> tuned)
    {
        List<string> a = new List<string> { In(@"programs\llama\llama-server.exe"), "-m", In(model.main), "--host", "127.0.0.1", "--port", port.ToString(), "--ctx-size", model.context.ToString(), "--parallel", "1",
            "--cache-ram", pc.ram >= 30 ? "2048" : "512", "--jinja", "--load-mode", "mmap", "--mmproj", In(model.eyes), "--no-mmproj-offload", "--min-p", "0.0" };
        if (model.moe) a.AddRange(new[] { "--chat-template-file", In(@"agent\template-think.jinja") });
        return a.Concat(tuned).ToList();
    }

    List<string[]> Ways()  // the first is the safe one
    {
        if (pc.Engine == "cpu") return new List<string[]> { new[] { "--threads", Math.Max(1, pc.threads / 2).ToString() }, new[] { "--threads", Math.Max(1, pc.threads - 1).ToString() } };
        if (model.moe) return new List<string[]> { new[] { "--cpu-moe", "--ubatch-size", "1024" }, new[] { "--ubatch-size", "1024" }, new[] { "--ubatch-size", "2048" } };  // without --cpu-moe the server fits what it can into the card
        return new List<string[]> { new[] { "--ubatch-size", "512" }, new[] { "--ubatch-size", "1024" } };
    }

    void Settings()
    {
        Dictionary<string, object> s = Old();
        if (!s.ContainsKey("project"))
        {
            string p = project ?? Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.MyDocuments), "Nightwatch project"), git = In(@"programs\git\cmd\git.exe");
            if (!Directory.Exists(Path.Combine(p, ".git")))
            {
                Directory.CreateDirectory(p); Pc.Run(git, "init -q", p, 60000);
                Pc.Run(git, "config user.name \"The Nightwatch\"", p, 60000); Pc.Run(git, "config user.email nightwatch@localhost", p, 60000);
                if (!File.Exists(Path.Combine(p, "README.md"))) File.WriteAllText(Path.Combine(p, "README.md"), "# My project\r\n\r\nPut the files here that The Nightwatch should work on.\r\n");
                Pc.Run(git, "add README.md", p, 60000); Pc.Run(git, "commit -q -m \"First version\"", p, 60000);
            }
            s["project"] = p; s["folders"] = new object[0];
        }
        s["context"] = model.context; s["server_command"] = Command(8090, Ways()[0]); s["phone"] = phone; s["web"] = web; if (language != null) s["language"] = language;
        Save(s);
    }

    // ---- measuring
    double Measure(string[] way)  // seconds for a usual step: 3000 words read, 300 written
    {
        List<string> c = Command(8091, way); string log = In(@"data\tuning.log");
        ProcessStartInfo i = new ProcessStartInfo(c[0], string.Join(" ", c.Skip(1).Select(x => x.Contains(" ") ? "\"" + x + "\"" : x))) { UseShellExecute = false, CreateNoWindow = true, RedirectStandardError = true, RedirectStandardOutput = true };
        using (Process p = new Process { StartInfo = i })
        {
            StringBuilder said = new StringBuilder(); DataReceivedEventHandler hear = delegate(object o, DataReceivedEventArgs e) { lock (said) said.AppendLine(e.Data); };
            p.OutputDataReceived += hear; p.ErrorDataReceived += hear; p.Start(); p.BeginOutputReadLine(); p.BeginErrorReadLine();
            try
            {
                Stopwatch w = Stopwatch.StartNew();
                while (true)
                {
                    stop.ThrowIfCancellationRequested();
                    if (p.HasExited || w.Elapsed.TotalMinutes > 6) throw new Exception("the model did not start");
                    try { Ask("health", null, 3000); break; } catch (WebException) { Thread.Sleep(700); }
                }
                StringBuilder text = new StringBuilder(); for (int n = 0; n < 420; n++) text.Append("Line " + n + " of the report says that all is well. ");
                IDictionary t = null;
                for (int n = 0; n < 2; n++)  // the first run only warms up
                    t = (IDictionary)((IDictionary)new JavaScriptSerializer().DeserializeObject(Ask("completion", new JavaScriptSerializer().Serialize(new Dictionary<string, object> { { "prompt", (n == 0 ? "Short. " : text.ToString()) + "Now a long story:" }, { "n_predict", n == 0 ? 8 : 80 }, { "cache_prompt", false }, { "ignore_eos", true } }), 300000)))["timings"];
                double read = Convert.ToDouble(t["prompt_per_second"]), write = Convert.ToDouble(t["predicted_per_second"]);
                File.AppendAllText(log, string.Format(CultureInfo.InvariantCulture, "{0:u} {1}: reads {2:0} and writes {3:0.0} tokens a second\r\n", DateTime.Now, string.Join(" ", way), read, write));
                return 3000 / read + 300 / write;
            }
            catch (Exception e) { if (!(e is OperationCanceledException)) lock (said) File.AppendAllText(log, string.Join(" ", way) + ": " + e.Message + "\r\n" + said.ToString(Math.Max(0, said.Length - 1500), Math.Min(1500, said.Length)) + "\r\n"); throw; }
            finally { if (!p.HasExited) { p.Kill(); p.WaitForExit(20000); } }
        }
    }

    static string Ask(string what, string body, int wait)
    {
        HttpWebRequest q = (HttpWebRequest)WebRequest.Create("http://127.0.0.1:8091/" + what); q.Proxy = null; q.Timeout = q.ReadWriteTimeout = wait;
        if (body != null) { q.Method = "POST"; q.ContentType = "application/json"; byte[] b = Encoding.UTF8.GetBytes(body); using (Stream s = q.GetRequestStream()) s.Write(b, 0, b.Length); }
        using (WebResponse r = q.GetResponse()) using (StreamReader s = new StreamReader(r.GetResponseStream())) return s.ReadToEnd();
    }

    public string result = "";
    void Tune()
    {
        List<string[]> ways = Ways(); string[] best = null; double time = double.MaxValue, first = 0; Exception why = null;
        for (int n = 0; n < ways.Count; n++)
        {
            tell(string.Format("Trying settings on your PC, {0} of {1}. This takes a few minutes", n + 1, ways.Count), 1);
            try { double t = Measure(ways[n]); if (n == 0) first = t; if (t < time) { time = t; best = ways[n]; } }
            catch (OperationCanceledException) { throw; }
            catch (Exception e) { why = e; }
        }
        if (best == null) throw new Exception("Everything is installed, but " + (why == null ? "the model did not start" : why.Message) + ". The details are in " + In(@"data\tuning.log") + ".");
        Dictionary<string, object> s = Old(); s["server_command"] = Command(8090, best); Save(s);
        result = string.Format("A usual step takes about {0:0} seconds on this PC{1}.", time, first > time * 1.05 ? string.Format(", {0:0} % faster than with the settings it began with", (first / time - 1) * 100) : "");
    }

    void Listed()  // under Installed apps in Windows, with this program as its own uninstaller
    {
        string me = Application.ExecutablePath, to = In(@"installer\Setup.exe");
        if (!string.Equals(Path.GetFullPath(to), me, StringComparison.OrdinalIgnoreCase)) File.Copy(me, to, true);
        using (RegistryKey k = Registry.CurrentUser.CreateSubKey(Gone.Key))
        {
            k.SetValue("DisplayName", "The Nightwatch"); k.SetValue("DisplayIcon", In(@"app\icon.ico")); k.SetValue("InstallLocation", dir); k.SetValue("UninstallString", "\"" + to + "\" /uninstall \"" + dir + "\"");
            k.SetValue("NoModify", 1); k.SetValue("NoRepair", 1); k.SetValue("EstimatedSize", (int)Math.Min(int.MaxValue, Files().Sum(p => Single(p) ? p.size : p.size * 3) / 1024));
        }
    }

    void Shortcuts()
    {
        List<string> to = new List<string> { Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory), Environment.GetFolderPath(Environment.SpecialFolder.Programs) };
        if (startup) to.Add(Environment.GetFolderPath(Environment.SpecialFolder.Startup));
        dynamic shell = Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
        foreach (string f in to)
        {
            dynamic l = shell.CreateShortcut(Path.Combine(f, "The Nightwatch.lnk")); l.TargetPath = In(@"programs\python\tools\pythonw.exe"); l.WorkingDirectory = dir;
            l.Arguments = "-B \"" + In(@"app\page.py") + "\" " + (to.IndexOf(f) == 2 ? "--no-browser" : "--window"); l.IconLocation = In(@"app\icon.ico") + ",0"; l.Save();
        }
    }
}

// Takes the program off the PC again: only what setup put there. What it knows and made (data) stays unless the user wants it gone; the user's
// project and documents lie elsewhere and are never touched.
static class Gone
{
    public const string Key = @"Software\Microsoft\Windows\CurrentVersion\Uninstall\The Nightwatch";
    static readonly string[] Folders = { "app", "agent", "installer", "programs", "models" }, Files = { "README.md", "LICENSES.md" };

    static string Root(string dir) { return Path.GetFullPath(dir).TrimEnd('\\') + "\\"; }

    public static string Refuse(string dir)  // why this folder is not ours to remove, or null
    {
        if (string.IsNullOrEmpty(dir) || !Path.IsPathRooted(dir) || Root(dir).Length < 5) return "That is not a folder of The Nightwatch.";
        if (!new[] { "page.py", "coordinator.py", "owntools.py" }.All(x => File.Exists(Path.Combine(dir, "app", x)))) return "The Nightwatch is not installed in " + dir + ".";
        if (Directory.Exists(Path.Combine(dir, ".git"))) return dir + " is a copy of the source code, not an installation. Delete it by hand if you want to.";
        return null;
    }

    public static void Folder(string path)
    {
        if (!Directory.Exists(path)) return;
        if ((File.GetAttributes(path) & FileAttributes.ReparsePoint) != 0) { Directory.Delete(path); return; }  // only the link, never what it leads to
        foreach (string f in Directory.GetFiles(path)) { File.SetAttributes(f, FileAttributes.Normal); File.Delete(f); }
        foreach (string d in Directory.GetDirectories(path)) Folder(d);
        Directory.Delete(path);
    }

    static void Stop(string root)  // the program and the model it started, told by where they lie
    {
        foreach (Process p in Process.GetProcesses())
            using (p)
                try { if (p.Id != Process.GetCurrentProcess().Id && p.MainModule.FileName.StartsWith(root, StringComparison.OrdinalIgnoreCase)) { p.Kill(); p.WaitForExit(15000); } }
                catch (Exception e) { if (!(e is System.ComponentModel.Win32Exception || e is InvalidOperationException)) throw; }  // of the system, or gone already
    }

    static void Shortcuts(string root)
    {
        dynamic shell = Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
        foreach (Environment.SpecialFolder f in new[] { Environment.SpecialFolder.DesktopDirectory, Environment.SpecialFolder.Programs, Environment.SpecialFolder.Startup })
        {
            string l = Path.Combine(Environment.GetFolderPath(f), "The Nightwatch.lnk");
            if (File.Exists(l) && ((string)shell.CreateShortcut(l).TargetPath).StartsWith(root, StringComparison.OrdinalIgnoreCase)) File.Delete(l);  // not that of another installation
        }
    }

    public static void Run(string dir, bool data)
    {
        string why = Refuse(dir), root = Root(dir); if (why != null) throw new Exception(why);
        Stop(root); Shortcuts(root);
        foreach (string f in Folders.Where(x => x != "app")) Folder(Path.Combine(dir, f));
        foreach (string f in Files) File.Delete(Path.Combine(dir, f));
        if (data) Folder(Path.Combine(dir, "data"));
        Folder(Path.Combine(dir, "app"));  // last: by it the folder is known, so a removal that broke off can be repeated
        using (RegistryKey k = Registry.CurrentUser.OpenSubKey(Key)) why = k == null ? null : Convert.ToString(k.GetValue("InstallLocation"));
        if (!string.IsNullOrEmpty(why) && Root(why).Equals(root, StringComparison.OrdinalIgnoreCase)) Registry.CurrentUser.DeleteSubKeyTree(Key, false);
        if (!Directory.EnumerateFileSystemEntries(dir).Any()) Directory.Delete(dir);
    }

    // A running program cannot delete itself, so a copy in the folder for temporary files does it
    public static bool Handed(string dir, string[] a)
    {
        string me = Application.ExecutablePath; if (!me.StartsWith(Root(dir), StringComparison.OrdinalIgnoreCase)) return false;
        string to = Path.Combine(Path.GetTempPath(), "Nightwatch-" + Guid.NewGuid().ToString("N")); Directory.CreateDirectory(to); to = Path.Combine(to, "Uninstall.exe"); File.Copy(me, to);
        Process.Start(new ProcessStartInfo(to, string.Join(" ", a.Select(x => "\"" + x.TrimEnd('\\') + "\""))) { UseShellExecute = false, WorkingDirectory = Path.GetTempPath() }); return true;
    }

    public static int Ask(string dir)
    {
        string why = Refuse(dir); if (why != null) { MessageBox.Show(why, "The Nightwatch", MessageBoxButtons.OK, MessageBoxIcon.Information); return 1; }
        using (Form f = new Form { Text = "Remove The Nightwatch", AutoSize = true, AutoSizeMode = AutoSizeMode.GrowAndShrink, FormBorderStyle = FormBorderStyle.FixedDialog, MaximizeBox = false, MinimizeBox = false, StartPosition = FormStartPosition.CenterScreen, Font = new Font("Segoe UI", 10), Icon = new Icon(Job.Resource("icon.ico")) })
        {
            int wide = f.Font.Height * 28;  // everything grows with the text, whatever size Windows shows it in
            FlowLayoutPanel all = new FlowLayoutPanel { FlowDirection = FlowDirection.TopDown, WrapContents = false, AutoSize = true, AutoSizeMode = AutoSizeMode.GrowAndShrink, Padding = new Padding(18) }, foot = new FlowLayoutPanel { FlowDirection = FlowDirection.RightToLeft, AutoSize = true, MinimumSize = new Size(wide, 0), Margin = new Padding(0, 18, 0, 0) };
            Label l = new Label { AutoSize = true, MaximumSize = new Size(wide, 0), Text = "This closes The Nightwatch and removes it, with its AI model and the programs it downloaded, from\r\n" + dir + "\r\n\r\nYour project and your documents stay." };
            CheckBox c = new CheckBox { AutoSize = true, Margin = new Padding(3, 18, 0, 0), Text = "Also delete its settings, memories, history, archive and own tools" };
            Label w = new Label { AutoSize = true, MaximumSize = new Size(wide, 0), Text = "That cannot be undone. Without the tick, a new installation takes them up again." };
            Button yes = new Button { Text = "Remove", DialogResult = DialogResult.OK, AutoSize = true, Padding = new Padding(10, 3, 10, 3) }, no = new Button { Text = "Keep it", DialogResult = DialogResult.Cancel, AutoSize = true, Padding = new Padding(10, 3, 10, 3) };
            foot.Controls.AddRange(new Control[] { no, yes }); all.Controls.AddRange(new Control[] { l, c, w, foot }); f.Controls.Add(all); f.CancelButton = no; f.ActiveControl = no;
            if (f.ShowDialog() != DialogResult.OK) return 0;
            try { Cursor.Current = Cursors.WaitCursor; Run(dir, c.Checked); MessageBox.Show(Directory.Exists(dir) ? "Removed. Its settings and memories are kept in " + dir + "; a new installation there takes them up again." : "Removed.", "The Nightwatch"); return 0; }
            catch (Exception e) { MessageBox.Show("Not everything could be removed: " + e.Message + "\r\n\r\nClose what still uses the folder and try again.", "The Nightwatch", MessageBoxButtons.OK, MessageBoxIcon.Warning); return 1; }
        }
    }
}

class Window : Form
{
    static readonly Color Back = Color.FromArgb(11, 13, 13), Card = Color.FromArgb(21, 25, 24), Soft = Color.FromArgb(152, 163, 159), Accent = Color.FromArgb(111, 224, 187), White = Color.FromArgb(237, 241, 239);
    [DllImport("dwmapi.dll")] static extern int DwmSetWindowAttribute(IntPtr w, int what, ref int v, int size);
    [DllImport("uxtheme.dll", CharSet = CharSet.Unicode)] static extern int SetWindowTheme(IntPtr w, string name, string ids);
    readonly Job job; readonly FlowLayoutPanel body = new FlowLayoutPanel(); readonly Label sum = new Label(), said = new Label(), head = new Label(); readonly Button go = new Button(), other = new Button(); readonly Panel bar = new Panel(), fill = new Panel();
    CancellationTokenSource cancel; readonly Dictionary<string, CheckBox> on = new Dictionary<string, CheckBox>(); ComboBox models, tongue; Label folder; bool ready; readonly string smi;

    public Window(Job j, string smi)
    {
        this.smi = smi; job = j; Text = "The Nightwatch Setup"; Icon = new Icon(Job.Resource("icon.ico")); BackColor = Back; ForeColor = White; Font = new Font("Segoe UI", 10); AutoScaleMode = AutoScaleMode.Dpi; AutoScaleDimensions = new SizeF(96, 96);
        ClientSize = new Size(700, Math.Min(860, Screen.PrimaryScreen.WorkingArea.Height - 80)); MinimumSize = new Size(560, 520); StartPosition = FormStartPosition.CenterScreen; int dark = 1; DwmSetWindowAttribute(Handle, 20, ref dark, 4); int plain = 0x0D0D0B; DwmSetWindowAttribute(Handle, 35, ref plain, 4); plain = 0x282A23; DwmSetWindowAttribute(Handle, 34, ref plain, 4);  // not the accent colour of Windows
        Panel top = new Panel { Dock = DockStyle.Top, Height = 104 }, foot = new Panel { Dock = DockStyle.Bottom, Size = new Size(700, 132) };
        top.Controls.Add(new PictureBox { Image = Image.FromStream(Job.Resource("icon.png")), SizeMode = PictureBoxSizeMode.Zoom, Bounds = new Rectangle(24, 18, 72, 72) });
        head.SetBounds(112, 18, 560, 72); head.Font = new Font("Segoe UI Semibold", 17); head.TextAlign = ContentAlignment.MiddleLeft; head.Text = "The Nightwatch"; top.Controls.Add(head);
        body.Dock = DockStyle.Fill; body.AutoScroll = true; body.FlowDirection = FlowDirection.TopDown; body.WrapContents = false; body.Padding = new Padding(24, 0, 24, 0); SetWindowTheme(body.Handle, "DarkMode_Explorer", null);
        sum.SetBounds(24, 8, 652, 44); sum.ForeColor = Soft; sum.Anchor = AnchorStyles.Left | AnchorStyles.Right | AnchorStyles.Top; bar.SetBounds(24, 56, 652, 8); bar.BackColor = Card; bar.Anchor = sum.Anchor; bar.Visible = false; fill.BackColor = Accent; fill.Height = 8; bar.Controls.Add(fill);
        Dress(go, "Install", true); go.SetBounds(536, 78, 140, 40); go.Anchor = AnchorStyles.Right | AnchorStyles.Top; Dress(other, "Close", false); other.SetBounds(384, 78, 140, 40); other.Anchor = go.Anchor;
        foot.Controls.AddRange(new Control[] { sum, bar, go, other }); Controls.Add(body); Controls.Add(top); Controls.Add(foot); AcceptButton = go;
        go.Click += delegate { if (ready) { Process.Start(new ProcessStartInfo(Path.Combine(job.dir, @"programs\python\tools\pythonw.exe"), "-B \"" + Path.Combine(job.dir, @"app\page.py") + "\" --window") { UseShellExecute = false }); Close(); } else Install(); };
        other.Click += delegate { if (cancel != null) cancel.Cancel(); else Close(); };
        FormClosing += delegate(object o, FormClosingEventArgs e) { if (cancel != null) { cancel.Cancel(); e.Cancel = true; } };
        job.language = job.Before(); Choose(); ActiveControl = go;
    }

    static void Dress(Button b, string text, bool main) { b.Text = text; b.FlatStyle = FlatStyle.Flat; b.FlatAppearance.BorderSize = 0; b.BackColor = main ? Accent : Color.FromArgb(33, 39, 38); b.ForeColor = main ? Color.FromArgb(5, 36, 26) : White; b.Font = new Font("Segoe UI Semibold", 10); b.Cursor = Cursors.Hand; }
    int Wide { get { return body.ClientSize.Width - 74; } }
    Label Line(string text, Color c, float size, bool bold) { return new Label { Text = text, ForeColor = c, AutoSize = true, MaximumSize = new Size(Wide, 0), Font = new Font(bold ? "Segoe UI Semibold" : "Segoe UI", size), Margin = new Padding(0, 0, 0, 3) }; }
    FlowLayoutPanel Box(string title)
    {
        FlowLayoutPanel p = new FlowLayoutPanel { FlowDirection = FlowDirection.TopDown, WrapContents = false, AutoSize = true, MinimumSize = new Size(Wide + 28, 0), BackColor = Card, Padding = new Padding(14, 12, 14, 12), Margin = new Padding(0, 0, 0, 12) };
        p.Controls.Add(Line(title, White, 11.5f, true)); body.Controls.Add(p); return p;
    }
    CheckBox Switch(FlowLayoutPanel p, string key, string name, string text, string advice, bool set, bool can, bool warn)
    {
        CheckBox c = new CheckBox { Text = name, Checked = set && can, Enabled = can, AutoSize = true, Font = new Font("Segoe UI Semibold", 10), ForeColor = White, Margin = new Padding(0, 8, 0, 0) }; c.CheckedChanged += delegate { Sum(); };
        p.Controls.Add(c); on[key] = c; Label t = Line(text, Soft, 9.25f, false), a = Line(advice, warn ? Color.FromArgb(255, 196, 92) : Accent, 9.25f, false); t.Margin = a.Margin = new Padding(20, 0, 0, 0); t.MaximumSize = a.MaximumSize = new Size(Wide - 20, 0); p.Controls.Add(t); if (advice != "") p.Controls.Add(a); return c;
    }

    void Choose()
    {
        body.Controls.Clear(); Model best = job.pc.Pick(job.all); Pc pc = job.pc;
        FlowLayoutPanel p = Box("Language"); p.Controls.Add(Line("What The Nightwatch answers and writes in. Its windows and buttons are in English for now. Can be changed at any time.", Soft, 9.25f, false));
        tongue = new ComboBox { DropDownStyle = ComboBoxStyle.DropDownList, Width = 280, FlatStyle = FlatStyle.Flat, BackColor = Color.FromArgb(33, 39, 38), ForeColor = White, Margin = new Padding(0, 6, 0, 0) };
        tongue.Items.Add("The one I write to it in"); foreach (Language l in job.all.languages) tongue.Items.Add(l.name);
        tongue.SelectedIndex = job.language != null ? 1 + job.all.languages.FindIndex(l => l.key == job.language) : Job.Tongue(job.all, CultureInfo.CurrentUICulture.TwoLetterISOLanguageName); p.Controls.Add(tongue);
        tongue.SelectedIndexChanged += delegate { job.language = tongue.SelectedIndex < 1 ? "" : job.all.languages[tongue.SelectedIndex - 1].key; };
        p = Box("Your PC");
        p.Controls.Add(Line(pc.cpu + "\r\n" + Math.Round(pc.ram) + " GB of memory\r\n" + (pc.vram >= 1 ? pc.gpu + ", " + Math.Round(pc.vram) + " GB" : "No separate graphics card" + (pc.gpu == "" ? "" : " (" + pc.gpu + ")")), Soft, 10, false));
        if (pc.asleep != "")
        {
            p.Controls.Add(Line("Windows knows an " + pc.asleep + ", but it does not answer. Laptops switch it off to save power: plug the PC in, choose the standard mode for the graphics card in the maker's program (Eco off), then check again. Without it the model runs much slower, and pictures are not possible.", Color.FromArgb(255, 196, 92), 9.25f, false));
            Button look = new Button(); Dress(look, "Check again", false); look.Size = new Size(130, 34); look.Margin = new Padding(0, 6, 0, 0); p.Controls.Add(look);
            look.Click += delegate { Cursor = Cursors.WaitCursor; job.pc = Pc.Look(smi); Cursor = Cursors.Default; BeginInvoke((MethodInvoker)Choose); };
        }
        p = Box("The AI model that fits it");
        if (best == null) { p.Controls.Add(Line("This PC has too little memory for a useful model: at least 8 GB are needed.", Color.FromArgb(255, 196, 92), 10, false)); go.Enabled = false; return; }
        models = new ComboBox { DropDownStyle = ComboBoxStyle.DropDownList, Width = 420, FlatStyle = FlatStyle.Flat, BackColor = Color.FromArgb(33, 39, 38), ForeColor = White, Margin = new Padding(0, 6, 0, 6) };
        foreach (Model m in job.all.models) models.Items.Add(string.Format("{0}, {1:0} GB{2}", m.name, m.files.Sum(f => f.size) / 1e9, m == best ? "  (best for this PC)" : m.need > pc.Usable ? "  (too large here)" : ""));
        models.SelectedIndex = job.all.models.IndexOf(best); p.Controls.Add(models);
        p.Controls.Add(Line((best.moe ? "The cleverest of the models here, in the size this PC can hold." : "A smaller model: quick here, but it makes more mistakes on hard tasks than the large one, which needs more memory.") + " After the download it is tried with several settings on this very PC, and the fastest are kept.", Soft, 9.25f, false));
        models.SelectedIndexChanged += delegate { Sum(); };
        p = Box("Extras for your kind of work"); p.Controls.Add(Line("Free, without an account, and all work on this PC. Setup can be run again later to add one.", Soft, 9.25f, false));
        foreach (Extra x in job.all.extras) { bool set, can; string advice = pc.Advice(x.key, out set, out can); Switch(p, x.key, string.Format("{0}  ·  {1}", x.name, Size(x.files.Sum(f => f.size))), x.text, advice, set, can, !can || advice.StartsWith("Not") || advice.StartsWith("Slow")); }
        p = Box("Comfort");
        Switch(p, "+phone", "Page for your phone", "Watch and write from a phone in the same Wi-Fi, at a secret address. Windows may ask once whether to allow it.", "", false, true, false);
        Switch(p, "+web", "Look things up on the web", "It may search and read pages. Only the search words leave this PC. Can be switched at any time.", "", false, true, false);
        Switch(p, "+startup", "Start with Windows", "It waits quietly in the background; the model is loaded only when there is something to do.", "", false, true, false);
        p = Box("Where"); folder = Line(job.dir, Soft, 9.75f, false); p.Controls.Add(folder); Button b = new Button(); Dress(b, "Change folder", false); b.Size = new Size(130, 34); b.Margin = new Padding(0, 6, 0, 0); p.Controls.Add(b);
        b.Click += delegate { using (FolderBrowserDialog d = new FolderBrowserDialog { Description = "The Nightwatch gets a folder of its own in here" }) if (d.ShowDialog(this) == DialogResult.OK) { job.dir = Path.Combine(d.SelectedPath, "The Nightwatch"); folder.Text = job.dir; Sum(); } };
        body.Controls.Add(Line("Every part comes straight from its maker and is checked before use. Each has its own licence: see LICENSES.md in the folder.", Soft, 9, false)); Sum();
    }

    static string Size(long n) { return n > 1e9 ? string.Format("{0:0.0} GB", n / 1e9) : string.Format("{0:0} MB", n / 1e6); }
    void Take() { job.language = tongue.SelectedIndex < 1 ? "" : job.all.languages[tongue.SelectedIndex - 1].key; job.model = job.all.models[models.SelectedIndex]; job.extras = on.Where(x => x.Value.Checked && !x.Key.StartsWith("+")).Select(x => x.Key).ToList(); job.phone = on["+phone"].Checked; job.web = on["+web"].Checked; job.startup = on["+startup"].Checked; }
    void Sum()
    {
        if (!on.ContainsKey("+startup")) return;
        Take(); long free; try { free = new DriveInfo(Path.GetPathRoot(job.dir)).AvailableFreeSpace; } catch (Exception) { free = 0; }
        bool fits = free >= job.Room(); sum.ForeColor = fits ? Soft : Color.FromArgb(255, 196, 92); go.Enabled = fits;
        sum.Text = string.Format("Download {0}. Needs up to {1} on {2}, {3} are free.{4}", Size(job.ToFetch()), Size(job.Room()), Path.GetPathRoot(job.dir), Size(free), fits ? "" : " Choose fewer extras, a smaller model or another drive.");
    }

    void Install()
    {
        if (job.pc.asleep != "" && MessageBox.Show(this, "Your " + job.pc.asleep + " does not answer, so setup would go on without it, and the model would be much slower.\r\n\r\nGo on without it?", Text, MessageBoxButtons.YesNo, MessageBoxIcon.Warning, MessageBoxDefaultButton.Button2) != DialogResult.Yes) return;
        Take(); body.Enabled = go.Enabled = false; bar.Visible = true; other.Text = "Stop"; cancel = new CancellationTokenSource(); job.stop = cancel.Token; sum.ForeColor = White; head.Text = "Setting up. You can use the PC meanwhile";
        job.tell = delegate(string t, double d) { try { BeginInvoke((MethodInvoker)delegate { sum.Text = t; fill.Width = (int)(bar.Width * Math.Max(0, Math.Min(1, d))); }); } catch (InvalidOperationException) { } };
        Task.Run((Action)job.Run).ContinueWith(delegate(Task t)
        {
            cancel = null; other.Text = "Close"; go.Enabled = true;
            if (t.Exception == null) { ready = true; head.Text = "Ready to keep watch"; go.Text = "Start"; sum.Text = job.result + " You find it on the desktop and in the Start menu."; return; }
            body.Enabled = true; bar.Visible = false; go.Text = "Go on"; Exception e = t.Exception.GetBaseException(); head.Text = "The Nightwatch"; sum.ForeColor = Color.FromArgb(255, 196, 92);
            sum.Text = e is OperationCanceledException ? "Stopped. What was downloaded is kept: Go on takes it up where it was." : e.Message;
        }, TaskScheduler.FromCurrentSynchronizationContext());
    }

    [DllImport("user32.dll")] static extern bool SetProcessDPIAware();

    static void Check(Parts all)
    {
        Func<double, double, bool, int, int, string> pick = (ram, vram, nv, driver, th) => { Pc p = new Pc { ram = ram, vram = vram, nvidia = nv, driver = driver, threads = th }; Model m = p.Pick(all); bool a, b; p.Advice("pictures", out a, out b); return (m == null ? "none" : m.key) + " " + p.Engine + " " + (b ? a ? "on" : "off" : "no"); };
        string[][] want = { new[] { pick(31.9, 8, true, 610, 12), "IQ4_XS cuda13 on" }, new[] { pick(63.8, 24, true, 600, 24), "Q5_K_XL cuda13 on" }, new[] { pick(15.8, 8, true, 566, 12), "Qwen3.5 9B cuda12 on" }, new[] { pick(15.8, 4, true, 600, 8), "Qwen3.5 4B cuda13 off" },
            new[] { pick(7.8, 0.1, false, 0, 4), "Qwen3.5 4B cpu no" }, new[] { pick(3.9, 0, false, 0, 2), "none cpu no" }, new[] { pick(31.9, 16, false, 0, 16), "Q5_K_XL vulkan no" }, new[] { pick(31.9, 0.5, false, 0, 16), "Q2_K_XL cpu no" } };
        foreach (string[] w in want) if (w[0] != w[1]) throw new Exception("picked " + w[0] + ", wanted " + w[1]);
        if (Job.Tongue(all, "en") != 0 || Job.Tongue(all, "xx") != 0 || all.languages[Job.Tongue(all, "de") - 1].key != "de") throw new Exception("language");
        List<Part> both = new Job { all = all, pc = new Pc { ram = 32 }, model = all.models[0], extras = new List<string> { "office", "charts" } }.Files(); if (both.Count(p => p.Name.StartsWith("pillow-")) != 1) throw new Exception("a shared part counts twice");
        string bad; bool on, can; Pc off = Pc.Told("No devices were found", "NVIDIA X"), up = Pc.Told("NVIDIA X, 8192, 621.01\r\n", "NVIDIA X"), none = Pc.Told("", "");
        bad = off.Advice("pictures", out on, out can); if (off.nvidia || off.asleep != "NVIDIA X" || can || !bad.Contains("does not answer")) throw new Exception("a sleeping card: " + bad);
        if (!up.nvidia || up.asleep != "" || up.driver != 621 || up.vram != 8 || up.Engine != "cuda13") throw new Exception("a card that answers");
        bad = none.Advice("pictures", out on, out can); if (none.asleep != "" || !bad.StartsWith("Not possible")) throw new Exception("no card: " + bad);
        if (Gone.Refuse(@"C:\") == null || Gone.Refuse("") == null || Gone.Refuse("app") == null || Gone.Refuse(Environment.SystemDirectory) == null) throw new Exception("would remove a folder that is not ours");
        foreach (Part p in all.@base.Concat(all.engine.Values.SelectMany(x => x)).Concat(all.models.SelectMany(x => x.files)).Concat(all.extras.SelectMany(x => x.files)))
            if (!p.url.StartsWith("https://") || p.size < 1000 || p.sha.Length != 64 && !p.sha.StartsWith("sha512:") || Path.IsPathRooted(p.to)) throw new Exception("bad part " + p.url);
    }

    [STAThread]
    static int Main(string[] a)
    {
        ServicePointManager.SecurityProtocol = SecurityProtocolType.Tls12 | (SecurityProtocolType)12288;
        Parts all = Job.Load(); Func<string, string> opt = n => a.Where(x => x.StartsWith("/" + n + ":")).Select(x => x.Substring(n.Length + 2)).FirstOrDefault();
        if (a.Length > 1 && a[0] == "/uninstall")
        {
            if (Gone.Refuse(a[1]) == null && Gone.Handed(a[1], a)) return 0;
            string log = opt("quiet"); SetProcessDPIAware(); Application.EnableVisualStyles(); if (log == null) return Gone.Ask(a[1]);
            try { Gone.Run(a[1], a.Contains("/data")); File.AppendAllText(log, "REMOVED\r\n"); return 0; } catch (Exception e) { File.AppendAllText(log, "FAILED " + e + "\r\n"); return 1; }
        }
        if (a.Length > 1 && (a[0] == "/check" || a[0] == "/quiet"))
            try
            {
                if (a[0] == "/check") { Check(all); File.WriteAllText(a[1], "setup OK"); return 0; }
                Pc pc = Pc.Look(opt("smi")); Job j = new Job { all = all, pc = pc, dir = a[2], from = opt("from"), project = opt("project"), tune = !a.Contains("/notune"), shortcuts = !a.Contains("/noshortcuts"), language = opt("language"), extras = (opt("extras") ?? "").Split(',').ToList() };
                j.model = opt("model") == null ? pc.Pick(all) : all.models.First(m => m.key == opt("model")); string last = "";
                j.tell = delegate(string t, double d) { string k = t.Split('·')[0]; if (k != last) File.AppendAllText(a[1], DateTime.Now.ToString("HH:mm:ss ") + k + "\r\n"); last = k; };
                File.AppendAllText(a[1], string.Format(CultureInfo.InvariantCulture, "{0}, {1:0.0} GB, {2} {3:0.0} GB, driver {4}, {5}: {6}\r\n", pc.cpu, pc.ram, pc.gpu, pc.vram, pc.driver, pc.Engine, j.model.key));
                if (pc.asleep != "") File.AppendAllText(a[1], "WARNING: " + pc.asleep + " does not answer, going on without it\r\n");
                if (!string.IsNullOrEmpty(j.language) && !all.languages.Any(l => l.key == j.language)) throw new Exception("Languages: " + string.Join(", ", all.languages.Select(l => l.key)));
                j.Run(); File.AppendAllText(a[1], "DONE " + j.result + "\r\n"); return 0;
            }
            catch (Exception e) { File.AppendAllText(a[1], "FAILED " + e + "\r\n"); return 1; }
        SetProcessDPIAware(); Application.EnableVisualStyles();
        Application.Run(new Window(new Job { all = all, pc = Pc.Look(opt("smi")), dir = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), @"Programs\The Nightwatch"), from = opt("from") }, opt("smi")));
        return 0;
    }
}

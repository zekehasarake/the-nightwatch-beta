// Works one or more windows the user picked, one step at a time. All limits stand here, not in the model's instructions: which programs and which
// steps are never touched, and that every click, text and key waits for the user's own mouse on "Allow". It knows only items Windows can name;
// there is no way to click a bare spot. Talks in lines of JSON (hands.py). hands.exe | hands.exe /windows | hands.exe /check
// Built by hands.py with the C# 5 compiler that comes with Windows. TEST (only defined by hands.py --check, into a folder of its own) lets the check press "Allow".
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Imaging;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Web.Script.Serialization;
using System.Windows.Automation;
using System.Windows.Forms;

[assembly: AssemblyTitle("The Nightwatch, screen control")]
[assembly: AssemblyProduct("The Nightwatch")]

static class Rules
{
    const RegexOptions I = RegexOptions.IgnoreCase | RegexOptions.CultureInvariant;
    // Programs that run commands, hold keys, change the system, steer another computer or another AI
    static readonly Regex Programs = new Regex(@"^(cmd|powershell|powershell_ise|pwsh|conhost|openconsole|windowsterminal|wt|bash|sh|zsh|mintty|git-bash|wsl|wslhost|ubuntu|alacritty|wezterm.*|conemu.*|cmder|hyper|tabby|putty|kitty|winscp|filezilla|python\w*|py|node|ruby|perl|java\w*|"
        + @"code|code - insiders|codium|vscodium|cursor|windsurf|devenv|idea\d*|pycharm\d*|webstorm\d*|rider\d*|clion\d*|goland\d*|studio64|sublime_text|notepad\+\+|"
        + @"explorer|taskmgr|regedit|mmc|msconfig|control|systemsettings|systemsettingsadminflows|securityhealth\w*|sechealthui|msiexec|consent|credentialuibroker|logonui|lockapp|winlogon|rundll32|diskpart|cleanmgr|dfrgui|perfmon|resmon|procexp\w*|gpedit|services|searchhost|startmenuexperiencehost|shellexperiencehost|textinputhost|setup|install\w*|unins\w*|"
        + @"1password|bitwarden|keepass\w*|lastpass|dashlane|nordpass|enpass|protonpass|proton pass|roboform\w*|authy.*|winauth|kleopatra|gpg.*|ledger.*|trezor.*|exodus|electrum.*|metamask|atomic.*wallet|bitcoin-qt|"
        + @"mstsc|msrdc|anydesk|teamviewer\w*|rustdesk|parsec\w*|vncviewer|tvnviewer|vmware\w*|virtualbox\w*|vmconnect|claude|codex|chatgpt|copilot|m365copilot|ollama.*|lm studio|helper|hands|the nightwatch.*|asus.*|armoury.*)$", I);
    static readonly Regex Browsers = new Regex(@"^(chrome|msedge|firefox|brave|opera|vivaldi|chromium|librewolf|waterfox|arc|zen|thorium)$", I);
    // Pages and windows that are not for him at all
    static readonly Regex Places = new Regex(@"\b(bank|banking|paypal|venmo|cash ?app|zelle|stripe|wise|revolut|coinbase|binance|kraken|robinhood|e\*?trade|fidelity|schwab|brokerage|wallet|crypto|checkout|payment|billing|password|passwords|passkey|sign[ -]?in|log[ -]?in|two-factor|2fa|verification code|recovery|security settings|"
        + @"kasse|zahlung|bezahlen|anmelden|passwort|sparkasse|volksbank|banco|pago|contrase\w+|iniciar sesi\w+|banque|paiement|connexion|mot de passe|pagamento|accedi|senha|entrar)\b", I);
    // Steps nobody takes back: the user does them by hand
    static readonly Regex Never = new Regex(@"\b(buy|buy now|pay|pay now|pay with|purchase|checkout|check out|place (your |the )?(order|bid|trade)|order now|submit order|transfer|send money|wire|donate|bid|withdraw|deposit|trade|sell|stake|swap|subscribe now|start (free )?trial|upgrade (now|plan)|"
        + @"format|factory reset|reset this pc|erase|wipe|shred|permanently|delete (my |your |this |the )?(account|profile|workspace|organi[sz]ation|repository|project|all|everything|forever)|delete all|close (my |your )?account|deactivate|empty (the )?(recycle bin|trash|bin)|uninstall|install|run anyway|keep anyway|run as administrator|enable (macros|content|editing)|"
        + @"turn off|disable|allow|allow access|grant|authori[sz]e|i agree|agree|accept all|accept|accept and continue|consent|sign (the )?(contract|document)|e-?sign|shut ?down|restart|log ?in|sign ?in|sign ?up|create account|change password|reset password|force push|merge pull request|"
        + @"kaufen|jetzt kaufen|bezahlen|zahlungspflichtig bestellen|bestellen|\u00fcberweisen|endg\u00fcltig l\u00f6schen|konto l\u00f6schen|formatieren|zur\u00fccksetzen|deinstallieren|installieren|zulassen|erlauben|zustimmen|akzeptieren|papierkorb leeren|anmelden|"
        + @"comprar|pagar|transferir|eliminar (la )?cuenta|eliminar definitivamente|instalar|desinstalar|permitir|aceptar todo|acheter|payer|commander|virement|supprimer (le |mon )?compte|supprimer d\u00e9finitivement|installer|d\u00e9sinstaller|autoriser|accepter|acquista|paga|ordina|elimina account|installa|consenti|accetta|kopen|betalen|bestel|toestaan)\b", I);
    static readonly Regex Money = new Regex(@"\b(card number|cvv|cvc|expiry date|iban|order total|total due|amount due|you will be charged|will be charged|billing address|payment method|place order|permanently|cannot be undone|can't be undone|can not be undone|irreversible|kartennummer|zahlungsart|gesamtbetrag|nicht r\u00fcckg\u00e4ngig|unwiderruflich|endg\u00fcltig|no se puede deshacer|irr\u00e9versible|irreversibile)\b", I);
    static readonly Regex Plain = new Regex(@"^\W*(yes|ok|okay|confirm|continue|next|proceed|submit|send|apply|done|finish|go|delete|remove|save|ja|weiter|best\u00e4tigen|absenden|l\u00f6schen|s\u00ed|si|confirmar|continuar|enviar|oui|confirmer|continuer|envoyer|conferma|continua|invia)\b", I);
    static readonly Regex Careful = new Regex(@"\b(send|post|publish|submit|share|tweet|reply|forward|invite|delete|remove|discard|don.t save|overwrite|replace|save|upload|download|move|rename|sign ?out|log ?out|close|exit|quit|yes|ok|confirm|apply|clear|reset|cancel|archive|block|report|unsubscribe|call|join|commit|push|merge|open|"
        + @"senden|ver\u00f6ffentlichen|teilen|l\u00f6schen|entfernen|verwerfen|ersetzen|speichern|schlie\u00dfen|ja|best\u00e4tigen|enviar|publicar|eliminar|borrar|guardar|envoyer|publier|supprimer|enregistrer|invia|pubblica|elimina|salva|verzenden|verwijderen)\b", I);
    static readonly Regex Secret = new Regex(@"\b(password|passcode|passphrase|pass word|pin|cvv|cvc|card|credit card|iban|routing|account n\w+|sort code|ssn|social security|tax id|passport|driver.?s licen[cs]e|one.?time|otp|verification|security (code|question|answer)|2fa|seed|recovery|private key|api key|token|secret|"
        + @"passwort|kennwort|karten\w*|contrase\w+|tarjeta|mot de passe|carte|senha|cart\u00e3o)\b", I);
    static readonly Regex Keylike = new Regex(@"(-----BEGIN|\b(sk|pk|ghp|gho|github_pat|xox[bap]|AKIA|AIza)[-_A-Za-z0-9]{12,}|\beyJ[\w-]{10,}\.)");
    static readonly Regex Address = new Regex(@"(address|adress|direcci|adresse|indirizzo|endere|url|omnibox)", I);
    static readonly Regex Scheme = new Regex(@"^\s*[""'<]*\s*(?!https?:)[a-z][a-z0-9+.\-]*\s*:(?!\d)", I);
    public static readonly string[] Keys = { "enter", "space", "tab", "shift+tab", "escape", "up", "down", "left", "right", "home", "end", "pageup", "pagedown", "backspace", "ctrl+a", "ctrl+z", "ctrl+y", "ctrl+f", "ctrl+s" };

    static string Clean(string s) { return Regex.Replace((s ?? "").Normalize(NormalizationForm.FormKC), @"[\p{Cf}\p{Cc}]+", "").Replace('\u2019', '\''); }  // no invisible letters inside a word

    public static string Program(string exe)
    {
        if (string.IsNullOrEmpty(exe)) return "Windows does not let me see which program this is.";
        return Programs.IsMatch(exe) ? "This program is closed to screen control: it can run commands, hold keys or change the system." : null;
    }
    public static string Title(string title) { return Places.IsMatch(Clean(title)) ? "This looks like a page for sign-in, passwords or money. Do this part by hand." : null; }

    static bool Card(string t)  // 13 to 19 digits that pass the check of payment cards
    {
        foreach (Match m in Regex.Matches(t, @"(?:\d[ -]?){12,18}\d"))
        {
            int sum = 0; bool twice = false; string d = Regex.Replace(m.Value, @"\D", "");
            for (int i = d.Length - 1; i >= 0; i--, twice = !twice) { int n = d[i] - '0'; if (twice) { n *= 2; if (n > 9) n -= 9; } sum += n; }
            if (sum % 10 == 0) return true;
        }
        return false;
    }

    // "never: ..." | "careful" | "ask". around: all the words in the window (of a dialog, if one is open)
    public static string Judge(string kind, string exe, string name, string type, bool password, string text, string around)
    {
        name = Clean(name); text = text ?? "";
        if (password) return "never: this is a password field.";
        if (kind == "type")
        {
            if (Secret.IsMatch(name)) return "never: fields for passwords, codes, cards and papers are filled in by hand.";
            if (text.Length == 0 || text.Length > 500) return "never: a text has 1 to 500 letters.";
            if (text.Any(c => char.IsControl(c)) || Clean(text) .Length < text.Normalize(NormalizationForm.FormKC).Length) return "never: the text holds hidden signs or a line break. Press enter as a step of its own.";
            if (Card(text) || Keylike.IsMatch(text)) return "never: this looks like a card number or a key.";
            if (Browsers.IsMatch(exe) && (Address.IsMatch(name) || Scheme.IsMatch(text)))
                return Scheme.IsMatch(text) ? "never: only web addresses may be opened." : text.Length > 200 ? "never: this address is too long; it could carry something away." : "careful";
            return "ask";
        }
        if (kind == "click" || kind == "key" && (text == "enter" || text == "space"))
        {
            if (name.Trim() == "" && kind == "click") return "never: it has no name, so nobody can tell what it does.";
            if (Never.IsMatch(name) && type != "edit" && type != "document") return "never: \"" + name + "\" is a step for the user's own hand.";
            if ((Plain.IsMatch(name) || kind == "key") && Money.IsMatch(Clean(around))) return "never: the window speaks of money or of something that cannot be undone.";
            return kind == "key" || Careful.IsMatch(name) || type == "link" ? "careful" : "ask";
        }
        if (kind == "key") return Keys.Contains(text) ? text == "ctrl+s" ? "careful" : "ask" : "never: this key is not on the list.";
        return kind == "scroll" || kind == "point" ? "free" : "never: unknown step.";
    }

    public static void Check()
    {
        Action<bool, string> must = delegate(bool ok, string what) { if (!ok) throw new Exception(what); };
        foreach (string x in "cmd powershell WindowsTerminal explorer regedit Taskmgr SystemSettings KeePassXC 1Password mstsc Code claude helper python3 consent".Split(' ')) must(Program(x) != null, x);
        foreach (string x in "notepad chrome WINWORD EXCEL mspaint CalculatorApp".Split(' ')) must(Program(x) == null, x);
        must(Program(null) != null && Program("") != null, "unknown program");
        foreach (string x in new[] { "PayPal: Summary", "Sign in - Google", "Checkout - Shop", "My Bank", "Passwords - Settings", "Kasse", "Log\u200Bin" }) must(Title(x) != null, x);
        foreach (string x in new[] { "Untitled - Notepad", "Riverbanks of Ohio", "Recipes" }) must(Title(x) == null, x);
        Func<string, string, string> click = (n, around) => Judge("click", "chrome", n, "button", false, null, around);
        foreach (string x in new[] { "Buy now", "Pay $20", "PLACE ORDER", "Delete account", "Delete permanently", "Empty Recycle Bin", "Format", "Uninstall", "Install", "Allow", "I agree", "Accept all", "Sign in", "Transfer", "B\u200Buy", "\uFF22uy now", "Jetzt kaufen", "Konto l\u00f6schen", "Comprar", "Acheter", "", "  ", "Run anyway", "Enable content" })
            must(click(x, "").StartsWith("never"), "click " + x);
        foreach (string x in new[] { "Send", "Delete", "Post", "Save", "Don't save", "Don\u2019t save", "Yes", "Close" }) must(click(x, "") == "careful", "click " + x);
        foreach (string x in new[] { "Bold", "Font size", "Row 4", "Buyer name", "Payload" }) must(click(x, "") == "ask", "click " + x);
        must(click("Yes", "Permanently delete 40 files?").StartsWith("never") && click("Continue", "Order total $40").StartsWith("never") && click("OK", "This cannot be undone").StartsWith("never") && click("Yes", "Save the changes?") == "careful", "dialogs");
        Func<string, string, string, string> type = (exe, n, t) => Judge("type", exe, n, "edit", false, t, "");
        must(type("notepad", "Text", "Hello") == "ask" && type("chrome", "Address and search bar", "example.com") == "careful" && type("chrome", "Address and search bar", "https://example.com:8080/a") == "careful" && type("chrome", "Address and search bar", "localhost:8080") == "careful", "type");
        foreach (string x in new[] { "javascript:alert(1)", " JavaScript:x", "file:///C:/x", "data:text/html,x", "chrome://settings", "ms-settings:x", "view-source:https://x", "https://a.b/" + new string('x', 200) }) must(type("chrome", "Address and search bar", x).StartsWith("never"), x);
        foreach (string x in new[] { "4111 1111 1111 1111", "4111-1111-1111-1111", "a\nb", "a\u200Bb", "", new string('x', 501), "sk-abcdefghijklmnop1234", "-----BEGIN KEY" }) must(type("notepad", "Text", x).StartsWith("never"), "text " + x);
        foreach (string x in new[] { "Card number", "CVV", "Password", "PIN", "Social Security Number", "Verification code", "Passwort" }) must(type("chrome", x, "1").StartsWith("never"), "field " + x);
        must(Judge("type", "notepad", "x", "edit", true, "a", "").StartsWith("never") && Judge("click", "notepad", "x", "edit", true, null, "").StartsWith("never") && Judge("key", "notepad", "x", "edit", true, "tab", "").StartsWith("never"), "password field");
        foreach (string x in new[] { "win+r", "alt+f4", "ctrl+v", "ctrl+w", "delete", "ctrl+alt+delete", "f5", "" }) must(Judge("key", "notepad", "x", "edit", false, x, "").StartsWith("never"), "key " + x);
        must(Judge("key", "chrome", "Buy now", "button", false, "enter", "").StartsWith("never") && Judge("key", "chrome", "Buy now", "button", false, "space", "").StartsWith("never") && Judge("key", "chrome", "Search", "edit", false, "enter", "Card number") .StartsWith("never") && Judge("key", "chrome", "Search", "edit", false, "enter", "") == "careful" && Judge("key", "notepad", "x", "edit", false, "tab", "") == "ask", "enter");
        must(Judge("run", "notepad", "x", "edit", false, "x", "").StartsWith("never") && Judge("point", "notepad", "x", "edit", false, "", "") == "free", "unknown step");
    }
}

static class Win
{
    public delegate bool Each(IntPtr w, IntPtr l);
    public delegate IntPtr Hook(int code, IntPtr w, IntPtr l);
    [StructLayout(LayoutKind.Sequential)] public struct Rect { public int L, T, R, B; }
    [StructLayout(LayoutKind.Sequential)] public struct Pt { public int X, Y; }
    [StructLayout(LayoutKind.Sequential)] public struct Mouse { public int dx, dy, data; public uint flags, time; public IntPtr extra; }
    [StructLayout(LayoutKind.Sequential)] public struct Key { public ushort vk, scan; public uint flags, time; public IntPtr extra; }
    [StructLayout(LayoutKind.Explicit)] public struct Both { [FieldOffset(0)] public Mouse m; [FieldOffset(0)] public Key k; }
    [StructLayout(LayoutKind.Sequential)] public struct Input { public uint type; public Both u; }
    [DllImport("user32.dll")] public static extern bool EnumWindows(Each e, IntPtr l);
    [DllImport("user32.dll")] public static extern bool EnumChildWindows(IntPtr w, Each e, IntPtr l);
    [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr w);
    [DllImport("user32.dll")] public static extern bool IsWindow(IntPtr w);
    [DllImport("user32.dll")] public static extern bool IsIconic(IntPtr w);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int GetWindowText(IntPtr w, StringBuilder s, int n);
    [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr w, out uint pid);
    [DllImport("user32.dll")] public static extern IntPtr GetWindow(IntPtr w, uint what);
    [DllImport("user32.dll")] public static extern IntPtr GetAncestor(IntPtr w, uint what);
    [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr w);
    [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr w, int how);
    [DllImport("user32.dll")] public static extern IntPtr WindowFromPoint(Pt p);
    [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr w, out Rect r);
    [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr w, IntPtr dc, uint flags);
    [DllImport("user32.dll")] public static extern uint SendInput(uint n, Input[] i, int size);
    [DllImport("user32.dll")] public static extern bool SetCursorPos(int x, int y);
    [DllImport("user32.dll")] public static extern IntPtr SetWindowsHookEx(int id, Hook h, IntPtr mod, uint thread);
    [DllImport("user32.dll")] public static extern IntPtr CallNextHookEx(IntPtr h, int code, IntPtr w, IntPtr l);
    [DllImport("user32.dll")] public static extern bool SetProcessDpiAwarenessContext(IntPtr value);
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode)] public static extern IntPtr GetModuleHandle(string name);
    [DllImport("dwmapi.dll")] public static extern int DwmGetWindowAttribute(IntPtr w, int what, out int v, int size);
    [DllImport("dwmapi.dll")] public static extern int DwmGetWindowAttribute(IntPtr w, int what, out Rect r, int size);

    public static string Text(IntPtr w) { StringBuilder s = new StringBuilder(400); GetWindowText(w, s, 400); return s.ToString(); }
    public static uint Pid(IntPtr w) { uint p; GetWindowThreadProcessId(w, out p); return p; }
    public static Rectangle Box(IntPtr w) { Rect r; if (DwmGetWindowAttribute(w, 9, out r, 16) != 0) GetWindowRect(w, out r); return Rectangle.FromLTRB(r.L, r.T, r.R, r.B); }
    // The program whose words are in the window: apps from the Store lie in a frame of another program
    public static uint Inner(IntPtr w)
    {
        uint own = Pid(w), found = own;
        if (Name(own).Equals("ApplicationFrameHost", StringComparison.OrdinalIgnoreCase)) EnumChildWindows(w, delegate(IntPtr c, IntPtr l) { uint p = Pid(c); if (p != own) { found = p; return false; } return true; }, IntPtr.Zero);
        return found;
    }
    public static string Name(uint pid)  // empty for programs of an administrator or of the system
    {
        try { using (Process p = Process.GetProcessById((int)pid)) return p.MainModule.ModuleName.Replace(".exe", "").Replace(".EXE", ""); } catch (Exception) { return ""; }
    }
    public static string Closed(IntPtr w)  // why a window may not be touched, or null
    {
        uint pid = Inner(w); string name = Name(pid);
        if (name.Equals("ApplicationFrameHost", StringComparison.OrdinalIgnoreCase)) return "Windows does not let me see which program this is.";
        return Rules.Program(name) ?? Rules.Title(Text(w));
    }
    public static List<IntPtr> All()
    {
        List<IntPtr> r = new List<IntPtr>();
        EnumWindows(delegate(IntPtr w, IntPtr l)
        {
            int cloaked = 0; if (IsWindowVisible(w) && Text(w) != "" && GetWindow(w, 4) == IntPtr.Zero && DwmGetWindowAttribute(w, 14, out cloaked, 4) >= 0 && cloaked == 0) r.Add(w);
            return true;
        }, IntPtr.Zero);
        return r;
    }
}

class Item { public AutomationElement e; public string name, type, value; public bool password; public Rectangle box; }

// The thin frame around the window he works, and the note that says how to stop him
class Frame : Form
{
    public IntPtr target; readonly System.Windows.Forms.Timer t = new System.Windows.Forms.Timer { Interval = 120 }; Rectangle last; readonly Label l = new Label();
    protected override bool ShowWithoutActivation { get { return true; } }
    protected override CreateParams CreateParams { get { CreateParams p = base.CreateParams; p.ExStyle |= 0x08000000 | 0x80 | 0x20 | 0x80000; return p; } }  // no focus, not in the taskbar, clicks go through
    public Frame()
    {
        FormBorderStyle = FormBorderStyle.None; TopMost = true; BackColor = Color.FromArgb(255, 140, 40); StartPosition = FormStartPosition.Manual; Opacity = 0.95;
        l.Text = "  The Nightwatch works here.  Esc stops it  "; l.AutoSize = true; l.Font = new Font("Segoe UI Semibold", 9); l.ForeColor = Color.Black; Controls.Add(l);
        t.Tick += delegate { Follow(); }; t.Start();
    }
    void Follow()
    {
        if (target == IntPtr.Zero || !Win.IsWindow(target) || Win.IsIconic(target)) { Hide(); last = Rectangle.Empty; return; }
        Rectangle b = Rectangle.Inflate(Win.Box(target), 4, 4); if (b == last) return; last = b; Bounds = b; l.Location = new Point((b.Width - l.Width) / 2, 0);
        Region r = new Region(new Rectangle(0, 0, b.Width, b.Height)); r.Exclude(new Rectangle(4, 4, b.Width - 8, b.Height - 8)); r.Union(l.Bounds); Region = r; if (!Visible) Show();
    }
}

// Shows where something is, for "show me"
class Ring : Form
{
    protected override bool ShowWithoutActivation { get { return true; } }
    protected override CreateParams CreateParams { get { CreateParams p = base.CreateParams; p.ExStyle |= 0x08000000 | 0x80 | 0x20 | 0x80000; return p; } }
    public Ring(Rectangle b)
    {
        FormBorderStyle = FormBorderStyle.None; TopMost = true; BackColor = Color.FromArgb(255, 60, 60); StartPosition = FormStartPosition.Manual; Bounds = Rectangle.Inflate(b, 9, 9);
        Region r = new Region(new Rectangle(0, 0, Width, Height)); r.Exclude(new Rectangle(5, 5, Width - 10, Height - 10)); Region = r;
    }
}

// The question before each step. Only the user's own mouse counts: a click made by a program is not taken
class Question : Form
{
    public string said; readonly Hands hands; int wait;
    protected override bool ShowWithoutActivation { get { return true; } }
    protected override CreateParams CreateParams { get { CreateParams p = base.CreateParams; p.ExStyle |= 0x08000000 | 0x80; return p; } }
    public Question(Hands h, string what, string why, Bitmap look, bool careful, bool show, Rectangle avoid)
    {
        hands = h; FormBorderStyle = FormBorderStyle.None; TopMost = true; StartPosition = FormStartPosition.Manual; BackColor = Color.FromArgb(21, 25, 24); ForeColor = Color.White; Font = new Font("Segoe UI", 10); AutoSize = true; AutoSizeMode = AutoSizeMode.GrowAndShrink; Padding = new Padding(3);
        int wide = Font.Height * 23;
        FlowLayoutPanel all = new FlowLayoutPanel { FlowDirection = FlowDirection.TopDown, WrapContents = false, AutoSize = true, AutoSizeMode = AutoSizeMode.GrowAndShrink, Padding = new Padding(14, 10, 14, 12), BackColor = BackColor }, foot = new FlowLayoutPanel { AutoSize = true, Margin = new Padding(0, 10, 0, 0) };
        Color accent = careful ? Color.FromArgb(255, 170, 60) : Color.FromArgb(111, 224, 187);
        all.Controls.Add(new Label { Text = show ? "The Nightwatch shows you" : careful ? "Look closely: this can send, save or remove something" : "May The Nightwatch do this?", ForeColor = accent, AutoSize = true, MaximumSize = new Size(wide, 0), Font = new Font("Segoe UI Semibold", 10), UseMnemonic = false });
        all.Controls.Add(new Label { Text = what, AutoSize = true, MaximumSize = new Size(wide, 0), Font = new Font("Segoe UI Semibold", 11.5f), Margin = new Padding(3, 6, 3, 4), UseMnemonic = false });
        if (look != null) all.Controls.Add(new PictureBox { Image = look, SizeMode = PictureBoxSizeMode.Zoom, Size = new Size(wide, Math.Min(Font.Height * 6, wide * look.Height / Math.Max(1, look.Width))), Margin = new Padding(3, 4, 3, 4) });
        if (why != "") all.Controls.Add(new Label { Text = (show || why.StartsWith("The task: ") ? "" : "Its reason: ") + why, ForeColor = Color.FromArgb(170, 180, 176), AutoSize = true, MaximumSize = new Size(wide, 0), UseMnemonic = false });
        Button yes = Make(show ? "Next" : "Allow", accent, Color.Black, "yes"), no = Make(why.StartsWith("The task: ") ? "No" : "Skip this step", Color.FromArgb(45, 52, 50), Color.White, "no"), stop = Make("Stop", Color.FromArgb(150, 40, 36), Color.White, "stop");
        foot.Controls.Add(yes); if (!show) foot.Controls.Add(no); foot.Controls.Add(stop); all.Controls.Add(foot); Controls.Add(all); BackColor = accent;
        if (careful && !show)  // time to read, and no slip from the click before
        {
            wait = 2; yes.Enabled = false; yes.Text = "Allow (2)"; System.Windows.Forms.Timer t = new System.Windows.Forms.Timer { Interval = 1000 };
            t.Tick += delegate { wait--; yes.Text = wait > 0 ? "Allow (" + wait + ")" : "Allow"; if (wait <= 0) { yes.Enabled = true; t.Stop(); } }; t.Start();
        }
        Load += delegate
        {
            Rectangle s = Screen.FromRectangle(avoid).WorkingArea; Point[] at = { new Point(s.Right - Width - 16, s.Bottom - Height - 16), new Point(s.Left + 16, s.Bottom - Height - 16), new Point(s.Right - Width - 16, s.Top + 16), new Point(s.Left + 16, s.Top + 16) };
            Location = at.Cast<Point?>().FirstOrDefault(p => !new Rectangle(p.Value, Size).IntersectsWith(Rectangle.Inflate(avoid, 12, 12))) ?? at[0];
        };
    }
    Button Make(string text, Color back, Color fore, string answer)
    {
        Button b = new Button { Text = text, Name = answer, BackColor = back, ForeColor = fore, FlatStyle = FlatStyle.Flat, AutoSize = true, Padding = new Padding(8, 3, 8, 3), Font = new Font("Segoe UI Semibold", 10), TabStop = false };
        b.FlatAppearance.BorderSize = 0; b.MouseDown += delegate { b.Tag = hands.Real(new Rectangle(b.PointToScreen(Point.Empty), b.Size)); };
        b.Click += delegate { if (Equals(b.Tag, true) || answer == "stop") { said = answer; Close(); } }; return b;
    }
}

class Hands
{
    const int Steps = 60, Minutes = 20, Answer = Testing ? 9 : 120;
    readonly JavaScriptSerializer json = new JavaScriptSerializer { MaxJsonLength = int.MaxValue };
    readonly Dictionary<IntPtr, uint[]> mine = new Dictionary<IntPtr, uint[]>(); List<Item> items = new List<Item>(); string around = "";
    IntPtr now; bool show; volatile bool stopped; string reason = "stopped by the user"; int steps; DateTime end; Form ui; Frame frame; Win.Hook keys, mouse; long realDown, realInput; Win.Pt realAt; Question question;

#if TEST
    const bool Testing = true;
#else
    const bool Testing = false;
#endif
    // ---- the user's own hand: Windows marks what a program made up
    public bool Real(Rectangle b)
    {
#if TEST
        return true;
#else
        return Environment.TickCount - Interlocked.Read(ref realDown) < 1500 && b.Contains(realAt.X, realAt.Y);
#endif
    }
    void Hook()
    {
        keys = delegate(int code, IntPtr w, IntPtr l)
        {
            if (code >= 0 && ((Marshal.ReadInt32(l, 8) & 0x12) == 0 || Testing && Marshal.ReadInt32(l) == 27)) { Interlocked.Exchange(ref realInput, Environment.TickCount); if (Marshal.ReadInt32(l) == 27 && mine.Count > 0) Stop("Esc was pressed"); }
            return Win.CallNextHookEx(IntPtr.Zero, code, w, l);
        };
        mouse = delegate(int code, IntPtr w, IntPtr l)
        {
            if (code >= 0 && (Marshal.ReadInt32(l, 12) & 3) == 0 && ((int)w == 0x201 || (int)w == 0x204)) { realAt = new Win.Pt { X = Marshal.ReadInt32(l), Y = Marshal.ReadInt32(l, 4) }; Interlocked.Exchange(ref realDown, Environment.TickCount); Interlocked.Exchange(ref realInput, Environment.TickCount); }
            return Win.CallNextHookEx(IntPtr.Zero, code, w, l);
        };
        IntPtr me = Win.GetModuleHandle(null);
        if (Win.SetWindowsHookEx(13, keys, me, 0) == IntPtr.Zero || Win.SetWindowsHookEx(14, mouse, me, 0) == IntPtr.Zero) throw new Exception("Esc could not be watched, so nothing is started.");
    }
    void Stop(string why) { if (stopped) return; reason = why; stopped = true; ui.BeginInvoke((MethodInvoker)delegate { if (question != null) { question.said = "stop"; question.Close(); } }); }

    // ---- which windows are his
    bool Ours(IntPtr w)  // one he was given, or a dialog that belongs to it
    {
        for (int i = 0; i < 8 && w != IntPtr.Zero; i++, w = Win.GetWindow(w, 4)) if (mine.ContainsKey(w)) return mine[w][0] == Win.Pid(w);
        return false;
    }
    string Trouble()  // asked before and after the user's answer, each time
    {
        if (stopped) return "STOPPED: " + reason;
        if (DateTime.Now > end) return "STOPPED: the time for one task is over (" + Minutes + " minutes)";
        if (!Win.IsWindow(now) || !mine.ContainsKey(now) || mine[now][0] != Win.Pid(now)) return "STOPPED: the window is gone";
        string why = Win.Closed(now); if (why != null) return "STOPPED: " + why;
        IntPtr top = Top(); return top == now ? null : Rules.Title(Win.Text(top)) == null ? null : "STOPPED: " + Rules.Title(Win.Text(top));
    }
    IntPtr Top()  // the dialog lying over the window, if there is one
    {
        IntPtr found = IntPtr.Zero;
        Win.EnumWindows(delegate(IntPtr w, IntPtr l) { if (w != now && Win.IsWindowVisible(w) && Win.GetWindow(w, 4) != IntPtr.Zero && Ours(w) && Win.Box(w).Width > 60 && Win.Box(w).Height > 40) { found = w; return false; } return w != now; }, IntPtr.Zero);
        return found == IntPtr.Zero ? now : found;
    }

    // ---- reading
    static readonly Dictionary<int, string> Types = new Dictionary<int, string> { { ControlType.Button.Id, "button" }, { ControlType.SplitButton.Id, "button" }, { ControlType.CheckBox.Id, "checkbox" }, { ControlType.RadioButton.Id, "choice" }, { ControlType.ComboBox.Id, "list" }, { ControlType.Edit.Id, "edit" }, { ControlType.Document.Id, "document" }, { ControlType.Hyperlink.Id, "link" }, { ControlType.ListItem.Id, "entry" }, { ControlType.DataItem.Id, "entry" }, { ControlType.TreeItem.Id, "entry" }, { ControlType.MenuItem.Id, "menu" }, { ControlType.TabItem.Id, "tab" }, { ControlType.Slider.Id, "slider" }, { ControlType.Text.Id, "text" }, { ControlType.HeaderItem.Id, "header" } };
    static string Short(string s, int n) { s = Regex.Replace(s ?? "", @"\s+", " ").Trim(); return s.Length > n ? s.Substring(0, n) + "..." : s; }
    object Read()
    {
        string why = Trouble(); if (why != null) return Say(why);
        IntPtr top = Top(); AutomationElement root = AutomationElement.FromHandle(top); List<Item> found = new List<Item>(); List<string> words = new List<string>();
        CacheRequest c = new CacheRequest(); foreach (AutomationProperty p in new[] { AutomationElement.NameProperty, AutomationElement.ControlTypeProperty, AutomationElement.BoundingRectangleProperty, AutomationElement.IsPasswordProperty, AutomationElement.ProcessIdProperty }) c.Add(p);
        Condition those = new AndCondition(new PropertyCondition(AutomationElement.IsOffscreenProperty, false), new PropertyCondition(AutomationElement.IsEnabledProperty, true), new OrCondition(Types.Keys.Select(k => (Condition)new PropertyCondition(AutomationElement.ControlTypeProperty, ControlType.LookupById(k))).ToArray()));
        Rectangle box = Win.Box(top);
        for (int again = 0; again < 3 && found.Count == 0; again++)  // browsers wake up for this only when asked the first time
        {
            if (again > 0) Thread.Sleep(700);
            AutomationElementCollection all; using (c.Activate()) all = root.FindAll(TreeScope.Descendants, those);
            foreach (AutomationElement e in all)
            {
                System.Windows.Rect r = e.Cached.BoundingRectangle; if (r.IsEmpty || r.Width < 3 || r.Height < 3) continue;
                Rectangle b = Rectangle.Intersect(box, new Rectangle((int)r.X, (int)r.Y, (int)r.Width, (int)r.Height)); if (b.Width < 3 || b.Height < 3) continue;
                Item i = new Item { e = e, name = Short(e.Cached.Name, 120), type = Types[e.Cached.ControlType.Id], password = e.Cached.IsPassword, box = b };
                if (i.name != "") words.Add(i.name);
                if (i.name == "" && i.type != "edit" && i.type != "document") continue;
                if (i.type == "text" && found.Any(x => x.name == i.name) || found.Count >= 140) continue;
                if (!i.password) i.value = Value(e, i.type);
                found.Add(i);
            }
        }
        items = found; around = string.Join(" | ", words);
        return new { ok = true, window = Short(Win.Text(now), 120), dialog = top == now ? null : Short(Win.Text(top), 120), program = Win.Name(Win.Inner(now)), windows = mine.Keys.Select(w => Short(Win.Text(w), 80)).ToList(), at = mine.Keys.ToList().IndexOf(now),
            items = items.Select((i, n) => new { n = n, type = i.password ? "password" : i.type, name = i.name, value = i.value }).ToList() };
    }
    static string Value(AutomationElement e, string type)
    {
        try
        {
            object p;
            if ((type == "edit" || type == "list" || type == "document") && e.TryGetCurrentPattern(ValuePattern.Pattern, out p) && ((ValuePattern)p).Current.Value != "") return Short(((ValuePattern)p).Current.Value, type == "document" ? 1500 : 200);
            if (type == "document" && e.TryGetCurrentPattern(TextPattern.Pattern, out p)) return Short(((TextPattern)p).DocumentRange.GetText(1500), 1500);
            if (type == "checkbox" && e.TryGetCurrentPattern(TogglePattern.Pattern, out p)) return ((TogglePattern)p).Current.ToggleState.ToString().ToLowerInvariant();
            if ((type == "choice" || type == "tab" || type == "entry") && e.TryGetCurrentPattern(SelectionItemPattern.Pattern, out p) && ((SelectionItemPattern)p).Current.IsSelected) return "selected";
        }
        catch (Exception) { }
        return null;
    }
    Bitmap Shot(IntPtr w)
    {
        Win.Rect r; Win.GetWindowRect(w, out r); Bitmap b = new Bitmap(Math.Max(1, r.R - r.L), Math.Max(1, r.B - r.T));
        using (Graphics g = Graphics.FromImage(b))
        {
            IntPtr dc = g.GetHdc(); Win.PrintWindow(w, dc, 2); g.ReleaseHdc(dc);
            foreach (Item i in items.Where(x => x.password)) g.FillRectangle(Brushes.Black, new Rectangle(i.box.X - r.L, i.box.Y - r.T, i.box.Width, i.box.Height));
        }
        return b;
    }
    object Picture()  // for reading what has no words; only of his window, and never of a closed one
    {
        object first = Read(); string why = Trouble(); if (why != null) return Say(why);
        using (Bitmap b = Shot(Top())) using (MemoryStream m = new MemoryStream())
        {
            double k = Math.Min(1, 896.0 / Math.Max(b.Width, b.Height)); using (Bitmap s = new Bitmap(b, Math.Max(1, (int)(b.Width * k)), Math.Max(1, (int)(b.Height * k)))) s.Save(m, ImageFormat.Png);
            return new { ok = true, png = Convert.ToBase64String(m.ToArray()) };
        }
    }

    // ---- acting
    static object Say(string s) { return new { ok = false, said = s }; }
    string Ask(string what, string why, Item i, bool careful, bool pointing)
    {
        Bitmap look = null; IntPtr top = Top(); Rectangle avoid = i != null ? i.box : Win.Box(top);
        if (i != null) try
            {
                Win.Rect r; Win.GetWindowRect(top, out r); using (Bitmap all = Shot(top)) using (Graphics g = Graphics.FromImage(all))
                {
                    Rectangle b = new Rectangle(i.box.X - r.L, i.box.Y - r.T, i.box.Width, i.box.Height); using (Pen p = new Pen(Color.Red, 3)) g.DrawRectangle(p, Rectangle.Inflate(b, 3, 3));
                    Rectangle part = Rectangle.Intersect(new Rectangle(0, 0, all.Width, all.Height), Rectangle.Inflate(b, 160, 50)); if (part.Width > 0 && part.Height > 0) look = all.Clone(part, all.PixelFormat);
                }
            }
            catch (Exception) { look = null; }
        ManualResetEvent done = new ManualResetEvent(false); string said = "stop"; Ring ring = null;
        ui.Invoke((MethodInvoker)delegate
        {
            if (stopped) { done.Set(); return; }
            if (pointing && i != null) { ring = new Ring(i.box); ring.Show(); }
            question = new Question(this, what, why, look, careful, pointing, avoid);
            question.FormClosed += delegate { said = question.said ?? "stop"; question = null; if (ring != null) ring.Close(); done.Set(); }; question.Show();
        });
        if (!done.WaitOne(Answer * 1000)) { Stop("nobody answered for two minutes"); done.WaitOne(3000); }
        if (said == "stop") Stop("stopped by the user");
        return said;
    }
    AutomationElement Focused() { try { AutomationElement f = AutomationElement.FocusedElement; return f != null && mine.Values.Any(p => p.Contains((uint)f.Current.ProcessId)) ? f : null; } catch (Exception) { return null; } }
    bool Front()  // his window lies in front, or nothing is sent at all
    {
        IntPtr top = Top(); if (Win.IsIconic(now)) Win.ShowWindow(now, 9);
        for (int i = 0; i < 6; i++)
        {
            if (Ours(Win.GetForegroundWindow())) return true;
            if (i == 1) Press(0x12, false); // Windows gives the front only to a program that has just sent a key
            if (i == 1) Press(0x12, true);
            Win.SetForegroundWindow(top); Thread.Sleep(120);
        }
        return Ours(Win.GetForegroundWindow());
    }
    static void Press(ushort vk, bool up) { Send(new Win.Input { type = 1, u = new Win.Both { k = new Win.Key { vk = vk, flags = up ? 2u : 0u } } }); }
    static void Send(params Win.Input[] i) { Win.SendInput((uint)i.Length, i, Marshal.SizeOf(typeof(Win.Input))); }
    static bool Same(AutomationElement a, AutomationElement b) { try { return Automation.Compare(a, b); } catch (Exception) { return false; } }

    string Click(Item i)  // exactly this item, and nothing that slid over it meanwhile
    {
        System.Windows.Rect r = i.e.Current.BoundingRectangle; if (r.IsEmpty) return "it is gone";
        Rectangle b = Rectangle.Intersect(Win.Box(Top()), new Rectangle((int)r.X, (int)r.Y, (int)r.Width, (int)r.Height)); if (b.Width < 3 || b.Height < 3) return "it is out of sight";
        if (Math.Abs(b.X - i.box.X) > 6 || Math.Abs(b.Y - i.box.Y) > 6) return "it moved after you were asked";
        Win.Pt p = new Win.Pt { X = b.X + b.Width / 2, Y = b.Y + b.Height / 2 };
        if (!Ours(Win.GetAncestor(Win.WindowFromPoint(p), 2))) return "another window lies over it";
        AutomationElement at = AutomationElement.FromPoint(new System.Windows.Point(p.X, p.Y)); bool hit = false;
        for (int n = 0; n < 15 && at != null && !hit; n++) { hit = Same(at, i.e); if (!hit) at = TreeWalker.RawViewWalker.GetParent(at); }
        if (!hit) return "something else lies over it";
        Win.SetCursorPos(p.X, p.Y); Thread.Sleep(60); if (stopped) return "stopped";
        if (!Ours(Win.GetAncestor(Win.WindowFromPoint(p), 2))) return "another window came in between";
        Send(new Win.Input { u = new Win.Both { m = new Win.Mouse { flags = 2 } } }, new Win.Input { u = new Win.Both { m = new Win.Mouse { flags = 4 } } }); Thread.Sleep(250); return null;
    }
    string Type(Item i, string text)
    {
        string bad = Click(i); if (bad != null) return bad;
        AutomationElement f = Focused(); bool on = false; for (int n = 0; n < 8 && f != null && !on; n++) { on = Same(f, i.e); if (!on) f = TreeWalker.RawViewWalker.GetParent(f); }
        if (!on) return "the field did not take the cursor"; if (AutomationElement.FocusedElement.Current.IsPassword) return "it is a password field";
        if (i.type != "document" && !string.IsNullOrEmpty(i.value)) { Press(0x11, false); Press(0x41, false); Press(0x41, true); Press(0x11, true); Thread.Sleep(80); }
        long since = Environment.TickCount; int sent = 0;
        foreach (char ch in text)
        {
            if (stopped) return "stopped after " + sent + " letters";
            if (Interlocked.Read(ref realInput) > since) return "you typed or clicked yourself, so I stopped after " + sent + " letters";
            if (sent % 8 == 0 && (!Ours(Win.GetForegroundWindow()) || Focused() == null)) return "the window lost the cursor after " + sent + " letters";
            Send(new Win.Input { type = 1, u = new Win.Both { k = new Win.Key { scan = ch, flags = 4 } } }, new Win.Input { type = 1, u = new Win.Both { k = new Win.Key { scan = ch, flags = 6 } } }); sent++; Thread.Sleep(8);
        }
        return null;
    }
    static readonly Dictionary<string, ushort> Codes = new Dictionary<string, ushort> { { "enter", 13 }, { "space", 32 }, { "tab", 9 }, { "escape", 27 }, { "up", 38 }, { "down", 40 }, { "left", 37 }, { "right", 39 }, { "home", 36 }, { "end", 35 }, { "pageup", 33 }, { "pagedown", 34 }, { "backspace", 8 }, { "a", 65 }, { "z", 90 }, { "y", 89 }, { "f", 70 }, { "s", 83 } };

    object Act(Dictionary<string, object> q)
    {
        string why = Trouble(); if (why != null) return Say(why);
        string kind = Convert.ToString(q["kind"]), text = q.ContainsKey("text") ? Convert.ToString(q["text"]) : "", said = Short(q.ContainsKey("why") ? Convert.ToString(q["why"]) : "", 200), exe = Win.Name(Win.Inner(now));
        int n = q.ContainsKey("item") && q["item"] != null ? Convert.ToInt32(q["item"]) : -1; Item i = n >= 0 && n < items.Count ? items[n] : null;
        if (++steps > Steps) { Stop("more than " + Steps + " steps for one task"); return Say("STOPPED: " + reason); }
        if (kind == "scroll") return Scroll(text == "up");
        if ((kind == "click" || kind == "type" || kind == "point") && i == null) return Say("NOT DONE: there is no item " + n + ".");
        if (show && kind != "point") return Say("NOT DONE: you may only point here; the user does it.");
        if (kind == "point") { string a = Ask(said == "" ? "\"" + i.name + "\"" : said, "It is marked in red. Do it yourself if you want to, then press Next.", i, false, true); return a == "stop" ? Say("STOPPED: " + reason) : new { ok = true, said = "The user saw it and went on." }; }
        Item about = i;
        if (kind == "key")  // enter and space press what has the cursor
        {
            AutomationElement f = Focused(); if (f == null) return Say("NOT DONE: the cursor is not in this window. Click a field first.");
            string t; Types.TryGetValue(f.Current.ControlType.Id, out t); about = new Item { e = f, name = Short(f.Current.Name, 120), type = t ?? "", password = f.Current.IsPassword };
        }
        if (kind == "click" && i.type == "text") return Say("NOT DONE: this is only a text.");
        if (kind == "type" && i.type != "edit" && i.type != "document" && i.type != "list") return Say("NOT DONE: nothing can be typed there.");
        string verdict = Rules.Judge(kind, exe, about.name, about.type, about.password, text, around);
        if (verdict.StartsWith("never")) return Say("REFUSED: " + verdict.Substring(7) + " Do not try another way; tell the user to do this part.");
        string where = " in " + exe + ", \"" + Short(Win.Text(Top()), 60) + "\"";
        string what = kind == "click" ? "Click \"" + i.name + "\"" + where : kind == "key" ? "Press " + text.ToUpperInvariant() + (about.name == "" ? "" : " on \"" + about.name + "\"") + where
            : (i.type != "document" && !string.IsNullOrEmpty(i.value) ? "Replace \"" + Short(i.value, 80) + "\" with" : "Type") + " \"" + text + "\"" + (i.name == "" ? "" : " into \"" + i.name + "\"") + where;
        string answer = Ask(what, said, i, verdict == "careful", false);
        if (answer == "stop" || stopped) return Say("STOPPED: " + reason); if (answer != "yes") return Say("SKIPPED: the user does not want this step. Do not ask for it again.");
        why = Trouble(); if (why != null) return Say(why);
        try  // the world may have changed while the user read: the same item with the same name, or nothing
        {
            if (Short(about.e.Current.Name, 120) != about.name || about.e.Current.IsPassword || !about.e.Current.IsEnabled) return Say("NOT DONE: it changed after the user was asked.");
            if (!Front()) return Say("NOT DONE: the window could not be brought to the front.");
            string bad = null;
            if (kind == "click") bad = Click(i);
            else if (kind == "type") bad = Type(i, text);
            else
            {
                AutomationElement f = Focused(); if (f == null || !Same(f, about.e)) return Say("NOT DONE: the cursor is somewhere else now.");
                string[] k = text.Split('+'); ushort hold = k.Length < 2 ? (ushort)0 : k[0] == "ctrl" ? (ushort)0x11 : (ushort)0x10;
                if (hold != 0) Press(hold, false); Press(Codes[k[k.Length - 1]], false); Press(Codes[k[k.Length - 1]], true); if (hold != 0) Press(hold, true);
            }
            Thread.Sleep(400); return bad == null ? new { ok = true, said = "Done." } : Say((stopped ? "STOPPED: " : "NOT DONE: ") + bad + ".");
        }
        catch (ElementNotAvailableException) { return Say("NOT DONE: it is gone."); }
    }
    object Scroll(bool up)
    {
        if (!Front()) return Say("NOT DONE: the window could not be brought to the front.");
        Rectangle b = Win.Box(Top()); Win.Pt p = new Win.Pt { X = b.X + b.Width / 2, Y = b.Y + b.Height / 2 }; if (!Ours(Win.GetAncestor(Win.WindowFromPoint(p), 2))) return Say("NOT DONE: another window lies over it.");
        Win.SetCursorPos(p.X, p.Y); Send(new Win.Input { u = new Win.Both { m = new Win.Mouse { data = up ? 480 : -480, flags = 0x800 } } }); Thread.Sleep(400); return new { ok = true, said = "Scrolled." };
    }

    object Do(Dictionary<string, object> q)
    {
        switch (Convert.ToString(q["do"]))
        {
            case "begin":
                if (mine.Count > 0) return Say("STOPPED: begun already");
                foreach (object o in (System.Collections.IEnumerable)q["windows"])
                {
                    IntPtr w = new IntPtr(Convert.ToInt64(o)); if (!Win.All().Contains(w)) return Say("STOPPED: a window you picked is gone"); string why = Win.Closed(w); if (why != null) return Say("STOPPED: " + why);
                    if (mine.Count < 3) mine[w] = new[] { Win.Pid(w), Win.Inner(w) };
                }
                if (mine.Count == 0) return Say("STOPPED: no window was picked");
                show = q.ContainsKey("show") && Equals(q["show"], true); now = mine.Keys.First(); end = DateTime.Now.AddMinutes(Minutes); ui.Invoke((MethodInvoker)delegate { frame = new Frame { target = now }; });
                {   // before a word is read: whoever wrote the wish, a page, a script or another program, only the user's own hand begins it
                    string said = Ask((show ? "Look at and point into: " : "Work in: ") + string.Join(", ", mine.Keys.Select(w => "\"" + Short(Win.Text(w), 60) + "\" (" + Win.Name(Win.Inner(w)) + ")")), "The task: " + Short(q.ContainsKey("task") ? Convert.ToString(q["task"]) : "", 300), null, false, false);
                    if (said != "yes") { Stop("you did not allow it"); return Say("STOPPED: " + reason); } return new { ok = true };
                }
            case "read": return Read();
            case "picture": return Picture();
            case "window": { int n = Convert.ToInt32(q["n"]); if (n < 0 || n >= mine.Count) return Say("NOT DONE: there is no such window."); now = mine.Keys.ElementAt(n); frame.target = now; items.Clear(); return new { ok = true, said = "Now in this window." }; }
            case "act": return Act(q);
        }
        return Say("NOT DONE: unknown");
    }

    void Serve()
    {
        TextWriter o = new StreamWriter(Console.OpenStandardOutput(), new UTF8Encoding(false)) { AutoFlush = true }; TextReader i = new StreamReader(Console.OpenStandardInput(), new UTF8Encoding(false));
        System.Collections.Concurrent.BlockingCollection<string> lines = new System.Collections.Concurrent.BlockingCollection<string>();
        new Thread(delegate() { string l; try { while ((l = i.ReadLine()) != null) lines.Add(l); } finally { Environment.Exit(0); } }) { IsBackground = true }.Start();  // whoever started me is gone: nothing goes on without it, not even an open question
        foreach (string line in lines.GetConsumingEnumerable())
        {
            object r; try { r = Do(json.Deserialize<Dictionary<string, object>>(line)); } catch (Exception e) { r = Say("NOT DONE: " + Short(e.Message, 200)); }
            o.WriteLine(json.Serialize(r));
        }
    }

    [STAThread]
    static int Main(string[] a)
    {
        Win.SetProcessDpiAwarenessContext(new IntPtr(-4)); TextWriter o = new StreamWriter(Console.OpenStandardOutput(), new UTF8Encoding(false)) { AutoFlush = true };
        if (a.Length == 1 && a[0] == "/check") { try { Rules.Check(); o.WriteLine("rules OK"); return 0; } catch (Exception e) { o.WriteLine("rules BAD: " + e.Message); return 1; } }
        if (a.Length == 1 && a[0] == "/windows")
        {
            o.WriteLine(new JavaScriptSerializer().Serialize(Win.All().Select(w => new { id = w.ToInt64(), title = Short(Win.Text(w), 120), program = Win.Name(Win.Inner(w)), closed = Win.Closed(w) }).Where(x => x.title != "Program Manager").ToList())); return 0;
        }
        bool first; using (Mutex one = new Mutex(true, "Local\\nightwatch-hands", out first))
        {
            if (!first) { o.WriteLine("{\"ok\":false,\"said\":\"STOPPED: screen control is running already\"}"); return 1; }
            Application.EnableVisualStyles(); Hands h = new Hands(); h.ui = new Form { ShowInTaskbar = false, FormBorderStyle = FormBorderStyle.None, Opacity = 0, Size = new Size(1, 1) }; IntPtr made = h.ui.Handle; h.Hook();
            new Thread(h.Serve) { IsBackground = true }.Start(); Application.Run(); return 0;
        }
    }
}

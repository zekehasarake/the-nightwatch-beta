// The program's own window: shows its page with the WebView2 part of Windows, no browser around it.
// helper.exe URL PROFILE_FOLDER; without them (started from the taskbar) it starts the whole program, as start.txt says.
// Built by page.py with the C# 5 compiler that comes with Windows.
using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

[assembly: AssemblyTitle("The Nightwatch")]
[assembly: AssemblyProduct("The Nightwatch")]

class Shell : Form
{
    [DllImport("user32.dll")] static extern bool SetProcessDpiAwarenessContext(IntPtr value);
    [DllImport("user32.dll")] static extern bool SetForegroundWindow(IntPtr window);
    [DllImport("user32.dll")] static extern bool ShowWindow(IntPtr window, int how);
    [DllImport("user32.dll")] static extern bool IsIconic(IntPtr window);
    [DllImport("user32.dll")] static extern bool IsZoomed(IntPtr window);
    [DllImport("user32.dll")] static extern int GetSystemMetricsForDpi(int what, uint dpi);
    [DllImport("user32.dll")] static extern bool SetWindowPos(IntPtr window, IntPtr after, int x, int y, int w, int h, uint flags);
    [DllImport("dwmapi.dll")] static extern int DwmSetWindowAttribute(IntPtr window, int what, ref int value, int size);

    static readonly string Here = AppDomain.CurrentDomain.BaseDirectory;
    readonly string url, folder, place;
    readonly WebView2 web = new WebView2();
    Size normal;
    FormWindowState was = FormWindowState.Normal;
    bool bare = true;  // no title bar: the page has the buttons and is the handle to drag

    int Edge { get { return GetSystemMetricsForDpi(33, (uint)DeviceDpi) + GetSystemMetricsForDpi(92, (uint)DeviceDpi); } }

    protected override void WndProc(ref Message m)
    {
        if (m.Msg == 0x83 && m.WParam != IntPtr.Zero && bare)  // WM_NCCALCSIZE: the page also gets the title bar's place; the other edges stay, to resize by
        {
            int top = Marshal.ReadInt32(m.LParam, 4);
            base.WndProc(ref m);
            Marshal.WriteInt32(m.LParam, 4, top + (IsZoomed(Handle) ? Edge : 0));  // maximized, the window's edge lies outside the screen
            return;
        }
        base.WndProc(ref m);
        if (m.Msg == 0x84 && bare && m.Result == (IntPtr)1 && !IsZoomed(Handle)) m.Result = (IntPtr)12;  // WM_NCHITTEST: the strip above the page resizes upwards
    }

    void Frame(bool own)
    {
        if (bare == own) return;
        bare = own;
        SetWindowPos(Handle, IntPtr.Zero, 0, 0, 0, 0, 0x37);  // only: work out the frame again
    }

    Shell(string url, string folder)
    {
        this.url = url;
        this.folder = folder;
        place = Path.Combine(Here, "place.txt");
        bool light = Convert.ToInt32(Microsoft.Win32.Registry.GetValue(@"HKEY_CURRENT_USER\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize", "AppsUseLightTheme", 1) ?? 1) != 0;
        BackColor = light ? Color.FromArgb(243, 245, 244) : Color.FromArgb(11, 13, 13);
        int dark = light ? 0 : 1;
        DwmSetWindowAttribute(Handle, 20, ref dark, 4);
        int line = light ? 0xE4E7E2 : 0x282A23;  // the thin line around, instead of the accent colour of Windows
        DwmSetWindowAttribute(Handle, 34, ref line, 4);
        Padding = new Padding(0, 4, 0, 0);
        Resize += delegate
        {
            Padding = new Padding(0, WindowState == FormWindowState.Maximized ? 0 : 4, 0, 0);
            if (WindowState == FormWindowState.Normal && was != WindowState)  // Windows Forms adds the title bar's height each time it comes back
            {
                Size right = normal;
                BeginInvoke((MethodInvoker)delegate { Size = right; });
            }
            else if (WindowState == FormWindowState.Normal) normal = Size;
            was = WindowState;
        };
        Text = "The Nightwatch";
        Icon = new Icon(Path.Combine(Here, "icon.ico"));
        MinimumSize = new Size(420, 480);
        StartPosition = FormStartPosition.Manual;
        Rectangle screen = Screen.PrimaryScreen.WorkingArea;
        int w = Math.Min(560 * DeviceDpi / 96, screen.Width), h = Math.Min(920 * DeviceDpi / 96, screen.Height);
        Bounds = new Rectangle(screen.X + (screen.Width - w) / 2, screen.Y + (screen.Height - h) / 2, w, h);
        try
        {
            string[] p = File.ReadAllText(place).Split(' ');
            Rectangle old = new Rectangle(int.Parse(p[0]), int.Parse(p[1]), int.Parse(p[2]), int.Parse(p[3]));
            foreach (Screen s in Screen.AllScreens)  // a screen may be gone since
                if (s.WorkingArea.Contains(old.X + old.Width / 2, old.Y + 20)) Bounds = old;
            normal = Size;
            if (p[4] == "1") WindowState = FormWindowState.Maximized;
        }
        catch (Exception) { normal = Size; }  // the first start
        web.Dock = DockStyle.Fill;
        web.DefaultBackgroundColor = BackColor;
        Controls.Add(web);
        Load += Begin;
        FormClosing += delegate
        {
            Rectangle b = WindowState == FormWindowState.Normal ? Bounds : RestoreBounds;
            try { File.WriteAllText(place, b.X + " " + b.Y + " " + normal.Width + " " + normal.Height + " " + (WindowState == FormWindowState.Maximized ? 1 : 0)); } catch (IOException) { }
        };
    }

    async void Begin(object sender, EventArgs e)
    {
        try
        {
            await web.EnsureCoreWebView2Async(await CoreWebView2Environment.CreateAsync(null, folder));
            CoreWebView2 core = web.CoreWebView2;
            core.Settings.AreDevToolsEnabled = core.Settings.IsStatusBarEnabled = core.Settings.IsPasswordAutosaveEnabled = core.Settings.IsGeneralAutofillEnabled = false;
            core.NavigationStarting += delegate(object s, CoreWebView2NavigationStartingEventArgs a) { a.Cancel = !a.Uri.StartsWith(url); };  // this page and nothing else
            core.NewWindowRequested += delegate(object s, CoreWebView2NewWindowRequestedEventArgs a) { a.Handled = true; };
            core.PermissionRequested += delegate(object s, CoreWebView2PermissionRequestedEventArgs a)
            {
                a.State = a.Uri.StartsWith(url) && (a.PermissionKind == CoreWebView2PermissionKind.Notifications || a.PermissionKind == CoreWebView2PermissionKind.Microphone && a.IsUserInitiated) ? CoreWebView2PermissionState.Allow : CoreWebView2PermissionState.Deny;
            };
            core.DocumentTitleChanged += delegate { Text = core.DocumentTitle; };
            core.WindowCloseRequested += delegate { Close(); };
            core.ProcessFailed += delegate(object s, CoreWebView2ProcessFailedEventArgs a) { if (a.ProcessFailedKind == CoreWebView2ProcessFailedKind.RenderProcessExited) core.Reload(); };
            core.Settings.IsNonClientRegionSupportEnabled = true;  // the page says where it can be dragged (app-region)
            await core.AddScriptToExecuteOnDocumentCreatedAsync("window.ownFrame=true");
            core.WebMessageReceived += delegate(object s, CoreWebView2WebMessageReceivedEventArgs a)
            {
                string what = a.Source.StartsWith(url) ? a.TryGetWebMessageAsString() : "";
                if (what == "min") WindowState = FormWindowState.Minimized;
                if (what == "max") WindowState = WindowState == FormWindowState.Maximized ? FormWindowState.Normal : FormWindowState.Maximized;
                if (what == "close") Close();
            };
            core.NavigationCompleted += delegate(object s, CoreWebView2NavigationCompletedEventArgs a) { Frame(a.IsSuccess); };  // without the page there must be a title bar to close it by
            core.Navigate(url);
        }
        catch (Exception)  // WebView2 is missing or broken: the page still opens, in the browser
        {
            Process.Start(url);
            Close();
        }
    }

    [STAThread]
    static void Main(string[] a)
    {
        if (a.Length < 2)
        {
            string[] start = File.ReadAllLines(Path.Combine(Here, "start.txt"));
            Process.Start(new ProcessStartInfo(start[0], "-B \"" + start[1] + "\" --window") { UseShellExecute = false });
            return;
        }
        bool first;
        using (Mutex one = new Mutex(true, "Local\\helper-window-" + a[1].Replace('\\', '/').ToLowerInvariant(), out first))
        {
            if (!first)  // open already: bring it to the front
            {
                foreach (Process p in Process.GetProcessesByName(Process.GetCurrentProcess().ProcessName))
                    if (p.Id != Process.GetCurrentProcess().Id && p.MainWindowHandle != IntPtr.Zero)
                    {
                        if (IsIconic(p.MainWindowHandle)) ShowWindow(p.MainWindowHandle, 9);
                        SetForegroundWindow(p.MainWindowHandle);
                    }
                return;
            }
            SetProcessDpiAwarenessContext(new IntPtr(-4));
            Application.EnableVisualStyles();
            Application.Run(new Shell(a[0], a[1]));
        }
    }
}

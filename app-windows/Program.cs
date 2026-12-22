using System.Diagnostics;
using System.Runtime.InteropServices;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

namespace MiddleEarth;

internal static class Program
{
    [STAThread]
    private static void Main()
    {
        ApplicationConfiguration.Initialize();
        Application.Run(new MainForm());
    }
}

internal sealed class MainForm : Form
{
    private const string Host = "middleearth.local";
    private const string RuntimeDownloadUrl = "https://developer.microsoft.com/microsoft-edge/webview2/";

    private const string PageScript = """
        window.addEventListener("keydown", function (e) {
          if (e.key === "F11") {
            e.preventDefault();
            window.chrome.webview.postMessage("toggle-fullscreen");
          } else if ((e.ctrlKey || e.metaKey) && !e.altKey && !e.shiftKey && String(e.key).toLowerCase() === "f") {
            e.preventDefault();
            var input = document.querySelector(".search-input");
            if (input) { input.focus(); input.select(); }
          }
        }, true);
        """;

    private readonly WebView2 webView = new() { Dock = DockStyle.Fill };
    private readonly bool debug = Environment.GetEnvironmentVariable("MEMAP_DEBUG") is not null;
    private bool fullScreen;
    private FormBorderStyle restoreBorder = FormBorderStyle.Sizable;
    private FormWindowState restoreState = FormWindowState.Normal;

    public MainForm()
    {
        Text = "Middle-earth";
        AutoScaleMode = AutoScaleMode.Dpi;
        MinimumSize = new Size(640, 480);
        StartPosition = FormStartPosition.CenterScreen;
        ClientSize = FitToScreen(new Size(1400, 900));
        Icon = LoadIcon();
        Controls.Add(webView);
        Load += async (_, _) => await StartAsync();
    }

    private Size FitToScreen(Size logical)
    {
        var area = Screen.FromPoint(Cursor.Position).WorkingArea;
        var width = Math.Min(LogicalToDeviceUnits(logical.Width), (int)(area.Width * 0.92));
        var height = Math.Min(LogicalToDeviceUnits(logical.Height), (int)(area.Height * 0.88));
        return new Size(width, height);
    }

    private static Icon? LoadIcon()
    {
        var exe = Environment.ProcessPath;
        if (exe is null) return null;
        try
        {
            return Icon.ExtractAssociatedIcon(exe);
        }
        catch (Exception error) when (error is ArgumentException or FileNotFoundException or IOException)
        {
            Trace.TraceWarning("Icon not loaded: {0}", error.Message);
            return null;
        }
    }

    private static string? ResolveWebRoot()
    {
        var overridePath = Environment.GetEnvironmentVariable("MEMAP_WEB");
        var exeDir = Path.GetDirectoryName(Environment.ProcessPath) ?? AppContext.BaseDirectory;
        var root = string.IsNullOrWhiteSpace(overridePath) ? Path.Combine(exeDir, "web") : overridePath;
        return File.Exists(Path.Combine(root, "index.html")) ? Path.GetFullPath(root) : null;
    }

    private void Fail(string message)
    {
        MessageBox.Show(this, message, "Middle-earth", MessageBoxButtons.OK, MessageBoxIcon.Error);
        Close();
    }

    private async Task StartAsync()
    {
        var root = ResolveWebRoot();
        if (root is null)
        {
            Fail("The map files were not found. Keep the \"web\" folder next to Middle-earth.exe.");
            return;
        }

        var userData = Path.Combine(
            Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Middle-earth", "WebView2");

        try
        {
            var environment = await CoreWebView2Environment.CreateAsync(null, userData);
            await webView.EnsureCoreWebView2Async(environment);
        }
        catch (WebView2RuntimeNotFoundException)
        {
            var answer = MessageBox.Show(
                this,
                "Middle-earth needs the Microsoft Edge WebView2 Runtime, which is not installed.\n\nOpen the download page?",
                "Middle-earth",
                MessageBoxButtons.YesNo,
                MessageBoxIcon.Warning);
            if (answer == DialogResult.Yes) OpenExternal(new Uri(RuntimeDownloadUrl));
            Close();
            return;
        }
        catch (Exception error) when (error is COMException or InvalidOperationException or IOException or UnauthorizedAccessException)
        {
            Fail($"The map view could not start.\n\n{error.Message}");
            return;
        }

        var core = webView.CoreWebView2;
        core.SetVirtualHostNameToFolderMapping(Host, root, CoreWebView2HostResourceAccessKind.Allow);
        ConfigureSettings(core.Settings);
        core.NavigationStarting += OnNavigationStarting;
        core.NewWindowRequested += OnNewWindowRequested;
        core.PermissionRequested += (_, e) => e.State = CoreWebView2PermissionState.Deny;
        core.WebMessageReceived += OnWebMessage;
        await core.AddScriptToExecuteOnDocumentCreatedAsync(PageScript);
        core.Navigate($"https://{Host}/index.html");
    }

    private void ConfigureSettings(CoreWebView2Settings settings)
    {
        settings.AreDevToolsEnabled = debug;
        settings.AreDefaultContextMenusEnabled = debug;
        settings.AreBrowserAcceleratorKeysEnabled = debug;
        settings.IsZoomControlEnabled = false;
        settings.IsPinchZoomEnabled = false;
        settings.IsSwipeNavigationEnabled = false;
        settings.IsStatusBarEnabled = false;
        settings.IsGeneralAutofillEnabled = false;
        settings.IsPasswordAutosaveEnabled = false;
    }

    private static bool IsInternal(Uri uri) =>
        (uri.Scheme == Uri.UriSchemeHttps && string.Equals(uri.Host, Host, StringComparison.OrdinalIgnoreCase))
        || uri.Scheme is "about" or "blob" or "data";

    private static void OpenExternal(Uri uri)
    {
        if (uri.Scheme is not ("http" or "https" or "mailto")) return;
        try
        {
            Process.Start(new ProcessStartInfo(uri.AbsoluteUri) { UseShellExecute = true });
        }
        catch (Exception error) when (error is System.ComponentModel.Win32Exception or InvalidOperationException)
        {
            Trace.TraceWarning("Could not open {0}: {1}", uri, error.Message);
        }
    }

    private static void OnNavigationStarting(object? sender, CoreWebView2NavigationStartingEventArgs e)
    {
        if (!Uri.TryCreate(e.Uri, UriKind.Absolute, out var uri))
        {
            e.Cancel = true;
            return;
        }
        if (IsInternal(uri)) return;
        e.Cancel = true;
        OpenExternal(uri);
    }

    private static void OnNewWindowRequested(object? sender, CoreWebView2NewWindowRequestedEventArgs e)
    {
        e.Handled = true;
        if (Uri.TryCreate(e.Uri, UriKind.Absolute, out var uri) && !IsInternal(uri)) OpenExternal(uri);
    }

    private void OnWebMessage(object? sender, CoreWebView2WebMessageReceivedEventArgs e)
    {
        if (e.TryGetWebMessageAsString() == "toggle-fullscreen") ToggleFullScreen();
    }

    private void ToggleFullScreen()
    {
        if (fullScreen)
        {
            FormBorderStyle = restoreBorder;
            WindowState = restoreState;
        }
        else
        {
            restoreBorder = FormBorderStyle;
            restoreState = WindowState;
            WindowState = FormWindowState.Normal;
            FormBorderStyle = FormBorderStyle.None;
            WindowState = FormWindowState.Maximized;
        }
        fullScreen = !fullScreen;
    }
}

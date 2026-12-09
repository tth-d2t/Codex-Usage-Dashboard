using System.Diagnostics;
using System.IO;
using System.Text;
using System.Text.Json;
using System.Windows;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.Wpf;

namespace UsageWebDashboard;

public sealed class App : Application
{
    [STAThread]
    public static void Main()
    {
        using var instance = new System.Threading.Mutex(true, @"Local\CodexUsageDashboard-" + Environment.UserName,
                                                        out bool firstInstance);
        if (!firstInstance) return;
        var app = new App { ShutdownMode = ShutdownMode.OnMainWindowClose };
        var window = new DashboardWindow();
        app.MainWindow = window;
        app.Run(window);
    }
}

internal static class DashboardPage
{
    internal const string Url = "https://usage-dashboard.invalid/index.html";

    internal static void Load(CoreWebView2 view, string htmlPath)
    {
        view.Settings.AreDefaultContextMenusEnabled = false;
        view.Settings.AreDevToolsEnabled = false;
        view.Settings.AreHostObjectsAllowed = false;
        view.NavigationStarting += (_, args) => args.Cancel = args.Uri != Url;
        view.FrameNavigationStarting += (_, args) => args.Cancel = true;
        view.NewWindowRequested += (_, args) => args.Handled = true;
        view.AddWebResourceRequestedFilter("https://usage-dashboard.invalid/*", CoreWebView2WebResourceContext.All);
        view.WebResourceRequested += (_, args) =>
        {
            bool allowed = args.Request.Uri == Url && args.Request.Method == "GET";
            var content = allowed ? File.OpenRead(htmlPath) : Stream.Null;
            args.Response = view.Environment.CreateWebResourceResponse(content, allowed ? 200 : 404,
                allowed ? "OK" : "Not Found",
                "Content-Type: text/html; charset=utf-8\r\n" +
                "Content-Security-Policy: default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'");
        };
        view.Navigate(Url);
    }

    internal static string ReadExecutable(string root, string key, string fileName)
    {
        using var settings = JsonDocument.Parse(File.ReadAllText(Path.Combine(root, "executables.local.json")));
        var path = settings.RootElement.GetProperty(key).GetString();
        if (path is null || !Path.IsPathFullyQualified(path) || path.StartsWith(@"\\") ||
            !string.Equals(Path.GetFileName(path), fileName, StringComparison.OrdinalIgnoreCase) || !File.Exists(path))
            throw new InvalidDataException($"Configure the absolute local path to {fileName}.");
        return path;
    }
}

public sealed class DashboardWindow : Window
{
    private readonly WebView2 browser = new();
    private readonly Process backend = new();
    private readonly string htmlPath = Path.Combine(AppContext.BaseDirectory, "index.html");
    private string lastState = "{\"type\":\"state\",\"data\":{\"accounts\":[]}}";
    private bool compact;
    private bool backendStarted;
    private FloatingUsageWindow? floating;

    public DashboardWindow()
    {
        Title = "Codex Usage";
        Width = 1160;
        Height = 840;
        MinWidth = 760;
        MinHeight = 600;
        WindowStartupLocation = WindowStartupLocation.CenterScreen;
        Content = browser;
        Loaded += async (_, _) => await InitializeAsync();
        StateChanged += (_, _) =>
        {
            if (WindowState == WindowState.Minimized)
            {
                WindowState = WindowState.Normal;
                SetCompact(true);
            }
        };
        Closing += (_, _) => StopBackend();
    }

    private async Task InitializeAsync()
    {
        try
        {
            await browser.EnsureCoreWebView2Async();
            browser.CoreWebView2.WebMessageReceived += OnMessage;
            DashboardPage.Load(browser.CoreWebView2, htmlPath);
            StartBackend();
            if (Environment.GetCommandLineArgs().Contains("--floating"))
                SetCompact(true);
        }
        catch (Exception error)
        {
            MessageBox.Show(error.Message, "Không mở được dashboard WebView2");
        }
    }

    private void StartBackend()
    {
        string root = Path.GetFullPath(Path.Combine(AppContext.BaseDirectory, "..", "..", "..", ".."));
        var script = Path.Combine(root, "web_backend.py");
        backend.StartInfo = new ProcessStartInfo(DashboardPage.ReadExecutable(root, "pythonw", "pythonw.exe"))
        {
            UseShellExecute = false,
            CreateNoWindow = true,
            RedirectStandardInput = true,
            RedirectStandardOutput = true,
            RedirectStandardError = true,
            StandardInputEncoding = Encoding.UTF8,
            StandardOutputEncoding = Encoding.UTF8,
            StandardErrorEncoding = Encoding.UTF8,
            WorkingDirectory = root
        };
        backend.StartInfo.ArgumentList.Add("-E");
        backend.StartInfo.ArgumentList.Add("-s");
        backend.StartInfo.ArgumentList.Add("-u");
        backend.StartInfo.ArgumentList.Add(script);
        backend.OutputDataReceived += (_, args) =>
        {
            if (args.Data is null) return;
            Dispatcher.BeginInvoke(() =>
            {
                lastState = args.Data;
                if (browser.CoreWebView2 is not null)
                    browser.CoreWebView2.PostWebMessageAsJson(args.Data);
                floating?.Post(args.Data);
            });
        };
        backend.ErrorDataReceived += (_, args) =>
        {
            if (args.Data is null) return;
            Dispatcher.BeginInvoke(() =>
            {
                if (browser.CoreWebView2 is not null)
                    browser.CoreWebView2.PostWebMessageAsJson(JsonSerializer.Serialize(
                        new { type = "error", message = "Không thể đọc dữ liệu dashboard. Kiểm tra backend." }));
            });
        };
        backend.Start();
        backendStarted = true;
        backend.BeginOutputReadLine();
        backend.BeginErrorReadLine();
    }

    private void OnMessage(object? sender, CoreWebView2WebMessageReceivedEventArgs args)
    {
        try
        {
            if (args.Source != DashboardPage.Url) return;
            using var message = JsonDocument.Parse(args.WebMessageAsJson);
            var action = message.RootElement.GetProperty("action").GetString();
            if (sender != browser.CoreWebView2 && action != "ready") return;
            if (action == "ready")
            {
                var source = (CoreWebView2)sender!;
                source.PostWebMessageAsJson(lastState);
                source.PostWebMessageAsJson(JsonSerializer.Serialize(new { type = "mode", compact = source != browser.CoreWebView2 }));
            }
            else if (action == "compact") SetCompact(true);
            else if (action == "restore") SetCompact(false);
            else if (action == "quit")
            {
                Close();
            }
            else if (action is ("select" or "refresh" or "refreshSelected" or "sort" or "choose" or "login" or "verifyDesktop" or "add" or "rename" or "remove")
                     && backendStarted && !backend.HasExited)
            {
                backend.StandardInput.WriteLine(args.WebMessageAsJson);
                backend.StandardInput.Flush();
            }
        }
        catch (Exception error)
        {
            MessageBox.Show(error.Message, "Codex Usage");
        }
    }

    private void SetCompact(bool value)
    {
        compact = value;
        if (value)
        {
            if (floating is null)
            {
                floating = new FloatingUsageWindow(htmlPath, OnMessage, () => lastState, () =>
                {
                    floating = null;
                    compact = false;
                    Show();
                    Activate();
                });
                floating.Show();
            }
            Hide();
        }
        else
        {
            floating?.Close();
            if (floating is null)
            {
                Show();
                Activate();
            }
        }
    }

    private void StopBackend()
    {
        if (!backendStarted || backend.HasExited) return;
        try
        {
            backend.StandardInput.WriteLine("{\"action\":\"quit\"}");
            backend.StandardInput.Flush();
            if (!backend.WaitForExit(2000)) backend.Kill();
        }
        catch (InvalidOperationException) { }
    }
}

public sealed class FloatingUsageWindow : Window
{
    private readonly WebView2CompositionControl browser = new();
    private readonly string htmlPath;
    private readonly EventHandler<CoreWebView2WebMessageReceivedEventArgs> onMessage;
    private readonly Func<string> currentState;
    private readonly Action onClosed;
    private System.Windows.Point? mouseDown;

    public FloatingUsageWindow(string htmlPath, EventHandler<CoreWebView2WebMessageReceivedEventArgs> onMessage,
                               Func<string> currentState, Action onClosed)
    {
        this.htmlPath = htmlPath;
        this.onMessage = onMessage;
        this.currentState = currentState;
        this.onClosed = onClosed;
        Title = "Codex Usage Floating";
        Width = 320;
        Height = 146;
        WindowStyle = WindowStyle.None;
        ResizeMode = ResizeMode.NoResize;
        AllowsTransparency = true;
        Background = new System.Windows.Media.SolidColorBrush(System.Windows.Media.Color.FromArgb(1, 0, 0, 0));
        Topmost = true;
        ShowInTaskbar = false;
        WindowStartupLocation = WindowStartupLocation.Manual;
        Left = SystemParameters.WorkArea.Right - Width - 24;
        Top = SystemParameters.WorkArea.Top + 24;
        browser.DefaultBackgroundColor = System.Drawing.Color.Transparent;
        Content = browser;
        AddHandler(System.Windows.Input.Mouse.PreviewMouseDownEvent,
                   new System.Windows.Input.MouseButtonEventHandler(OnPreviewMouseDown), true);
        AddHandler(System.Windows.Input.Mouse.PreviewMouseMoveEvent,
                   new System.Windows.Input.MouseEventHandler(OnPreviewMouseMove), true);
        AddHandler(System.Windows.Input.Mouse.PreviewMouseUpEvent,
                   new System.Windows.Input.MouseButtonEventHandler(OnPreviewMouseUp), true);
        Loaded += async (_, _) => await InitializeAsync();
        Closed += (_, _) => onClosed();
    }

    private async Task InitializeAsync()
    {
        try
        {
            await browser.EnsureCoreWebView2Async();
            browser.CoreWebView2.WebMessageReceived += onMessage;
            browser.CoreWebView2.NavigationCompleted += (_, _) =>
            {
                Post(currentState());
                Post(JsonSerializer.Serialize(new { type = "mode", compact = true }));
            };
            DashboardPage.Load(browser.CoreWebView2, htmlPath);
        }
        catch (Exception error)
        {
            MessageBox.Show(error.Message, "Không mở được cửa sổ nổi");
            Close();
        }
    }

    private void OnPreviewMouseDown(object sender, System.Windows.Input.MouseButtonEventArgs e)
    {
        if (e.ChangedButton != System.Windows.Input.MouseButton.Left) return;
        if (e.ClickCount == 2)
        {
            mouseDown = null;
            e.Handled = true;
            Close();
            return;
        }
        mouseDown = e.GetPosition(this);
    }

    private void OnPreviewMouseMove(object sender, System.Windows.Input.MouseEventArgs e)
    {
        if (mouseDown is not { } start || e.LeftButton != System.Windows.Input.MouseButtonState.Pressed) return;
        var current = e.GetPosition(this);
        if (Math.Abs(current.X - start.X) < SystemParameters.MinimumHorizontalDragDistance
            && Math.Abs(current.Y - start.Y) < SystemParameters.MinimumVerticalDragDistance) return;
        mouseDown = null;
        DragMove();
    }

    private void OnPreviewMouseUp(object sender, System.Windows.Input.MouseButtonEventArgs e)
    {
        if (e.ChangedButton == System.Windows.Input.MouseButton.Left) mouseDown = null;
    }

    public void Post(string json)
    {
        if (browser.CoreWebView2 is not null) browser.CoreWebView2.PostWebMessageAsJson(json);
    }
}

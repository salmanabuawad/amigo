using System.Diagnostics;
using System.Net.Http;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Ink;
using System.Windows.Media;
using KortexD.Kiosk.Core;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.Wpf;

namespace KortexD.Kiosk;

/// <summary>Hidden local administrator mode (5-second hold in the top-left corner). A PIN set by the central
/// administrator (only its PBKDF2 hash reaches the kiosk) opens it; 5 wrong PINs lock it for 5 minutes. Every entry,
/// failure and action is logged. No credential is stored in this application.</summary>
public sealed class AdminWindow : Window
{
    readonly KioskConfig _cfg;
    readonly PinVerifier _pin;
    readonly KioskWindow _kiosk;
    readonly PasswordBox _pinBox = new() { FontSize = 40, Width = 360, MaxLength = 12, HorizontalContentAlignment = HorizontalAlignment.Center };
    readonly TextBlock _msg = new() { FontSize = 20, Foreground = Brushes.DarkRed, Margin = new Thickness(0, 10, 0, 0), TextAlignment = TextAlignment.Center };
    readonly ContentControl _body = new();
    readonly System.Windows.Threading.DispatcherTimer _autoClose = new() { Interval = TimeSpan.FromMinutes(3) };

    public AdminWindow(KioskConfig cfg, PinVerifier pin, KioskWindow kiosk)
    {
        (_cfg, _pin, _kiosk) = (cfg, pin, kiosk);
        Title = "Kiosk administration";
        WindowStyle = WindowStyle.None;
        ResizeMode = ResizeMode.NoResize;
        WindowState = WindowState.Maximized;
        ShowInTaskbar = false;
        Background = new SolidColorBrush(Color.FromRgb(0xf4, 0xf6, 0xf9));
        FontFamily = new FontFamily("Segoe UI");
        Content = _body;
        var f = KioskWindow.ScreenFactor();                       // larger on a large (portrait) screen
        _body.LayoutTransform = new ScaleTransform(f, f);
        _autoClose.Tick += (_, _) => { OpLog.Info("admin.timeout"); Close(); };      // never left open
        _autoClose.Start();
        PreviewMouseDown += (_, _) => { _autoClose.Stop(); _autoClose.Start(); };
        PreviewTouchDown += (_, _) => { _autoClose.Stop(); _autoClose.Start(); };
        ShowPinPad();
    }

    static Button Btn(string text, Action onClick, double w = 240)
    {
        var b = new Button { Content = text, FontSize = 22, MinHeight = 64, Width = w, Margin = new Thickness(6), Padding = new Thickness(10) };
        b.Click += (_, _) => onClick();
        return b;
    }

    // -------------------------------------------------------------------------------------------- PIN
    void ShowPinPad()
    {
        var pad = new UniformGrid { Columns = 3, Width = 380 };
        foreach (var k in new[] { "1", "2", "3", "4", "5", "6", "7", "8", "9", "⌫", "0", "OK" })
            pad.Children.Add(Btn(k, () => Key(k), 110));
        var panel = new StackPanel { VerticalAlignment = VerticalAlignment.Center, HorizontalAlignment = HorizontalAlignment.Center };
        panel.Children.Add(new TextBlock { Text = "Kiosk administrator", FontSize = 32, FontWeight = FontWeights.SemiBold,
                                           TextAlignment = TextAlignment.Center, Margin = new Thickness(0, 0, 0, 16) });
        panel.Children.Add(_pinBox);
        panel.Children.Add(pad);
        panel.Children.Add(_msg);
        panel.Children.Add(Btn("Cancel", Close));
        if (string.IsNullOrEmpty(_cfg.AdminPinHash))
            _msg.Text = "No administrator PIN is set for this kiosk. Set one in the Kiosks page of the administration portal.";
        _body.Content = panel;
        _pinBox.Focus();
    }

    void Key(string k)
    {
        if (k == "⌫") { if (_pinBox.Password.Length > 0) _pinBox.Password = _pinBox.Password[..^1]; return; }
        if (k != "OK") { _pinBox.Password += k; return; }
        if (_pin.Check(_pinBox.Password, _cfg.AdminPinHash, DateTime.UtcNow))
        {
            OpLog.Info("admin.login");
            ShowPanel();
        }
        else
        {
            OpLog.Warn("admin.login_failed");
            _pinBox.Password = "";
            _msg.Text = _pin.LockedOut(DateTime.UtcNow) ? "Too many attempts. Try again in 5 minutes." : "Wrong PIN.";
            if (_pin.LockedOut(DateTime.UtcNow)) Close();
        }
    }

    // -------------------------------------------------------------------------------------------- panel
    void ShowPanel()
    {
        var info = new TextBlock { FontSize = 18, TextWrapping = TextWrapping.Wrap, Margin = new Thickness(8) };
        var active = Json.Read<ActiveVersions>(Paths.ActiveFile);
        var device = Json.Read<DeviceInfo>(Paths.DeviceFile);
        info.Text = $"Kiosk {device?.KioskId ?? "?"} · {_cfg.Name}\nVersion {AppInfo.Version} (active {active?.Active}, last good {active?.LastGood}, previous {active?.Previous})\n" +
                    $"Target version {_cfg.TargetVersion ?? "—"} · state {_kiosk.State} · application {_cfg.AppUrl}\n" +
                    $"Touch points {Native.TouchPoints} · Windows {Environment.OSVersion.Version}\nLast error: {(_kiosk.LastError is { Length: > 0 } e ? e : "—")}";
        var result = new TextBlock { FontSize = 18, TextWrapping = TextWrapping.Wrap, Margin = new Thickness(8), Foreground = Brushes.DarkSlateBlue };
        var buttons = new WrapPanel();
        buttons.Children.Add(Btn("Test connectivity", async () => result.Text = await TestConnectivity()));
        buttons.Children.Add(Btn("Test touchscreen", ShowTouchTest));
        buttons.Children.Add(Btn("Test microphone, speakers, camera", ShowMediaTests));
        buttons.Children.Add(Btn("Portrait", () => { _kiosk.ApplyOrientation("portrait"); OpLog.Info("admin.orientation", "portrait"); }));
        buttons.Children.Add(Btn("Landscape", () => { _kiosk.ApplyOrientation("landscape"); OpLog.Info("admin.orientation", "landscape"); }));
        buttons.Children.Add(Btn("Force update", () => { Request("update_now"); result.Text = "Update requested: it installs when no visitor is using the kiosk."; }));
        buttons.Children.Add(Btn("Roll back version", () => { Request("rollback"); result.Text = "Rollback requested."; }));
        buttons.Children.Add(Btn("Maintenance on", () => { _kiosk.SetLocalMaintenance(true); result.Text = "Maintenance screen on."; }));
        buttons.Children.Add(Btn("Maintenance off", () => { _kiosk.SetLocalMaintenance(false); result.Text = "Maintenance screen off."; }));
        buttons.Children.Add(Btn("Restart application", () => { OpLog.Info("admin.restart"); Close(); _kiosk.Restart("local administrator"); }));
        buttons.Children.Add(Btn("Close AMIGO", ConfirmExit));
        buttons.Children.Add(Btn("Close", Close));
        var panel = new StackPanel { Margin = new Thickness(24) };
        panel.Children.Add(new TextBlock { Text = "Kiosk administration", FontSize = 32, FontWeight = FontWeights.SemiBold });
        panel.Children.Add(info);
        panel.Children.Add(buttons);
        panel.Children.Add(result);
        _body.Content = new ScrollViewer { Content = panel, VerticalScrollBarVisibility = ScrollBarVisibility.Auto, PanningMode = PanningMode.VerticalOnly };
    }

    static void Request(string what)
    {
        Json.WriteAtomic(Paths.RequestFile, new LocalRequest { Seq = DateTime.UtcNow.Ticks, Request = what, Ts = DateTime.UtcNow });
        OpLog.Info("admin.request", what);
    }

    async Task<string> TestConnectivity()
    {
        var device = Json.Read<DeviceInfo>(Paths.DeviceFile);
        var lines = new List<string>();
        using var http = new HttpClient { Timeout = TimeSpan.FromSeconds(10) };
        foreach (var url in new[] { $"{device?.Server ?? "https://amigo.kortexd.com"}/api/kiosk/version", _cfg.AppUrl })
        {
            var sw = Stopwatch.StartNew();
            try
            {
                using var r = await http.GetAsync(url);
                lines.Add($"{url}: HTTP {(int)r.StatusCode} in {sw.ElapsedMilliseconds} ms");
            }
            catch (Exception ex) { lines.Add($"{url}: FAILED ({ex.GetType().Name})"); }
        }
        OpLog.Info("admin.test_connectivity", string.Join(" | ", lines));
        return string.Join("\n", lines);
    }

    void ShowTouchTest()
    {
        var ink = new InkCanvas { Background = Brushes.White, MinHeight = 600 };
        ink.DefaultDrawingAttributes = new DrawingAttributes { Width = 8, Height = 8, Color = Colors.DarkBlue };
        var touches = new TextBlock { FontSize = 20, Margin = new Thickness(8) };
        var count = 0;
        ink.TouchDown += (_, _) => touches.Text = $"Touch points down: {++count}";
        ink.TouchUp += (_, _) => touches.Text = $"Touch points down: {Math.Max(0, --count)}";
        var p = new DockPanel();
        var top = new StackPanel { Orientation = Orientation.Horizontal };
        top.Children.Add(Btn("Back", ShowPanel));
        top.Children.Add(Btn("Clear", () => ink.Strokes.Clear()));
        top.Children.Add(touches);
        DockPanel.SetDock(top, Dock.Top);
        p.Children.Add(top);
        p.Children.Add(ink);
        _body.Content = p;
        OpLog.Info("admin.test_touch");
    }

    async void ShowMediaTests()
    {
        var web = new WebView2();
        var p = new DockPanel();
        var back = Btn("Back", () => { web.Dispose(); ShowPanel(); });
        DockPanel.SetDock(back, Dock.Top);
        p.Children.Add(back);
        p.Children.Add(web);
        _body.Content = p;
        var dataDir = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), @"KortexD\Kiosk\AdminWebView2");
        await web.EnsureCoreWebView2Async(await CoreWebView2Environment.CreateAsync(null, dataDir));
        var w = web.CoreWebView2;
        w.Settings.AreDevToolsEnabled = false;
        w.Settings.AreDefaultContextMenusEnabled = false;
        w.SetVirtualHostNameToFolderMapping("kiosk-admin.local", Path.Combine(AppContext.BaseDirectory, "admin"),
                                            CoreWebView2HostResourceAccessKind.Deny);
        w.NavigationStarting += (_, e) => { if (!e.Uri.StartsWith("https://kiosk-admin.local/")) e.Cancel = true; };
        w.PermissionRequested += (_, e) => e.State = e.Uri.StartsWith("https://kiosk-admin.local/")
            && e.PermissionKind is CoreWebView2PermissionKind.Camera or CoreWebView2PermissionKind.Microphone
            ? CoreWebView2PermissionState.Allow : CoreWebView2PermissionState.Deny;
        w.Navigate("https://kiosk-admin.local/admin-tests.html");
        OpLog.Info("admin.test_media");
    }

    void ConfirmExit()
    {
        var r = MessageBox.Show(this, "Close AMIGO? It opens again from the AMIGO shortcut or at the next sign-in.",
                                "Close AMIGO", MessageBoxButton.YesNo, MessageBoxImage.Question);
        if (r != MessageBoxResult.Yes) return;
        Close();
        _kiosk.ExitToDesktop();
    }

    protected override void OnClosed(EventArgs e)
    {
        _autoClose.Stop();
        OpLog.Info("admin.closed");
        base.OnClosed(e);
    }
}

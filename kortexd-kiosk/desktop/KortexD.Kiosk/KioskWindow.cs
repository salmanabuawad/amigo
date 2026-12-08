using System.Diagnostics;
using System.Net.Http;
using System.Text.Json;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Threading;
using KortexD.Kiosk.Core;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.Wpf;

namespace KortexD.Kiosk;

/// <summary>The kiosk: one borderless, topmost, full-screen window with WebView2 on the approved site, and the public
/// status screens (starting, unavailable, maintenance, closed, out of service) drawn over it.</summary>
public sealed class KioskWindow : Window
{
    readonly Grid _root = new();
    readonly WebView2 _web = new();
    readonly Border _overlay = new();
    readonly StackPanel _overlayText = new() { VerticalAlignment = VerticalAlignment.Center, HorizontalAlignment = HorizontalAlignment.Center };
    readonly Border _adminCorner = new() { Width = 64, Height = 64, Background = Brushes.Transparent,
                                           HorizontalAlignment = HorizontalAlignment.Left, VerticalAlignment = VerticalAlignment.Top };
    readonly DispatcherTimer _tick = new() { Interval = TimeSpan.FromSeconds(1) };
    readonly HttpClient _probe = new() { Timeout = TimeSpan.FromSeconds(10) };
    readonly Backoff _reconnect = new(TimeSpan.FromSeconds(5), TimeSpan.FromSeconds(60), TimeSpan.FromMinutes(5));
    readonly PinVerifier _pin = new();
    readonly string _version = AppInfo.Version;
    readonly DateTime _started = DateTime.UtcNow;

    KioskConfig _cfg = new();
    KioskState _state = KioskState.STARTING;
    bool _webReady, _pageLoaded, _playingAudio, _allowExit, _localMaintenance, _resetting;
    string _lastError = "", _webStatus = "starting", _appliedOrientation = "", _overlayKind = "";
    int _appliedVolume = -1, _appliedConfigVersion = -1;
    DateTime _lastActivity = DateTime.MinValue, _sessionStart = DateTime.MinValue, _nextRetry = DateTime.MinValue,
             _lastStatus = DateTime.MinValue, _adminHoldStart = DateTime.MinValue;
    long _lastControlSeq = -1;
    string? _siteVersion;
    DateTime _nextSiteCheck = DateTime.MinValue;
    Dictionary<string, object> _devices = [];

    public KioskWindow()
    {
        Title = "AMIGO";
        WindowStyle = WindowStyle.None;
        ResizeMode = ResizeMode.NoResize;
        WindowState = WindowState.Maximized;
        ShowInTaskbar = true;                  // a regular application: Alt+Tab, the taskbar and closing work normally
        Background = Brushes.Black;
        Cursor = Cursors.Arrow;
        _overlay.Background = new SolidColorBrush(Color.FromRgb(0x0f, 0x2a, 0x4a));
        _overlay.Child = _overlayText;
        _root.Children.Add(_web);
        _root.Children.Add(_overlay);
        _root.Children.Add(_adminCorner);
        Content = _root;
        _adminCorner.PreviewMouseDown += (_, _) => _adminHoldStart = DateTime.UtcNow;      // admin entry over status screens
        _adminCorner.PreviewMouseUp += (_, _) => _adminHoldStart = DateTime.MinValue;
        _adminCorner.PreviewTouchDown += (_, _) => _adminHoldStart = DateTime.UtcNow;
        _adminCorner.PreviewTouchUp += (_, _) => _adminHoldStart = DateTime.MinValue;
        PreviewMouseDown += (_, _) => Activity();
        // the exit key on the status screens (the page handles it while the site is shown)
        PreviewKeyDown += (_, e) =>
        {
            var k = _cfg.Settings.ExitKey;
            if (!string.IsNullOrEmpty(k) && Keyboard.Modifiers == ModifierKeys.None
                && string.Equals(e.Key.ToString(), k, StringComparison.OrdinalIgnoreCase))
            {
                e.Handled = true;
                StopByUser("exit key");
            }
        };
        PreviewTouchDown += (_, _) => Activity();
        Loaded += async (_, _) => await Start();
        // closing the window (Alt+F4, the taskbar) stops AMIGO until it is started again or the user signs in again
        Closing += (_, e) => { if (!_allowExit) { e.Cancel = true; Dispatcher.BeginInvoke(() => StopByUser("window closed")); } };
        _tick.Tick += (_, _) => Tick();
    }

    bool AdminOpen => OwnedWindows.Count > 0;

    // ------------------------------------------------------------------------------------------ start
    async Task Start()
    {
        Paths.EnsureDataFolders();
        SetState(KioskState.STARTING);
        ShowOverlay("starting");
        LoadConfig(force: true);
        OpLog.Info("app.started", _version, new { version = _version, touch = Native.TouchPoints });
        try
        {
            var dataDir = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), @"KortexD\Kiosk\WebView2");
            var env = await CoreWebView2Environment.CreateAsync(null, dataDir,
                new CoreWebView2EnvironmentOptions("--autoplay-policy=no-user-gesture-required --disable-features=Translate"));
            await _web.EnsureCoreWebView2Async(env);
            ConfigureWebView(_web.CoreWebView2);
            _webReady = true;
            _webStatus = "ok";
        }
        catch (Exception ex)
        {
            _webStatus = "failed";
            _lastError = "WebView2 unavailable: " + ex.GetType().Name;
            OpLog.Error("webview.init_failed", ex.Message);
            SetState(KioskState.ERROR);
            ShowOverlay("unavailable");
        }
        _tick.Start();
        await Connect();
    }

    void ConfigureWebView(CoreWebView2 w)
    {
        var s = w.Settings;
        s.AreDevToolsEnabled = false;
        s.AreDefaultContextMenusEnabled = false;
        s.AreBrowserAcceleratorKeysEnabled = false;      // no F5/F12/Ctrl+P/Ctrl+F…
        s.IsStatusBarEnabled = false;
        s.IsZoomControlEnabled = false;
        s.IsPinchZoomEnabled = false;
        s.IsSwipeNavigationEnabled = false;
        s.IsGeneralAutofillEnabled = false;
        s.IsPasswordAutosaveEnabled = false;
        s.AreDefaultScriptDialogsEnabled = true;
        s.AreHostObjectsAllowed = false;
        s.IsBuiltInErrorPageEnabled = false;             // our own multilingual screen instead
        w.Profile.PreferredTrackingPreventionLevel = CoreWebView2TrackingPreventionLevel.Strict;

        // the resident chat may be limited to the kiosks: requests to AMIGO's own address carry the kiosk's short-lived
        // chat token (state\chat-token.json, renewed by the service) — never to any other site
        if (Uri.TryCreate(_cfg.AppUrl, UriKind.Absolute, out var app))
        {
            w.AddWebResourceRequestedFilter($"{app.Scheme}://{app.Host}/*", CoreWebView2WebResourceContext.All);
            w.WebResourceRequested += (_, e) =>
            {
                if (!Uri.TryCreate(e.Request.Uri, UriKind.Absolute, out var u) || u.Host != app.Host || u.Scheme != "https") return;
                var t = ChatTokenNow();
                if (t.Length > 0) e.Request.Headers.SetHeader("X-Kiosk-Chat", t);
            };
        }

        w.NavigationStarting += (_, e) =>
        {
            if (!UrlPolicy.Allowed(e.Uri, _cfg.AllowedOrigins))
            {
                e.Cancel = true;
                OpLog.Warn("nav.blocked", new Uri(e.Uri).GetLeftPart(UriPartial.Authority));
            }
        };
        w.FrameNavigationStarting += (_, e) => { if (!UrlPolicy.Allowed(e.Uri, _cfg.AllowedOrigins)) e.Cancel = true; };
        w.NewWindowRequested += (_, e) =>
        {
            e.Handled = true;                                                     // no popups, no new windows
            if (UrlPolicy.Allowed(e.Uri, _cfg.AllowedOrigins)) w.Navigate(e.Uri);
        };
        w.DownloadStarting += (_, e) => { e.Cancel = true; OpLog.Warn("download.blocked"); };
        w.ContextMenuRequested += (_, e) => e.Handled = true;
        w.PermissionRequested += (_, e) =>
        {
            // camera / microphone / autoplay only for the approved origin; everything else is denied
            var ok = UrlPolicy.Allowed(e.Uri, _cfg.AllowedOrigins) && e.PermissionKind is CoreWebView2PermissionKind.Camera
                     or CoreWebView2PermissionKind.Microphone or CoreWebView2PermissionKind.Autoplay;
            e.State = ok ? CoreWebView2PermissionState.Allow : CoreWebView2PermissionState.Deny;
            if (!ok) OpLog.Warn("permission.denied", e.PermissionKind.ToString());
        };
        w.ProcessFailed += (_, e) =>
        {
            _webStatus = "failed";
            _lastError = "WebView2 process failed: " + e.ProcessFailedKind;
            OpLog.Error("webview.process_failed", e.ProcessFailedKind.ToString());
            if (e.ProcessFailedKind == CoreWebView2ProcessFailedKind.BrowserProcessExited)
                Restart("webview browser process exited");                       // the launcher starts a fresh one
            else
                Dispatcher.BeginInvoke(async () => { _webStatus = "ok"; await Connect(); });
        };
        w.NavigationCompleted += (_, e) =>
        {
            if (w.Source == "about:blank") return;
            if (e.IsSuccess && e.HttpStatusCode is >= 200 and < 400)
            {
                _pageLoaded = true;
                _siteVersion = null;                 // the version just loaded is read at the next check
                _nextSiteCheck = DateTime.UtcNow.AddSeconds(30);
                _reconnect.Reset();
                HideOverlay();
                SetState(KioskState.IDLE);
                SendConfigToPage();
            }
            else
            {
                _pageLoaded = false;
                _lastError = $"page load failed ({e.WebErrorStatus}, HTTP {e.HttpStatusCode})";
                OpLog.Warn("nav.failed", _lastError);
                GoOffline();
            }
        };
        w.IsDocumentPlayingAudioChanged += (_, _) => { _playingAudio = w.IsDocumentPlayingAudio; if (_playingAudio) Activity(); };
        w.WebMessageReceived += (_, e) => OnPageMessage(e.WebMessageAsJson);
        w.SetVirtualHostNameToFolderMapping("kiosk-admin.local",
            Path.Combine(AppContext.BaseDirectory, "admin"), CoreWebView2HostResourceAccessKind.Deny);
        using var s2 = typeof(KioskWindow).Assembly.GetManifestResourceStream("bridge.js")!;
        _ = w.AddScriptToExecuteOnDocumentCreatedAsync(new StreamReader(s2).ReadToEnd());
    }

    // ------------------------------------------------------------------------------------------ connection
    async Task Connect()
    {
        if (!_webReady || Blocked()) return;
        SetState(KioskState.CONNECTING);
        try
        {
            using var r = await _probe.SendAsync(new HttpRequestMessage(HttpMethod.Head, _cfg.AppUrl));
            if ((int)r.StatusCode >= 500) throw new HttpRequestException($"HTTP {(int)r.StatusCode}");
        }
        catch (Exception ex)
        {
            _lastError = "server unreachable: " + ex.GetType().Name;
            GoOffline();
            return;
        }
        _web.CoreWebView2.Navigate(_cfg.AppUrl);
    }

    void GoOffline()
    {
        _pageLoaded = false;
        if (Blocked()) return;
        SetState(KioskState.OFFLINE);
        ShowOverlay("unavailable");
        if (_webReady && _web.CoreWebView2.Source != "about:blank") _web.CoreWebView2.Navigate("about:blank");  // stops mic & audio
        _nextRetry = DateTime.UtcNow + _reconnect.Next(DateTime.UtcNow);
    }

    /// <summary>The page's version as the server states it (ETag / Last-Modified of the application URL); when it
    /// differs from the one loaded, the site is reloaded (only between visitors).</summary>
    async Task CheckSiteVersion()
    {
        try
        {
            using var r = await _probe.SendAsync(new HttpRequestMessage(HttpMethod.Head, _cfg.AppUrl));
            var v = r.Headers.ETag?.Tag ?? r.Content.Headers.LastModified?.ToString("R");
            if (string.IsNullOrEmpty(v)) return;
            if (_siteVersion is null) { _siteVersion = v; return; }
            if (v == _siteVersion || _state != KioskState.IDLE) return;
            OpLog.Info("site.updated", "reloading the new version of the site");
            _siteVersion = v;
            await Connect();
        }
        catch (Exception) { /* checked again later */ }
    }

    // ------------------------------------------------------------------------------------------ page messages
    void OnPageMessage(string json)
    {
        try
        {
            using var d = JsonDocument.Parse(json);
            var m = d.RootElement;
            switch (m.GetProperty("type").GetString())
            {
                case "activity": Activity(); break;
                case "session":
                    if (m.TryGetProperty("active", out var a) && !a.GetBoolean() && _state == KioskState.ACTIVE_SESSION)
                        _ = ResetSession("page ended the session");
                    else Activity();
                    break;
                case "presence":
                    if (m.TryGetProperty("present", out var p) && p.GetBoolean() && _state == KioskState.IDLE)
                        SetState(KioskState.USER_DETECTED);
                    break;
                case "admin": OpenAdmin(); break;
                case "exit": StopByUser("exit key"); break;
                case "devices":
                    _devices = new Dictionary<string, object>
                    {
                        ["cameras"] = Names(m, "cameras"), ["microphones"] = Names(m, "microphones"),
                        ["speakers"] = Names(m, "speakers"), ["touch"] = Native.TouchPoints,
                    };
                    break;
            }
        }
        catch (Exception) { /* malformed message: ignored */ }
    }

    static List<string> Names(JsonElement m, string key) =>
        m.TryGetProperty(key, out var a) && a.ValueKind == JsonValueKind.Array
            ? a.EnumerateArray().Select(x => (x.GetString() ?? "").Length > 80 ? x.GetString()![..80] : x.GetString() ?? "").Take(10).ToList()
            : [];

    void Activity()
    {
        _lastActivity = DateTime.UtcNow;
        if (_state is KioskState.IDLE or KioskState.USER_DETECTED && _pageLoaded)
        {
            _sessionStart = DateTime.UtcNow;
            SetState(KioskState.ACTIVE_SESSION);
            OpLog.Info("session.started");
        }
    }

    void SendConfigToPage()
    {
        if (!_webReady) return;
        var s = _cfg.Settings;
        // the Bluetooth headset (runtime\headset.json, written by the service): while it is connected, AMIGO plays
        // through it (and records with its microphone when the portal says so); otherwise the preferred devices
        var hs = HeadsetRoute();
        _web.CoreWebView2.PostWebMessageAsJson(JsonSerializer.Serialize(new
        {
            type = "config", kiosk_id = _cfg.KioskId, presence_detection = s.PresenceDetection,
            inactivity_seconds = s.InactivitySeconds,
            preferred_microphone = hs.Microphone.Length > 0 ? hs.Microphone : s.PreferredMicrophone,
            preferred_camera = s.PreferredCamera,
            preferred_speaker = hs.Speaker.Length > 0 ? hs.Speaker : s.PreferredSpeaker, orientation = ScreenOrientation(),
            exit_key = s.ExitKey, headset = hs.Connected ? hs.Name : "",
        }));
    }

    string _headsetKey = "";
    /// <summary>The headset endpoints to use now ("" = none), from the service's status (ignored when stale).</summary>
    HeadsetStatus HeadsetRoute()
    {
        var hs = Json.Read<HeadsetStatus>(Paths.HeadsetStatus);
        if (hs is null || !hs.Connected || string.IsNullOrEmpty(_cfg.Settings.BluetoothHeadset)
            || !string.Equals(hs.Address, _cfg.Settings.BluetoothHeadset, StringComparison.OrdinalIgnoreCase)) return new HeadsetStatus();
        return hs;
    }

    /// <summary>Every few seconds: when the headset connects or drops, the page is told at once (bridge.js re-routes
    /// the sound that is playing and the next recording).</summary>
    void WatchHeadset()
    {
        var hs = HeadsetRoute();
        var key = $"{hs.Connected}|{hs.Speaker}|{hs.Microphone}";
        if (key == _headsetKey) return;
        _headsetKey = key;
        OpLog.Info(hs.Connected ? "headset.routed" : "headset.unrouted", hs.Connected ? $"{hs.Speaker} / {(hs.Microphone.Length > 0 ? hs.Microphone : "kiosk microphone")}" : "");
        SendConfigToPage();
    }

    // ------------------------------------------------------------------------------------------ session reset
    /// <summary>End the visitor session: tell the page, stop microphone and audio, clear every trace (cookies,
    /// storage, cache, history), reset the language, and return to the welcome screen.</summary>
    async Task ResetSession(string reason)
    {
        if (_resetting || !_webReady) return;
        _resetting = true;
        var seconds = _sessionStart == DateTime.MinValue ? 0 : (int)(DateTime.UtcNow - _sessionStart).TotalSeconds;
        SetState(KioskState.SESSION_RESET);
        try
        {
            _web.CoreWebView2.PostWebMessageAsJson("{\"type\":\"session.reset\"}");   // the page may close its own session
            await Task.Delay(400);
            _web.CoreWebView2.Navigate("about:blank");                               // stops capture and playback
            await Task.Delay(200);
            await _web.CoreWebView2.Profile.ClearBrowsingDataAsync(CoreWebView2BrowsingDataKinds.AllProfile);
            OpLog.Info("session.reset", reason, new { seconds });
        }
        catch (Exception ex) { OpLog.Error("session.reset_failed", ex.Message); }
        finally
        {
            _sessionStart = DateTime.MinValue;
            _lastActivity = DateTime.MinValue;
            _pageLoaded = false;
            _resetting = false;
        }
        if (!Blocked()) await Connect();
    }

    // ------------------------------------------------------------------------------------------ the 1-second tick
    void Tick()
    {
        var now = DateTime.UtcNow;
        if (_adminHoldStart != DateTime.MinValue && now - _adminHoldStart > TimeSpan.FromSeconds(5))
        {
            _adminHoldStart = DateTime.MinValue;
            OpenAdmin();
        }
        if ((now - _lastStatus).TotalSeconds >= 3) { LoadConfig(); ReadControl(); WriteStatus(); WatchHeadset(); _lastStatus = now; }

        // operating hours, maintenance, disabled
        if (Blocked())
        {
            var kind = !_cfg.Enabled ? "disabled" : (_cfg.Maintenance || _localMaintenance) ? "maintenance" : "closed";
            if (_overlayKind != kind)
            {
                if (_state == KioskState.ACTIVE_SESSION) _ = ResetSession(kind);
                ShowOverlay(kind);
                SetState(KioskState.MAINTENANCE);
                if (_webReady) _web.CoreWebView2.Navigate("about:blank");
            }
            return;
        }
        if (_overlayKind is "disabled" or "maintenance" or "closed") { HideOverlay(); _ = Connect(); return; }

        if (_state == KioskState.OFFLINE && now >= _nextRetry) { _ = Connect(); return; }

        // a new version of the site (its page changed on the server): reload it while nobody is using the kiosk
        if (_state == KioskState.IDLE && _pageLoaded && now >= _nextSiteCheck)
        {
            _nextSiteCheck = now.AddMinutes(5);
            _ = CheckSiteVersion();
        }

        // inactivity: no touch and no sound for the configured time
        if (_state is KioskState.ACTIVE_SESSION or KioskState.USER_DETECTED && !_playingAudio && !AdminOpen
            && _lastActivity != DateTime.MinValue && now - _lastActivity > TimeSpan.FromSeconds(_cfg.Settings.InactivitySeconds))
            _ = ResetSession("inactivity");
        if (_state == KioskState.USER_DETECTED && _lastActivity == DateTime.MinValue)
            _lastActivity = now;
    }

    string _chatToken = "";
    DateTime _chatTokenRead = DateTime.MinValue;

    /// <summary>The current chat token, re-read from disk at most once a minute.</summary>
    string ChatTokenNow()
    {
        if (DateTime.UtcNow - _chatTokenRead < TimeSpan.FromMinutes(1)) return _chatToken;
        _chatTokenRead = DateTime.UtcNow;
        var t = Json.Read<ChatToken>(Paths.ChatToken);
        _chatToken = t is not null && t.ExpiresUnix > DateTimeOffset.UtcNow.ToUnixTimeSeconds() ? t.Token : "";
        return _chatToken;
    }

    bool Blocked() => !_cfg.Enabled || _cfg.Maintenance || _localMaintenance
                      || !_cfg.Settings.OperatingHours.IsOpen(DateTime.Now);

    // ------------------------------------------------------------------------------------------ configuration & control
    void LoadConfig(bool force = false)
    {
        var c = Json.Read<KioskConfig>(Paths.ConfigCache);
        if (c is null) { if (force) _cfg = new KioskConfig(); return; }
        if (!UrlPolicy.Allowed(c.AppUrl, c.AllowedOrigins)) { OpLog.Error("config.bad_url"); return; }
        var urlChanged = c.AppUrl != _cfg.AppUrl;
        _cfg = c;
        if (c.ConfigVersion != _appliedConfigVersion) { _appliedConfigVersion = c.ConfigVersion; ApplyDevices(); SendConfigToPage(); }
        if (urlChanged && !force && _state != KioskState.ACTIVE_SESSION) _ = Connect();
    }

    void ApplyDevices()
    {
        var s = _cfg.Settings;
        if (s.Orientation != _appliedOrientation)
        {
            if (!Native.SetOrientation(s.Orientation)) OpLog.Warn("display.orientation_failed", s.Orientation);
            _appliedOrientation = s.Orientation;
        }
        if (s.Volume != _appliedVolume)
        {
            if (!Native.SetMasterVolume(s.Volume)) OpLog.Warn("audio.volume_failed");
            _appliedVolume = s.Volume;
        }
    }

    void ReadControl()
    {
        var c = Json.Read<ControlMessage>(Paths.ControlFile);
        if (c is null || c.Seq <= _lastControlSeq) return;
        var first = _lastControlSeq < 0;
        _lastControlSeq = c.Seq;
        if (first && DateTime.UtcNow - c.Ts > TimeSpan.FromMinutes(2)) return;   // stale from before this start
        OpLog.Info("control.received", c.Command);
        switch (c.Command)
        {
            case "reset_session": _ = ResetSession("remote"); break;
            case "maintenance_on": _localMaintenance = true; break;
            case "maintenance_off": _localMaintenance = false; break;
            case "reload_config": _appliedConfigVersion = -1; LoadConfig(); _ = Connect(); break;
            case "restart_app": Restart("remote command"); break;
            case "restart_for_update": if (_state != KioskState.ACTIVE_SESSION) Restart("update"); break;
        }
    }

    void WriteStatus()
    {
        try
        {
            Json.WriteAtomic(Paths.AppStatus, new AppStatus
            {
                Pid = Environment.ProcessId, Version = _version, State = _state, Ts = DateTime.UtcNow, WebView = _webStatus,
                PageLoaded = _pageLoaded, SessionActive = _state == KioskState.ACTIVE_SESSION, LastError = _lastError,
                MemoryMb = Process.GetCurrentProcess().WorkingSet64 / (1024 * 1024),
                Screen = new Dictionary<string, object>
                {
                    ["width"] = (int)(SystemParameters.PrimaryScreenWidth * Scale()),
                    ["height"] = (int)(SystemParameters.PrimaryScreenHeight * Scale()),
                    ["orientation"] = ScreenOrientation(), ["scale"] = Math.Round(Scale(), 2),
                },
                Devices = _devices.Count > 0 ? _devices : new Dictionary<string, object> { ["touch"] = Native.TouchPoints },
            });
        }
        catch (Exception) { }
    }

    double Scale() => PresentationSource.FromVisual(this)?.CompositionTarget?.TransformToDevice.M11 ?? 1.0;
    static string ScreenOrientation() =>
        SystemParameters.PrimaryScreenHeight > SystemParameters.PrimaryScreenWidth ? "portrait" : "landscape";

    void SetState(KioskState s)
    {
        if (s == _state) return;
        if (!StateRules.Allowed(_state, s) && s != KioskState.ERROR)
        {
            OpLog.Warn("state.unexpected", $"{_state} → {s}");
        }
        _state = s;
    }

    // ------------------------------------------------------------------------------------------ status screens
    void ShowOverlay(string kind)
    {
        _overlayKind = kind;
        _overlayText.Children.Clear();
        var hours = _cfg.Settings.OperatingHours;
        foreach (var (lang, rtl) in Strings.Languages)
        {
            var text = string.Format(Strings.Text[kind][lang], $"{hours.Open}–{hours.Close}");
            _overlayText.Children.Add(new TextBlock
            {
                Text = text, Foreground = Brushes.White, FontSize = (lang == "he" ? 44 : 30) * ScreenFactor(), Margin = new Thickness(40, 14, 40, 14),
                TextWrapping = TextWrapping.Wrap, TextAlignment = TextAlignment.Center, FontFamily = new FontFamily("Segoe UI, Nyala, Ebrima"),
                FlowDirection = rtl ? FlowDirection.RightToLeft : FlowDirection.LeftToRight,
            });
        }
        _overlay.Visibility = Visibility.Visible;
    }

    /// <summary>How much larger the host's own screens draw on a large display (1 on a laptop; ~1.2 on a 1080×1920
    /// portrait screen at 100 % scaling), from the smaller screen side in device-independent pixels.</summary>
    internal static double ScreenFactor() =>
        Math.Clamp(Math.Min(SystemParameters.PrimaryScreenWidth, SystemParameters.PrimaryScreenHeight) / 900.0, 1.0, 2.0);

    void HideOverlay()
    {
        _overlayKind = "";
        _overlay.Visibility = Visibility.Collapsed;
    }

    // ------------------------------------------------------------------------------------------ administration
    void OpenAdmin()
    {
        if (AdminOpen) return;
        if (_pin.LockedOut(DateTime.UtcNow)) { OpLog.Warn("admin.locked_out"); return; }
        var w = new AdminWindow(_cfg, _pin, this) { Owner = this };
        w.ShowDialog();
    }

    internal void SetLocalMaintenance(bool on) { _localMaintenance = on; OpLog.Info("admin.maintenance", on ? "on" : "off"); }
    internal void ApplyOrientation(string o) { if (!Native.SetOrientation(o)) OpLog.Warn("display.orientation_failed", o); _appliedOrientation = o; }
    internal KioskState State => _state;
    internal string LastError => _lastError;

    internal void Restart(string reason)
    {
        OpLog.Info("app.restart", reason);
        Exit(Program.ExitRestart, restoreDesktop: false);
    }

    /// <summary>The user closed AMIGO (window closed, exit key, administrator): it stays closed until started again
    /// from the shortcut or at the next sign-in (the launcher and the service do not reopen it).</summary>
    internal void StopByUser(string how)
    {
        if (_allowExit) return;
        OpLog.Info("app.closed_by_user", how);
        var boot = DateTime.UtcNow - TimeSpan.FromMilliseconds(Environment.TickCount64);
        try { Json.WriteAtomic(Path.Combine(Paths.Runtime, "stopped.json"), new { boot = boot.ToString("O"), how }); }
        catch (Exception) { }
        Exit(Program.ExitToDesktop, restoreDesktop: false);
    }

    internal void ExitToDesktop() => StopByUser("administrator");

    void Exit(int code, bool restoreDesktop)
    {
        _allowExit = true;
        _tick.Stop();
        if (restoreDesktop) Native.StartExplorerIfMissing();
        try { _web.Dispose(); } catch (Exception) { }
        Application.Current.Shutdown(code);
    }
}

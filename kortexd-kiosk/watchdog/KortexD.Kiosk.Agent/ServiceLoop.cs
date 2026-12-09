using System.Diagnostics;
using System.Runtime.InteropServices;
using KortexD.Kiosk.Core;
using KortexD.Kiosk.Updater;

namespace KortexD.Kiosk.Agent;

/// <summary>The service's work, every few seconds: configuration, heartbeat, allowlisted commands, log upload, signed
/// updates (staged while visitors use the kiosk, activated only between sessions, health-checked, rolled back on
/// failure), and the watchdog of the user-session launcher. Without the server it keeps the last configuration and
/// the last good version running.</summary>
public sealed class ServiceLoop
{
    readonly VersionManager _versions = new();
    readonly Headset _headset = new();
    readonly DateTime _started = DateTime.UtcNow;
    DateTime _nextServer = DateTime.MinValue, _lastLauncherKick = DateTime.MinValue, _stagedAt = DateTime.MinValue;
    long _lastRequestSeq = -1;
    bool _forceUpdate;
    string _connectivity = "starting", _lastError = "", _updateState = "idle";

    public async Task Run(CancellationToken ct)
    {
        OpLog.Component = "service";
        Paths.EnsureDataFolders();
        OpLog.Info("service.started", AppInfo.Version);
        SelfUpdate.Cleanup();
        _ = Task.Run(() => _headset.Run(ct), ct);         // the Bluetooth headset on its own thread (Headset.cs)
        while (!ct.IsCancellationRequested)
        {
            try { await Step(ct); }
            catch (OperationCanceledException) { break; }
            catch (Exception ex)
            {
                _lastError = $"{ex.GetType().Name}: {ex.Message}";
                OpLog.Error("service.error", _lastError);
            }
            try { await Task.Delay(TimeSpan.FromSeconds(5), ct); } catch (OperationCanceledException) { break; }
        }
        OpLog.Info("service.stopped");
    }

    async Task Step(CancellationToken ct)
    {
        var app = Json.Read<AppStatus>(Paths.AppStatus);
        HandleLocalRequest();
        if (_versions.CheckHealth(app, AppCannotRun()) == HealthResult.RolledBack)
        {
            _lastError = "update failed its health check; rolled back";
            Control("restart_app");
        }
        TrySelfUpdate();
        ReadBluetoothHardware();
        WatchLauncher(app);
        if (DateTime.UtcNow < _nextServer && !_forceUpdate) return;

        var device = Json.Read<DeviceInfo>(Paths.DeviceFile);
        var secret = SecretStore.Load();
        var cfg = Json.Read<KioskConfig>(Paths.ConfigCache);
        _nextServer = DateTime.UtcNow.AddSeconds(Math.Clamp(cfg?.Settings.HeartbeatSeconds ?? 30, 10, 600));
        if (device is null || string.IsNullOrEmpty(secret)) { _connectivity = "not enrolled"; return; }

        using var server = new ServerClient(device.Server, device.KioskId, secret);
        try
        {
            var fresh = await server.Config(ct);
            if (UrlPolicy.Allowed(fresh.AppUrl, fresh.AllowedOrigins))
            {
                if (cfg is null || fresh.ConfigVersion != cfg.ConfigVersion || fresh.TargetVersion != cfg.TargetVersion
                    || fresh.Enabled != cfg.Enabled || fresh.Maintenance != cfg.Maintenance)
                    OpLog.Info("config.received", $"version {fresh.ConfigVersion}");
                Json.WriteAtomic(Paths.ConfigCache, fresh);
                cfg = fresh;
            }
            else OpLog.Error("config.rejected", "application URL not allowed");
            _connectivity = "ok";
        }
        catch (ServerException ex) when (ex.Status == 401)
        {
            _connectivity = "credential rejected";
            OpLog.Error("server.credential_rejected");
            return;
        }
        catch (Exception ex) when (ex is HttpRequestException or TaskCanceledException)
        {
            _connectivity = "unreachable";
            return;                                    // keep running on the cached configuration
        }

        if (cfg?.Release is not null && _versions.Wants(cfg.TargetVersion))
            await Update(cfg, server, app, ct);
        else _updateState = "idle";

        try
        {
            var hb = await server.Heartbeat(Report(app, device), ct);
            if ((int?)hb["commands_pending"] > 0) await RunCommands(server, ct);
        }
        catch (Exception ex) when (ex is HttpRequestException or TaskCanceledException or ServerException)
        {
            _connectivity = "unreachable";
        }
        await RefreshChatToken(server, ct);
        await UploadLogs(server, ct);
        OpLog.Prune();
    }

    // ------------------------------------------------------------------------------------------ updates
    DateTime _nextSelfCheck = DateTime.MinValue, _nextBtRead = DateTime.MinValue;
    string _btHardware = "";

    /// <summary>The PC's Bluetooth hardware and device problems (BluetoothHardware.cs): at start, then every 30 minutes.</summary>
    void ReadBluetoothHardware()
    {
        if (DateTime.UtcNow < _nextBtRead) return;
        _nextBtRead = DateTime.UtcNow.AddMinutes(30);
        _ = Task.Run(() =>
        {
            try
            {
                var devices = BluetoothHardware.Read();
                var summary = BluetoothHardware.Summary(devices);
                if (summary != _btHardware) OpLog.Info("bluetooth.hardware", summary, new { devices });
                _btHardware = summary;
            }
            catch (Exception ex) { _btHardware = $"error: {ex.GetType().Name}: {ex.Message}"; }
        });
    }

    /// <summary>A healthy package with a newer service: install it and exit, Windows restarts the service on it.</summary>
    void TrySelfUpdate()
    {
        if (DateTime.UtcNow < _nextSelfCheck) return;
        _nextSelfCheck = DateTime.UtcNow.AddMinutes(1);
        try
        {
            var src = SelfUpdate.Candidate(_versions.State, AppInfo.Version);
            if (src is null) return;
            var to = SelfUpdate.Apply(src);
            OpLog.Info("service.self_update", $"{AppInfo.Version} → {to}", new { from = AppInfo.Version, to });
            Environment.Exit(1);                 // not "stopped": Windows' failure action restarts the service
        }
        catch (Exception ex)
        {
            _nextSelfCheck = DateTime.UtcNow.AddHours(1);
            OpLog.Error("service.self_update_failed", $"{ex.GetType().Name}: {ex.Message}");
        }
    }

    async Task Update(KioskConfig cfg, ServerClient server, AppStatus? app, CancellationToken ct)
    {
        var target = cfg.TargetVersion!;
        if (!_versions.Installed(target))
        {
            _updateState = "downloading";
            try
            {
                await _versions.Stage(cfg.Release!, server, ct);
                _stagedAt = DateTime.UtcNow;
                OpLog.Info("update.staged", target, new { version = target });
            }
            catch (UpdateRefused ex)
            {
                _lastError = "update refused: " + ex.Message;
                _updateState = "refused";
                OpLog.Error("update.refused", ex.Message, new { version = target });
                return;
            }
            catch (Exception ex) when (ex is HttpRequestException or IOException or TaskCanceledException)
            {
                _updateState = "download failed";
                OpLog.Warn("update.download_failed", ex.Message);
                return;
            }
        }
        if (_stagedAt == DateTime.MinValue) _stagedAt = DateTime.UtcNow;
        // only between visitors; preferably in the update window; a forced update, a rollback, or a version staged
        // for a day installs at the next idle moment
        var inSession = app is not null && (app.SessionActive || app.State == KioskState.ACTIVE_SESSION)
                        && DateTime.UtcNow - app.Ts < TimeSpan.FromMinutes(1);
        var rollback = VersionManager.Compare(target, _versions.State.Active) < 0;
        var due = _forceUpdate || rollback || cfg.Settings.UpdateWindow.Contains(DateTime.Now)
                  || DateTime.UtcNow - _stagedAt > TimeSpan.FromHours(24);
        if (inSession || !due) { _updateState = inSession ? "waiting for the session to end" : "staged, waiting for the update window"; return; }
        _versions.Activate(target);
        _forceUpdate = false;
        _updateState = "activated";
        Control("restart_for_update");
    }

    // ------------------------------------------------------------------------------------------ commands
    /// <summary>Keeps state\chat-token.json valid: a new token when fewer than 6 of its 24 hours are left.</summary>
    async Task RefreshChatToken(ServerClient server, CancellationToken ct)
    {
        var now = DateTimeOffset.UtcNow.ToUnixTimeSeconds();
        var have = Json.Read<ChatToken>(Paths.ChatToken);
        if (have is not null && have.ExpiresUnix - now > 6 * 3600) return;
        try
        {
            var t = await server.ChatToken(ct);
            if (t.Token.Length > 0) Json.WriteAtomic(Paths.ChatToken, t);
        }
        catch (Exception ex) when (ex is HttpRequestException or TaskCanceledException or ServerException)
        {
            OpLog.Write("warn", "chat_token", "the resident-chat token could not be renewed", new { error = ex.GetType().Name });
        }
    }

    async Task RunCommands(ServerClient server, CancellationToken ct)
    {
        foreach (var (id, cmd) in await server.Commands(ct))
        {
            bool ok = true;
            string msg;
            if (!Commands.Allowed.Contains(cmd)) { ok = false; msg = "not an allowed command"; }
            else
                switch (cmd)
                {
                    case "update_now": _forceUpdate = true; _nextServer = DateTime.MinValue; msg = "update check scheduled"; break;
                    case "rollback":
                        ok = _versions.RollBack("remote command");
                        if (ok) Control("restart_app");
                        msg = ok ? $"rolled back to {_versions.State.Active}" : "no earlier version installed";
                        break;
                    case "reboot":
                        Process.Start(new ProcessStartInfo(Path.Combine(Environment.SystemDirectory, "shutdown.exe"),
                            "/r /t 60 /c \"KortexD Kiosk: restart requested by the administrator\"") { UseShellExecute = false, CreateNoWindow = true });
                        msg = "restarting in 60 seconds";
                        break;
                    default: Control(cmd); msg = "sent to the application"; break;      // restart_app and the app's own
                }
            OpLog.Info("command.executed", cmd, new { id, ok });
            try { await server.CommandResult(id, ok, msg, ct); } catch (Exception) { }
        }
    }

    static void Control(string command) =>
        Json.WriteAtomic(Paths.ControlFile, new ControlMessage { Seq = DateTime.UtcNow.Ticks, Command = command, Ts = DateTime.UtcNow });

    void HandleLocalRequest()
    {
        var r = Json.Read<LocalRequest>(Paths.RequestFile);
        if (r is null || r.Seq <= _lastRequestSeq) return;
        var first = _lastRequestSeq < 0;
        _lastRequestSeq = r.Seq;
        if (first && DateTime.UtcNow - r.Ts > TimeSpan.FromMinutes(2)) return;
        if (!LocalRequest.Allowed.Contains(r.Request)) { OpLog.Warn("request.refused", r.Request); return; }
        OpLog.Info("request.local", r.Request);
        switch (r.Request)
        {
            case "update_now": _forceUpdate = true; _nextServer = DateTime.MinValue; break;
            case "rollback": if (_versions.RollBack("local administrator")) Control("restart_app"); break;
            case "reload_config": _nextServer = DateTime.MinValue; Control("reload_config"); break;
        }
    }

    // ------------------------------------------------------------------------------------------ watchdog of the launcher
    void WatchLauncher(AppStatus? app)
    {
        var stale = app is null || DateTime.UtcNow - app.Ts > TimeSpan.FromMinutes(3);
        if (!stale || DateTime.UtcNow - _lastLauncherKick < TimeSpan.FromMinutes(5)) return;
        if (ClosedByUser()) return;                     // the user closed AMIGO: not reopened until they start it
        var userLoggedOn = Process.GetProcessesByName("sihost").Length > 0;
        var launcherRunning = Process.GetProcessesByName("KortexD.Kiosk.Agent").Any(p => p.SessionId != 0);
        if (!userLoggedOn || launcherRunning) return;
        _lastLauncherKick = DateTime.UtcNow;
        OpLog.Warn("watchdog.launcher_restart", "no application status and no launcher in the user session");
        try
        {
            Process.Start(new ProcessStartInfo(Path.Combine(Environment.SystemDirectory, "schtasks.exe"),
                "/Run /TN \"KortexD Kiosk Launcher\"") { UseShellExecute = false, CreateNoWindow = true });
        }
        catch (Exception ex) { OpLog.Error("watchdog.kick_failed", ex.Message); }
    }

    /// <summary>AMIGO is not supposed to be running: a person closed it, or no one is signed in to Windows.</summary>
    static bool AppCannotRun() => ClosedByUser() || Process.GetProcessesByName("sihost").Length == 0;

    static bool ClosedByUser()
    {
        var j = Json.Parse(File.Exists(Path.Combine(Paths.Runtime, "stopped.json"))
                           ? File.ReadAllText(Path.Combine(Paths.Runtime, "stopped.json")) : "{}");
        if (j?["boot"] is not { } b || !DateTime.TryParse(b.ToString(), null, System.Globalization.DateTimeStyles.RoundtripKind, out var stopped))
            return false;
        var boot = DateTime.UtcNow - TimeSpan.FromMilliseconds(Environment.TickCount64);
        return Math.Abs((boot - stopped.ToUniversalTime()).TotalMinutes) < 5;          // same Windows session
    }

    // ------------------------------------------------------------------------------------------ heartbeat & logs
    object Report(AppStatus? app, DeviceInfo device)
    {
        var fresh = app is not null && DateTime.UtcNow - app.Ts < TimeSpan.FromSeconds(60);
        var v = _versions.State;
        var closed = !fresh && ClosedByUser();
        var state = fresh ? app!.State : closed ? KioskState.MAINTENANCE : (_updateState == "activated" ? KioskState.UPDATING : KioskState.ERROR);
        var lastError = closed ? "" : !fresh ? "AMIGO is not running" : _lastError is { Length: > 0 } e ? e : app!.LastError;
        long diskFreeGb = 0;
        try { diskFreeGb = new DriveInfo(Path.GetPathRoot(Paths.DataRoot)!).AvailableFreeSpace / (1L << 30); } catch (Exception) { }
        return new
        {
            state = state.ToString(),
            installed_version = v.Active,
            previous_version = v.Previous,
            os_version = $"{RuntimeInformation.OSDescription} ({Environment.OSVersion.Version})",
            hostname = Environment.MachineName,
            screen = fresh ? app!.Screen : new Dictionary<string, object>(),
            devices = fresh ? app!.Devices : new Dictionary<string, object>(),
            uptime_s = Environment.TickCount64 / 1000,
            health = new Dictionary<string, object>
            {
                ["application"] = fresh ? "running" : closed ? "closed by the user" : "not running", ["webview"] = fresh ? app!.WebView : "unknown",
                ["page_loaded"] = fresh && app!.PageLoaded, ["app_memory_mb"] = fresh ? app!.MemoryMb : 0,
                ["update"] = _updateState, ["disk_free_gb"] = diskFreeGb,
                ["bad_versions"] = string.Join(",", v.BadVersions), ["service_version"] = AppInfo.Version,
                ["service_uptime_s"] = (long)(DateTime.UtcNow - _started).TotalSeconds,
                ["headset"] = _headset.Summary(),
                ["bluetooth_hw"] = _btHardware,
            },
            server_connectivity = _connectivity,
            last_error = lastError.Length > 500 ? lastError[..500] : lastError,
        };
    }

    static async Task UploadLogs(ServerClient server, CancellationToken ct)
    {
        var (entries, files) = OpLog.Drain();
        if (files.Count == 0) return;
        try
        {
            if (entries.Count > 0) await server.Logs(entries, ct);
            foreach (var f in files) File.Delete(f);
        }
        catch (Exception)
        {
            foreach (var f in files)                                       // try again next time
                try { File.Move(f, f[..^".sending".Length], overwrite: false); } catch (IOException) { }
        }
    }
}

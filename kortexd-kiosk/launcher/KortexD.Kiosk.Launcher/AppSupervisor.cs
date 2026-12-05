using System.Diagnostics;
using KortexD.Kiosk.Core;

namespace KortexD.Kiosk.Launcher;

/// <summary>Starts the active application version in the kiosk user's session and keeps it running:
/// restarts after a crash (exponential backoff, 2 s up to 5 min, reset after 10 stable minutes), kills and restarts a
/// hung application (no status for 60 s), restarts one using too much memory when no visitor is using it, starts the
/// last good version when the active one is missing, and pauses after an authorized "exit to desktop".</summary>
public sealed class AppSupervisor(Func<DateTime>? clock = null)
{
    public static readonly TimeSpan HungAfter = TimeSpan.FromSeconds(60);
    public static readonly TimeSpan StartGrace = TimeSpan.FromSeconds(90);
    public const long MemoryLimitMb = 2500;
    const int ExitRestart = 3, ExitToDesktop = 4;

    readonly Func<DateTime> _now = clock ?? (() => DateTime.UtcNow);
    readonly Backoff _backoff = new(TimeSpan.FromSeconds(2), TimeSpan.FromMinutes(5), TimeSpan.FromMinutes(10));

    public async Task Run(CancellationToken ct)
    {
        OpLog.Component = "launcher";
        OpLog.Info("launcher.started", AppInfo.Version);
        var delay = TimeSpan.Zero;
        while (!ct.IsCancellationRequested)
        {
            if (delay > TimeSpan.Zero) { await Task.Delay(delay, ct); delay = TimeSpan.Zero; }
            if (PausedForAdmin()) { await Task.Delay(TimeSpan.FromSeconds(10), ct); continue; }
            var exe = ExeToStart(out var version);
            if (exe is null)
            {
                OpLog.Error("launcher.no_version", "no installed application version");
                delay = _backoff.Next(_now());
                continue;
            }
            Process p;
            try { p = Process.Start(new ProcessStartInfo(exe) { UseShellExecute = false, WorkingDirectory = Path.GetDirectoryName(exe)! })!; }
            catch (Exception ex)
            {
                OpLog.Error("launcher.start_failed", ex.Message, new { version });
                delay = _backoff.Next(_now());
                continue;
            }
            OpLog.Info("launcher.app_started", version, new { version, pid = p.Id });
            var started = _now();
            var reason = await Supervise(p, started, ct);
            switch (reason)
            {
                case "restart": delay = TimeSpan.Zero; break;                       // asked for: no backoff
                case "desktop": OpLog.Info("launcher.paused_for_admin"); break;
                default:
                    delay = _backoff.Next(_now());
                    OpLog.Warn("launcher.app_stopped", reason, new { version, retry_in_s = (int)delay.TotalSeconds, attempts = _backoff.Attempts });
                    break;
            }
        }
    }

    async Task<string> Supervise(Process p, DateTime started, CancellationToken ct)
    {
        while (!ct.IsCancellationRequested)
        {
            if (p.WaitForExit(2000))
                return p.ExitCode switch { ExitRestart => "restart", ExitToDesktop => "desktop", 0 => "exited", _ => $"crashed (exit {p.ExitCode})" };
            var s = Json.Read<AppStatus>(Paths.AppStatus);
            var now = _now();
            var fresh = s is not null && s.Pid == p.Id && now - s.Ts < HungAfter;
            if (!fresh && now - started > StartGrace)
            {
                Kill(p);
                return "not responding";
            }
            if (s is not null && s.Pid == p.Id && s.MemoryMb > MemoryLimitMb && !s.SessionActive)
            {
                Kill(p);
                return $"memory {s.MemoryMb} MB";
            }
            await Task.Delay(1000, ct);
        }
        return "stopping";
    }

    static void Kill(Process p)
    {
        try { p.Kill(entireProcessTree: true); p.WaitForExit(5000); } catch (Exception) { }
    }

    bool PausedForAdmin()
    {
        var f = Path.Combine(Paths.Runtime, "admin-exit.json");
        var j = File.Exists(f) ? Json.Parse(File.ReadAllText(f)) : null;
        if (j?["until"] is { } u && DateTime.TryParse(u.ToString(), null, System.Globalization.DateTimeStyles.RoundtripKind, out var until) && until > _now())
            return true;
        // stopped with the exit key: paused until Windows restarts (same boot = boot times within 5 minutes)
        if (j?["until_boot"] is { } b && DateTime.TryParse(b.ToString(), null, System.Globalization.DateTimeStyles.RoundtripKind, out var stoppedBoot))
        {
            var boot = DateTime.UtcNow - TimeSpan.FromMilliseconds(Environment.TickCount64);
            if (Math.Abs((boot - stoppedBoot.ToUniversalTime()).TotalMinutes) < 5) return true;
        }
        if (File.Exists(f)) try { File.Delete(f); } catch (IOException) { }
        return false;
    }

    /// <summary>The active version's executable, else the last good one.</summary>
    public static string? ExeToStart(out string version)
    {
        var a = Json.Read<ActiveVersions>(Paths.ActiveFile) ?? new ActiveVersions();
        foreach (var v in new[] { a.Active, a.LastGood, a.Previous })
            if (!string.IsNullOrEmpty(v) && File.Exists(Paths.AppExe(v))) { version = v; return Paths.AppExe(v); }
        version = "";
        return null;
    }
}

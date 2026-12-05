using System.Windows;
using KortexD.Kiosk.Core;

namespace KortexD.Kiosk;

public static class Program
{
    /// <summary>Exit code asking the launcher to start the application again at once (restart, update, config).</summary>
    public const int ExitRestart = 3;
    /// <summary>Exit code after an authorized "exit to desktop" (the launcher pauses).</summary>
    public const int ExitToDesktop = 4;

    [STAThread]
    public static int Main(string[] args)
    {
        OpLog.Component = "app";
        using var single = new Mutex(true, @"Local\KortexD.Kiosk.App", out var first);
        if (!first) return 0;                                    // one kiosk window per session
        var app = new Application { ShutdownMode = ShutdownMode.OnExplicitShutdown };
        AppDomain.CurrentDomain.UnhandledException += (_, e) =>
        {
            var ex = e.ExceptionObject as Exception;
            OpLog.Error("app.crash", ex is null ? "unknown" : $"{ex.GetType().Name}: {ex.Message} @ {ex.StackTrace?.Split('\n').FirstOrDefault()?.Trim()}");
            StatusWriter.WriteError("crash");
        };
        app.DispatcherUnhandledException += (_, e) =>
        {
            OpLog.Error("app.exception", $"{e.Exception.GetType().Name}: {e.Exception.Message} @ {e.Exception.StackTrace?.Split('\n').FirstOrDefault()?.Trim()}");
            e.Handled = true;                                    // keep serving; the watchdog sees health in the status
        };
        var window = new KioskWindow();
        window.Show();
        return app.Run();
    }
}

internal static class StatusWriter
{
    public static void WriteError(string err)
    {
        try
        {
            var s = Json.Read<AppStatus>(Paths.AppStatus) ?? new AppStatus();
            s.State = KioskState.ERROR;
            s.LastError = err;
            s.Ts = DateTime.UtcNow;
            Json.WriteAtomic(Paths.AppStatus, s);
        }
        catch (Exception) { }
    }
}

using System.ServiceProcess;
using KortexD.Kiosk.Core;
using KortexD.Kiosk.Launcher;

namespace KortexD.Kiosk.Agent;

public static class Program
{
    public const string ServiceName = "KortexDKioskService";

    public static int Main(string[] args)
    {
        var mode = args.FirstOrDefault()?.TrimStart('-', '/').ToLowerInvariant() ?? "launcher";
        switch (mode)
        {
            case "service":
                ServiceBase.Run(new AgentService());
                return 0;
            case "service-console":                       // diagnostics: the service loop in the foreground
                using (var cts = new CancellationTokenSource())
                {
                    Console.CancelKeyPress += (_, e) => { e.Cancel = true; cts.Cancel(); };
                    new ServiceLoop().Run(cts.Token).GetAwaiter().GetResult();
                }
                return 0;
            case "version":
                Console.WriteLine(AppInfo.Version);
                return 0;
            default:                                      // the kiosk user's session (logon task or custom shell)
                using (var single = new Mutex(true, @"Local\KortexD.Kiosk.Launcher", out var first))
                {
                    if (!first) return 0;
                    new AppSupervisor().Run(CancellationToken.None).GetAwaiter().GetResult();
                }
                return 0;
        }
    }
}

/// <summary>The Windows service (LocalSystem). Stopping it is possible only for administrators.</summary>
public sealed class AgentService : ServiceBase
{
    readonly CancellationTokenSource _cts = new();
    Task? _loop;

    public AgentService()
    {
        ServiceName = Program.ServiceName;
        CanStop = true;
        CanShutdown = true;
    }

    protected override void OnStart(string[] args) => _loop = Task.Run(() => new ServiceLoop().Run(_cts.Token));

    protected override void OnStop()
    {
        _cts.Cancel();
        try { _loop?.Wait(TimeSpan.FromSeconds(15)); } catch (AggregateException) { }
    }

    protected override void OnShutdown() => OnStop();
}

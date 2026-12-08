namespace KortexD.Kiosk.Core;

/// <summary>Where everything lives on a kiosk computer.
/// Program files (binaries, versions): writable only by Administrators and SYSTEM.
/// ProgramData\secure: the device credential (SYSTEM and Administrators only).
/// ProgramData\state: what the service decides (active version, configuration), readable by the kiosk user.
/// ProgramData\runtime: the application's status, the control file and the log outbox (the kiosk user writes here).</summary>
public static class Paths
{
    public const string ProductFolder = @"KortexD\Kiosk";

    static string Env(string name, string fallback) =>
        Environment.GetEnvironmentVariable(name) is { Length: > 0 } v ? v : fallback;

    /// <summary>For tests: KORTEXD_KIOSK_ROOT puts everything under one folder.</summary>
    static string? TestRoot => Environment.GetEnvironmentVariable("KORTEXD_KIOSK_ROOT");

    public static string ProgramRoot => TestRoot is { } t ? Path.Combine(t, "program")
        : Path.Combine(Env("ProgramFiles", @"C:\Program Files"), ProductFolder);
    public static string DataRoot => TestRoot is { } t ? Path.Combine(t, "data")
        : Path.Combine(Env("ProgramData", @"C:\ProgramData"), ProductFolder);

    public static string Versions => Path.Combine(ProgramRoot, "versions");
    public static string Bin => Path.Combine(ProgramRoot, "bin");
    public static string Staging => Path.Combine(DataRoot, "staging");
    public static string Secure => Path.Combine(DataRoot, "secure");
    public static string State => Path.Combine(DataRoot, "state");
    public static string Runtime => Path.Combine(DataRoot, "runtime");
    public static string Logs => Path.Combine(DataRoot, "logs");

    public static string DeviceFile => Path.Combine(DataRoot, "kiosk.json");
    public static string SecretFile => Path.Combine(Secure, "device.bin");
    public static string ConfigCache => Path.Combine(State, "config.json");
    public static string ActiveFile => Path.Combine(State, "active.json");
    public static string AppStatus => Path.Combine(Runtime, "app-status.json");
    public static string HeadsetStatus => Path.Combine(Runtime, "headset.json");
    /// <summary>Written by the service (SYSTEM), read by the kiosk screen: state, which the kiosk user cannot change.</summary>
    public static string ChatToken => Path.Combine(State, "chat-token.json");
    public static string ControlFile => Path.Combine(Runtime, "control.json");
    public static string RequestFile => Path.Combine(Runtime, "request.json");
    public static string LogOutbox => Path.Combine(Runtime, "outbox");

    public static string AppExe(string version) => Path.Combine(Versions, version, "KortexD.Kiosk.exe");

    public static void EnsureDataFolders()
    {
        foreach (var d in new[] { DataRoot, Staging, Secure, State, Runtime, Logs, LogOutbox })
            Directory.CreateDirectory(d);
    }
}

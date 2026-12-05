using System.Text.Json.Nodes;
using System.Text.RegularExpressions;

namespace KortexD.Kiosk.Core;

/// <summary>Operational log: a local rolling file (7 days) and an outbox the service sends to the server.
/// Only events and short technical messages — never what a visitor said or saw (the server drops such fields too).</summary>
public static partial class OpLog
{
    static readonly object Gate = new();
    public static string Component { get; set; } = "kiosk";

    [GeneratedRegex("text|question|answer|transcript|conversation|utterance|audio|image|frame|photo|password|secret|token|pin",
        RegexOptions.IgnoreCase)]
    private static partial Regex PrivateKey();

    public static void Info(string evt, string message = "", object? data = null) => Write("info", evt, message, data);
    public static void Warn(string evt, string message = "", object? data = null) => Write("warn", evt, message, data);
    public static void Error(string evt, string message = "", object? data = null) => Write("error", evt, message, data);

    public static JsonObject Entry(string level, string evt, string message, object? data)
    {
        var d = new JsonObject();
        if (data is not null)
            foreach (var p in data.GetType().GetProperties())
            {
                if (PrivateKey().IsMatch(p.Name)) continue;
                var v = p.GetValue(data);
                d[p.Name] = v switch
                {
                    null => null, bool b => b, int i => i, long l => l, double x => x,
                    _ => JsonValue.Create(v.ToString()![..Math.Min(200, v.ToString()!.Length)]),
                };
            }
        d["component"] = Component;
        return new JsonObject
        {
            ["ts"] = DateTime.UtcNow.ToString("O"), ["level"] = level, ["event"] = evt,
            ["message"] = message.Length > 500 ? message[..500] : message, ["data"] = d,
        };
    }

    public static void Write(string level, string evt, string message, object? data = null)
    {
        try
        {
            var line = Entry(level, evt, message, data).ToJsonString();
            lock (Gate)
            {
                Directory.CreateDirectory(Paths.Logs);
                Directory.CreateDirectory(Paths.LogOutbox);
                File.AppendAllText(Path.Combine(Paths.Logs, $"{Component}-{DateTime.UtcNow:yyyyMMdd}.log"), line + "\n");
                File.AppendAllText(Path.Combine(Paths.LogOutbox, $"{Component}-{Environment.ProcessId}.jsonl"), line + "\n");
            }
        }
        catch (Exception) { /* logging must never stop the kiosk */ }
    }

    /// <summary>Delete local log files older than a week.</summary>
    public static void Prune()
    {
        try
        {
            foreach (var f in Directory.EnumerateFiles(Paths.Logs, "*.log"))
                if (File.GetLastWriteTimeUtc(f) < DateTime.UtcNow.AddDays(-7)) File.Delete(f);
        }
        catch (Exception) { }
    }

    /// <summary>Take up to <paramref name="max"/> entries from the outbox (files are claimed by renaming).</summary>
    public static (List<JsonNode> Entries, List<string> Files) Drain(int max = 200)
    {
        var entries = new List<JsonNode>();
        var files = new List<string>();
        if (!Directory.Exists(Paths.LogOutbox)) return (entries, files);
        foreach (var f in Directory.EnumerateFiles(Paths.LogOutbox, "*.jsonl").OrderBy(File.GetLastWriteTimeUtc))
        {
            var claimed = f + ".sending";
            try { File.Move(f, claimed); } catch (IOException) { continue; }
            files.Add(claimed);
            foreach (var line in File.ReadLines(claimed))
                if (Json.Parse(line) is { } n) entries.Add(n);
            if (entries.Count >= max) break;
        }
        return (entries.Take(max * 2).ToList(), files);
    }
}

/// <summary>Exponential backoff with a ceiling, reset after a stable period (prevents endless restart loops).</summary>
public sealed class Backoff(TimeSpan initial, TimeSpan max, TimeSpan stableAfter)
{
    int _attempt;
    DateTime _lastStart = DateTime.MinValue;

    public TimeSpan Next(DateTime now)
    {
        if (_lastStart != DateTime.MinValue && now - _lastStart >= stableAfter) _attempt = 0;
        var delay = TimeSpan.FromTicks(Math.Min(max.Ticks, initial.Ticks * (1L << Math.Min(_attempt, 20))));
        _attempt++;
        _lastStart = now + delay;
        return delay;
    }

    public int Attempts => _attempt;
    public void Reset() => _attempt = 0;
}

/// <summary>Allowed transitions between kiosk states (anything not listed is ignored and logged).</summary>
public static class StateRules
{
    static readonly Dictionary<KioskState, KioskState[]> Next = new()
    {
        [KioskState.STARTING] = [KioskState.CONNECTING, KioskState.ERROR, KioskState.MAINTENANCE, KioskState.OFFLINE],
        [KioskState.CONNECTING] = [KioskState.IDLE, KioskState.OFFLINE, KioskState.ERROR, KioskState.MAINTENANCE],
        [KioskState.IDLE] = [KioskState.USER_DETECTED, KioskState.ACTIVE_SESSION, KioskState.OFFLINE, KioskState.UPDATING,
                             KioskState.MAINTENANCE, KioskState.ERROR, KioskState.CONNECTING],
        [KioskState.USER_DETECTED] = [KioskState.ACTIVE_SESSION, KioskState.IDLE, KioskState.SESSION_RESET, KioskState.OFFLINE,
                                      KioskState.MAINTENANCE, KioskState.ERROR],
        [KioskState.ACTIVE_SESSION] = [KioskState.SESSION_RESET, KioskState.OFFLINE, KioskState.MAINTENANCE, KioskState.ERROR],
        [KioskState.SESSION_RESET] = [KioskState.CONNECTING, KioskState.IDLE, KioskState.OFFLINE, KioskState.ERROR, KioskState.MAINTENANCE],
        [KioskState.OFFLINE] = [KioskState.CONNECTING, KioskState.IDLE, KioskState.MAINTENANCE, KioskState.ERROR],
        [KioskState.UPDATING] = [KioskState.STARTING, KioskState.IDLE, KioskState.ERROR, KioskState.CONNECTING],
        [KioskState.MAINTENANCE] = [KioskState.CONNECTING, KioskState.IDLE, KioskState.OFFLINE, KioskState.ERROR],
        [KioskState.ERROR] = [KioskState.CONNECTING, KioskState.STARTING, KioskState.OFFLINE, KioskState.MAINTENANCE],
    };

    public static bool Allowed(KioskState from, KioskState to) => from == to || Next[from].Contains(to);
}

using System.Diagnostics;
using System.Text.Json;

namespace KortexD.Kiosk.Core;

/// <summary>What the PC has for Bluetooth, for the portal (1.2.5): the present Bluetooth devices (adapter and its
/// services) and any present device Windows reports a problem with (no driver, disabled, failed to start), with its
/// hardware id (USB\VID_…&amp;PID_…) so the right driver can be chosen remotely. Read with PowerShell's Get-PnpDevice
/// (its property names are not translated, unlike pnputil's text). Reads only; changes nothing.</summary>
public static class BluetoothHardware
{
    const string Query =
        "$d = Get-PnpDevice -PresentOnly | Where-Object { $_.Class -eq 'Bluetooth' -or $_.Status -ne 'OK' -or " +
        "$_.FriendlyName -match 'Bluetooth|Wireless|Wi-?Fi|802\\.11|WLAN' }; " +
        "@($d | Select-Object Class, FriendlyName, Status, Problem, InstanceId) | ConvertTo-Json -Compress";

    public sealed record Device(string Class, string Name, string Status, string Problem, string Id);

    /// <summary>The devices, or null when the query could not run.</summary>
    public static List<Device>? Read()
    {
        var psi = new ProcessStartInfo(Path.Combine(Environment.SystemDirectory, @"WindowsPowerShell\v1.0\powershell.exe"),
            $"-NoProfile -NonInteractive -ExecutionPolicy Bypass -Command \"{Query.Replace("\"", "\\\"")}\"")
        { UseShellExecute = false, CreateNoWindow = true, RedirectStandardOutput = true, RedirectStandardError = true };
        using var p = Process.Start(psi);
        if (p is null) return null;
        var outText = p.StandardOutput.ReadToEnd();
        if (!p.WaitForExit(60_000)) { try { p.Kill(); } catch (Exception) { } return null; }
        return Parse(outText);
    }

    public static List<Device> Parse(string json)
    {
        var list = new List<Device>();
        if (string.IsNullOrWhiteSpace(json)) return list;
        using var doc = JsonDocument.Parse(json);
        var items = doc.RootElement.ValueKind == JsonValueKind.Array ? doc.RootElement.EnumerateArray().ToList() : [doc.RootElement];
        foreach (var e in items)
        {
            static string S(JsonElement e, string n) => e.TryGetProperty(n, out var v) ? v.ValueKind switch
            {
                JsonValueKind.String => v.GetString() ?? "", JsonValueKind.Null => "", _ => v.ToString(),
            } : "";
            list.Add(new Device(S(e, "Class"), S(e, "FriendlyName"), S(e, "Status"), S(e, "Problem"), S(e, "InstanceId")));
        }
        return list;
    }

    /// <summary>One line for the portal's Application health (at most ~900 characters).</summary>
    public static string Summary(List<Device>? devices)
    {
        if (devices is null) return "could not read the device list";
        var bt = devices.Where(d => d.Class == "Bluetooth").ToList();
        var problems = devices.Where(d => d.Status != "OK").ToList();
        var parts = new List<string>();
        var adapter = bt.Where(d => d.Id.StartsWith("USB\\", StringComparison.OrdinalIgnoreCase) || d.Id.StartsWith("PCI\\", StringComparison.OrdinalIgnoreCase)).ToList();
        parts.Add(bt.Count == 0 ? "no Bluetooth devices"
            : $"Bluetooth: {string.Join(", ", (adapter.Count > 0 ? adapter : bt.Take(3)).Select(d => $"{d.Name} [{d.Status}]"))} ({bt.Count} Bluetooth entries)");
        if (problems.Count > 0)
            parts.Add("problems: " + string.Join("; ", problems.Take(6).Select(d =>
                $"{(d.Name.Length > 0 ? d.Name : "(unnamed)")} ({d.Class}) {d.Status}{(d.Problem.Length > 0 && d.Problem != "0" && d.Problem != "CM_PROB_NONE" ? " " + d.Problem : "")} {Short(d.Id)}")));
        else parts.Add("no device problems");
        var s = string.Join(" | ", parts);
        return s.Length > 900 ? s[..900] : s;
    }

    static string Short(string id)
    {
        var m = System.Text.RegularExpressions.Regex.Match(id, @"(VID_[0-9A-F]{4}&PID_[0-9A-F]{4}|VEN_[0-9A-F]{4}&DEV_[0-9A-F]{4})", System.Text.RegularExpressions.RegexOptions.IgnoreCase);
        return m.Success ? m.Value : (id.Length > 60 ? id[..60] : id);
    }
}

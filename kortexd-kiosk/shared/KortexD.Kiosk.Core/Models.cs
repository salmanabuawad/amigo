using System.Text.Json;
using System.Text.Json.Nodes;
using System.Text.Json.Serialization;

namespace KortexD.Kiosk.Core;

public enum KioskState { STARTING, CONNECTING, IDLE, USER_DETECTED, ACTIVE_SESSION, SESSION_RESET, OFFLINE, UPDATING, MAINTENANCE, ERROR }

/// <summary>kiosk.json — written once by the installer (no secret in it).</summary>
public sealed class DeviceInfo
{
    [JsonPropertyName("server")] public string Server { get; set; } = "https://amigo.kortexd.com";
    [JsonPropertyName("kiosk_id")] public string KioskId { get; set; } = "";
    [JsonPropertyName("enrolled_at")] public string EnrolledAt { get; set; } = "";
}

public sealed class OperatingHours
{
    [JsonPropertyName("enabled")] public bool Enabled { get; set; }
    [JsonPropertyName("days")] public List<int> Days { get; set; } = [0, 1, 2, 3, 4];
    [JsonPropertyName("open")] public string Open { get; set; } = "08:00";
    [JsonPropertyName("close")] public string Close { get; set; } = "18:00";

    /// <summary>True when the kiosk should serve visitors at this local time.</summary>
    public bool IsOpen(DateTime local)
    {
        if (!Enabled) return true;
        if (!Days.Contains((int)local.DayOfWeek)) return false;
        var now = local.TimeOfDay;
        return TimeSpan.TryParse(Open, out var o) && TimeSpan.TryParse(Close, out var c) && now >= o && now < c;
    }
}

public sealed class TimeWindow
{
    [JsonPropertyName("start")] public string Start { get; set; } = "02:00";
    [JsonPropertyName("end")] public string End { get; set; } = "05:00";

    public bool Contains(DateTime local)
    {
        if (!TimeSpan.TryParse(Start, out var s) || !TimeSpan.TryParse(End, out var e)) return false;
        var t = local.TimeOfDay;
        return s <= e ? t >= s && t < e : t >= s || t < e;     // a window may cross midnight
    }
}

public sealed class KioskSettings
{
    [JsonPropertyName("orientation")] public string Orientation { get; set; } = "auto";
    [JsonPropertyName("volume")] public int Volume { get; set; } = 80;
    [JsonPropertyName("inactivity_seconds")] public int InactivitySeconds { get; set; } = 90;
    [JsonPropertyName("operating_hours")] public OperatingHours OperatingHours { get; set; } = new();
    [JsonPropertyName("presence_detection")] public bool PresenceDetection { get; set; }
    [JsonPropertyName("preferred_microphone")] public string PreferredMicrophone { get; set; } = "";
    [JsonPropertyName("preferred_camera")] public string PreferredCamera { get; set; } = "";
    [JsonPropertyName("preferred_speaker")] public string PreferredSpeaker { get; set; } = "";
    [JsonPropertyName("heartbeat_seconds")] public int HeartbeatSeconds { get; set; } = 30;
    [JsonPropertyName("update_window")] public TimeWindow UpdateWindow { get; set; } = new();
    /// <summary>One letter that stops the kiosk (not while typing in a field); "" = no exit key.</summary>
    [JsonPropertyName("exit_key")] public string ExitKey { get; set; } = "x";
    /// <summary>A paired Bluetooth headset's address (AA:BB:CC:DD:EE:FF; "" = none): the service keeps it connected
    /// (and pairs exactly this address when it is in pairing mode); the application sends its sound there.</summary>
    [JsonPropertyName("bluetooth_headset")] public string BluetoothHeadset { get; set; } = "";
    /// <summary>Use the headset's microphone (true), or the kiosk's own one (the headset then plays at full quality).</summary>
    [JsonPropertyName("headset_microphone")] public bool HeadsetMicrophone { get; set; } = true;
}

/// <summary>state\chat-token.json — the short-lived token the kiosk screen sends with its resident-chat requests
/// (header X-Kiosk-Chat), obtained by the service with the device credential (POST api/kiosk/chat-token). The resident
/// chat can be limited to the kiosks (server setting chat_access.kiosk_only); the device secret never reaches the
/// screen.</summary>
public sealed class ChatToken
{
    [JsonPropertyName("token")] public string Token { get; set; } = "";
    [JsonPropertyName("expires_unix")] public long ExpiresUnix { get; set; }
}

/// <summary>runtime\headset.json — the service's view of the configured Bluetooth headset, rewritten when it changes.
/// The application routes AMIGO's sound (and microphone) to the named endpoints while Connected.</summary>
public sealed class HeadsetStatus
{
    [JsonPropertyName("address")] public string Address { get; set; } = "";
    [JsonPropertyName("name")] public string Name { get; set; } = "";
    /// <summary>none | not paired | pairing | not connected | connecting | connected | error</summary>
    [JsonPropertyName("state")] public string State { get; set; } = "none";
    [JsonPropertyName("connected")] public bool Connected { get; set; }
    /// <summary>Windows endpoint names (as browsers list them) to play to and to record from; "" = Windows default.</summary>
    [JsonPropertyName("speaker")] public string Speaker { get; set; } = "";
    [JsonPropertyName("microphone")] public string Microphone { get; set; } = "";
    [JsonPropertyName("detail")] public string Detail { get; set; } = "";
    /// <summary>With no headset configured: the Bluetooth devices in pairing mode near the kiosk ("Name AA:BB:…; …").</summary>
    [JsonPropertyName("nearby")] public string Nearby { get; set; } = "";
    [JsonPropertyName("ts")] public DateTime Ts { get; set; }
}

/// <summary>Bluetooth addresses: "AA:BB:CC:DD:EE:FF" (any case, ':' '-' or none) to the 48-bit number Windows uses.</summary>
public static class BluetoothAddress
{
    public static ulong? Parse(string? text)
    {
        var hex = new string((text ?? "").Where(Uri.IsHexDigit).ToArray());
        if (hex.Length != 12 || (text ?? "").Any(c => !Uri.IsHexDigit(c) && c is not (':' or '-' or ' ' or '.'))) return null;
        var v = Convert.ToUInt64(hex, 16);
        return v is 0 or 0xFFFFFFFFFFFF ? null : v;
    }

    public static string Format(ulong v) => string.Join(":", Enumerable.Range(0, 6).Select(i => ((v >> (8 * (5 - i))) & 0xFF).ToString("X2")));

    /// <summary>The 12 hexadecimal digits without separators, as Windows writes them in device paths.</summary>
    public static string Compact(ulong v) => v.ToString("X12");
}

public sealed class SignedRelease
{
    [JsonPropertyName("manifest")] public string Manifest { get; set; } = "";
    [JsonPropertyName("signature")] public string Signature { get; set; } = "";
}

/// <summary>/api/kiosk/config — cached in state\config.json so the kiosk keeps working offline.</summary>
public sealed class KioskConfig
{
    [JsonPropertyName("kiosk_id")] public string KioskId { get; set; } = "";
    [JsonPropertyName("name")] public string Name { get; set; } = "";
    [JsonPropertyName("app_url")] public string AppUrl { get; set; } = "https://amigo.kortexd.com/";
    [JsonPropertyName("allowed_origins")] public List<string> AllowedOrigins { get; set; } = ["https://amigo.kortexd.com"];
    [JsonPropertyName("enabled")] public bool Enabled { get; set; } = true;
    [JsonPropertyName("maintenance")] public bool Maintenance { get; set; }
    [JsonPropertyName("config")] public KioskSettings Settings { get; set; } = new();
    [JsonPropertyName("config_version")] public int ConfigVersion { get; set; }
    [JsonPropertyName("admin_pin_hash")] public string? AdminPinHash { get; set; }
    [JsonPropertyName("target_version")] public string? TargetVersion { get; set; }
    [JsonPropertyName("release")] public SignedRelease? Release { get; set; }
}

/// <summary>state\active.json — which installed version runs, and the last one that passed its health check.</summary>
public sealed class ActiveVersions
{
    [JsonPropertyName("active")] public string Active { get; set; } = "";
    [JsonPropertyName("last_good")] public string LastGood { get; set; } = "";
    [JsonPropertyName("previous")] public string Previous { get; set; } = "";
    [JsonPropertyName("pending_health_check")] public bool PendingHealthCheck { get; set; }
    [JsonPropertyName("switched_at")] public DateTime? SwitchedAt { get; set; }
    [JsonPropertyName("bad_versions")] public List<string> BadVersions { get; set; } = [];
}

/// <summary>runtime\app-status.json — the application's own report, rewritten every few seconds.</summary>
public sealed class AppStatus
{
    [JsonPropertyName("pid")] public int Pid { get; set; }
    [JsonPropertyName("version")] public string Version { get; set; } = "";
    [JsonPropertyName("state")] public KioskState State { get; set; } = KioskState.STARTING;
    [JsonPropertyName("ts")] public DateTime Ts { get; set; }
    [JsonPropertyName("webview")] public string WebView { get; set; } = "starting";   // ok | starting | failed
    [JsonPropertyName("page_loaded")] public bool PageLoaded { get; set; }
    [JsonPropertyName("session_active")] public bool SessionActive { get; set; }
    [JsonPropertyName("screen")] public Dictionary<string, object> Screen { get; set; } = [];
    [JsonPropertyName("devices")] public Dictionary<string, object> Devices { get; set; } = [];
    [JsonPropertyName("last_error")] public string LastError { get; set; } = "";
    [JsonPropertyName("memory_mb")] public long MemoryMb { get; set; }
}

/// <summary>runtime\control.json — the service's instructions to the application (seq increases).</summary>
public sealed class ControlMessage
{
    [JsonPropertyName("seq")] public long Seq { get; set; }
    [JsonPropertyName("command")] public string Command { get; set; } = "";
    [JsonPropertyName("ts")] public DateTime Ts { get; set; }
}

/// <summary>runtime\request.json — the local administrator asks the service for something (only these).</summary>
public sealed class LocalRequest
{
    public static readonly string[] Allowed = ["update_now", "rollback", "reload_config"];
    [JsonPropertyName("seq")] public long Seq { get; set; }
    [JsonPropertyName("request")] public string Request { get; set; } = "";
    [JsonPropertyName("ts")] public DateTime Ts { get; set; }
}

public sealed class ManifestFile
{
    [JsonPropertyName("name")] public string Name { get; set; } = "";
    [JsonPropertyName("url")] public string Url { get; set; } = "";
    [JsonPropertyName("sha256")] public string Sha256 { get; set; } = "";
    [JsonPropertyName("size")] public long Size { get; set; }
}

public sealed class ReleaseManifest
{
    [JsonPropertyName("product")] public string Product { get; set; } = "";
    [JsonPropertyName("version")] public string Version { get; set; } = "";
    [JsonPropertyName("channel")] public string Channel { get; set; } = "";
    [JsonPropertyName("released_at")] public string ReleasedAt { get; set; } = "";
    [JsonPropertyName("files")] public Dictionary<string, ManifestFile> Files { get; set; } = [];
    [JsonPropertyName("notes")] public string Notes { get; set; } = "";
}

public static class Commands
{
    /// <summary>The only remote commands a kiosk executes (the server allowlists the same set). No shell, no scripts.</summary>
    public static readonly HashSet<string> Allowed =
        ["restart_app", "reboot", "update_now", "rollback", "maintenance_on", "maintenance_off", "reload_config", "reset_session"];

    /// <summary>Commands the application itself carries out (forwarded through the control file).</summary>
    public static readonly HashSet<string> ForApp = ["maintenance_on", "maintenance_off", "reload_config", "reset_session"];
}

public static class Json
{
    public static readonly JsonSerializerOptions Options = new()
    {
        PropertyNameCaseInsensitive = true,
        WriteIndented = true,
        Converters = { new JsonStringEnumConverter() },
        DefaultIgnoreCondition = JsonIgnoreCondition.Never,
    };

    public static T? Read<T>(string path) where T : class
    {
        try { return File.Exists(path) ? JsonSerializer.Deserialize<T>(File.ReadAllText(path), Options) : null; }
        catch (Exception) { return null; }       // a half-written or corrupt file is treated as missing
    }

    /// <summary>Write via a temporary file and an atomic replace: readers never see half a file.</summary>
    public static void WriteAtomic<T>(string path, T value)
    {
        Directory.CreateDirectory(Path.GetDirectoryName(path)!);
        var tmp = path + ".tmp-" + Environment.ProcessId;
        File.WriteAllText(tmp, JsonSerializer.Serialize(value, Options));
        File.Move(tmp, path, overwrite: true);
    }

    public static JsonNode? Parse(string s) { try { return JsonNode.Parse(s); } catch { return null; } }
}

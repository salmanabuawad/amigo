using System.Net.Http.Headers;
using System.Net.Http.Json;
using System.Text.Json;
using System.Text.Json.Nodes;

namespace KortexD.Kiosk.Core;

/// <summary>The kiosk side of /api/kiosk/*. HTTPS only; every call (except enrollment and the public version) carries
/// the device credential. Errors surface as exceptions; callers keep running on cached configuration.</summary>
public sealed class ServerClient : IDisposable
{
    readonly HttpClient _http;
    readonly string? _kioskId;
    readonly string? _secret;

    public ServerClient(string server, string? kioskId = null, string? secret = null, HttpMessageHandler? handler = null)
    {
        var baseUri = new Uri(server.TrimEnd('/') + "/");
        if (baseUri.Scheme != Uri.UriSchemeHttps && baseUri.Host != "127.0.0.1" && baseUri.Host != "localhost")
            throw new ArgumentException("the kiosk server must use HTTPS");
        _http = handler is null ? new HttpClient() : new HttpClient(handler);
        _http.BaseAddress = baseUri;
        _http.Timeout = TimeSpan.FromSeconds(30);
        _http.DefaultRequestHeaders.UserAgent.Add(new ProductInfoHeaderValue("KortexD-Kiosk", AppInfo.Version));
        (_kioskId, _secret) = (kioskId, secret);
    }

    HttpRequestMessage Req(HttpMethod m, string path, object? body = null)
    {
        var r = new HttpRequestMessage(m, path.TrimStart('/'));
        if (_kioskId is not null && _secret is not null)
            r.Headers.Authorization = new AuthenticationHeaderValue("Kiosk", $"{_kioskId}.{_secret}");
        if (body is not null) r.Content = JsonContent.Create(body, options: Json.Options);
        return r;
    }

    async Task<JsonNode> Send(HttpMethod m, string path, object? body = null, CancellationToken ct = default)
    {
        using var resp = await _http.SendAsync(Req(m, path, body), ct).ConfigureAwait(false);
        var text = await resp.Content.ReadAsStringAsync(ct).ConfigureAwait(false);
        if (!resp.IsSuccessStatusCode)
            throw new ServerException((int)resp.StatusCode, Json.Parse(text)?["detail"]?.ToString() ?? resp.ReasonPhrase ?? "");
        return Json.Parse(text) ?? new JsonObject();
    }

    public async Task<(string KioskId, string Secret, KioskConfig Config)> Register(string code, object deviceInfo, CancellationToken ct = default)
    {
        var body = new Dictionary<string, object?> { ["enrollment_code"] = code };
        foreach (var p in JsonSerializer.SerializeToElement(deviceInfo, Json.Options).EnumerateObject())
            body[p.Name] = p.Value;
        var j = await Send(HttpMethod.Post, "api/kiosk/register", body, ct);
        return (j["kiosk_id"]!.ToString(), j["secret"]!.ToString(), j["config"].Deserialize<KioskConfig>(Json.Options)!);
    }

    public async Task<KioskConfig> Config(CancellationToken ct = default) =>
        (await Send(HttpMethod.Get, "api/kiosk/config", null, ct)).Deserialize<KioskConfig>(Json.Options)!;

    public Task<JsonNode> Heartbeat(object report, CancellationToken ct = default) =>
        Send(HttpMethod.Post, "api/kiosk/heartbeat", report, ct);

    public async Task<List<(long Id, string Command)>> Commands(CancellationToken ct = default)
    {
        var j = await Send(HttpMethod.Get, "api/kiosk/commands", null, ct);
        return j["commands"]!.AsArray().Select(c => ((long)c!["id"]!, c["command"]!.ToString())).ToList();
    }

    public Task CommandResult(long id, bool ok, string message, CancellationToken ct = default) =>
        Send(HttpMethod.Post, $"api/kiosk/commands/{id}/result", new { status = ok ? "done" : "failed", message }, ct);

    public Task Logs(IEnumerable<JsonNode> entries, CancellationToken ct = default) =>
        Send(HttpMethod.Post, "api/kiosk/logs", new { entries }, ct);

    public Task<JsonNode> Version(CancellationToken ct = default) => Send(HttpMethod.Get, "api/kiosk/version", null, ct);

    /// <summary>A short-lived resident-chat token for the kiosk screen (24 hours).</summary>
    public async Task<ChatToken> ChatToken(CancellationToken ct = default)
    {
        var j = await Send(HttpMethod.Post, "api/kiosk/chat-token", new { }, ct);
        return new ChatToken { Token = (string?)j["token"] ?? "", ExpiresUnix = (long?)j["expires_unix"] ?? 0 };
    }

    /// <summary>Download to a file (the caller verifies the SHA-256 before using it).</summary>
    public async Task Download(string url, string dest, long maxBytes, CancellationToken ct = default)
    {
        var u = new Uri(url);
        if (u.Scheme != Uri.UriSchemeHttps) throw new ArgumentException("downloads must use HTTPS");
        using var resp = await _http.GetAsync(u, HttpCompletionOption.ResponseHeadersRead, ct);
        resp.EnsureSuccessStatusCode();
        await using var src = await resp.Content.ReadAsStreamAsync(ct);
        await using var dst = File.Create(dest);
        var buf = new byte[1 << 16];
        long total = 0;
        int n;
        while ((n = await src.ReadAsync(buf, ct)) > 0)
        {
            total += n;
            if (total > maxBytes) throw new InvalidOperationException("download larger than the manifest says");
            await dst.WriteAsync(buf.AsMemory(0, n), ct);
        }
    }

    public void Dispose() => _http.Dispose();
}

public sealed class ServerException(int status, string detail) : Exception($"server {status}: {detail}")
{
    public int Status { get; } = status;
}

public static class AppInfo
{
    public static string Version =>
        typeof(AppInfo).Assembly.GetName().Version is { } v ? $"{v.Major}.{v.Minor}.{v.Build}" : "0.0.0";
}

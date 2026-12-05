using System.Reflection;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;

namespace KortexD.Kiosk.Core;

/// <summary>Verifies signed release manifests (ECDSA P-256 / SHA-256, DER signature) with the public key built into
/// every kiosk binary. The private key never leaves the release machine.</summary>
public static class ManifestVerifier
{
    static string EmbeddedPublicKey()
    {
        using var s = typeof(ManifestVerifier).Assembly.GetManifestResourceStream("release-signing-public.pem")
                      ?? throw new InvalidOperationException("release public key missing from the build");
        using var r = new StreamReader(s);
        return r.ReadToEnd();
    }

    public static bool Verify(string manifest, string signatureB64, string? publicKeyPem = null)
    {
        try
        {
            using var ec = ECDsa.Create();
            ec.ImportFromPem(publicKeyPem ?? EmbeddedPublicKey());
            return ec.VerifyData(Encoding.UTF8.GetBytes(manifest), Convert.FromBase64String(signatureB64),
                                 HashAlgorithmName.SHA256, DSASignatureFormat.Rfc3279DerSequence);
        }
        catch (Exception) { return false; }      // malformed key or signature: not verified
    }

    /// <summary>The manifest, only if its signature verifies; otherwise null (never trust an unsigned manifest).</summary>
    public static ReleaseManifest? Open(SignedRelease? release, string? publicKeyPem = null)
    {
        if (release is null || string.IsNullOrEmpty(release.Manifest) || !Verify(release.Manifest, release.Signature, publicKeyPem))
            return null;
        try { return JsonSerializer.Deserialize<ReleaseManifest>(release.Manifest, Json.Options); }
        catch (JsonException) { return null; }
    }

    public static string Sha256File(string path)
    {
        using var f = File.OpenRead(path);
        return Convert.ToHexString(SHA256.HashData(f)).ToLowerInvariant();
    }

    /// <summary>The file matches the signed manifest entry (size and SHA-256).</summary>
    public static bool FileMatches(string path, ManifestFile entry) =>
        File.Exists(path) && new FileInfo(path).Length == entry.Size
        && string.Equals(Sha256File(path), entry.Sha256, StringComparison.OrdinalIgnoreCase);
}

/// <summary>The device credential, encrypted with DPAPI for the machine (only processes on this computer can decrypt
/// it) and placed in a folder only SYSTEM and Administrators can read (the installer sets that ACL).</summary>
public static class SecretStore
{
    static readonly byte[] Entropy = Encoding.UTF8.GetBytes("KortexD.Kiosk.device-credential.v1");

    public static void Save(string secret, string? path = null)
    {
        path ??= Paths.SecretFile;
        Directory.CreateDirectory(Path.GetDirectoryName(path)!);
        var data = Encoding.UTF8.GetBytes(secret);
        var blob = OperatingSystem.IsWindows()
            ? ProtectedData.Protect(data, Entropy, DataProtectionScope.LocalMachine)
            : data;   // tests on Linux only
        File.WriteAllBytes(path, blob);
    }

    public static string? Load(string? path = null)
    {
        path ??= Paths.SecretFile;
        try
        {
            if (!File.Exists(path)) return null;
            var blob = File.ReadAllBytes(path);
            var data = OperatingSystem.IsWindows()
                ? ProtectedData.Unprotect(blob, Entropy, DataProtectionScope.LocalMachine)
                : blob;
            return Encoding.UTF8.GetString(data);
        }
        catch (Exception) { return null; }
    }
}

/// <summary>Which web addresses the kiosk may show: HTTPS on an approved origin only.</summary>
public static class UrlPolicy
{
    public static string Origin(Uri u) => $"{u.Scheme}://{u.Authority}".ToLowerInvariant();

    public static bool Allowed(string? url, IEnumerable<string> allowedOrigins)
    {
        if (!Uri.TryCreate(url, UriKind.Absolute, out var u)) return false;
        if (u.Scheme == "about" && url == "about:blank") return true;
        if (u.Scheme != Uri.UriSchemeHttps) return false;
        var o = Origin(u);
        return allowedOrigins.Any(a => string.Equals(a.TrimEnd('/'), o, StringComparison.OrdinalIgnoreCase));
    }
}

/// <summary>The local administrator PIN: PBKDF2-SHA256 hash from the server ("pbkdf2-sha256$iter$salt$hash"),
/// verified offline. Five failures lock the admin entry for five minutes.</summary>
public sealed class PinVerifier
{
    int _failures;
    DateTime _lockedUntil = DateTime.MinValue;
    public const int MaxFailures = 5;
    public static readonly TimeSpan Lockout = TimeSpan.FromMinutes(5);

    public bool LockedOut(DateTime now) => now < _lockedUntil;

    public bool Check(string pin, string? stored, DateTime now)
    {
        if (LockedOut(now) || string.IsNullOrEmpty(stored)) return false;
        var ok = Matches(pin, stored);
        if (ok) { _failures = 0; return true; }
        if (++_failures >= MaxFailures) { _lockedUntil = now + Lockout; _failures = 0; }
        return false;
    }

    public static bool Matches(string pin, string stored)
    {
        try
        {
            var p = stored.Split('$');
            if (p.Length != 4 || p[0] != "pbkdf2-sha256") return false;
            var expected = Convert.FromBase64String(p[3]);
            var got = Rfc2898DeriveBytes.Pbkdf2(Encoding.UTF8.GetBytes(pin), Convert.FromBase64String(p[2]),
                                                int.Parse(p[1]), HashAlgorithmName.SHA256, expected.Length);
            return CryptographicOperations.FixedTimeEquals(got, expected);
        }
        catch (Exception) { return false; }
    }
}

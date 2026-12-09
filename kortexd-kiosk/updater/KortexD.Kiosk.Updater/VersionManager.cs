using System.IO.Compression;
using KortexD.Kiosk.Core;

namespace KortexD.Kiosk.Updater;

public enum HealthResult { NotPending, Waiting, Healthy, RolledBack }

/// <summary>Installed application versions and the switch between them.
///   1. the signed manifest is verified (ManifestVerifier.Open) — an unsigned or altered manifest is refused;
///   2. the package is downloaded to staging and its size and SHA-256 checked against the signed manifest;
///   3. it is extracted (no path may leave the target folder) to versions\&lt;v&gt;.staging, then renamed into place;
///   4. it is activated only when no visitor session is active (the caller decides when);
///   5. the application must report a healthy start within the health window, else the last good version returns
///      and the failed version is never retried automatically.
/// The last known good version is always kept on disk.</summary>
public sealed class VersionManager(Func<DateTime>? clock = null)
{
    public static readonly TimeSpan HealthWindow = TimeSpan.FromMinutes(3);
    public const long MaxPackageBytes = 600L * 1024 * 1024;
    readonly Func<DateTime> _now = clock ?? (() => DateTime.UtcNow);

    public ActiveVersions State => Json.Read<ActiveVersions>(Paths.ActiveFile) ?? new ActiveVersions();
    void Save(ActiveVersions s) => Json.WriteAtomic(Paths.ActiveFile, s);

    public static int Compare(string a, string b)
    {
        static int[] Parts(string v) => v.Split('.', '-', '+').Select(x => int.TryParse(x, out var n) ? n : 0).Concat([0, 0, 0]).Take(4).ToArray();
        var (x, y) = (Parts(a), Parts(b));
        for (var i = 0; i < 4; i++) if (x[i] != y[i]) return x[i].CompareTo(y[i]);
        return 0;
    }

    public bool Installed(string version) => File.Exists(Paths.AppExe(version));

    public IEnumerable<string> InstalledVersions() =>
        Directory.Exists(Paths.Versions)
            ? Directory.EnumerateDirectories(Paths.Versions).Select(Path.GetFileName).Where(v => v is not null && !v.EndsWith(".staging") && Installed(v!))!
            : [];

    /// <summary>Should this kiosk move to <paramref name="target"/>? (not if it runs it, or it failed here before)</summary>
    public bool Wants(string? target) =>
        !string.IsNullOrEmpty(target) && target != State.Active && !State.BadVersions.Contains(target);

    /// <summary>Download and verify the release's package and stage it. Returns the staged version, or throws.</summary>
    public async Task<string> Stage(SignedRelease release, ServerClient server, CancellationToken ct, string? publicKeyPem = null)
    {
        var m = ManifestVerifier.Open(release, publicKeyPem)
                ?? throw new UpdateRefused("the release manifest is not signed by the KortexD release key");
        if (!m.Files.TryGetValue("package", out var pkg)) throw new UpdateRefused("the manifest has no application package");
        if (pkg.Size <= 0 || pkg.Size > MaxPackageBytes) throw new UpdateRefused("package size out of range");
        if (!System.Text.RegularExpressions.Regex.IsMatch(m.Version, @"^\d+\.\d+\.\d+([.\-][0-9A-Za-z]+)?$"))
            throw new UpdateRefused("invalid version");
        if (Installed(m.Version)) return m.Version;
        Directory.CreateDirectory(Paths.Staging);
        var zip = Path.Combine(Paths.Staging, $"{m.Version}.zip");
        if (!ManifestVerifier.FileMatches(zip, pkg))
        {
            File.Delete(zip);
            await server.Download(pkg.Url, zip, pkg.Size, ct);
        }
        if (!ManifestVerifier.FileMatches(zip, pkg))
        {
            File.Delete(zip);
            throw new UpdateRefused("the downloaded package does not match the signed SHA-256");
        }
        Extract(zip, m.Version);
        File.Delete(zip);
        return m.Version;
    }

    /// <summary>Extract a verified package into versions\&lt;version&gt; (atomic rename at the end).</summary>
    public void Extract(string zipPath, string version)
    {
        var target = Path.Combine(Paths.Versions, version);
        var tmp = target + ".staging";
        if (Directory.Exists(tmp)) Directory.Delete(tmp, true);
        Directory.CreateDirectory(tmp);
        var root = Path.GetFullPath(tmp) + Path.DirectorySeparatorChar;
        using (var z = ZipFile.OpenRead(zipPath))
            foreach (var e in z.Entries)
            {
                var dest = Path.GetFullPath(Path.Combine(tmp, e.FullName));
                if (!dest.StartsWith(root, StringComparison.OrdinalIgnoreCase))
                    throw new UpdateRefused($"unsafe path in package: {e.FullName}");      // zip-slip
                if (e.FullName.EndsWith('/')) { Directory.CreateDirectory(dest); continue; }
                Directory.CreateDirectory(Path.GetDirectoryName(dest)!);
                e.ExtractToFile(dest, overwrite: true);
            }
        if (!File.Exists(Path.Combine(tmp, "KortexD.Kiosk.exe")))
            throw new UpdateRefused("the package has no KortexD.Kiosk.exe");
        if (Directory.Exists(target)) Directory.Delete(target, true);
        Directory.Move(tmp, target);
    }

    /// <summary>Make <paramref name="version"/> the active one, pending its health check.</summary>
    public void Activate(string version)
    {
        if (!Installed(version)) throw new UpdateRefused($"version {version} is not installed");
        var s = State;
        if (s.Active == version) return;
        s.Previous = s.Active;
        if (string.IsNullOrEmpty(s.LastGood)) s.LastGood = s.Active;
        s.Active = version;
        s.PendingHealthCheck = true;
        s.SwitchedAt = _now();
        Save(s);
        OpLog.Info("update.activated", $"{s.Previous} → {version}", new { from = s.Previous, to = version });
    }

    /// <summary>First installation: the version is good by definition (the installer checked it starts).</summary>
    public void InitialInstall(string version)
    {
        Save(new ActiveVersions { Active = version, LastGood = version, Previous = "", SwitchedAt = _now() });
    }

    /// <summary>Check the application's report after a switch; roll back when it did not start healthy in time.
    /// <paramref name="appCannotRun"/>: the application is not supposed to be running now (closed by a person, or no
    /// one signed in to Windows). Then the new version has had no chance to start, so the health window does not run:
    /// it starts again when the application can run, and the version is never marked bad for it.</summary>
    public HealthResult CheckHealth(AppStatus? app, bool appCannotRun = false)
    {
        var s = State;
        if (!s.PendingHealthCheck) return HealthResult.NotPending;
        var since = s.SwitchedAt ?? _now();
        var started = app is not null && app.Version == s.Active && app.Ts > since;
        if (appCannotRun && !started)
        {
            s.SwitchedAt = _now();                    // the window counts from when the application can start
            Save(s);
            return HealthResult.Waiting;
        }
        if (started && app!.WebView == "ok" && app.PageLoaded)
        {
            s.PendingHealthCheck = false;
            s.LastGood = s.Active;
            Save(s);
            OpLog.Info("update.healthy", s.Active, new { version = s.Active });
            Cleanup();
            return HealthResult.Healthy;
        }
        if (_now() - since < HealthWindow) return HealthResult.Waiting;
        RollBack($"version {s.Active} did not start healthy within {HealthWindow.TotalMinutes} minutes", markBad: true);
        return HealthResult.RolledBack;
    }

    /// <summary>Return to the last good (or previous) version.</summary>
    public bool RollBack(string reason, bool markBad = false)
    {
        var s = State;
        var to = !string.IsNullOrEmpty(s.LastGood) && s.LastGood != s.Active ? s.LastGood
               : !string.IsNullOrEmpty(s.Previous) && s.Previous != s.Active ? s.Previous : "";
        if (string.IsNullOrEmpty(to) || !Installed(to))
        {
            OpLog.Error("update.rollback_impossible", reason);
            return false;
        }
        if (markBad && !s.BadVersions.Contains(s.Active)) s.BadVersions.Add(s.Active);
        var from = s.Active;
        s.Previous = from;
        s.Active = to;
        s.LastGood = to;
        s.PendingHealthCheck = false;
        s.SwitchedAt = _now();
        Save(s);
        OpLog.Warn("update.rolled_back", reason, new { from, to });
        return true;
    }

    /// <summary>Keep the active, last good and previous versions and any newer (staged) one; remove older ones.</summary>
    public void Cleanup()
    {
        var s = State;
        var keep = new HashSet<string> { s.Active, s.LastGood, s.Previous };
        foreach (var v in InstalledVersions().ToList())
            if (!keep.Contains(v) && Compare(v, s.Active) < 0)
                try { Directory.Delete(Path.Combine(Paths.Versions, v), true); } catch (IOException) { }
    }
}

public sealed class UpdateRefused(string message) : Exception(message);

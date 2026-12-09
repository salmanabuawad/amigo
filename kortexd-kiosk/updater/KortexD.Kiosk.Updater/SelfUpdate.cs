using System.Diagnostics;
using KortexD.Kiosk.Core;

namespace KortexD.Kiosk.Updater;

/// <summary>The service updating itself (from KortexD Kiosk 1.2.4): every update package carries the service as
/// agent\KortexD.Kiosk.Agent.exe. Once the package's application has started healthy (VersionManager's health check),
/// a newer service in it replaces bin\KortexD.Kiosk.Agent.exe — a running program can be renamed on Windows, not
/// overwritten — and the service exits; Windows restarts it within 5 seconds (the failure actions setup.exe sets) on
/// the new program. The package was verified against the signed manifest before it was extracted, so only a
/// KortexD-signed service is ever installed. Never downgrades: a rollback to an older package keeps the newer service.
/// Before 1.2.4 the service could only be replaced by setup.exe.</summary>
public static class SelfUpdate
{
    const string Exe = "KortexD.Kiosk.Agent.exe";

    /// <summary>The service in the active, healthy package when it is newer than the running one; else null.</summary>
    public static string? Candidate(ActiveVersions state, string running)
    {
        if (state.PendingHealthCheck || string.IsNullOrEmpty(state.Active)) return null;
        var src = Path.Combine(Paths.Versions, state.Active, "agent", Exe);
        if (!File.Exists(src) || new FileInfo(src).Length < 1_000_000) return null;
        var v = FileVersionInfo.GetVersionInfo(src).FileVersion ?? "";
        return v.Length > 0 && VersionManager.Compare(v, running) > 0 ? src : null;
    }

    /// <summary>Put the newer service in place of the running one. Returns its version, or null when nothing changed.</summary>
    public static string? Apply(string src)
    {
        var bin = Path.Combine(Paths.Bin, Exe);
        var version = FileVersionInfo.GetVersionInfo(src).FileVersion ?? "?";
        File.Copy(src, bin + ".new", overwrite: true);
        var old = bin + ".old";
        if (File.Exists(old)) try { File.Delete(old); } catch (Exception) { old = $"{bin}.old-{DateTime.UtcNow.Ticks}"; }
        File.Move(bin, old);
        try { File.Move(bin + ".new", bin); }
        catch (Exception) { File.Move(old, bin); throw; }      // never leave the service without its program
        return version;
    }

    /// <summary>At start: remove the programs that earlier self-updates replaced (free once they no longer run).</summary>
    public static void Cleanup()
    {
        if (!Directory.Exists(Paths.Bin)) return;
        foreach (var f in Directory.EnumerateFiles(Paths.Bin, Exe + ".old*").Concat(Directory.EnumerateFiles(Paths.Bin, Exe + ".new")))
            try { File.Delete(f); } catch (Exception) { }
    }
}

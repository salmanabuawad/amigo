using System.IO.Compression;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using KortexD.Kiosk.Core;
using KortexD.Kiosk.Updater;
using Xunit;

namespace KortexD.Kiosk.Tests;

/// <summary>Every test gets its own kiosk folder tree (KORTEXD_KIOSK_ROOT).</summary>
public abstract class KioskFolderTest : IDisposable
{
    protected readonly string Root = Path.Combine(Path.GetTempPath(), "kortexd-test-" + Guid.NewGuid().ToString("N"));
    protected KioskFolderTest()
    {
        Environment.SetEnvironmentVariable("KORTEXD_KIOSK_ROOT", Root);
        Paths.EnsureDataFolders();
    }
    public void Dispose()
    {
        Environment.SetEnvironmentVariable("KORTEXD_KIOSK_ROOT", null);
        try { Directory.Delete(Root, true); } catch (IOException) { }
    }
}

[Collection("kiosk-folders")]
public class ManifestTests
{
    static (string Manifest, string Sig, string Pub) Sign(string manifest)
    {
        using var k = ECDsa.Create(ECCurve.NamedCurves.nistP256);
        var sig = Convert.ToBase64String(k.SignData(Encoding.UTF8.GetBytes(manifest), HashAlgorithmName.SHA256,
                                                     DSASignatureFormat.Rfc3279DerSequence));
        return (manifest, sig, k.ExportSubjectPublicKeyInfoPem());
    }

    [Fact]
    public void Accepts_a_manifest_signed_by_the_python_release_signer()
    {
        var f = JsonDocument.Parse(File.ReadAllText(Path.Combine(AppContext.BaseDirectory, "fixtures", "python-signed.json"))).RootElement;
        var m = ManifestVerifier.Open(new SignedRelease { Manifest = f.GetProperty("manifest").GetString()!,
            Signature = f.GetProperty("signature").GetString()! }, f.GetProperty("public_key").GetString());
        Assert.NotNull(m);
        Assert.Equal("9.9.9", m!.Version);
        Assert.Equal("שלום", m.Notes);
    }

    [Fact]
    public void Rejects_tampered_or_unsigned_or_foreign_key_manifests()
    {
        var (man, sig, pub) = Sign("""{"version":"1.0.1","files":{}}""");
        Assert.True(ManifestVerifier.Verify(man, sig, pub));
        Assert.False(ManifestVerifier.Verify(man.Replace("1.0.1", "1.0.2"), sig, pub));
        Assert.Null(ManifestVerifier.Open(new SignedRelease { Manifest = man, Signature = "" }, pub));
        var (_, _, otherPub) = Sign("x");
        Assert.False(ManifestVerifier.Verify(man, sig, otherPub));
        // the key built into the kiosk did not sign this test manifest
        Assert.False(ManifestVerifier.Verify(man, sig));
    }

    [Fact]
    public void The_published_release_verifies_with_the_key_built_into_the_kiosk()
    {
        // fixtures/release-1.0.0.json: the signed manifest as https://amigo.kortexd.com/api/kiosk/config returned it
        var f = JsonDocument.Parse(File.ReadAllText(Path.Combine(AppContext.BaseDirectory, "fixtures", "release-1.0.0.json"))).RootElement;
        var rel = new SignedRelease { Manifest = f.GetProperty("manifest").GetString()!, Signature = f.GetProperty("signature").GetString()! };
        var m = ManifestVerifier.Open(rel);                 // no key given: the embedded production key
        Assert.NotNull(m);
        Assert.Equal("1.0.0", m!.Version);
        Assert.StartsWith("https://amigo.kortexd.com/kiosk/releases/1.0.0/", m.Files["package"].Url);
        Assert.Null(ManifestVerifier.Open(new SignedRelease { Manifest = rel.Manifest.Replace("1.0.0", "1.0.9"), Signature = rel.Signature }));
    }

    [Fact]
    public void The_embedded_release_key_is_present() =>
        Assert.False(ManifestVerifier.Verify("{}", Convert.ToBase64String(new byte[70])));   // loads without throwing
}

[Collection("kiosk-folders")]
public class UpdaterTests : KioskFolderTest
{
    DateTime _now = new(2026, 12, 5, 3, 0, 0, DateTimeKind.Utc);
    VersionManager Vm() => new(() => _now);

    string MakePackage(string version, bool withExe = true, string? evilEntry = null)
    {
        var zip = Path.Combine(Root, $"pkg-{version}-{Guid.NewGuid():N}.zip");
        using (var z = ZipFile.Open(zip, ZipArchiveMode.Create))
        {
            if (withExe) using (var w = new StreamWriter(z.CreateEntry("KortexD.Kiosk.exe").Open())) w.Write("MZ" + version);
            using (var w = new StreamWriter(z.CreateEntry("runtimes/x.dll").Open())) w.Write("dll");
            if (evilEntry is not null) using (var w = new StreamWriter(z.CreateEntry(evilEntry).Open())) w.Write("evil");
        }
        return zip;
    }

    void Install(string v) { Vm().Extract(MakePackage(v), v); }

    [Fact]
    public void Extract_refuses_zip_slip_and_packages_without_the_app()
    {
        Assert.Throws<UpdateRefused>(() => Vm().Extract(MakePackage("1.0.1", evilEntry: "../../evil.txt"), "1.0.1"));
        Assert.False(File.Exists(Path.Combine(Paths.ProgramRoot, "evil.txt")));
        Assert.Throws<UpdateRefused>(() => Vm().Extract(MakePackage("1.0.2", withExe: false), "1.0.2"));
        Assert.False(Vm().Installed("1.0.2"));
    }

    [Fact]
    public void Healthy_update_becomes_last_good_and_old_versions_are_cleaned()
    {
        foreach (var v in new[] { "1.0.0", "1.0.1", "1.0.2" }) Install(v);
        var vm = Vm();
        vm.InitialInstall("1.0.0");
        vm.Activate("1.0.1");
        _now = _now.AddSeconds(30);
        Assert.Equal(HealthResult.Healthy, Vm().CheckHealth(new AppStatus { Version = "1.0.1", Ts = _now, WebView = "ok", PageLoaded = true }));
        Vm().Activate("1.0.2");
        _now = _now.AddSeconds(30);
        Assert.Equal(HealthResult.Healthy, Vm().CheckHealth(new AppStatus { Version = "1.0.2", Ts = _now, WebView = "ok", PageLoaded = true }));
        var s = Vm().State;
        Assert.Equal(("1.0.2", "1.0.2", "1.0.1"), (s.Active, s.LastGood, s.Previous));
        Assert.False(Vm().Installed("1.0.0"));           // older than previous: removed
        Assert.True(Vm().Installed("1.0.1"));
    }

    [Fact]
    public void The_service_updates_itself_only_from_a_healthy_package_that_carries_it()
    {
        Install("1.0.0"); Install("1.0.1");
        Vm().InitialInstall("1.0.0");
        Assert.Null(SelfUpdate.Candidate(Vm().State, "1.0.0"));      // no agent\ in the package
        Vm().Activate("1.0.1");
        var agent = Path.Combine(Paths.Versions, "1.0.1", "agent");
        Directory.CreateDirectory(agent);
        File.WriteAllBytes(Path.Combine(agent, "KortexD.Kiosk.Agent.exe"), new byte[2_000_000]);
        Assert.Null(SelfUpdate.Candidate(Vm().State, "1.0.0"));      // health check pending
        Directory.CreateDirectory(Paths.Bin);
        File.WriteAllText(Path.Combine(Paths.Bin, "KortexD.Kiosk.Agent.exe"), "running");
        SelfUpdate.Apply(Path.Combine(agent, "KortexD.Kiosk.Agent.exe"));
        Assert.Equal(2_000_000, new FileInfo(Path.Combine(Paths.Bin, "KortexD.Kiosk.Agent.exe")).Length);
        Assert.Equal("running", File.ReadAllText(Path.Combine(Paths.Bin, "KortexD.Kiosk.Agent.exe.old")));
        SelfUpdate.Cleanup();
        Assert.False(File.Exists(Path.Combine(Paths.Bin, "KortexD.Kiosk.Agent.exe.old")));
    }

    [Fact]
    public void Failed_health_check_rolls_back_and_never_retries_the_bad_version()
    {
        Install("1.0.0"); Install("1.0.1");
        Vm().InitialInstall("1.0.0");
        Vm().Activate("1.0.1");
        _now = _now.AddMinutes(1);
        Assert.Equal(HealthResult.Waiting, Vm().CheckHealth(new AppStatus { Version = "1.0.1", Ts = _now, WebView = "failed" }));
        _now = _now.AddMinutes(3);
        Assert.Equal(HealthResult.RolledBack, Vm().CheckHealth(null));
        var s = Vm().State;
        Assert.Equal("1.0.0", s.Active);
        Assert.Contains("1.0.1", s.BadVersions);
        Assert.False(Vm().Wants("1.0.1"));
        Assert.True(Vm().Wants("1.0.2"));
    }

    [Fact]
    public void An_update_while_the_app_is_closed_waits_instead_of_marking_the_version_bad()
    {
        Install("1.0.0"); Install("1.0.1");
        Vm().InitialInstall("1.0.0");
        Vm().Activate("1.0.1");
        _now = _now.AddHours(10);                        // closed by a person for hours: no rollback, no bad mark
        Assert.Equal(HealthResult.Waiting, Vm().CheckHealth(null, appCannotRun: true));
        Assert.Equal("1.0.1", Vm().State.Active);
        Assert.Empty(Vm().State.BadVersions);
        _now = _now.AddMinutes(2);                       // reopened: the window counts from now
        Assert.Equal(HealthResult.Waiting, Vm().CheckHealth(null));
        _now = _now.AddSeconds(30);
        Assert.Equal(HealthResult.Healthy, Vm().CheckHealth(new AppStatus { Version = "1.0.1", Ts = _now, WebView = "ok", PageLoaded = true }));
    }

    [Fact]
    public void After_the_app_is_reopened_a_failed_start_still_rolls_back()
    {
        Install("1.0.0"); Install("1.0.1");
        Vm().InitialInstall("1.0.0");
        Vm().Activate("1.0.1");
        _now = _now.AddHours(1);
        Vm().CheckHealth(null, appCannotRun: true);
        _now = _now.AddMinutes(4);
        Assert.Equal(HealthResult.RolledBack, Vm().CheckHealth(null));
        Assert.Contains("1.0.1", Vm().State.BadVersions);
    }

    [Fact]
    public void A_status_from_before_the_switch_does_not_count_as_healthy()
    {
        Install("1.0.0"); Install("1.0.1");
        Vm().InitialInstall("1.0.0");
        var stale = new AppStatus { Version = "1.0.1", Ts = _now.AddSeconds(-5), WebView = "ok", PageLoaded = true };
        Vm().Activate("1.0.1");
        Assert.Equal(HealthResult.Waiting, Vm().CheckHealth(stale));
    }

    [Fact]
    public void Manual_rollback_returns_to_the_previous_version()
    {
        Install("1.0.0"); Install("1.0.1");
        Vm().InitialInstall("1.0.0");
        Vm().Activate("1.0.1");
        _now = _now.AddSeconds(10);
        Vm().CheckHealth(new AppStatus { Version = "1.0.1", Ts = _now, WebView = "ok", PageLoaded = true });
        Assert.True(Vm().RollBack("admin asked"));
        Assert.Equal("1.0.0", Vm().State.Active);
    }

    [Fact]
    public async Task Stage_refuses_an_unsigned_release_before_downloading()
    {
        using var server = new ServerClient("https://amigo.kortexd.com");
        await Assert.ThrowsAsync<UpdateRefused>(() => Vm().Stage(
            new SignedRelease { Manifest = """{"version":"6.6.6","files":{"package":{"url":"https://x/p.zip","sha256":"00","size":10}}}""",
                                Signature = "AAAA" }, server, CancellationToken.None));
    }

    [Fact]
    public void Version_compare()
    {
        Assert.True(VersionManager.Compare("1.0.10", "1.0.9") > 0);
        Assert.True(VersionManager.Compare("1.1.0", "1.0.99") > 0);
        Assert.Equal(0, VersionManager.Compare("1.0.0", "1.0.0"));
    }
}

[Collection("kiosk-folders")]
public class PolicyTests : KioskFolderTest
{
    static readonly string[] Origins = ["https://amigo.kortexd.com"];

    [Theory]
    [InlineData("https://amigo.kortexd.com/", true)]
    [InlineData("https://amigo.kortexd.com/test?q=1", true)]
    [InlineData("https://AMIGO.kortexd.com/x", true)]
    [InlineData("http://amigo.kortexd.com/", false)]
    [InlineData("https://amigo.kortexd.com.evil.com/", false)]
    [InlineData("https://evil.com/?u=https://amigo.kortexd.com", false)]
    [InlineData("file:///C:/Windows/System32/cmd.exe", false)]
    [InlineData("javascript:alert(1)", false)]
    [InlineData("about:blank", true)]
    public void Url_allowlist(string url, bool ok) => Assert.Equal(ok, UrlPolicy.Allowed(url, Origins));

    [Fact]
    public void Pin_from_the_server_verifies_and_locks_out_after_five_failures()
    {
        // generated by mks.kiosk.pin_hash("482913") format: pbkdf2-sha256$iter$salt$hash
        var salt = RandomNumberGenerator.GetBytes(16);
        var dk = Rfc2898DeriveBytes.Pbkdf2("482913"u8.ToArray(), salt, 1000, HashAlgorithmName.SHA256, 32);
        var stored = $"pbkdf2-sha256$1000${Convert.ToBase64String(salt)}${Convert.ToBase64String(dk)}";
        var p = new PinVerifier();
        var t = DateTime.UtcNow;
        Assert.True(p.Check("482913", stored, t));
        for (var i = 0; i < 5; i++) Assert.False(p.Check("000000", stored, t));
        Assert.True(p.LockedOut(t));
        Assert.False(p.Check("482913", stored, t));                  // locked even with the right PIN
        Assert.True(p.Check("482913", stored, t + PinVerifier.Lockout + TimeSpan.FromSeconds(1)));
        Assert.False(p.Check("482913", null, t));                    // no PIN configured: no entry
    }

    [Fact]
    public void Backoff_grows_caps_and_resets_after_stability()
    {
        var b = new Backoff(TimeSpan.FromSeconds(2), TimeSpan.FromMinutes(5), TimeSpan.FromMinutes(10));
        var t = DateTime.UtcNow;
        var delays = Enumerable.Range(0, 10).Select(_ => b.Next(t).TotalSeconds).ToList();
        Assert.Equal([2, 4, 8, 16, 32, 64, 128, 256, 300, 300], delays);
        Assert.Equal(2, b.Next(t.AddHours(1)).TotalSeconds);
    }

    [Fact]
    public void State_rules()
    {
        Assert.True(StateRules.Allowed(KioskState.IDLE, KioskState.ACTIVE_SESSION));
        Assert.True(StateRules.Allowed(KioskState.ACTIVE_SESSION, KioskState.SESSION_RESET));
        Assert.False(StateRules.Allowed(KioskState.ACTIVE_SESSION, KioskState.UPDATING));   // never update during a session
        Assert.False(StateRules.Allowed(KioskState.ACTIVE_SESSION, KioskState.IDLE));       // a session always ends with a reset
    }

    [Fact]
    public void Logs_drop_private_fields_and_reach_the_outbox()
    {
        OpLog.Component = "test";
        OpLog.Info("session.reset", "inactivity", new { seconds = 90, question = "מה ההנחה?", transcript = "x" });
        var (entries, files) = OpLog.Drain();
        var e = Assert.Single(entries);
        Assert.Equal("session.reset", e["event"]!.ToString());
        Assert.Equal(90, (int)e["data"]!["seconds"]!);
        Assert.Null(e["data"]!["question"]);
        Assert.Null(e["data"]!["transcript"]);
        Assert.Single(files);
    }

    [Fact]
    public void Operating_hours_and_update_window()
    {
        var oh = new OperatingHours { Enabled = true, Days = [0, 1, 2, 3, 4], Open = "08:00", Close = "16:00" };
        Assert.True(oh.IsOpen(new DateTime(2026, 12, 6, 9, 0, 0)));     // Sunday 09:00
        Assert.False(oh.IsOpen(new DateTime(2026, 12, 5, 9, 0, 0)));    // Saturday
        Assert.False(oh.IsOpen(new DateTime(2026, 12, 6, 17, 0, 0)));
        var w = new TimeWindow { Start = "23:00", End = "02:00" };
        Assert.True(w.Contains(new DateTime(2026, 12, 6, 1, 0, 0)));
        Assert.False(w.Contains(new DateTime(2026, 12, 6, 12, 0, 0)));
    }

    [Fact]
    public void Commands_are_an_allowlist() =>
        Assert.False(Commands.Allowed.Contains("powershell") || Commands.Allowed.Contains("exec"));

    [Fact]
    public void Server_client_refuses_plain_http() =>
        Assert.Throws<ArgumentException>(() => new ServerClient("http://amigo.kortexd.com"));
}

[CollectionDefinition("kiosk-folders", DisableParallelization = true)]
public class KioskFoldersCollection;

public class BluetoothHeadsetTests
{
    [Theory]
    [InlineData("A4:C1:38:5F:22:9E")]
    [InlineData("a4-c1-38-5f-22-9e")]
    [InlineData("a4c1385f229e")]
    public void Addresses_in_every_common_form(string text)
    {
        var v = BluetoothAddress.Parse(text);
        Assert.Equal(0xA4C1385F229EUL, v);
        Assert.Equal("A4:C1:38:5F:22:9E", BluetoothAddress.Format(v!.Value));
        Assert.Equal("A4C1385F229E", BluetoothAddress.Compact(v.Value));
    }

    [Theory]
    [InlineData("")]
    [InlineData(null)]
    [InlineData("A4:C1:38:5F:22")]
    [InlineData("00:00:00:00:00:00")]
    [InlineData("FF:FF:FF:FF:FF:FF")]
    [InlineData("A4:C1:38:5F:22:9G")]
    public void Not_an_address(string? text) => Assert.Null(BluetoothAddress.Parse(text));

    [Fact]
    public void Settings_default_to_no_headset_and_its_microphone()
    {
        var s = JsonSerializer.Deserialize<KioskSettings>("{}")!;
        Assert.Equal("", s.BluetoothHeadset);
        Assert.True(s.HeadsetMicrophone);
        var t = JsonSerializer.Deserialize<KioskSettings>("{\"bluetooth_headset\":\"A4:C1:38:5F:22:9E\",\"headset_microphone\":false}")!;
        Assert.Equal("A4:C1:38:5F:22:9E", t.BluetoothHeadset);
        Assert.False(t.HeadsetMicrophone);
    }
}


public class BluetoothHardwareTests
{
    [Fact]
    public void Report_names_the_adapter_and_devices_without_a_driver()
    {
        var json = @"[{""Class"":""Bluetooth"",""FriendlyName"":""Intel(R) Wireless Bluetooth(R)"",""Status"":""OK"",""Problem"":0,""InstanceId"":""USB\\VID_8087&PID_0029\\5&1""},
                     {""Class"":null,""FriendlyName"":null,""Status"":""Error"",""Problem"":28,""InstanceId"":""USB\\VID_0BDA&PID_8771\\00E04C""}]";
        var s = BluetoothHardware.Summary(BluetoothHardware.Parse(json));
        Assert.Contains("Intel(R) Wireless Bluetooth(R) [OK]", s);
        Assert.Contains("Error 28 VID_0BDA&PID_8771", s);
        var none = @"{""Class"":""Net"",""FriendlyName"":""Ethernet"",""Status"":""OK"",""Problem"":0,""InstanceId"":""PCI\\VEN_10EC&DEV_8168""}";
        Assert.Equal("no Bluetooth devices | no device problems", BluetoothHardware.Summary(BluetoothHardware.Parse(none)));
    }
}

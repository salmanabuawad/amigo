using System.Diagnostics;
using System.IO.Compression;
using System.Security.AccessControl;
using System.Security.Principal;
using KortexD.Kiosk.Core;
using KortexD.Kiosk.Updater;
using Microsoft.Win32;

namespace KortexD.Kiosk.Setup;

/// <summary>KortexD Kiosk installer.
///   setup.exe                         interactive (asks for the enrollment code)
///   setup.exe /code=ABCD-EFGH-JKLM [/server=https://amigo.kortexd.com] [/remove-kiosk-user] [/quiet]
///   setup.exe /uninstall [/remove-user]
/// </summary>
public static class Program
{
    const string TaskName = "KortexD Kiosk Launcher";
    const string ServiceName = "KortexDKioskService";
    const string WebView2ClientKey = @"SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}";
    const string WebView2Bootstrapper = "https://go.microsoft.com/fwlink/p/?LinkId=2124703";
    static bool _quiet;

    public static int Main(string[] args)
    {
        var a = args.Select(x => x.TrimStart('/', '-')).ToDictionary(x => x.Split('=')[0].ToLowerInvariant(),
                                                                     x => x.Contains('=') ? x[(x.IndexOf('=') + 1)..] : "true");
        _quiet = a.ContainsKey("quiet");
        Console.Title = "KortexD Kiosk setup";
        Say($"KortexD Kiosk {AppInfo.Version} — setup");
        try
        {
            if (!new WindowsPrincipal(WindowsIdentity.GetCurrent()).IsInRole(WindowsBuiltInRole.Administrator))
                return Fail("Run setup as Administrator.");
            if (!Environment.Is64BitOperatingSystem || Environment.OSVersion.Version.Build < 17763)
                return Fail("KortexD Kiosk needs 64-bit Windows 10 (1809 or later) or Windows 11.");
            OpLog.Component = "setup";
            if (a.ContainsKey("uninstall")) return Uninstall(a.ContainsKey("remove-user") || a.ContainsKey("remove-kiosk-user"));
            return Install(a).GetAwaiter().GetResult();
        }
        catch (Exception ex)
        {
            return Fail($"{ex.GetType().Name}: {ex.Message}");
        }
        finally
        {
            if (!_quiet) { Console.WriteLine("\nPress Enter to close."); Console.ReadLine(); }
        }
    }

    static void Say(string s) => Console.WriteLine(s);
    static int Fail(string s) { Console.ForegroundColor = ConsoleColor.Red; Console.WriteLine("ERROR: " + s); Console.ResetColor(); OpLog.Error("setup.failed", s); return 1; }

    static string Ask(string question, string? fallback = null)
    {
        if (_quiet) return fallback ?? throw new InvalidOperationException($"missing /{question} in quiet mode");
        Console.Write(question + (fallback is null ? ": " : $" [{fallback}]: "));
        var s = Console.ReadLine()?.Trim();
        return string.IsNullOrEmpty(s) ? fallback ?? "" : s;
    }

    // ============================================================================================ install
    static async Task<int> Install(Dictionary<string, string> a)
    {
        var server = a.GetValueOrDefault("server", "https://amigo.kortexd.com").TrimEnd('/');
        if (!server.StartsWith("https://")) return Fail("the server must use HTTPS");
        var version = AppInfo.Version;
        using var payload = typeof(Program).Assembly.GetManifestResourceStream("payload.zip");
        if (payload is null) return Fail("this setup.exe has no application payload (build error)");

        // 1. folders and permissions
        Say("1/7 Preparing folders…");
        Paths.EnsureDataFolders();
        Directory.CreateDirectory(Paths.ProgramRoot);
        SecureFolders();

        // 2. enrollment (once): the device credential is stored with DPAPI, readable only by SYSTEM and Administrators
        var device = Json.Read<DeviceInfo>(Paths.DeviceFile);
        if (device is null || SecretStore.Load() is null || a.ContainsKey("code"))
        {
            var code = a.TryGetValue("code", out var c) ? c : Ask("Enrollment code (from the administration portal → Kiosks)");
            Say("2/7 Registering this kiosk with " + server + "…");
            var (w, h, touch) = WinApi.Screen();
            using var client = new ServerClient(server);
            var (kid, secret, cfg) = await client.Register(code, new
            {
                hostname = Environment.MachineName, os_version = $"Windows {Environment.OSVersion.Version}", installed_version = version,
                screen = new { width = w, height = h, orientation = h > w ? "portrait" : "landscape" },
                devices = new { touch },
            });
            SecretStore.Save(secret);
            device = new DeviceInfo { Server = server, KioskId = kid, EnrolledAt = DateTime.UtcNow.ToString("O") };
            Json.WriteAtomic(Paths.DeviceFile, device);
            Json.WriteAtomic(Paths.ConfigCache, cfg);
            Say($"    registered as {kid} ({cfg.Name})");
        }
        else Say($"2/7 Already registered as {device.KioskId}");

        // 3. WebView2 runtime
        Say("3/7 Checking the Microsoft WebView2 runtime…");
        if (!WebView2Installed()) await InstallWebView2();

        // 4. files
        Say("4/7 Installing files…");
        StopRunning();
        var tmp = Path.Combine(Path.GetTempPath(), "kortexd-kiosk-" + Guid.NewGuid().ToString("N"));
        using (var z = new ZipArchive(payload)) z.ExtractToDirectory(tmp, overwriteFiles: true);
        var vm = new VersionManager();
        var appDir = Path.Combine(Paths.Versions, version);
        if (Directory.Exists(appDir)) Directory.Delete(appDir, true);
        CopyDir(Path.Combine(tmp, "app"), appDir);
        CopyDir(Path.Combine(tmp, "bin"), Paths.Bin);
        CopyDir(Path.Combine(tmp, "scripts"), Path.Combine(Paths.ProgramRoot, "scripts"));
        CopyDir(Path.Combine(tmp, "docs"), Path.Combine(Paths.ProgramRoot, "docs"));
        Directory.Delete(tmp, true);
        if (!vm.Installed(version)) return Fail("the application files are incomplete");
        vm.InitialInstall(version);
        File.Copy(Environment.ProcessPath!, Path.Combine(Paths.Bin, "setup.exe"), overwrite: true);   // for uninstall
        RegisterUninstall(version);

        // 5. a computer installed earlier in locked-down kiosk mode becomes a regular computer again: no automatic
        //    sign-in into the "kiosk" account, its restrictions removed (the account itself stays unless asked)
        Say("5/7 Checking for an earlier kiosk-mode installation…");
        UndoKioskMode(a.ContainsKey("remove-kiosk-user"));

        // 6. service (SYSTEM): configuration, heartbeat, signed updates; restarts on failure
        Say("6/7 Installing the KortexD Kiosk service…");
        var agent = Path.Combine(Paths.Bin, "KortexD.Kiosk.Agent.exe");
        Run("sc.exe", $"stop {ServiceName}", ignore: true);
        Run("sc.exe", $"delete {ServiceName}", ignore: true);
        Thread.Sleep(1500);
        Run("sc.exe", $"create {ServiceName} binPath= \"\\\"{agent}\\\" -service\" start= auto DisplayName= \"KortexD Kiosk Service\"");
        Run("sc.exe", $"description {ServiceName} \"KortexD Kiosk: configuration, heartbeat, signed updates\"");
        Run("sc.exe", $"failure {ServiceName} reset= 86400 actions= restart/5000/restart/15000/restart/60000");
        Run("sc.exe", $"start {ServiceName}", ignore: true);

        // 7. a regular application: starts at sign-in for every user, AMIGO shortcuts on the desktop and Start menu
        Say("7/7 Start at sign-in and shortcuts…");
        var xml = Path.Combine(Path.GetTempPath(), "kortexd-launcher-task.xml");
        File.WriteAllText(xml, TaskXml(agent, null), System.Text.Encoding.Unicode);
        Run("schtasks.exe", $"/Create /TN \"{TaskName}\" /XML \"{xml}\" /F");
        File.Delete(xml);
        var shortcuts = CreateShortcuts(agent, Paths.AppExe(version));

        OpLog.Info("setup.installed", version, new { version });
        Console.ForegroundColor = ConsoleColor.Green;
        Say($"\nKortexD Kiosk (AMIGO) {version} is installed. It starts when anyone signs in to Windows, or from the AMIGO shortcut.");
        Console.ResetColor();
        if (!_quiet && shortcuts.Count > 0)
            try { Process.Start(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Windows), "explorer.exe"), $"\"{shortcuts[0]}\""); }
            catch (Exception) { }                     // started through Explorer: runs as the signed-in user, not elevated
        return 0;
    }

    /// <summary>AMIGO shortcuts (all users' desktop and Start menu) to the launcher.</summary>
    static List<string> CreateShortcuts(string agent, string appExe)
    {
        var made = new List<string>();
        foreach (var dir in new[] { Environment.GetFolderPath(Environment.SpecialFolder.CommonDesktopDirectory),
                                    Environment.GetFolderPath(Environment.SpecialFolder.CommonPrograms) })
        {
            try
            {
                var path = Path.Combine(dir, "AMIGO.lnk");
                dynamic shell = Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell")!)!;
                dynamic lnk = shell.CreateShortcut(path);
                lnk.TargetPath = agent;
                lnk.Arguments = "-launcher";
                lnk.WorkingDirectory = Paths.Bin;
                var ico = Path.Combine(Paths.Bin, "amigo.ico");      // survives updates (version folders change)
                lnk.IconLocation = (File.Exists(ico) ? ico : appExe) + ",0";
                lnk.Description = "AMIGO";
                lnk.Save();
                made.Add(path);
            }
            catch (Exception ex) { Say($"    shortcut in {dir} not created: {ex.Message}"); }
        }
        return made;
    }

    static void RemoveShortcuts()
    {
        foreach (var dir in new[] { Environment.GetFolderPath(Environment.SpecialFolder.CommonDesktopDirectory),
                                    Environment.GetFolderPath(Environment.SpecialFolder.CommonPrograms) })
            try { File.Delete(Path.Combine(dir, "AMIGO.lnk")); } catch (Exception) { }
    }

    /// <summary>Remove what versions before 1.1.0 set up for a locked-down kiosk: automatic sign-in into the kiosk
    /// account (and its stored secret) and that account's restrictions. Deletes the account only when asked.</summary>
    static void UndoKioskMode(bool removeUser)
    {
        string? user;
        using (var wl = Registry.LocalMachine.OpenSubKey(@"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon", writable: true))
        {
            user = wl?.GetValue("DefaultUserName") as string;
            var ours = wl?.GetValue("AutoAdminLogon") as string == "1" && string.Equals(user, "kiosk", StringComparison.OrdinalIgnoreCase);
            if (!ours) { Say("    none found"); return; }
            wl!.SetValue("AutoAdminLogon", "0");
        }
        WinApi.StoreAutoLogonSecret(null);
        Say($"    automatic sign-in into '{user}' turned off");
        var script = Path.Combine(Paths.ProgramRoot, "scripts", "Set-KioskLockdown.ps1");
        if (File.Exists(script))
        {
            Run(Path.Combine(Environment.SystemDirectory, @"WindowsPowerShell\v1.0\powershell.exe"),
                $"-NoProfile -ExecutionPolicy Bypass -File \"{script}\" -KioskUser \"{user}\" -Remove", ignore: true);
            Say($"    restrictions of '{user}' removed");
        }
        try { Directory.Delete(Path.Combine(Paths.ProgramRoot, "scripts"), true); } catch (Exception) { }
        if (removeUser && !string.IsNullOrEmpty(user))
            Say($"    Windows user '{user}' {(WinApi.DeleteUser(user) == 0 ? "removed" : "could not be removed")}");
        else
            Say($"    the Windows user '{user}' was kept (setup.exe /remove-kiosk-user deletes it)");
    }

    static bool WebView2Installed()
    {
        foreach (var root in new[] { Registry.LocalMachine, Registry.CurrentUser })
            using (var k = root.OpenSubKey(WebView2ClientKey) ?? root.OpenSubKey(WebView2ClientKey.Replace(@"WOW6432Node\", "")))
                if (k?.GetValue("pv") is string pv && pv.Length > 0 && pv != "0.0.0.0") return true;
        return false;
    }

    static async Task InstallWebView2()
    {
        Say("    downloading the WebView2 runtime from Microsoft…");
        var f = Path.Combine(Path.GetTempPath(), "MicrosoftEdgeWebview2Setup.exe");
        using (var http = new HttpClient())
        await using (var fs = File.Create(f))
            await (await http.GetStreamAsync(WebView2Bootstrapper)).CopyToAsync(fs);
        if (!WinApi.SignedBy(f, "Microsoft Corporation"))
        {
            File.Delete(f);
            throw new InvalidOperationException("the WebView2 installer is not signed by Microsoft; not run");
        }
        Run(f, "/silent /install");
        File.Delete(f);
        if (!WebView2Installed()) throw new InvalidOperationException("the WebView2 runtime could not be installed");
    }

    /// <summary>secure: SYSTEM + Administrators only. state: + Users read. runtime and logs: + Users modify.</summary>
    static void SecureFolders()
    {
        static void Set(string dir, FileSystemRights? users)
        {
            var sec = new DirectorySecurity();
            sec.SetAccessRuleProtection(true, false);
            var inherit = InheritanceFlags.ContainerInherit | InheritanceFlags.ObjectInherit;
            sec.AddAccessRule(new FileSystemAccessRule(new SecurityIdentifier(WellKnownSidType.LocalSystemSid, null), FileSystemRights.FullControl, inherit, PropagationFlags.None, AccessControlType.Allow));
            sec.AddAccessRule(new FileSystemAccessRule(new SecurityIdentifier(WellKnownSidType.BuiltinAdministratorsSid, null), FileSystemRights.FullControl, inherit, PropagationFlags.None, AccessControlType.Allow));
            if (users is { } r)
                sec.AddAccessRule(new FileSystemAccessRule(new SecurityIdentifier(WellKnownSidType.BuiltinUsersSid, null), r, inherit, PropagationFlags.None, AccessControlType.Allow));
            new DirectoryInfo(dir).SetAccessControl(sec);
        }
        Set(Paths.DataRoot, FileSystemRights.ReadAndExecute);
        Set(Paths.Secure, null);
        Set(Paths.Staging, null);
        Set(Paths.State, FileSystemRights.ReadAndExecute);
        Set(Paths.Runtime, FileSystemRights.Modify);
        Set(Paths.Logs, FileSystemRights.Modify);
        Set(Paths.LogOutbox, FileSystemRights.Modify);
        Set(Paths.ProgramRoot, FileSystemRights.ReadAndExecute);
    }

    static string TaskXml(string agent, string? user)
    {
        var who = user is null
            ? "<GroupId>S-1-5-32-545</GroupId>"
            : $"<UserId>{Environment.MachineName}\\{user}</UserId><LogonType>InteractiveToken</LogonType>";
        var trigger = user is null ? "" : $"<UserId>{Environment.MachineName}\\{user}</UserId>";
        return $"""
            <?xml version="1.0" encoding="UTF-16"?>
            <Task version="1.4" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
              <RegistrationInfo><Description>Starts and watches the KortexD Kiosk application in the kiosk user's session.</Description></RegistrationInfo>
              <Triggers><LogonTrigger><Enabled>true</Enabled>{trigger}</LogonTrigger></Triggers>
              <Principals><Principal id="Author">{who}<RunLevel>LeastPrivilege</RunLevel></Principal></Principals>
              <Settings>
                <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
                <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
                <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
                <ExecutionTimeLimit>PT0S</ExecutionTimeLimit>
                <RestartOnFailure><Interval>PT1M</Interval><Count>999</Count></RestartOnFailure>
                <AllowHardTerminate>true</AllowHardTerminate>
                <Priority>4</Priority>
              </Settings>
              <Actions Context="Author"><Exec><Command>"{agent}"</Command><Arguments>-launcher</Arguments></Exec></Actions>
            </Task>
            """;
    }

    static void RegisterUninstall(string version)
    {
        using var k = Registry.LocalMachine.CreateSubKey(@"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\KortexDKiosk");
        k.SetValue("DisplayName", "KortexD Kiosk");
        k.SetValue("DisplayVersion", version);
        k.SetValue("Publisher", "KortexD");
        k.SetValue("InstallLocation", Paths.ProgramRoot);
        k.SetValue("UninstallString", $"\"{Path.Combine(Paths.Bin, "setup.exe")}\" /uninstall");
        k.SetValue("NoModify", 1, RegistryValueKind.DWord);
        k.SetValue("NoRepair", 1, RegistryValueKind.DWord);
    }

    static void StopRunning()
    {
        Run("sc.exe", $"stop {ServiceName}", ignore: true);
        foreach (var n in new[] { "KortexD.Kiosk", "KortexD.Kiosk.Agent" })
            foreach (var p in Process.GetProcessesByName(n))
                try { p.Kill(true); p.WaitForExit(5000); } catch (Exception) { }
    }

    static void CopyDir(string src, string dst)
    {
        if (!Directory.Exists(src)) return;
        Directory.CreateDirectory(dst);
        foreach (var f in Directory.EnumerateFiles(src, "*", SearchOption.AllDirectories))
        {
            var t = Path.Combine(dst, Path.GetRelativePath(src, f));
            Directory.CreateDirectory(Path.GetDirectoryName(t)!);
            File.Copy(f, t, overwrite: true);
        }
    }

    static void Run(string exe, string args, bool ignore = false)
    {
        var path = Path.IsPathRooted(exe) ? exe : Path.Combine(Environment.SystemDirectory, exe);
        using var p = Process.Start(new ProcessStartInfo(path, args) { UseShellExecute = false, CreateNoWindow = true,
                                                                       RedirectStandardOutput = true, RedirectStandardError = true })!;
        var output = p.StandardOutput.ReadToEnd() + p.StandardError.ReadToEnd();
        p.WaitForExit();
        if (p.ExitCode != 0 && !ignore)
            throw new InvalidOperationException($"{Path.GetFileName(exe)} failed ({p.ExitCode}): {output.Trim()}");
    }

    // ============================================================================================ uninstall
    static int Uninstall(bool removeUser)
    {
        Say("Removing KortexD Kiosk…");
        UndoKioskMode(removeUser);                     // only what an earlier kiosk-mode installation set up
        RemoveShortcuts();
        StopRunning();
        Run("sc.exe", $"delete {ServiceName}", ignore: true);
        Run("schtasks.exe", $"/Delete /TN \"{TaskName}\" /F", ignore: true);
        Registry.LocalMachine.DeleteSubKeyTree(@"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\KortexDKiosk", false);
        Native.ShowTaskbarAgain();
        // the running setup.exe may live in bin: delete everything else now, the rest at the next restart
        foreach (var dir in new[] { Paths.DataRoot, Paths.ProgramRoot })
            try { Directory.Delete(dir, true); } catch (Exception) { Say($"    some files in {dir} are removed after a restart"); }
        Say("KortexD Kiosk removed. Restart Windows.");
        return 0;
    }
}

internal static class Native
{
    [System.Runtime.InteropServices.DllImport("user32.dll", CharSet = System.Runtime.InteropServices.CharSet.Unicode)]
    static extern IntPtr FindWindow(string cls, string? name);
    [System.Runtime.InteropServices.DllImport("user32.dll")] static extern bool ShowWindow(IntPtr h, int cmd);
    public static void ShowTaskbarAgain() { var h = FindWindow("Shell_TrayWnd", null); if (h != IntPtr.Zero) ShowWindow(h, 5); }
}

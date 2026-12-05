using System.Diagnostics;
using System.Runtime.InteropServices;

namespace KortexD.Kiosk;

/// <summary>Windows calls the kiosk application needs. Application-level measures only: the keyboard filter and the
/// hidden taskbar make casual exit hard, but they are NOT a Windows lockdown — that is the restricted kiosk user,
/// Shell Launcher / the per-user shell and the policies applied by scripts\Set-KioskLockdown.ps1
/// (docs\WINDOWS_LOCKDOWN.md). Ctrl+Alt+Del can never be blocked by an application, by design.</summary>
internal static class Native
{
    // ---------------------------------------------------------------------------------------- taskbar
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern IntPtr FindWindow(string cls, string? name);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern IntPtr FindWindowEx(IntPtr parent, IntPtr after, string cls, string? name);
    [DllImport("user32.dll")] static extern bool ShowWindow(IntPtr h, int cmd);

    public static void ShowTaskbar(bool show)
    {
        var cmd = show ? 5 : 0;   // SW_SHOW / SW_HIDE
        foreach (var cls in new[] { "Shell_TrayWnd", "Shell_SecondaryTrayWnd" })
        {
            var h = IntPtr.Zero;
            while ((h = FindWindowEx(IntPtr.Zero, h, cls, null)) != IntPtr.Zero) ShowWindow(h, cmd);
        }
    }

    // ---------------------------------------------------------------------------------------- keyboard filter
    delegate IntPtr HookProc(int code, IntPtr wParam, IntPtr lParam);
    [DllImport("user32.dll", SetLastError = true)] static extern IntPtr SetWindowsHookEx(int id, HookProc proc, IntPtr mod, uint thread);
    [DllImport("user32.dll")] static extern bool UnhookWindowsHookEx(IntPtr h);
    [DllImport("user32.dll")] static extern IntPtr CallNextHookEx(IntPtr h, int code, IntPtr w, IntPtr l);
    [DllImport("user32.dll")] static extern short GetAsyncKeyState(int vk);
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode)] static extern IntPtr GetModuleHandle(string? name);

    [StructLayout(LayoutKind.Sequential)]
    struct KbdLL { public uint vk, scan, flags, time; public IntPtr extra; }

    static IntPtr _hook = IntPtr.Zero;
    static HookProc? _proc;
    public static bool KeyboardFilterOn => _hook != IntPtr.Zero;

    /// <summary>Swallow Windows keys, Alt+Tab, Alt+Esc, Ctrl+Esc, Alt+F4 and Ctrl+Shift+Esc while the kiosk runs.</summary>
    public static void BlockSystemKeys(bool on)
    {
        if (on && _hook == IntPtr.Zero)
        {
            _proc = (code, w, l) =>
            {
                if (code >= 0)
                {
                    var k = Marshal.PtrToStructure<KbdLL>(l);
                    var alt = (k.flags & 0x20) != 0;
                    var ctrl = (GetAsyncKeyState(0x11) & 0x8000) != 0;
                    var shift = (GetAsyncKeyState(0x10) & 0x8000) != 0;
                    var block = k.vk is 0x5B or 0x5C or 0x5D                    // LWin, RWin, Apps
                                || (alt && k.vk is 0x09 or 0x1B or 0x73)       // Alt+Tab, Alt+Esc, Alt+F4
                                || (ctrl && k.vk == 0x1B)                       // Ctrl+Esc (Start), Ctrl+Shift+Esc
                                || (ctrl && shift && k.vk == 0x1B);
                    if (block) return 1;
                }
                return CallNextHookEx(_hook, code, w, l);
            };
            _hook = SetWindowsHookEx(13, _proc, GetModuleHandle(null), 0);      // WH_KEYBOARD_LL
        }
        else if (!on && _hook != IntPtr.Zero)
        {
            UnhookWindowsHookEx(_hook);
            _hook = IntPtr.Zero;
        }
    }

    // ---------------------------------------------------------------------------------------- display
    [DllImport("user32.dll")] static extern int GetSystemMetrics(int index);
    public static int TouchPoints => GetSystemMetrics(95);      // SM_MAXIMUMTOUCHES (0 = no touch screen)

    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    struct DEVMODE
    {
        [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 32)] public string dmDeviceName;
        public short dmSpecVersion, dmDriverVersion, dmSize, dmDriverExtra;
        public int dmFields, dmPositionX, dmPositionY, dmDisplayOrientation, dmDisplayFixedOutput;
        public short dmColor, dmDuplex, dmYResolution, dmTTOption, dmCollate;
        [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 32)] public string dmFormName;
        public short dmLogPixels;
        public int dmBitsPerPel, dmPelsWidth, dmPelsHeight, dmDisplayFlags, dmDisplayFrequency,
                   dmICMMethod, dmICMIntent, dmMediaType, dmDitherType, dmReserved1, dmReserved2, dmPanningWidth, dmPanningHeight;
    }
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern bool EnumDisplaySettings(string? dev, int mode, ref DEVMODE dm);
    [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern int ChangeDisplaySettingsEx(string? dev, ref DEVMODE dm, IntPtr hwnd, int flags, IntPtr param);

    /// <summary>Rotate the primary display: 0 landscape, 1 portrait, 2 landscape flipped, 3 portrait flipped.
    /// Returns false when the display driver refuses (then the screen's own setting stays).</summary>
    public static bool SetOrientation(string orientation)
    {
        int want = orientation switch { "landscape" => 0, "portrait" => 1, "landscape-flipped" => 2, "portrait-flipped" => 3, _ => -1 };
        if (want < 0) return true;
        var dm = new DEVMODE { dmSize = (short)Marshal.SizeOf<DEVMODE>(), dmDeviceName = "", dmFormName = "" };
        if (!EnumDisplaySettings(null, -1, ref dm)) return false;                 // ENUM_CURRENT_SETTINGS
        if (dm.dmDisplayOrientation == want) return true;
        var nowPortrait = dm.dmDisplayOrientation % 2 == 1;
        var wantPortrait = want % 2 == 1;
        if (nowPortrait != wantPortrait) (dm.dmPelsWidth, dm.dmPelsHeight) = (dm.dmPelsHeight, dm.dmPelsWidth);
        dm.dmDisplayOrientation = want;
        dm.dmFields = 0x80 | 0x80000 | 0x100000;     // DM_DISPLAYORIENTATION | DM_PELSWIDTH | DM_PELSHEIGHT
        return ChangeDisplaySettingsEx(null, ref dm, IntPtr.Zero, 0, IntPtr.Zero) == 0;   // DISP_CHANGE_SUCCESSFUL
    }

    // ---------------------------------------------------------------------------------------- master volume (Core Audio)
    [ComImport, Guid("BCDE0395-E52F-467C-8E3D-C4579291692E")] class MMDeviceEnumeratorCom;

    [Guid("A95664D2-9614-4F35-A746-DE8DB63617E6"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IMMDeviceEnumerator
    {
        int NotImpl1();
        [PreserveSig] int GetDefaultAudioEndpoint(int dataFlow, int role, out IMMDevice device);
    }
    [Guid("D666063F-1587-4E43-81F1-B948E807363F"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IMMDevice
    {
        [PreserveSig] int Activate(ref Guid iid, int clsCtx, IntPtr activationParams, [MarshalAs(UnmanagedType.IUnknown)] out object iface);
    }
    [Guid("5CDF2C82-841E-4546-9722-0CF74078229A"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IAudioEndpointVolume
    {
        int RegisterControlChangeNotify(IntPtr p); int UnregisterControlChangeNotify(IntPtr p); int GetChannelCount(out int n);
        [PreserveSig] int SetMasterVolumeLevel(float db, ref Guid ctx);
        [PreserveSig] int SetMasterVolumeLevelScalar(float level, ref Guid ctx);
        int GetMasterVolumeLevel(out float db);
        [PreserveSig] int GetMasterVolumeLevelScalar(out float level);
        int SetChannelVolumeLevel(uint ch, float db, ref Guid ctx); int SetChannelVolumeLevelScalar(uint ch, float l, ref Guid ctx);
        int GetChannelVolumeLevel(uint ch, out float db); int GetChannelVolumeLevelScalar(uint ch, out float l);
        [PreserveSig] int SetMute([MarshalAs(UnmanagedType.Bool)] bool mute, ref Guid ctx);
    }

    /// <summary>Set the default output device's volume (0..100) and unmute it.</summary>
    public static bool SetMasterVolume(int percent)
    {
        try
        {
            var en = (IMMDeviceEnumerator)new MMDeviceEnumeratorCom();
            if (en.GetDefaultAudioEndpoint(0, 1, out var dev) != 0) return false;   // eRender, eMultimedia
            var iid = typeof(IAudioEndpointVolume).GUID;
            if (dev.Activate(ref iid, 23, IntPtr.Zero, out var o) != 0) return false;   // CLSCTX_ALL
            var vol = (IAudioEndpointVolume)o;
            var ctx = Guid.Empty;
            vol.SetMute(false, ref ctx);
            return vol.SetMasterVolumeLevelScalar(Math.Clamp(percent, 0, 100) / 100f, ref ctx) == 0;
        }
        catch (Exception) { return false; }
    }

    public static void StartExplorerIfMissing()
    {
        if (Process.GetProcessesByName("explorer").Length == 0)
            Process.Start(new ProcessStartInfo(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Windows), "explorer.exe"))
                          { UseShellExecute = true });
    }
}

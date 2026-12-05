using System.Diagnostics;
using System.Runtime.InteropServices;

namespace KortexD.Kiosk;

/// <summary>Windows calls the application needs: touch points, display orientation, master volume.</summary>
internal static class Native
{
    [DllImport("user32.dll")] static extern int GetSystemMetrics(int index);
    public static int TouchPoints => GetSystemMetrics(95);      // SM_MAXIMUMTOUCHES (0 = no touch screen)

    // ---------------------------------------------------------------------------------------- display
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

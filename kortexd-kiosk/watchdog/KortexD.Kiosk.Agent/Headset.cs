using System.Runtime.InteropServices;
using KortexD.Kiosk.Core;

namespace KortexD.Kiosk.Agent;

/// <summary>
/// Keeps the kiosk's configured Bluetooth headset (settings.bluetooth_headset, an address) connected, on its own thread:
/// <list type="bullet">
/// <item>not paired: while the headset is in pairing mode near the kiosk, pairs exactly that address ("just works" /
/// numeric comparison accepted, legacy PIN 0000) and turns on its audio services; never any other device;</item>
/// <item>paired but not connected: asks Windows to connect it, as the "Connect" button in the sound settings does
/// (KSPROPERTY_ONESHOT_RECONNECT on the headset's audio endpoint);</item>
/// <item>connected: writes runtime\headset.json with its speaker and microphone endpoint names, which the
/// application uses to route AMIGO's sound (KioskWindow, web/bridge.js).</item>
/// </list>
/// Windows only; every failure is reported in the status, never thrown.
/// </summary>
public sealed class Headset
{
    HeadsetStatus _status = new();
    DateTime _nextPairAttempt = DateTime.MinValue, _nextReconnect = DateTime.MinValue, _nextScan = DateTime.MinValue;
    string _nearby = "";

    public HeadsetStatus Status => _status;

    /// <summary>The service's background loop (MTA thread pool): checks every 10 seconds.</summary>
    public async Task Run(CancellationToken ct)
    {
        while (!ct.IsCancellationRequested)
        {
            try { Check(); }
            catch (Exception ex) { Publish(new HeadsetStatus { Address = _status.Address, State = "error", Detail = $"{ex.GetType().Name}: {ex.Message}" }); }
            try { await Task.Delay(TimeSpan.FromSeconds(10), ct); } catch (OperationCanceledException) { break; }
        }
    }

    void Check()
    {
        var cfg = Json.Read<KioskConfig>(Paths.ConfigCache);
        var wanted = cfg?.Settings.BluetoothHeadset ?? "";
        var useMic = cfg?.Settings.HeadsetMicrophone ?? true;
        var addr = BluetoothAddress.Parse(wanted);
        if (addr is null)
        {
            // no headset chosen yet: list the Bluetooth devices in pairing mode near the kiosk (every minute, ~5 s),
            // so the administrator can read the headset's address in the portal and set it
            if (DateTime.UtcNow >= _nextScan)
            {
                _nextScan = DateTime.UtcNow.AddSeconds(60);
                var r = Bt.OpenRadio();
                if (r == IntPtr.Zero) _nearby = "no Bluetooth radio";
                else try { _nearby = Bt.Nearby(r); } finally { Bt.CloseHandle(r); }
            }
            Publish(new HeadsetStatus { State = "none", Detail = wanted.Length > 0 ? "invalid address" : "", Nearby = _nearby });
            return;
        }
        _nextScan = DateTime.MinValue; _nearby = "";
        var address = BluetoothAddress.Format(addr.Value);
        var radio = Bt.OpenRadio();
        if (radio == IntPtr.Zero) { Publish(new HeadsetStatus { Address = address, State = "error", Detail = "no Bluetooth radio" }); return; }
        try
        {
            var info = Bt.DeviceInfo(radio, addr.Value);
            if (info is null || !info.Value.fAuthenticated)
            {
                Publish(new HeadsetStatus { Address = address, Name = info?.szName ?? "", State = "not paired",
                    Detail = "put the headset in pairing mode near the kiosk" });
                if (DateTime.UtcNow >= _nextPairAttempt)
                {
                    _nextPairAttempt = DateTime.UtcNow.AddSeconds(45);
                    var result = Bt.Pair(radio, addr.Value);
                    OpLog.Info("headset.pair", $"{address}: {result}");
                    if (result == "paired") _nextReconnect = DateTime.MinValue;
                }
                return;
            }
            var name = info.Value.szName ?? "";
            var (speaker, microphone, active) = Audio.Endpoints(addr.Value, name, useMic);
            if (active)
            {
                if (!_status.Connected) OpLog.Info("headset.connected", $"{name} ({address})");
                Publish(new HeadsetStatus { Address = address, Name = name, State = "connected", Connected = true,
                    Speaker = speaker, Microphone = useMic ? microphone : "" });
                return;
            }
            if (_status.Connected) OpLog.Info("headset.disconnected", $"{name} ({address})");
            var detail = "switch the headset on near the kiosk";
            if (DateTime.UtcNow >= _nextReconnect)
            {
                _nextReconnect = DateTime.UtcNow.AddSeconds(20);
                var asked = Audio.Reconnect(addr.Value, name);
                if (asked == 0) { Bt.EnableAudioServices(radio, addr.Value); detail = "no audio endpoint yet: audio services turned on"; }
            }
            Publish(new HeadsetStatus { Address = address, Name = name, State = "not connected", Detail = detail });
        }
        finally { Bt.CloseHandle(radio); }
    }

    void Publish(HeadsetStatus s)
    {
        s.Ts = DateTime.UtcNow;
        var changed = s.State != _status.State || s.Speaker != _status.Speaker || s.Microphone != _status.Microphone
                      || s.Nearby != _status.Nearby
                      || s.Address != _status.Address || s.Name != _status.Name || s.Detail != _status.Detail;
        _status = s;
        if (changed || !File.Exists(Paths.HeadsetStatus)) Json.WriteAtomic(Paths.HeadsetStatus, s);
    }

    /// <summary>The text shown in the portal (heartbeat health).</summary>
    public string Summary() => _status.State switch
    {
        "none" => _status.Nearby.Length > 0 ? $"none — nearby in pairing mode: {_status.Nearby}" : "none",
        "connected" => $"connected: {_status.Name}",
        _ => $"{_status.State}{(_status.Name.Length > 0 ? $": {_status.Name}" : "")}{(_status.Detail.Length > 0 ? $" ({_status.Detail})" : "")}",
    };

    // ============================================================================================ Bluetooth (bthprops)
    static class Bt
    {
        const string Dll = "bthprops.cpl";
        static readonly Guid AudioSink = new("0000110B-0000-1000-8000-00805F9B34FB");     // A2DP: stereo sound
        static readonly Guid HandsFree = new("0000111E-0000-1000-8000-00805F9B34FB");     // HFP: microphone
        static readonly Guid HeadsetProfile = new("00001108-0000-1000-8000-00805F9B34FB");

        [StructLayout(LayoutKind.Sequential)] public struct SYSTEMTIME { public ushort y, mo, dow, d, h, mi, s, ms; }

        [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
        public struct BLUETOOTH_DEVICE_INFO
        {
            public uint dwSize;
            public ulong Address;
            public uint ulClassofDevice;
            [MarshalAs(UnmanagedType.Bool)] public bool fConnected;
            [MarshalAs(UnmanagedType.Bool)] public bool fRemembered;
            [MarshalAs(UnmanagedType.Bool)] public bool fAuthenticated;
            public SYSTEMTIME stLastSeen, stLastUsed;
            [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 248)] public string szName;
        }

        [StructLayout(LayoutKind.Sequential)]
        struct BLUETOOTH_DEVICE_SEARCH_PARAMS
        {
            public uint dwSize;
            [MarshalAs(UnmanagedType.Bool)] public bool fReturnAuthenticated, fReturnRemembered, fReturnUnknown, fReturnConnected, fIssueInquiry;
            public byte cTimeoutMultiplier;
            public IntPtr hRadio;
        }

        [StructLayout(LayoutKind.Sequential)] struct BLUETOOTH_FIND_RADIO_PARAMS { public uint dwSize; }

        [StructLayout(LayoutKind.Sequential)]
        struct BLUETOOTH_AUTHENTICATION_CALLBACK_PARAMS
        {
            public BLUETOOTH_DEVICE_INFO deviceInfo;
            public int authenticationMethod, ioCapability, authenticationRequirements;
            public uint numericOrPasskey;
        }

        [StructLayout(LayoutKind.Explicit, Size = 48)]
        struct BLUETOOTH_AUTHENTICATE_RESPONSE
        {
            [FieldOffset(0)] public ulong bthAddressRemote;
            [FieldOffset(8)] public int authMethod;
            [FieldOffset(12)] public uint numericOrPasskey;          // numeric comparison / passkey
            [FieldOffset(12)] public uint pin0123;                   // legacy PIN bytes "0000"
            [FieldOffset(28)] public byte pinLength;
            [FieldOffset(44)] public byte negativeResponse;
        }

        delegate bool AuthCallback(IntPtr param, ref BLUETOOTH_AUTHENTICATION_CALLBACK_PARAMS p);

        [DllImport(Dll, SetLastError = true)] static extern IntPtr BluetoothFindFirstRadio(ref BLUETOOTH_FIND_RADIO_PARAMS p, out IntPtr radio);
        [DllImport(Dll, SetLastError = true)] static extern bool BluetoothFindRadioClose(IntPtr find);
        [DllImport(Dll, SetLastError = true)] static extern uint BluetoothGetDeviceInfo(IntPtr radio, ref BLUETOOTH_DEVICE_INFO info);
        [DllImport(Dll, SetLastError = true)] static extern IntPtr BluetoothFindFirstDevice(ref BLUETOOTH_DEVICE_SEARCH_PARAMS p, ref BLUETOOTH_DEVICE_INFO info);
        [DllImport(Dll, SetLastError = true)] static extern bool BluetoothFindNextDevice(IntPtr find, ref BLUETOOTH_DEVICE_INFO info);
        [DllImport(Dll, SetLastError = true)] static extern bool BluetoothFindDeviceClose(IntPtr find);
        [DllImport(Dll, SetLastError = true)] static extern uint BluetoothAuthenticateDeviceEx(IntPtr hwnd, IntPtr radio, ref BLUETOOTH_DEVICE_INFO info, IntPtr oob, int requirements);
        [DllImport(Dll, SetLastError = true)] static extern uint BluetoothRegisterForAuthenticationEx(ref BLUETOOTH_DEVICE_INFO info, out IntPtr handle, AuthCallback cb, IntPtr param);
        [DllImport(Dll, SetLastError = true)] static extern bool BluetoothUnregisterAuthentication(IntPtr handle);
        [DllImport(Dll, SetLastError = true)] static extern uint BluetoothSendAuthenticationResponseEx(IntPtr radio, ref BLUETOOTH_AUTHENTICATE_RESPONSE r);
        [DllImport(Dll, SetLastError = true)] static extern uint BluetoothSetServiceState(IntPtr radio, ref BLUETOOTH_DEVICE_INFO info, ref Guid service, uint flags);
        [DllImport("kernel32.dll")] public static extern bool CloseHandle(IntPtr h);

        static BLUETOOTH_DEVICE_INFO New(ulong address) =>
            new() { dwSize = (uint)Marshal.SizeOf<BLUETOOTH_DEVICE_INFO>(), Address = address, szName = "" };

        public static IntPtr OpenRadio()
        {
            var p = new BLUETOOTH_FIND_RADIO_PARAMS { dwSize = (uint)Marshal.SizeOf<BLUETOOTH_FIND_RADIO_PARAMS>() };
            var find = BluetoothFindFirstRadio(ref p, out var radio);
            if (find == IntPtr.Zero) return IntPtr.Zero;
            BluetoothFindRadioClose(find);
            return radio;
        }

        /// <summary>What Windows knows about this address (null: never seen).</summary>
        public static BLUETOOTH_DEVICE_INFO? DeviceInfo(IntPtr radio, ulong address)
        {
            var info = New(address);
            return BluetoothGetDeviceInfo(radio, ref info) == 0 ? info : null;
        }

        /// <summary>The devices in pairing mode near the kiosk (about 5 s), audio devices first: "Name AA:BB:CC:DD:EE:FF"
        /// joined by "; " (at most 6), or "nothing found". Nothing is paired.</summary>
        public static string Nearby(IntPtr radio)
        {
            var sp = new BLUETOOTH_DEVICE_SEARCH_PARAMS
            {
                dwSize = (uint)Marshal.SizeOf<BLUETOOTH_DEVICE_SEARCH_PARAMS>(), fReturnAuthenticated = false, fReturnRemembered = false,
                fReturnUnknown = true, fReturnConnected = false, fIssueInquiry = true, cTimeoutMultiplier = 4, hRadio = radio,
            };
            var found = new List<(bool Audio, string Text)>();
            var info = New(0);
            var find = BluetoothFindFirstDevice(ref sp, ref info);
            if (find != IntPtr.Zero)
            {
                do
                {
                    var audio = ((info.ulClassofDevice >> 8) & 0x1F) == 0x04;      // major device class: audio/video
                    var name = string.IsNullOrWhiteSpace(info.szName) ? "(no name)" : info.szName.Trim();
                    found.Add((audio, $"{name} {BluetoothAddress.Format(info.Address)}"));
                    info = New(0);
                } while (BluetoothFindNextDevice(find, ref info));
                BluetoothFindDeviceClose(find);
            }
            return found.Count == 0 ? "nothing found"
                : string.Join("; ", found.OrderByDescending(f => f.Audio).Select(f => f.Text).Distinct().Take(6));
        }

        /// <summary>Look for the headset (about 5 s) and pair it if it is in pairing mode. Only this address.</summary>
        public static string Pair(IntPtr radio, ulong address)
        {
            var sp = new BLUETOOTH_DEVICE_SEARCH_PARAMS
            {
                dwSize = (uint)Marshal.SizeOf<BLUETOOTH_DEVICE_SEARCH_PARAMS>(), fReturnAuthenticated = true, fReturnRemembered = true,
                fReturnUnknown = true, fReturnConnected = true, fIssueInquiry = true, cTimeoutMultiplier = 4, hRadio = radio,
            };
            var info = New(0);
            BLUETOOTH_DEVICE_INFO? found = null;
            var find = BluetoothFindFirstDevice(ref sp, ref info);
            if (find != IntPtr.Zero)
            {
                do { if (info.Address == address) { found = info; break; } info = New(0); } while (BluetoothFindNextDevice(find, ref info));
                BluetoothFindDeviceClose(find);
            }
            if (found is null) return "not in range or not in pairing mode";
            var dev = found.Value;
            // answer the pairing request ourselves (no window on a kiosk): accept numeric comparison / "just works"
            // for this address only; old headsets ask for the PIN 0000
            AuthCallback cb = (IntPtr _, ref BLUETOOTH_AUTHENTICATION_CALLBACK_PARAMS p) =>
            {
                if (p.deviceInfo.Address != address) return false;
                var r = new BLUETOOTH_AUTHENTICATE_RESPONSE { bthAddressRemote = address, authMethod = p.authenticationMethod };
                if (p.authenticationMethod == 1) { r.pin0123 = 0x30303030; r.pinLength = 4; }          // legacy PIN "0000"
                else r.numericOrPasskey = p.numericOrPasskey;                                         // confirm
                return BluetoothSendAuthenticationResponseEx(radio, ref r) == 0;
            };
            if (BluetoothRegisterForAuthenticationEx(ref dev, out var reg, cb, IntPtr.Zero) != 0) reg = IntPtr.Zero;
            try
            {
                var rc = BluetoothAuthenticateDeviceEx(IntPtr.Zero, radio, ref dev, IntPtr.Zero, 2 /* MITM not required, bonding */);
                GC.KeepAlive(cb);
                if (rc != 0 && rc != 0xB7 /* already paired */) return $"pairing failed ({rc})";
            }
            finally { if (reg != IntPtr.Zero) BluetoothUnregisterAuthentication(reg); }
            EnableAudioServices(radio, address);
            return "paired";
        }

        /// <summary>Turn on the headset's audio services (Windows installs its speaker and microphone endpoints).</summary>
        public static void EnableAudioServices(IntPtr radio, ulong address)
        {
            var info = DeviceInfo(radio, address);
            if (info is null) return;
            var dev = info.Value;
            foreach (var g in new[] { AudioSink, HandsFree, HeadsetProfile })
            {
                var guid = g;
                BluetoothSetServiceState(radio, ref dev, ref guid, 1 /* BLUETOOTH_SERVICE_ENABLE */);
            }
        }
    }

    // ============================================================================================ audio endpoints (MMDevice)
    static class Audio
    {
        const uint DEVICE_STATE_ACTIVE = 1, DEVICE_STATEMASK_ALL = 0xF, CLSCTX_ALL = 0x17, CLSCTX_INPROC_SERVER = 1;
        static readonly Guid KSPROPSETID_BtAudio = new("7FA06C40-B8F6-4C7E-8556-E8C33A12E54D");
        static readonly PROPERTYKEY FriendlyName = new(new Guid("A45C254E-DF1C-4EFD-8020-67D146A850E0"), 14);
        static readonly PROPERTYKEY InterfaceName = new(new Guid("026E516E-B814-414B-83CD-856D6FEF4822"), 2);

        record Endpoint(IMMDevice Device, int Flow, string Name, string Adapter, string FilterId, bool Active)
        {
            public bool HandsFree => (Name + " " + Adapter).Contains("Hands-Free", StringComparison.OrdinalIgnoreCase);
        }

        /// <summary>The headset's endpoints: matched by the address in the driver's device path (stereo) or by the
        /// headset's name (hands-free, whose path has no address). Returns the names to route to.</summary>
        public static (string Speaker, string Microphone, bool Active) Endpoints(ulong address, string name, bool useMic)
        {
            var mine = Find(address, name);
            var render = mine.Where(e => e.Flow == 0 && e.Active).ToList();
            var capture = mine.Where(e => e.Flow == 1 && e.Active).ToList();
            // with the headset's microphone, play through its hands-free endpoint too (Windows 10 cannot play stereo
            // while the microphone is open); otherwise the stereo one, at full quality
            var speaker = (useMic ? render.FirstOrDefault(e => e.HandsFree) : render.FirstOrDefault(e => !e.HandsFree)) ?? render.FirstOrDefault();
            var mic = capture.FirstOrDefault();
            return (speaker?.Name ?? "", mic?.Name ?? "", speaker is not null);
        }

        /// <summary>Ask Windows to connect the headset; returns how many endpoints were asked (0 = none installed).</summary>
        public static int Reconnect(ulong address, string name)
        {
            var asked = 0;
            foreach (var e in Find(address, name).Where(e => !e.Active))
            {
                try
                {
                    var topoIid = typeof(IDeviceTopology).GUID;
                    e.Device.Activate(ref topoIid, CLSCTX_ALL, IntPtr.Zero, out var topoObj);
                    var topo = (IDeviceTopology)topoObj;
                    topo.GetConnector(0, out var conn);
                    conn.GetConnectedTo(out var other);
                    var part = (IPart)other;
                    var ksIid = typeof(IKsControl).GUID;
                    part.Activate(CLSCTX_INPROC_SERVER, ref ksIid, out var ksObj);
                    var prop = new KSPROPERTY { Set = KSPROPSETID_BtAudio, Id = 0 /* ONESHOT_RECONNECT */, Flags = 1 /* GET */ };
                    ((IKsControl)ksObj).KsProperty(ref prop, (uint)Marshal.SizeOf<KSPROPERTY>(), IntPtr.Zero, 0, out _);
                    asked++;
                }
                catch (Exception) { /* this endpoint has no Bluetooth connection control: try the next */ }
            }
            return asked;
        }

        static List<Endpoint> Find(ulong address, string name)
        {
            var compact = BluetoothAddress.Compact(address);
            var list = new List<Endpoint>();
            var en = (IMMDeviceEnumerator)new MMDeviceEnumerator();
            foreach (var flow in new[] { 0 /* render */, 1 /* capture */ })
            {
                en.EnumAudioEndpoints(flow, DEVICE_STATEMASK_ALL, out var col);
                col.GetCount(out var n);
                for (uint i = 0; i < n; i++)
                {
                    col.Item(i, out var dev);
                    dev.GetState(out var state);
                    dev.OpenPropertyStore(0, out var props);
                    var fn = Prop(props, FriendlyName); var adapter = Prop(props, InterfaceName);
                    var filter = FilterId(dev);
                    var byAddress = filter.Contains(compact, StringComparison.OrdinalIgnoreCase);
                    var byName = name.Length > 0 && (adapter.Contains(name, StringComparison.OrdinalIgnoreCase) || fn.Contains(name, StringComparison.OrdinalIgnoreCase))
                                 && (filter.Contains("BTH", StringComparison.OrdinalIgnoreCase) || filter.Length == 0);
                    if (byAddress || byName) list.Add(new Endpoint(dev, flow, fn, adapter, filter, state == DEVICE_STATE_ACTIVE));
                }
            }
            return list;
        }

        static string FilterId(IMMDevice dev)
        {
            try
            {
                var iid = typeof(IDeviceTopology).GUID;
                dev.Activate(ref iid, CLSCTX_ALL, IntPtr.Zero, out var o);
                ((IDeviceTopology)o).GetConnector(0, out var c);
                c.GetDeviceIdConnectedTo(out var id);
                return id ?? "";
            }
            catch (Exception) { return ""; }
        }

        static string Prop(IPropertyStore store, PROPERTYKEY key)
        {
            var k = key;
            if (store.GetValue(ref k, out var v) != 0) return "";
            try { return v.vt == 31 /* VT_LPWSTR */ ? Marshal.PtrToStringUni(v.p) ?? "" : ""; }
            finally { PropVariantClear(ref v); }
        }

        [DllImport("ole32.dll")] static extern int PropVariantClear(ref PROPVARIANT v);

        [StructLayout(LayoutKind.Sequential)] struct PROPERTYKEY { public Guid fmtid; public uint pid; public PROPERTYKEY(Guid g, uint p) { fmtid = g; pid = p; } }
        [StructLayout(LayoutKind.Sequential)] struct PROPVARIANT { public ushort vt, r1, r2, r3; public IntPtr p; public IntPtr p2; }
        [StructLayout(LayoutKind.Sequential)] struct KSPROPERTY { public Guid Set; public uint Id; public uint Flags; }

        [ComImport, Guid("BCDE0395-E52F-467C-8E3D-C4579291692E")] class MMDeviceEnumerator { }

        [ComImport, Guid("A95664D2-9614-4F35-A746-DE8DB63617E6"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        interface IMMDeviceEnumerator
        {
            [PreserveSig] int EnumAudioEndpoints(int dataFlow, uint stateMask, out IMMDeviceCollection devices);
            [PreserveSig] int GetDefaultAudioEndpoint(int dataFlow, int role, out IMMDevice device);
            [PreserveSig] int GetDevice([MarshalAs(UnmanagedType.LPWStr)] string id, out IMMDevice device);
            [PreserveSig] int RegisterEndpointNotificationCallback(IntPtr client);
            [PreserveSig] int UnregisterEndpointNotificationCallback(IntPtr client);
        }

        [ComImport, Guid("0BD7A1BE-7A1A-44DB-8397-CC5392387B5E"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        interface IMMDeviceCollection
        {
            [PreserveSig] int GetCount(out uint count);
            [PreserveSig] int Item(uint index, out IMMDevice device);
        }

        [ComImport, Guid("D666063F-1587-4E43-81F1-B948E807363F"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        interface IMMDevice
        {
            void Activate(ref Guid iid, uint clsCtx, IntPtr activationParams, [MarshalAs(UnmanagedType.IUnknown)] out object instance);
            void OpenPropertyStore(uint access, out IPropertyStore properties);
            void GetId([MarshalAs(UnmanagedType.LPWStr)] out string id);
            void GetState(out uint state);
        }

        [ComImport, Guid("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        interface IPropertyStore
        {
            [PreserveSig] int GetCount(out uint count);
            [PreserveSig] int GetAt(uint index, out PROPERTYKEY key);
            [PreserveSig] int GetValue(ref PROPERTYKEY key, out PROPVARIANT value);
            [PreserveSig] int SetValue(ref PROPERTYKEY key, ref PROPVARIANT value);
            [PreserveSig] int Commit();
        }

        [ComImport, Guid("2A07407E-6497-4A18-9787-32F79BD0D98F"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        interface IDeviceTopology
        {
            void GetConnectorCount(out uint count);
            void GetConnector(uint index, out IConnector connector);
            void GetSubunitCount(out uint count);
            void GetSubunit(uint index, [MarshalAs(UnmanagedType.IUnknown)] out object subunit);
            void GetPartById(uint id, out IPart part);
            void GetDeviceId([MarshalAs(UnmanagedType.LPWStr)] out string id);
            void GetSignalPath(IPart from, IPart to, bool rejectMixedPaths, [MarshalAs(UnmanagedType.IUnknown)] out object parts);
        }

        [ComImport, Guid("9C2C4058-23F5-41DE-877A-DF3AF236A09E"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        interface IConnector
        {
            void GetType(out int type);
            void GetDataFlow(out int flow);
            void ConnectTo(IConnector to);
            void Disconnect();
            void IsConnected([MarshalAs(UnmanagedType.Bool)] out bool connected);
            void GetConnectedTo(out IConnector to);
            void GetConnectorIdConnectedTo([MarshalAs(UnmanagedType.LPWStr)] out string id);
            void GetDeviceIdConnectedTo([MarshalAs(UnmanagedType.LPWStr)] out string id);
        }

        [ComImport, Guid("AE2DE0E4-5BCA-4F2D-AA46-5D13F8FDB3A9"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        interface IPart
        {
            void GetName([MarshalAs(UnmanagedType.LPWStr)] out string name);
            void GetLocalId(out uint id);
            void GetGlobalId([MarshalAs(UnmanagedType.LPWStr)] out string id);
            void GetPartType(out int type);
            void GetSubType(out Guid subType);
            void GetControlInterfaceCount(out uint count);
            void GetControlInterface(uint index, [MarshalAs(UnmanagedType.IUnknown)] out object iface);
            void EnumPartsIncoming([MarshalAs(UnmanagedType.IUnknown)] out object parts);
            void EnumPartsOutgoing([MarshalAs(UnmanagedType.IUnknown)] out object parts);
            void GetTopologyObject(out IDeviceTopology topology);
            void Activate(uint clsContext, ref Guid iid, [MarshalAs(UnmanagedType.IUnknown)] out object instance);
            void RegisterControlChangeCallback(ref Guid iid, IntPtr notify);
            void UnregisterControlChangeCallback(IntPtr notify);
        }

        [ComImport, Guid("28F54685-06FD-11D2-B27A-00A0C9223196"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
        interface IKsControl
        {
            void KsProperty(ref KSPROPERTY property, uint propertyLength, IntPtr data, uint dataLength, out uint returned);
            void KsMethod(IntPtr method, uint methodLength, IntPtr data, uint dataLength, out uint returned);
            void KsEvent(IntPtr ev, uint eventLength, IntPtr data, uint dataLength, out uint returned);
        }
    }
}

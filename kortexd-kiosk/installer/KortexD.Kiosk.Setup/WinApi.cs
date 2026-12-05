using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Security.Cryptography.X509Certificates;

namespace KortexD.Kiosk.Setup;

/// <summary>Windows account, auto-logon, profile and signature calls the installer needs.</summary>
internal static class WinApi
{
    // ---------------------------------------------------------------------------------------- local accounts
    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    struct USER_INFO_1
    {
        public string name, password; public uint password_age, priv; public string? home_dir, comment; public uint flags; public string? script_path;
    }
    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)] struct LOCALGROUP_MEMBERS_INFO_3 { public string domainandname; }
    [DllImport("netapi32.dll", CharSet = CharSet.Unicode)] static extern int NetUserAdd(string? server, int level, ref USER_INFO_1 buf, out int err);
    [DllImport("netapi32.dll", CharSet = CharSet.Unicode)] static extern int NetUserDel(string? server, string user);
    [DllImport("netapi32.dll", CharSet = CharSet.Unicode)] static extern int NetUserSetInfo(string? server, string user, int level, ref USER_INFO_1003 buf, out int err);
    [DllImport("netapi32.dll", CharSet = CharSet.Unicode)] static extern int NetLocalGroupAddMembers(string? server, string group, int level, ref LOCALGROUP_MEMBERS_INFO_3 buf, int count);
    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)] struct USER_INFO_1003 { public string password; }

    const uint UF_SCRIPT = 0x1, UF_DONT_EXPIRE_PASSWD = 0x10000, UF_PASSWD_CANT_CHANGE = 0x40;

    /// <summary>Create (or reset the password of) a standard local user. Returns the Win32 status (0 = ok).</summary>
    public static int CreateOrResetUser(string user, string password, string comment)
    {
        var info = new USER_INFO_1 { name = user, password = password, priv = 1, comment = comment,
                                     flags = UF_SCRIPT | UF_DONT_EXPIRE_PASSWD | UF_PASSWD_CANT_CHANGE };
        var rc = NetUserAdd(null, 1, ref info, out _);
        if (rc == 2224)                                                     // NERR_UserExists
        {
            var p = new USER_INFO_1003 { password = password };
            rc = NetUserSetInfo(null, user, 1003, ref p, out _);
        }
        if (rc != 0) return rc;
        var usersGroup = new System.Security.Principal.SecurityIdentifier("S-1-5-32-545")
            .Translate(typeof(System.Security.Principal.NTAccount)).Value.Split('\\').Last();   // localized "Users"
        var m = new LOCALGROUP_MEMBERS_INFO_3 { domainandname = $"{Environment.MachineName}\\{user}" };
        var g = NetLocalGroupAddMembers(null, usersGroup, 3, ref m, 1);
        return g is 0 or 1378 ? 0 : g;                                       // 1378: already a member
    }

    public static int DeleteUser(string user) => NetUserDel(null, user);

    public static string Sid(string user) =>
        ((System.Security.Principal.SecurityIdentifier)new System.Security.Principal.NTAccount(Environment.MachineName, user)
            .Translate(typeof(System.Security.Principal.SecurityIdentifier))).Value;

    // ---------------------------------------------------------------------------------------- profile
    [DllImport("userenv.dll", CharSet = CharSet.Unicode)] static extern int CreateProfile(string sid, string user, System.Text.StringBuilder path, uint size);

    /// <summary>Create the user's profile now (so its registry hive can be configured before the first logon).</summary>
    public static string? EnsureProfile(string user)
    {
        var sb = new System.Text.StringBuilder(260);
        var hr = CreateProfile(Sid(user), user, sb, (uint)sb.Capacity);
        if (hr == 0) return sb.ToString();
        if (hr == unchecked((int)0x800700B7)) return Path.Combine(Path.GetDirectoryName(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile))!, user); // exists
        return null;
    }

    // ---------------------------------------------------------------------------------------- auto-logon secret (LSA)
    [StructLayout(LayoutKind.Sequential)] struct LSA_UNICODE_STRING { public ushort Length, MaximumLength; public IntPtr Buffer; }
    [StructLayout(LayoutKind.Sequential)] struct LSA_OBJECT_ATTRIBUTES { public int Length; public IntPtr RootDirectory, ObjectName; public uint Attributes; public IntPtr SecurityDescriptor, SecurityQualityOfService; }
    [DllImport("advapi32.dll")] static extern uint LsaOpenPolicy(IntPtr system, ref LSA_OBJECT_ATTRIBUTES attrs, uint access, out IntPtr handle);
    [DllImport("advapi32.dll")] static extern uint LsaStorePrivateData(IntPtr policy, ref LSA_UNICODE_STRING key, IntPtr data);
    [DllImport("advapi32.dll")] static extern uint LsaClose(IntPtr policy);

    static LSA_UNICODE_STRING Lsa(string s)
    {
        var buf = Marshal.StringToHGlobalUni(s);
        return new LSA_UNICODE_STRING { Buffer = buf, Length = (ushort)(s.Length * 2), MaximumLength = (ushort)((s.Length + 1) * 2) };
    }

    /// <summary>Store (or, with null, remove) the auto-logon password as the LSA secret "DefaultPassword" — never as
    /// plain text in the registry.</summary>
    public static bool StoreAutoLogonSecret(string? password)
    {
        var attrs = new LSA_OBJECT_ATTRIBUTES { Length = Marshal.SizeOf<LSA_OBJECT_ATTRIBUTES>() };
        if (LsaOpenPolicy(IntPtr.Zero, ref attrs, 0x00000020 /* POLICY_CREATE_SECRET */, out var h) != 0) return false;
        var key = Lsa("DefaultPassword");
        var dataPtr = IntPtr.Zero;
        LSA_UNICODE_STRING data = default;
        try
        {
            if (password is not null)
            {
                data = Lsa(password);
                dataPtr = Marshal.AllocHGlobal(Marshal.SizeOf<LSA_UNICODE_STRING>());
                Marshal.StructureToPtr(data, dataPtr, false);
            }
            return LsaStorePrivateData(h, ref key, dataPtr) == 0;
        }
        finally
        {
            if (data.Buffer != IntPtr.Zero) { ZeroAndFree(data); }
            if (dataPtr != IntPtr.Zero) Marshal.FreeHGlobal(dataPtr);
            Marshal.FreeHGlobal(key.Buffer);
            LsaClose(h);
        }
    }

    static void ZeroAndFree(LSA_UNICODE_STRING s)
    {
        Marshal.Copy(new byte[s.MaximumLength], 0, s.Buffer, s.MaximumLength);
        Marshal.FreeHGlobal(s.Buffer);
    }

    public static string RandomPassword()
    {
        const string chars = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz23456789!#%+=?";
        var b = RandomNumberGenerator.GetBytes(32);
        return "Kx9!" + new string(b.Select(x => chars[x % chars.Length]).ToArray());
    }

    // ---------------------------------------------------------------------------------------- Authenticode
    [DllImport("wintrust.dll", CharSet = CharSet.Unicode)]
    static extern int WinVerifyTrust(IntPtr hwnd, ref Guid action, ref WINTRUST_DATA data);
    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)] struct WINTRUST_FILE_INFO { public uint cbStruct; public string path; public IntPtr hFile, pgKnownSubject; }
    [StructLayout(LayoutKind.Sequential)]
    struct WINTRUST_DATA
    {
        public uint cbStruct; public IntPtr pPolicyCallbackData, pSIPClientData; public uint dwUIChoice, fdwRevocationChecks, dwUnionChoice;
        public IntPtr pFile; public uint dwStateAction; public IntPtr hWVTStateData, pwszURLReference; public uint dwProvFlags, dwUIContext; public IntPtr pSignatureSettings;
    }

    /// <summary>The file has a valid Authenticode signature and its signer is <paramref name="publisher"/>.</summary>
    public static bool SignedBy(string path, string publisher)
    {
        var fi = new WINTRUST_FILE_INFO { cbStruct = (uint)Marshal.SizeOf<WINTRUST_FILE_INFO>(), path = path };
        var pFile = Marshal.AllocHGlobal(Marshal.SizeOf<WINTRUST_FILE_INFO>());
        try
        {
            Marshal.StructureToPtr(fi, pFile, false);
            var data = new WINTRUST_DATA { cbStruct = (uint)Marshal.SizeOf<WINTRUST_DATA>(), dwUIChoice = 2 /* none */,
                                           fdwRevocationChecks = 0, dwUnionChoice = 1 /* file */, pFile = pFile };
            var action = new Guid("00AAC56B-CD44-11d0-8CC2-00C04FC295EE");   // WINTRUST_ACTION_GENERIC_VERIFY_V2
            if (WinVerifyTrust(IntPtr.Zero, ref action, ref data) != 0) return false;
            var cert = new X509Certificate2(X509Certificate.CreateFromSignedFile(path));
            return cert.Subject.Contains($"O={publisher}", StringComparison.OrdinalIgnoreCase);
        }
        catch (Exception) { return false; }
        finally { Marshal.FreeHGlobal(pFile); }
    }

    [DllImport("user32.dll")] static extern int GetSystemMetrics(int i);
    public static (int W, int H, int Touch) Screen() => (GetSystemMetrics(0), GetSystemMetrics(1), GetSystemMetrics(95));
}

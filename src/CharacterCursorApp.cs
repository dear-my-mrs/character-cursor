using System;
using System.Collections;
using System.Collections.Generic;
using System.ComponentModel;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.IO.Compression;
using System.Net;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Input;
using System.Windows.Interop;
using System.Windows.Markup;
using System.Windows.Media;
using System.Windows.Media.Effects;
using System.Windows.Media.Imaging;
using System.Windows.Shapes;
using System.Windows.Shell;
using Microsoft.Win32;
using MeowCursor;

[assembly: AssemblyTitle("Character Cursor")]
[assembly: AssemblyProduct("Character Cursor (Kuromi & My Melody Edition)")]
[assembly: AssemblyVersion("1.0.2.0")]
[assembly: AssemblyFileVersion("1.0.2.0")]

namespace MeowCursorHig
{
    internal static class HigBoot
    {
        private static Assembly coreAsm;

        [STAThread]
        public static int Main(string[] args)
        {
            AppDomain.CurrentDomain.AssemblyResolve += ResolveCore;
            try
            {
                return CallRun(args);
            }
            catch (Exception ex)
            {
                if (args.Length == 2 && args[0] == "--render-hig-shots")
                {
                    Directory.CreateDirectory(args[1]);
                    File.WriteAllText(System.IO.Path.Combine(args[1], "err.txt"), ex.ToString());
                }
                return 1;
            }
        }

        [System.Runtime.CompilerServices.MethodImpl(System.Runtime.CompilerServices.MethodImplOptions.NoInlining)]
        private static int CallRun(string[] args)
        {
            return HigProgram.Run(args);
        }

        private static Assembly ResolveCore(object sender, ResolveEventArgs e)
        {
            if (e.Name != null && (e.Name.StartsWith("MeowCursorCore") || e.Name.StartsWith("TheThingCursor")))
            {
                if (coreAsm != null) return coreAsm;
                using (Stream gz = Assembly.GetExecutingAssembly().GetManifestResourceStream("MeowCore.dll.gz"))
                using (var decomp = new GZipStream(gz, CompressionMode.Decompress))
                using (var ms = new MemoryStream(18010000))
                {
                    byte[] tmp = new byte[65536];
                    int n;
                    while ((n = decomp.Read(tmp, 0, tmp.Length)) > 0)
                        ms.Write(tmp, 0, n);
                    coreAsm = Assembly.Load(ms.ToArray());
                    return coreAsm;
                }
            }
            return null;
        }
    }

    internal sealed class HigPrefs
    {
        public const string DefaultRepo = "dear-my-mrs/character-cursor";
        public const string CurrentVersion = "1.0.2";

        public bool Korean = true;
        public bool Dark = false;
        public bool FullscreenFixMigrated = false;
        public string Repo = DefaultRepo;
        public string LatestTag = "";
        public string LatestUrl = "";
        public string LatestAssetUrl = "";
        public string LatestAssetName = "";
        public string UpdateStateKo = "최신 버전 (v" + CurrentVersion + ") · GitHub 자동 업데이트 연결됨";
        public string UpdateStateEn = "Up to date (v" + CurrentVersion + ") · Connected to GitHub Releases";
        public bool IsUpdating = false;

        public static string AppDir
        {
            get
            {
                return System.IO.Path.Combine(
                    Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData),
                    "CharacterCursor");
            }
        }

        public static string SettingsFilePath
        {
            get { return System.IO.Path.Combine(AppDir, "settings.ini"); }
        }

        public static string PrefsPath
        {
            get { return System.IO.Path.Combine(AppDir, "hig_ui.ini"); }
        }

        public static HigPrefs Load()
        {
            var p = new HigPrefs();
            try
            {
                string fp = PrefsPath;
                if (File.Exists(fp))
                {
                    foreach (string raw in File.ReadAllLines(fp))
                    {
                        int eq = raw.IndexOf('=');
                        if (eq <= 0) continue;
                        string k = raw.Substring(0, eq).Trim();
                        string v = raw.Substring(eq + 1).Trim();
                        bool b;
                        if (k == "korean" && bool.TryParse(v, out b)) p.Korean = b;
                        else if (k == "dark" && bool.TryParse(v, out b)) p.Dark = b;
                        else if (k == "fullscreen_fix_migrated" && bool.TryParse(v, out b)) p.FullscreenFixMigrated = b;
                        else if (k == "repo" && !string.IsNullOrWhiteSpace(v)) p.Repo = v;
                    }
                }
            }
            catch { }
            return p;
        }

        public void Save()
        {
            try
            {
                string fp = PrefsPath;
                Directory.CreateDirectory(System.IO.Path.GetDirectoryName(fp));
                string content = "korean=" + Korean + "\r\ndark=" + Dark + "\r\nfullscreen_fix_migrated=" + FullscreenFixMigrated + "\r\nrepo=" + Repo + "\r\n";
                File.WriteAllText(fp, content);
            }
            catch { }
        }

        public string T(string ko, string en)
        {
            return Korean ? ko : en;
        }

        public string RepoReleasesUrl
        {
            get
            {
                string r = string.IsNullOrWhiteSpace(Repo) ? DefaultRepo : Repo.Trim();
                return "https://github.com/" + r + "/releases";
            }
        }

        public string RepoHomeUrl
        {
            get
            {
                string r = string.IsNullOrWhiteSpace(Repo) ? DefaultRepo : Repo.Trim();
                return "https://github.com/" + r;
            }
        }
    }

    internal static class HigGitHubUpdater
    {
        public static void CheckAsync(HigPrefs prefs, bool manual, Action onStateChanged)
        {
            if (prefs.IsUpdating) return;
            string repo = string.IsNullOrWhiteSpace(prefs.Repo) ? HigPrefs.DefaultRepo : prefs.Repo.Trim();
            if (!repo.Contains("/")) return;

            if (manual)
            {
                prefs.UpdateStateKo = "GitHub에서 최신 버전을 확인하는 중…";
                prefs.UpdateStateEn = "Checking GitHub Releases for updates…";
                if (onStateChanged != null) onStateChanged();
            }

            ThreadPool.QueueUserWorkItem(_ =>
            {
                try
                {
                    ServicePointManager.SecurityProtocol |= (SecurityProtocolType)3072; // TLS 1.2
                    string apiUrl = "https://api.github.com/repos/" + repo + "/releases/latest";
                    var req = (HttpWebRequest)WebRequest.Create(apiUrl);
                    req.UserAgent = "CharacterCursor-Updater/" + HigPrefs.CurrentVersion;
                    req.Accept = "application/vnd.github+json";
                    req.Timeout = 8000;

                    string json;
                    using (var resp = req.GetResponse())
                    using (var sr = new StreamReader(resp.GetResponseStream(), Encoding.UTF8))
                    {
                        json = sr.ReadToEnd();
                    }

                    string tag = ExtractJsonString(json, "tag_name");
                    string htmlUrl = ExtractJsonString(json, "html_url");
                    string assetName, assetUrl;
                    FindBestAsset(json, out assetName, out assetUrl);

                    if (!string.IsNullOrEmpty(tag) && IsNewer(tag, HigPrefs.CurrentVersion))
                    {
                        string cleanVer = tag.TrimStart('v', 'V');
                        prefs.LatestTag = cleanVer;
                        prefs.LatestUrl = string.IsNullOrEmpty(htmlUrl)
                            ? ("https://github.com/" + repo + "/releases/latest")
                            : htmlUrl;
                        prefs.LatestAssetName = assetName;
                        prefs.LatestAssetUrl = assetUrl;
                        prefs.UpdateStateKo = "새 버전 v" + cleanVer + " 출시! '지금 업데이트'를 누르면 앱 안에서 자동 설치됩니다.";
                        prefs.UpdateStateEn = "New version v" + cleanVer + " available! Click 'Update Now' to install automatically.";
                    }
                    else
                    {
                        prefs.LatestTag = "";
                        prefs.LatestAssetUrl = "";
                        prefs.UpdateStateKo = "현재 최신 버전(v" + HigPrefs.CurrentVersion + ")을 사용 중입니다.";
                        prefs.UpdateStateEn = "You're up to date (v" + HigPrefs.CurrentVersion + ").";
                    }
                }
                catch
                {
                    if (manual)
                    {
                        prefs.UpdateStateKo = "업데이트 서버에 연결할 수 없습니다. 인터넷 연결 또는 GitHub 릴리즈를 확인해 주세요.";
                        prefs.UpdateStateEn = "Could not reach GitHub Releases. Please check your connection.";
                    }
                }
                if (onStateChanged != null) onStateChanged();
            });
        }

        public static void DownloadAndApplyAsync(HigPrefs prefs, Action onStateChanged, Action onReadyToQuit)
        {
            if (prefs.IsUpdating) return;
            if (string.IsNullOrEmpty(prefs.LatestAssetUrl))
            {
                if (!string.IsNullOrEmpty(prefs.LatestUrl))
                    HigProgram.OpenUrl(prefs.LatestUrl);
                else
                    HigProgram.OpenUrl(prefs.RepoReleasesUrl);
                return;
            }

            prefs.IsUpdating = true;
            prefs.UpdateStateKo = "업데이트 다운로드 준비 중… 0%";
            prefs.UpdateStateEn = "Preparing update download… 0%";
            if (onStateChanged != null) onStateChanged();

            ThreadPool.QueueUserWorkItem(_ =>
            {
                string curExe = Assembly.GetEntryAssembly().Location;
                string newExe = curExe + ".new";
                string tmpDownload = curExe + ".download";
                try
                {
                    ServicePointManager.SecurityProtocol |= (SecurityProtocolType)3072;
                    var req = (HttpWebRequest)WebRequest.Create(prefs.LatestAssetUrl);
                    req.UserAgent = "CharacterCursor-Updater/" + HigPrefs.CurrentVersion;
                    req.AllowAutoRedirect = true;
                    req.Timeout = 20000;

                    using (var resp = req.GetResponse())
                    using (var net = resp.GetResponseStream())
                    using (var fs = new FileStream(tmpDownload, FileMode.Create, FileAccess.Write, FileShare.None))
                    {
                        long total = resp.ContentLength;
                        byte[] buf = new byte[65536];
                        long readTotal = 0;
                        int lastPct = -1;
                        int n;
                        while ((n = net.Read(buf, 0, buf.Length)) > 0)
                        {
                            fs.Write(buf, 0, n);
                            readTotal += n;
                            if (total > 0)
                            {
                                int pct = (int)Math.Min(99L, (readTotal * 100L) / total);
                                if (pct != lastPct)
                                {
                                    lastPct = pct;
                                    prefs.UpdateStateKo = "새 버전 다운로드 중… " + pct + "%";
                                    prefs.UpdateStateEn = "Downloading update… " + pct + "%";
                                    if (onStateChanged != null) onStateChanged();
                                }
                            }
                        }
                    }

                    bool isZip = prefs.LatestAssetName != null &&
                                 prefs.LatestAssetName.EndsWith(".zip", StringComparison.OrdinalIgnoreCase);
                    if (isZip)
                    {
                        bool extracted = false;
                        using (var fs = new FileStream(tmpDownload, FileMode.Open, FileAccess.Read))
                        using (var za = new ZipArchive(fs, ZipArchiveMode.Read))
                        {
                            foreach (ZipArchiveEntry entry in za.Entries)
                            {
                                if (entry.FullName.EndsWith(".exe", StringComparison.OrdinalIgnoreCase))
                                {
                                    using (Stream es = entry.Open())
                                    using (var outFs = new FileStream(newExe, FileMode.Create, FileAccess.Write))
                                    {
                                        es.CopyTo(outFs);
                                    }
                                    extracted = true;
                                    break;
                                }
                            }
                        }
                        try { File.Delete(tmpDownload); } catch { }
                        if (!extracted) throw new InvalidDataException("ZIP inside release did not contain an .exe file.");
                    }
                    else
                    {
                        if (File.Exists(newExe)) File.Delete(newExe);
                        File.Move(tmpDownload, newExe);
                    }

                    // PE header sanity check ('M','Z' and > 500 KB)
                    var fi = new FileInfo(newExe);
                    if (!fi.Exists || fi.Length < 500000)
                        throw new InvalidDataException("Downloaded update binary is incomplete.");
                    byte[] hdr = new byte[2];
                    using (var checkFs = new FileStream(newExe, FileMode.Open, FileAccess.Read))
                    {
                        checkFs.Read(hdr, 0, 2);
                    }
                    if (hdr[0] != 0x4D || hdr[1] != 0x5A)
                        throw new InvalidDataException("Downloaded file is not a valid Windows executable.");

                    prefs.UpdateStateKo = "설치 및 재시작 중…";
                    prefs.UpdateStateEn = "Installing and restarting…";
                    if (onStateChanged != null) onStateChanged();

                    // Spawn Unicode-safe hidden PowerShell self-replacer using Win32 EnvironmentVariables
                    var psi = new ProcessStartInfo(
                        "powershell.exe",
                        "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -Command \"" +
                        "try { Wait-Process -Id ([int]$env:CC_PID) -Timeout 15 -ErrorAction SilentlyContinue } catch {}; " +
                        "for ($i = 0; $i -lt 25; $i++) { try { Move-Item -LiteralPath $env:CC_NEW -Destination $env:CC_CUR -Force -ErrorAction Stop; break } catch { Start-Sleep -Milliseconds 250 } }; " +
                        "Start-Process -FilePath $env:CC_CUR\"")
                    {
                        UseShellExecute = false,
                        CreateNoWindow = true
                    };
                    psi.EnvironmentVariables["CC_PID"] = Process.GetCurrentProcess().Id.ToString(CultureInfo.InvariantCulture);
                    psi.EnvironmentVariables["CC_CUR"] = curExe;
                    psi.EnvironmentVariables["CC_NEW"] = newExe;
                    Process.Start(psi);

                    if (onReadyToQuit != null) onReadyToQuit();
                }
                catch
                {
                    try { if (File.Exists(tmpDownload)) File.Delete(tmpDownload); } catch { }
                    try { if (File.Exists(newExe)) File.Delete(newExe); } catch { }
                    prefs.IsUpdating = false;
                    prefs.UpdateStateKo = "자동 다운로드에 실패했습니다. GitHub 페이지를 열어 직접 내려받을 수 있습니다.";
                    prefs.UpdateStateEn = "Auto-update failed. Click GitHub to download manually.";
                    if (onStateChanged != null) onStateChanged();
                }
            });
        }

        private static void FindBestAsset(string json, out string bestName, out string bestUrl)
        {
            bestName = "";
            bestUrl = "";
            string exeName = "", exeUrl = "";
            string zipName = "", zipUrl = "";

            int pos = 0;
            while (true)
            {
                int idx = json.IndexOf("\"browser_download_url\"", pos, StringComparison.Ordinal);
                if (idx < 0) break;
                string url = ExtractJsonStringAt(json, "browser_download_url", idx);
                // Look slightly backward for asset "name"
                int backStart = Math.Max(0, idx - 600);
                string chunk = json.Substring(backStart, idx - backStart);
                int namePos = chunk.LastIndexOf("\"name\"", StringComparison.Ordinal);
                string name = (namePos >= 0) ? ExtractJsonStringAt(chunk, "name", namePos) : System.IO.Path.GetFileName(url);

                if (!string.IsNullOrEmpty(url))
                {
                    if (url.EndsWith(".exe", StringComparison.OrdinalIgnoreCase) && string.IsNullOrEmpty(exeUrl))
                    {
                        exeName = name;
                        exeUrl = url;
                    }
                    else if (url.EndsWith(".zip", StringComparison.OrdinalIgnoreCase) && string.IsNullOrEmpty(zipUrl))
                    {
                        zipName = name;
                        zipUrl = url;
                    }
                }
                pos = idx + 22;
            }

            if (!string.IsNullOrEmpty(exeUrl))
            {
                bestName = exeName;
                bestUrl = exeUrl;
            }
            else if (!string.IsNullOrEmpty(zipUrl))
            {
                bestName = zipName;
                bestUrl = zipUrl;
            }
        }

        private static string ExtractJsonString(string json, string key)
        {
            return ExtractJsonStringAt(json, key, 0);
        }

        private static string ExtractJsonStringAt(string json, string key, int startIndex)
        {
            string pat = "\"" + key + "\"";
            int i = json.IndexOf(pat, startIndex, StringComparison.Ordinal);
            if (i < 0) return "";
            int colon = json.IndexOf(':', i + pat.Length);
            if (colon < 0) return "";
            int q1 = json.IndexOf('"', colon + 1);
            if (q1 < 0) return "";
            var sb = new StringBuilder();
            for (int k = q1 + 1; k < json.Length; k++)
            {
                char c = json[k];
                if (c == '\\' && k + 1 < json.Length)
                {
                    k++;
                    sb.Append(json[k]);
                }
                else if (c == '"')
                {
                    break;
                }
                else
                {
                    sb.Append(c);
                }
            }
            return sb.ToString();
        }

        public static bool IsNewer(string remoteVer, string localVer)
        {
            int[] r = ParseTuple(remoteVer);
            int[] l = ParseTuple(localVer);
            int len = Math.Max(r.Length, l.Length);
            for (int i = 0; i < len; i++)
            {
                int rv = (i < r.Length) ? r[i] : 0;
                int lv = (i < l.Length) ? l[i] : 0;
                if (rv != lv) return rv > lv;
            }
            return false;
        }

        private static int[] ParseTuple(string v)
        {
            string clean = (v ?? "").Trim().TrimStart('v', 'V');
            int dash = clean.IndexOf('-');
            if (dash > 0) clean = clean.Substring(0, dash);
            string[] parts = clean.Split('.');
            var res = new int[parts.Length];
            for (int i = 0; i < parts.Length; i++) int.TryParse(parts[i], out res[i]);
            return res;
        }
    }

    internal static class CustomVoices
    {
        public static void InstallInto(Voice voice)
        {
            if (voice == null || voice.sounds == null) return;
            using (Stream st = Assembly.GetExecutingAssembly().GetManifestResourceStream("voices.bin"))
            {
                if (st == null) return;
                using (var br = new BinaryReader(st, Encoding.ASCII))
                {
                    int count = br.ReadUInt16();
                    for (int i = 0; i < count; i++)
                    {
                        int keyLen = br.ReadByte();
                        string key = Encoding.ASCII.GetString(br.ReadBytes(keyLen));
                        int wavLen = br.ReadInt32();
                        byte[] wav = br.ReadBytes(wavLen);
                        List<byte[]> bucket;
                        if (!voice.sounds.TryGetValue(key, out bucket))
                        {
                            bucket = new List<byte[]>();
                            voice.sounds[key] = bucket;
                        }
                        bucket.Add(wav);
                    }
                }
            }
        }
    }

    /// <summary>
    /// Dedicated Kuromi & My Melody Toy Set drawn via GDI+ on both the desktop overlay and settings UI.
    /// Matches MeowCursor.Toys anchor & scale contracts (ground contact at (x, y), unit size u).
    /// </summary>
    internal static class CustomToys
    {
        private static readonly System.Drawing.Color InkCol = System.Drawing.Color.FromArgb(43, 29, 34);
        private static readonly System.Drawing.Color CharcoalPlum = System.Drawing.Color.FromArgb(52, 41, 61);
        private static readonly System.Drawing.Color CharcoalHi = System.Drawing.Color.FromArgb(78, 63, 92);
        private static readonly System.Drawing.Color KuromiPink = System.Drawing.Color.FromArgb(255, 148, 194);
        private static readonly System.Drawing.Color MelodyPink = System.Drawing.Color.FromArgb(255, 174, 208);
        private static readonly System.Drawing.Color SoftPink = System.Drawing.Color.FromArgb(255, 214, 232);
        private static readonly System.Drawing.Color BakuPurple = System.Drawing.Color.FromArgb(185, 146, 234);
        private static readonly System.Drawing.Color BakuLight = System.Drawing.Color.FromArgb(221, 198, 250);
        private static readonly System.Drawing.Color CreamWhite = System.Drawing.Color.FromArgb(255, 251, 248);
        private static readonly System.Drawing.Color GoldKey = System.Drawing.Color.FromArgb(255, 212, 84);

        public static void InstallHook()
        {
            Program.ToyHook = OnHookInvoke;
        }

        private static void OnHookInvoke()
        {
            object[] args = Program.ToyArgs as object[];
            if (args == null || args.Length < 6) return;
            var g = args[0] as System.Drawing.Graphics;
            if (g == null) return;
            int packed = (int)args[1];
            Toy toy = (Toy)(packed & 7);
            bool front = (packed & 8) != 0;
            bool left = (packed & 16) != 0;
            float x = (float)args[2];
            float y = (float)args[3];
            float u = (float)args[4];
            double turn = (double)args[5];

            Draw(g, toy, x, y, u, turn, front, left);
        }

        public static void Draw(System.Drawing.Graphics g, Toy toy, float x, float y, float u, double turn, bool front, bool left)
        {
            g.SmoothingMode = System.Drawing.Drawing2D.SmoothingMode.AntiAlias;
            switch (toy)
            {
                case Toy.Yarn:
                    if (!front) DrawSkullRibbonBall(g, x, y, u, turn);
                    break;
                case Toy.Mouse:
                    if (!front) DrawWindUpBaku(g, x, y, u, turn, left);
                    break;
                case Toy.Butterfly:
                    if (!front) DrawHeartButterfly(g, x, y, u, turn);
                    break;
                case Toy.Box:
                    DrawRibbonGiftBox(g, x, y, u, front);
                    break;
                case Toy.Cushion:
                    if (!front) DrawLaceHeartCushion(g, x, y, u);
                    break;
            }
        }

        private static void DrawStickerPath(System.Drawing.Graphics g, System.Drawing.Drawing2D.GraphicsPath path, System.Drawing.Color fill, float u, bool outerHalo)
        {
            if (outerHalo)
            {
                using (var halo = new System.Drawing.Pen(System.Drawing.Color.White, Math.Max(2f, 0.058f * u)))
                {
                    halo.LineJoin = System.Drawing.Drawing2D.LineJoin.Round;
                    halo.StartCap = System.Drawing.Drawing2D.LineCap.Round;
                    halo.EndCap = System.Drawing.Drawing2D.LineCap.Round;
                    g.DrawPath(halo, path);
                }
            }
            using (var br = new System.Drawing.SolidBrush(fill))
            {
                g.FillPath(br, path);
            }
            using (var ink = new System.Drawing.Pen(InkCol, Math.Max(1.2f, 0.022f * u)))
            {
                ink.LineJoin = System.Drawing.Drawing2D.LineJoin.Round;
                ink.StartCap = System.Drawing.Drawing2D.LineCap.Round;
                ink.EndCap = System.Drawing.Drawing2D.LineCap.Round;
                g.DrawPath(ink, path);
            }
        }

        private static void DrawGroundShadow(System.Drawing.Graphics g, float cx, float cy, float w, float h)
        {
            using (var sh = new System.Drawing.SolidBrush(System.Drawing.Color.FromArgb(34, 24, 16, 36)))
            {
                g.FillEllipse(sh, cx - w * 0.5f, cy - h * 0.5f, w, h);
            }
        }

        // 0: Yarn -> Kuromi & My Melody Skull Ribbon Plush Ball (r = 0.165 * u)
        private static void DrawSkullRibbonBall(System.Drawing.Graphics g, float x, float y, float u, double turn)
        {
            float r = 0.168f * u;
            float cx = x;
            float cy = y - r;
            DrawGroundShadow(g, x, y + 0.01f * u, 0.38f * u, 0.12f * u);

            // Trailing satin ribbon tail on the ground
            float wave = (float)Math.Sin(turn * 2.0) * 0.025f * u;
            using (var tail = new System.Drawing.Drawing2D.GraphicsPath())
            {
                tail.AddBezier(
                    cx + r * 0.65f, y - 0.035f * u,
                    cx + r * 1.15f, y - 0.06f * u + wave,
                    cx + r * 1.45f, y + 0.015f * u - wave,
                    cx + r * 1.82f, y - 0.02f * u);
                using (var halo = new System.Drawing.Pen(System.Drawing.Color.White, Math.Max(2.5f, 0.072f * u)) { StartCap = System.Drawing.Drawing2D.LineCap.Round, EndCap = System.Drawing.Drawing2D.LineCap.Round })
                using (var ribInk = new System.Drawing.Pen(InkCol, Math.Max(1.8f, 0.048f * u)) { StartCap = System.Drawing.Drawing2D.LineCap.Round, EndCap = System.Drawing.Drawing2D.LineCap.Round })
                using (var ribFill = new System.Drawing.Pen(KuromiPink, Math.Max(1.2f, 0.028f * u)) { StartCap = System.Drawing.Drawing2D.LineCap.Round, EndCap = System.Drawing.Drawing2D.LineCap.Round })
                {
                    g.DrawPath(halo, tail);
                    g.DrawPath(ribInk, tail);
                    g.DrawPath(ribFill, tail);
                }
            }

            // Main charcoal-plum plush sphere with white sticker halo
            using (var ball = new System.Drawing.Drawing2D.GraphicsPath())
            {
                ball.AddEllipse(cx - r, cy - r, r * 2f, r * 2f);
                DrawStickerPath(g, ball, CharcoalPlum, u, true);
            }

            // Soft top-left sheen + clipped rotating pastel-pink ribbon bands
            var oldClip = g.Clip;
            using (var clipPath = new System.Drawing.Drawing2D.GraphicsPath())
            {
                clipPath.AddEllipse(cx - r * 0.94f, cy - r * 0.94f, r * 1.88f, r * 1.88f);
                g.SetClip(clipPath);

                using (var sheen = new System.Drawing.SolidBrush(CharcoalHi))
                {
                    g.FillEllipse(sheen, cx - r * 0.82f, cy - r * 0.85f, r * 1.35f, r * 1.15f);
                }

                float angDeg = (float)(turn * 180.0 / Math.PI);
                var st = g.Save();
                g.TranslateTransform(cx, cy);
                g.RotateTransform(angDeg);

                using (var bandPen = new System.Drawing.Pen(MelodyPink, Math.Max(2f, 0.052f * u)))
                using (var bandEdge = new System.Drawing.Pen(InkCol, Math.Max(2.6f, 0.074f * u)))
                {
                    g.DrawArc(bandEdge, -r * 1.15f, -r * 0.52f, r * 2.3f, r * 1.04f, 0f, 360f);
                    g.DrawArc(bandPen, -r * 1.15f, -r * 0.52f, r * 2.3f, r * 1.04f, 0f, 360f);
                    g.DrawArc(bandEdge, -r * 0.52f, -r * 1.15f, r * 1.04f, r * 2.3f, 0f, 360f);
                    g.DrawArc(bandPen, -r * 0.52f, -r * 1.15f, r * 1.04f, r * 2.3f, 0f, 360f);
                }

                // Mini Kuromi pink skull emblem in center
                float sr = r * 0.44f;
                using (var sk = new System.Drawing.Drawing2D.GraphicsPath())
                {
                    sk.AddEllipse(-sr, -sr * 0.92f, sr * 2f, sr * 1.65f);
                    sk.AddRectangle(new System.Drawing.RectangleF(-sr * 0.48f, sr * 0.35f, sr * 0.96f, sr * 0.52f));
                    using (var skFill = new System.Drawing.SolidBrush(SoftPink))
                    using (var skPen = new System.Drawing.Pen(InkCol, Math.Max(1f, 0.018f * u)) { LineJoin = System.Drawing.Drawing2D.LineJoin.Round })
                    {
                        g.FillPath(skFill, sk);
                        g.DrawPath(skPen, sk);
                    }
                }
                using (var eyeBr = new System.Drawing.SolidBrush(InkCol))
                {
                    g.FillEllipse(eyeBr, -sr * 0.58f, -sr * 0.22f, sr * 0.42f, sr * 0.52f);
                    g.FillEllipse(eyeBr, sr * 0.16f, -sr * 0.22f, sr * 0.42f, sr * 0.52f);
                }

                g.Restore(st);
            }
            g.Clip = oldClip;

            // Re-stroke crisp outer ball ring
            using (var ring = new System.Drawing.Pen(InkCol, Math.Max(1.2f, 0.022f * u)))
            {
                g.DrawEllipse(ring, cx - r, cy - r, r * 2f, r * 2f);
            }
        }

        // 1: Mouse -> Wind-up Baku Plush (Kuromi's lavender tapir sidekick!)
        private static void DrawWindUpBaku(System.Drawing.Graphics g, float x, float y, float u, double turn, bool left)
        {
            DrawGroundShadow(g, x, y + 0.012f * u, 0.46f * u, 0.12f * u);
            var st = g.Save();
            g.TranslateTransform(x, y);
            if (!left) g.ScaleTransform(-1f, 1f); // Nose at -X faces left when left==true, right when left==false

            // Golden wind-up key on Baku's back (+0.07u, -0.21u)
            float keySquash = 0.28f + 0.72f * (float)Math.Abs(Math.Cos(turn * 6.0));
            using (var keyPath = new System.Drawing.Drawing2D.GraphicsPath())
            {
                float kx = 0.075f * u, ky = -0.205f * u;
                keyPath.AddLine(kx - 0.015f * u, ky + 0.04f * u, kx + 0.01f * u, ky - 0.015f * u);
                float kw = 0.052f * u * keySquash;
                keyPath.AddEllipse(kx - kw, ky - 0.068f * u, kw * 2f, 0.055f * u);
                DrawStickerPath(g, keyPath, GoldKey, u, true);
            }

            // Little curly tail at +0.21u
            using (var tailP = new System.Drawing.Drawing2D.GraphicsPath())
            {
                tailP.AddEllipse(0.18f * u, -0.115f * u, 0.075f * u, 0.065f * u);
                DrawStickerPath(g, tailP, BakuPurple, u, true);
            }

            // Plump chibi Baku plush body + curved tapir trunk snout at -0.25u
            using (var bodyP = new System.Drawing.Drawing2D.GraphicsPath())
            {
                bodyP.StartFigure();
                bodyP.AddBezier(
                    -0.255f * u, -0.048f * u,   // cute curved trunk tip
                    -0.265f * u, -0.145f * u,
                    -0.175f * u, -0.218f * u,
                    -0.035f * u, -0.212f * u);  // forehead/crown
                bodyP.AddBezier(
                    -0.035f * u, -0.212f * u,
                    0.135f * u, -0.208f * u,
                    0.225f * u, -0.135f * u,
                    0.205f * u, -0.022f * u);   // plump rump
                bodyP.AddBezier(
                    0.205f * u, -0.022f * u,
                    0.165f * u, 0.016f * u,
                    -0.125f * u, 0.016f * u,
                    -0.195f * u, -0.015f * u);  // flat plush belly
                bodyP.AddBezier(
                    -0.195f * u, -0.015f * u,
                    -0.235f * u, -0.012f * u,
                    -0.252f * u, -0.022f * u,
                    -0.255f * u, -0.048f * u);
                bodyP.CloseFigure();
                DrawStickerPath(g, bodyP, BakuPurple, u, true);
            }

            // Soft cream belly patch & top highlight
            using (var tummy = new System.Drawing.SolidBrush(CreamWhite))
            using (var hi = new System.Drawing.SolidBrush(BakuLight))
            {
                g.FillEllipse(hi, -0.13f * u, -0.19f * u, 0.22f * u, 0.08f * u);
                g.FillEllipse(tummy, -0.09f * u, -0.078f * u, 0.21f * u, 0.078f * u);
            }

            // Cute little stubby paws
            using (var pawP = new System.Drawing.Drawing2D.GraphicsPath())
            {
                pawP.AddEllipse(-0.135f * u, -0.028f * u, 0.068f * u, 0.042f * u);
                pawP.AddEllipse(0.065f * u, -0.028f * u, 0.072f * u, 0.042f * u);
                DrawStickerPath(g, pawP, BakuLight, u, false);
            }

            // Droopy tapir ear with pink inner lining
            using (var earP = new System.Drawing.Drawing2D.GraphicsPath())
            {
                earP.AddEllipse(-0.078f * u, -0.195f * u, 0.082f * u, 0.112f * u);
                DrawStickerPath(g, earP, CharcoalPlum, u, false);
            }
            using (var innerEar = new System.Drawing.SolidBrush(KuromiPink))
            {
                g.FillEllipse(innerEar, -0.06f * u, -0.172f * u, 0.045f * u, 0.068f * u);
            }

            // Glossy dark eye + white catchlight + rosy cheek
            using (var blush = new System.Drawing.SolidBrush(System.Drawing.Color.FromArgb(170, 255, 130, 180)))
            using (var eyeBr = new System.Drawing.SolidBrush(InkCol))
            using (var spBr = new System.Drawing.SolidBrush(System.Drawing.Color.White))
            {
                g.FillEllipse(blush, -0.165f * u, -0.092f * u, 0.052f * u, 0.032f * u);
                g.FillEllipse(eyeBr, -0.172f * u, -0.138f * u, 0.042f * u, 0.048f * u);
                g.FillEllipse(spBr, -0.164f * u, -0.132f * u, 0.016f * u, 0.016f * u);
            }

            g.Restore(st);
        }

        // 2: Butterfly -> Heart-Ribbon Butterfly hovering around (x, y - 0.62 * u)
        private static void DrawHeartButterfly(System.Drawing.Graphics g, float x, float y, float u, double turn)
        {
            DrawGroundShadow(g, x, y, 0.20f * u, 0.06f * u);
            float cy = y - 0.62f * u + (float)Math.Sin(turn * 4.0) * 0.025f * u;
            float flap = 0.36f + 0.64f * (float)Math.Abs(Math.Sin(turn * 7.0));

            var st = g.Save();
            g.TranslateTransform(x, cy);

            // Curled ribbon antennae
            using (var antPenHalo = new System.Drawing.Pen(System.Drawing.Color.White, Math.Max(2f, 0.045f * u)) { StartCap = System.Drawing.Drawing2D.LineCap.Round, EndCap = System.Drawing.Drawing2D.LineCap.Round })
            using (var antPen = new System.Drawing.Pen(InkCol, Math.Max(1.2f, 0.02f * u)) { StartCap = System.Drawing.Drawing2D.LineCap.Round, EndCap = System.Drawing.Drawing2D.LineCap.Round })
            {
                g.DrawBezier(antPenHalo, 0f, -0.055f * u, -0.015f * u, -0.115f * u, -0.055f * u, -0.135f * u, -0.045f * u, -0.105f * u);
                g.DrawBezier(antPenHalo, 0f, -0.055f * u, 0.015f * u, -0.115f * u, 0.055f * u, -0.135f * u, 0.045f * u, -0.105f * u);
                g.DrawBezier(antPen, 0f, -0.055f * u, -0.015f * u, -0.115f * u, -0.055f * u, -0.135f * u, -0.045f * u, -0.105f * u);
                g.DrawBezier(antPen, 0f, -0.055f * u, 0.015f * u, -0.115f * u, 0.055f * u, -0.135f * u, 0.045f * u, -0.105f * u);
            }

            // Lower lavender ribbon wings
            float lw = 0.125f * u * flap;
            using (var lowWings = new System.Drawing.Drawing2D.GraphicsPath())
            {
                lowWings.AddEllipse(-lw - 0.01f * u, -0.005f * u, lw, 0.095f * u);
                lowWings.AddEllipse(0.01f * u, -0.005f * u, lw, 0.095f * u);
                DrawStickerPath(g, lowWings, BakuPurple, u, true);
            }

            // Upper strawberry-pink heart-bow wings
            float uw = 0.165f * u * flap;
            using (var upWings = new System.Drawing.Drawing2D.GraphicsPath())
            {
                upWings.AddEllipse(-uw - 0.008f * u, -0.095f * u, uw, 0.122f * u);
                upWings.AddEllipse(0.008f * u, -0.095f * u, uw, 0.122f * u);
                DrawStickerPath(g, upWings, KuromiPink, u, true);
            }

            // Lace pearl dots on upper wings
            if (flap > 0.52f)
            {
                using (var dotBr = new System.Drawing.SolidBrush(CreamWhite))
                {
                    float dx = uw * 0.58f;
                    float dr = 0.018f * u;
                    g.FillEllipse(dotBr, -dx - dr, -0.048f * u - dr, dr * 2f, dr * 2f);
                    g.FillEllipse(dotBr, dx - dr, -0.048f * u - dr, dr * 2f, dr * 2f);
                }
            }

            // Dainty charcoal-plum butterfly body + pink heart knot
            using (var bodyP = new System.Drawing.Drawing2D.GraphicsPath())
            {
                bodyP.AddEllipse(-0.022f * u, -0.072f * u, 0.044f * u, 0.148f * u);
                DrawStickerPath(g, bodyP, CharcoalPlum, u, false);
            }
            using (var knotBr = new System.Drawing.SolidBrush(SoftPink))
            {
                g.FillEllipse(knotBr, -0.024f * u, -0.024f * u, 0.048f * u, 0.044f * u);
            }

            g.Restore(st);
        }

        // 3: Box -> Two-layer Ribbon Gift Box (front==false: back wall & open flaps; front==true: striped front wall & bow)
        private static void DrawRibbonGiftBox(System.Drawing.Graphics g, float x, float y, float u, bool front)
        {
            float hw = 0.43f * u;
            float topY = y - 0.36f * u;
            float botY = y + 0.12f * u;
            float backTopY = y - 0.47f * u;

            if (!front)
            {
                DrawGroundShadow(g, x, y + 0.105f * u, 1.02f * u, 0.23f * u);

                // Open pastel-pink & lavender gift flaps angled outward at top
                using (var flaps = new System.Drawing.Drawing2D.GraphicsPath())
                {
                    // Back flap
                    flaps.AddPolygon(new[]
                    {
                        new System.Drawing.PointF(x - hw * 0.96f, backTopY),
                        new System.Drawing.PointF(x - hw * 0.84f, y - 0.545f * u),
                        new System.Drawing.PointF(x + hw * 0.84f, y - 0.545f * u),
                        new System.Drawing.PointF(x + hw * 0.96f, backTopY)
                    });
                    // Left open side flap
                    flaps.AddPolygon(new[]
                    {
                        new System.Drawing.PointF(x - hw, topY),
                        new System.Drawing.PointF(x - hw * 1.18f, y - 0.48f * u),
                        new System.Drawing.PointF(x - hw * 0.92f, y - 0.535f * u),
                        new System.Drawing.PointF(x - hw * 0.88f, backTopY)
                    });
                    // Right open side flap
                    flaps.AddPolygon(new[]
                    {
                        new System.Drawing.PointF(x + hw, topY),
                        new System.Drawing.PointF(x + hw * 1.18f, y - 0.48f * u),
                        new System.Drawing.PointF(x + hw * 0.92f, y - 0.535f * u),
                        new System.Drawing.PointF(x + hw * 0.88f, backTopY)
                    });
                    DrawStickerPath(g, flaps, MelodyPink, u, true);
                }

                // Cozy dark plum box interior (character sits inside this space!)
                using (var inside = new System.Drawing.Drawing2D.GraphicsPath())
                {
                    inside.AddPolygon(new[]
                    {
                        new System.Drawing.PointF(x - hw, topY),
                        new System.Drawing.PointF(x - hw * 0.94f, backTopY),
                        new System.Drawing.PointF(x + hw * 0.94f, backTopY),
                        new System.Drawing.PointF(x + hw, topY),
                        new System.Drawing.PointF(x + hw, botY - 0.04f * u),
                        new System.Drawing.PointF(x - hw, botY - 0.04f * u)
                    });
                    DrawStickerPath(g, inside, CharcoalPlum, u, false);
                }
            }
            else
            {
                // Front gift box facade covering lower body from topY (y - 0.36u) to botY (y + 0.12u)
                float boxW = hw * 2f;
                float boxH = botY - topY;
                using (var frontWall = RoundedRect(x - hw, topY, boxW, boxH, 0.05f * u))
                {
                    DrawStickerPath(g, frontWall, SoftPink, u, true);

                    // Candy vertical stripes clipped to front facade
                    var oldClip = g.Clip;
                    g.SetClip(frontWall);
                    using (var stripeBr = new System.Drawing.SolidBrush(MelodyPink))
                    {
                        int numStripes = 5;
                        float sw = boxW / (numStripes * 2f);
                        for (int i = 0; i < numStripes; i++)
                        {
                            g.FillRectangle(stripeBr, x - hw + sw * (i * 2 + 0.5f), topY, sw, boxH);
                        }
                    }

                    // Charcoal-plum satin top trim band & vertical center ribbon
                    using (var trimBr = new System.Drawing.SolidBrush(CharcoalPlum))
                    {
                        g.FillRectangle(trimBr, x - hw, topY, boxW, 0.082f * u);
                        g.FillRectangle(trimBr, x - 0.068f * u, topY, 0.136f * u, boxH);
                    }
                    using (var trimLine = new System.Drawing.Pen(InkCol, Math.Max(1f, 0.018f * u)))
                    {
                        g.DrawLine(trimLine, x - hw, topY + 0.082f * u, x + hw, topY + 0.082f * u);
                        g.DrawLine(trimLine, x - 0.068f * u, topY, x - 0.068f * u, botY);
                        g.DrawLine(trimLine, x + 0.068f * u, topY, x + 0.068f * u, botY);
                    }
                    g.Clip = oldClip;

                    // Crisp outer outline
                    using (var ink = new System.Drawing.Pen(InkCol, Math.Max(1.2f, 0.022f * u)))
                    {
                        g.DrawPath(ink, frontWall);
                    }
                }

                // Plush 3D satin bow + heart charm on the front center!
                float by = topY + 0.15f * u;
                using (var bow = new System.Drawing.Drawing2D.GraphicsPath())
                {
                    bow.AddEllipse(x - 0.19f * u, by - 0.075f * u, 0.16f * u, 0.125f * u);
                    bow.AddEllipse(x + 0.03f * u, by - 0.075f * u, 0.16f * u, 0.125f * u);
                    DrawStickerPath(g, bow, KuromiPink, u, false);
                }
                using (var knot = new System.Drawing.Drawing2D.GraphicsPath())
                {
                    knot.AddEllipse(x - 0.052f * u, by - 0.05f * u, 0.104f * u, 0.092f * u);
                    DrawStickerPath(g, knot, CreamWhite, u, false);
                }
                // Gold mini button charm in center of bow
                using (var goldBr = new System.Drawing.SolidBrush(GoldKey))
                {
                    g.FillEllipse(goldBr, x - 0.024f * u, by - 0.024f * u, 0.048f * u, 0.048f * u);
                }
            }
        }

        // 4: Cushion -> Frilly White Lace & Strawberry-Pink Heart Cushion (rx = 0.55u, ry = 0.235u)
        private static void DrawLaceHeartCushion(System.Drawing.Graphics g, float x, float y, float u)
        {
            float cy = y - 0.035f * u;
            DrawGroundShadow(g, x, y + 0.045f * u, 1.18f * u, 0.40f * u);

            // 16-scallop white eyelet lace trim around outer perimeter
            using (var lace = new System.Drawing.Drawing2D.GraphicsPath())
            {
                int petals = 16;
                for (int i = 0; i < petals; i++)
                {
                    double a = (i * 2.0 * Math.PI) / petals;
                    float px = x + (float)Math.Cos(a) * 0.515f * u;
                    float py = cy + (float)Math.Sin(a) * 0.212f * u;
                    lace.AddEllipse(px - 0.095f * u, py - 0.056f * u, 0.19f * u, 0.112f * u);
                }
                lace.FillMode = System.Drawing.Drawing2D.FillMode.Winding;
                DrawStickerPath(g, lace, CreamWhite, u, true);
            }

            // Charcoal-plum piping rim
            using (var rim = new System.Drawing.Drawing2D.GraphicsPath())
            {
                rim.AddEllipse(x - 0.515f * u, cy - 0.215f * u, 1.03f * u, 0.43f * u);
                DrawStickerPath(g, rim, CharcoalPlum, u, false);
            }

            // Plush strawberry-pink velvet cushion top
            using (var top = new System.Drawing.Drawing2D.GraphicsPath())
            {
                top.AddEllipse(x - 0.475f * u, cy - 0.198f * u, 0.95f * u, 0.376f * u);
                DrawStickerPath(g, top, KuromiPink, u, false);
            }

            // Quilted soft-pink inner oval + cute stitched center heart
            using (var innerBr = new System.Drawing.SolidBrush(SoftPink))
            using (var stitchPen = new System.Drawing.Pen(System.Drawing.Color.FromArgb(150, 90, 45, 70), Math.Max(1f, 0.015f * u)))
            {
                stitchPen.DashStyle = System.Drawing.Drawing2D.DashStyle.Dash;
                g.FillEllipse(innerBr, x - 0.35f * u, cy - 0.135f * u, 0.70f * u, 0.255f * u);
                g.DrawEllipse(stitchPen, x - 0.35f * u, cy - 0.135f * u, 0.70f * u, 0.255f * u);
            }

            // Two dainty charcoal-plum ribbon bows on left & right cushion rims
            foreach (float side in new[] { -1f, 1f })
            {
                float bx = x + side * 0.43f * u;
                float by = cy + 0.04f * u;
                using (var miniBow = new System.Drawing.Drawing2D.GraphicsPath())
                {
                    miniBow.AddEllipse(bx - 0.075f * u, by - 0.038f * u, 0.07f * u, 0.058f * u);
                    miniBow.AddEllipse(bx + 0.005f * u, by - 0.038f * u, 0.07f * u, 0.058f * u);
                    DrawStickerPath(g, miniBow, CharcoalPlum, u, false);
                }
                using (var dot = new System.Drawing.SolidBrush(MelodyPink))
                {
                    g.FillEllipse(dot, bx - 0.02f * u, by - 0.022f * u, 0.04f * u, 0.036f * u);
                }
            }
        }

        private static System.Drawing.Drawing2D.GraphicsPath RoundedRect(float x, float y, float w, float h, float r)
        {
            var p = new System.Drawing.Drawing2D.GraphicsPath();
            float d = Math.Min(Math.Min(w, h) * 0.5f, Math.Max(1f, r * 2f));
            p.AddArc(x, y, d, d, 180, 90);
            p.AddArc(x + w - d, y, d, d, 270, 90);
            p.AddArc(x + w - d, y + h - d, d, d, 0, 90);
            p.AddArc(x, y + h - d, d, d, 90, 90);
            p.CloseFigure();
            return p;
        }
    }

    internal static class HigLocale
    {
        // id -> [koName, enName, koSubtitle, enSubtitle, koDesc, enDesc]
        public static readonly Dictionary<string, string[]> Chars = new Dictionary<string, string[]>
        {
            {
                "kuromi",
                new[]
                {
                    "쿠로미",
                    "Kuromi",
                    "새침한 광대 후드 & 악마 꼬리",
                    "Cheeky Jester Hood & Imp Tail",
                    "분홍 해골 장식의 검은 광대 후드와 악마 꼬리를 흔들며 새침하고 장난기 넘치는 표정·목소리로 화면을 누빕니다.",
                    "Dashes across your screen in her signature black jester hood with pink skull emblem, wagging imp tail, and cheeky chirps."
                }
            },
            {
                "mymelody",
                new[]
                {
                    "마이멜로디",
                    "My Melody",
                    "하얀 꽃 분홍 후드 & 다정한 미소",
                    "Sweet Pink Hood & White Flower",
                    "하얀 꽃이 달린 분홍 토끼 후드를 쓰고 폴짝폴짝 뛰어다니며 사랑스러운 미소와 맑은 목소리로 반겨 줍니다.",
                    "Hops cheerfully in her sweet pink bunny hood with white flower ornament, gentle smiles, and soft bell-like coos."
                }
            }
        };

        // [id, koName, enName] — Dedicated Kuromi & My Melody Toy Set
        public static readonly string[][] ToyList = new[]
        {
            new[] { "Yarn", "해골 리본볼", "Skull Ball" },
            new[] { "Mouse", "태엽 바쿠", "Wind-up Baku" },
            new[] { "Butterfly", "하트 나비", "Heart Fly" },
            new[] { "Box", "리본 선물상자", "Gift Box" },
            new[] { "Cushion", "레이스 방석", "Lace Cushion" }
        };

        // [id, koName, enName, koHint, enHint]
        public static readonly string[][] PoseList = new[]
        {
            new[] { "iyada", "새침 엉덩이 흔들기", "Cheeky wiggle", "엉덩이를 흔들며 새침하게 뒤돌아봅니다", "Cheeky wiggle and look back" },
            new[] { "please", "양손 애교 포즈", "Cute pose", "양손을 들고 사랑스러운 미소로 포즈를 잡습니다", "Raise both paws with an adorable smile" },
            new[] { "dance", "신나는 댄스", "Happy dance", "목소리와 함께 리듬에 맞춰 폴짝이며 춤을 춥니다", "Bouncy cheerful rhythmic dance with voice" },
            new[] { "cry", "울먹이기", "Cry", "귀를 축 늘어뜨리고 눈물을 글썽이며 떱니다", "Tear up and tremble softly" },
            new[] { "idle", "기본 대기", "Idle", "마우스가 멈췄을 때", "When the mouse stops" },
            new[] { "walk", "산책", "Walk", "혼자 거닐거나 가까운 마우스를 따라갈 때", "Strolling, or following a nearby pointer" },
            new[] { "run", "달리기", "Run", "마우스를 쫓아가거나 신나서 질주할 때", "Chasing the mouse, or a sudden zoomie dash" },
            new[] { "tap_l", "왼손 톡", "Left paw", "캐릭터 가까이에서 좌클릭할 때", "Left-click near companion" },
            new[] { "tap_r", "오른손 톡", "Right paw", "캐릭터 가까이에서 우클릭할 때", "Right-click near companion" },
            new[] { "both", "양손 짝", "Both paws", "캐릭터 가까이에서 휠 클릭할 때", "Middle-click near companion" },
            new[] { "grab", "붙잡기", "Grab", "근처에서 드래그하거나 장난감을 잡을 때", "Dragging nearby, or holding a toy" },
            new[] { "roll", "데구르르", "Roll", "캐릭터 가까이에서 마우스 휠을 굴릴 때", "Scrolling the wheel nearby" },
            new[] { "meow", "목소리 · 인사", "Voice chirp", "몇 분마다 한 번씩, 또는 볼륨 변경·미리 듣기 시", "Periodic cute chirp, or on volume change" },
            new[] { "purr", "쓰다듬기 반응", "Happy sway", "마우스를 좌우로 부드럽게 흔들어 쓰다듬을 때", "Shaking the mouse gently to pet" },
            new[] { "dizzy", "어지러움", "Spin and fall", "마우스를 빠르게 세게 흔들었을 때", "Shaking the mouse rapidly" },
            new[] { "load", "로딩 대기", "Loading", "Windows가 작업 중(모래시계 커서)일 때", "While Windows cursor is busy" },
            new[] { "groom", "단장하기", "Tidy up", "쉬면서 기분 내킬 때", "Whenever your companion likes" },
            new[] { "scratch", "귀 긁적이기", "Scratch ear", "쉬면서 기분 내킬 때", "Whenever your companion likes" },
            new[] { "yawn", "하품", "Yawn", "나른하게 하품 소리를 낼 때", "Sleepy yawn with voice" },
            new[] { "loaf", "식빵 자세", "Cozy tuck", "쉬면서 기분 내킬 때", "Whenever your companion likes" },
            new[] { "stare", "멍때리기", "Daydream", "쉬면서 기분 내킬 때", "Whenever your companion likes" },
            new[] { "stretch", "기지개", "Stretch", "쉬면서 기분 내킬 때", "Whenever your companion likes" },
            new[] { "stalk", "엉덩이 들썩", "Ready to pounce", "장난감이나 마우스를 덮치기 직전", "Before pouncing on a toy or pointer" },
            new[] { "pounce", "덮치기", "Pounce", "장난감이나 마우스를 향해 점프할 때", "Pouncing on a toy or pointer" },
            new[] { "leap", "폴짝 뛰기", "Leap", "하트 나비를 잡거나 선물상자 속으로 뛰어들 때", "Leaping at the butterfly or into the gift box" },
            new[] { "tail", "꼬리 잡기", "Chase tail", "쉬면서 기분 내킬 때", "Whenever your companion likes" },
            new[] { "belly", "발라당", "Roll back", "쉬면서 기분 내킬 때", "Whenever your companion likes" },
            new[] { "startle", "깜짝 놀람", "Startled", "갑자기 놀랐을 때", "Whenever startled" },
            new[] { "sneeze", "재채기", "Sneeze", "에취! 귀여운 재채기를 할 때", "Cute little sneeze with voice" },
            new[] { "sit_loop", "앉아 있기", "Sit", "차분히 앉아 쉴 때", "Sitting calmly" },
            new[] { "lie_loop", "엎드리기", "Lie down", "낮잠 자기 전 레이스 방석이나 바닥에 엎드릴 때", "Resting before a nap" },
            new[] { "sleep", "잠자기", "Sleep", "낮잠을 자거나 자리를 비웠을 때 깊게 잠듭니다", "Naps freely, and sleeps longer while you are away" },
            new[] { "wake", "잠에서 깨기", "Wake up", "낮잠 후 일어나며 반갑게 소리 낼 때", "Waking up from a nap with a soft coo" }
        };

        public static string CharName(CharacterInfo info, HigPrefs p)
        {
            string[] row;
            if (Chars.TryGetValue(info.Id, out row)) return p.T(row[0], row[1]);
            return info.En;
        }

        public static string CharSub(CharacterInfo info, HigPrefs p)
        {
            string[] row;
            if (Chars.TryGetValue(info.Id, out row)) return p.T(row[2], row[3]);
            return "";
        }

        public static string CharDesc(CharacterInfo info, HigPrefs p)
        {
            string[] row;
            if (Chars.TryGetValue(info.Id, out row)) return p.T(row[4], row[5]);
            return info.RunEn;
        }
    }

    internal static class NativeDwm
    {
        [DllImport("dwmapi.dll")]
        private static extern int DwmSetWindowAttribute(IntPtr hwnd, int attr, ref int attrValue, int attrSize);

        [DllImport("user32.dll", CharSet = CharSet.Auto)]
        private static extern IntPtr LoadCursor(IntPtr hInstance, IntPtr lpCursorName);

        [DllImport("user32.dll", EntryPoint = "SetClassLongPtrW")]
        private static extern IntPtr SetClassLongPtr64(IntPtr hWnd, int nIndex, IntPtr dwNewLong);

        public static void EnsureOverlayClassCursor(Overlay ov)
        {
            if (ov == null) return;
            ThreadPool.QueueUserWorkItem(_ =>
            {
                try
                {
                    for (int i = 0; i < 100; i++)
                    {
                        IntPtr hw = ov.CatWindow;
                        if (hw != IntPtr.Zero)
                        {
                            IntPtr arrow = LoadCursor(IntPtr.Zero, (IntPtr)32512); // IDC_ARROW
                            if (arrow != IntPtr.Zero)
                                SetClassLongPtr64(hw, -12, arrow); // GCLP_HCURSOR
                            break;
                        }
                        Thread.Sleep(15);
                    }
                }
                catch { }
            });
        }

        public static void ApplyWin11Chrome(IntPtr hwnd, bool dark)
        {
            if (hwnd == IntPtr.Zero) return;
            try
            {
                int round = 2; // DWMWCP_ROUND
                DwmSetWindowAttribute(hwnd, 33, ref round, 4);
                int darkVal = dark ? 1 : 0;
                DwmSetWindowAttribute(hwnd, 20, ref darkVal, 4);
            }
            catch { }
        }
    }

    internal sealed class HigTrayColorTable : System.Windows.Forms.ProfessionalColorTable
    {
        private readonly bool dark;
        public HigTrayColorTable(bool isDark) { dark = isDark; }

        private System.Drawing.Color Bg { get { return dark ? System.Drawing.Color.FromArgb(44, 44, 48) : System.Drawing.Color.FromArgb(250, 250, 252); } }
        private System.Drawing.Color Edge { get { return dark ? System.Drawing.Color.FromArgb(72, 72, 78) : System.Drawing.Color.FromArgb(212, 212, 218); } }
        private System.Drawing.Color Sel { get { return dark ? System.Drawing.Color.FromArgb(10, 132, 255) : System.Drawing.Color.FromArgb(0, 113, 227); } }
        private System.Drawing.Color Sep { get { return dark ? System.Drawing.Color.FromArgb(64, 64, 70) : System.Drawing.Color.FromArgb(228, 228, 234); } }

        public override System.Drawing.Color ToolStripDropDownBackground { get { return Bg; } }
        public override System.Drawing.Color ImageMarginGradientBegin { get { return Bg; } }
        public override System.Drawing.Color ImageMarginGradientMiddle { get { return Bg; } }
        public override System.Drawing.Color ImageMarginGradientEnd { get { return Bg; } }
        public override System.Drawing.Color MenuBorder { get { return Edge; } }
        public override System.Drawing.Color MenuItemBorder { get { return Sel; } }
        public override System.Drawing.Color MenuItemSelected { get { return Sel; } }
        public override System.Drawing.Color MenuItemSelectedGradientBegin { get { return Sel; } }
        public override System.Drawing.Color MenuItemSelectedGradientEnd { get { return Sel; } }
        public override System.Drawing.Color SeparatorDark { get { return Sep; } }
        public override System.Drawing.Color SeparatorLight { get { return System.Drawing.Color.Transparent; } }
        public override System.Drawing.Color CheckBackground { get { return System.Drawing.Color.Transparent; } }
        public override System.Drawing.Color CheckSelectedBackground { get { return System.Drawing.Color.Transparent; } }
        public override System.Drawing.Color ButtonSelectedBorder { get { return System.Drawing.Color.Transparent; } }
    }

    internal sealed class HigTrayRenderer : System.Windows.Forms.ToolStripProfessionalRenderer
    {
        private readonly bool dark;
        public HigTrayRenderer(bool isDark) : base(new HigTrayColorTable(isDark))
        {
            dark = isDark;
            RoundedEdges = true;
        }

        protected override void OnRenderItemText(System.Windows.Forms.ToolStripItemTextRenderEventArgs e)
        {
            e.TextColor = e.Item.Selected
                ? System.Drawing.Color.White
                : (dark ? System.Drawing.Color.FromArgb(242, 242, 245) : System.Drawing.Color.FromArgb(29, 29, 31));
            base.OnRenderItemText(e);
        }

        protected override void OnRenderArrow(System.Windows.Forms.ToolStripArrowRenderEventArgs e)
        {
            e.ArrowColor = e.Item.Selected
                ? System.Drawing.Color.White
                : (dark ? System.Drawing.Color.FromArgb(161, 161, 166) : System.Drawing.Color.FromArgb(110, 110, 115));
            base.OnRenderArrow(e);
        }

        protected override void OnRenderItemCheck(System.Windows.Forms.ToolStripItemImageRenderEventArgs e)
        {
            e.Graphics.SmoothingMode = System.Drawing.Drawing2D.SmoothingMode.AntiAlias;
            var col = e.Item.Selected
                ? System.Drawing.Color.White
                : (dark ? System.Drawing.Color.FromArgb(10, 132, 255) : System.Drawing.Color.FromArgb(0, 122, 255));
            using (var pen = new System.Drawing.Pen(col, 1.9f))
            {
                pen.StartCap = System.Drawing.Drawing2D.LineCap.Round;
                pen.EndCap = System.Drawing.Drawing2D.LineCap.Round;
                pen.LineJoin = System.Drawing.Drawing2D.LineJoin.Round;
                var r = e.ImageRectangle;
                int cx = r.Left + r.Width / 2;
                int cy = r.Top + r.Height / 2;
                e.Graphics.DrawLines(pen, new[]
                {
                    new System.Drawing.PointF(cx - 4.5f, cy + 0.2f),
                    new System.Drawing.PointF(cx - 1.2f, cy + 3.5f),
                    new System.Drawing.PointF(cx + 4.8f, cy - 3.5f)
                });
            }
        }
    }

    internal sealed class HigMainWindow
    {
        public Window Window;
        private readonly Settings s;
        private readonly HigPrefs prefs;
        private readonly Dictionary<string, Body> cast;
        private Body body;
        private readonly Motion motion;
        private readonly Studio studio;
        private readonly Action changed;
        private readonly Action themeOrLangChanged;
        private readonly Action<string> previewRequest;
        private readonly Action checkUpdateAction;
        private readonly Action applyUpdateAction;

        private readonly List<Button> toyButtons = new List<Button>();
        private readonly List<Button> homeToyButtons = new List<Button>();
        private readonly Dictionary<string, RadioButton> poseButtons = new Dictionary<string, RadioButton>();
        private readonly List<RadioButton> compass = new List<RadioButton>();
        private readonly List<RadioButton> chars = new List<RadioButton>();
        private readonly Random rng = new Random();

        private readonly Image cat;
        private WriteableBitmap surface;
        private System.Drawing.Bitmap canvas;
        private System.Drawing.Graphics gfx;
        private WindowChrome chrome;

        private string anim = "sit_loop";
        private double t;
        private double clock;
        private double speed = 1.0;
        private double petting;
        private int dir = 7;
        private double angle = -Math.PI / 4.0;
        private double aim = -Math.PI / 4.0;
        private double spin;
        private double dragAim;
        private bool playing = true;
        private bool loading = true;
        private bool scrubbing;
        private TimeSpan last;
        private Point dragFrom;
        private bool dragging;
        private bool moved;

        public HigMainWindow(
            Settings settings,
            HigPrefs uiPrefs,
            Dictionary<string, Body> allBodies,
            Action onChange,
            Action onUiChange,
            Action<string> ask,
            Action onCheckUpdate,
            Action onApplyUpdate)
        {
            s = settings;
            prefs = uiPrefs;
            cast = allBodies;
            body = PickBody(s.Character);
            changed = onChange;
            themeOrLangChanged = onUiChange;
            previewRequest = ask;
            checkUpdateAction = onCheckUpdate;
            applyUpdateAction = onApplyUpdate;
            motion = new Motion(body);
            studio = new Studio(body);

            using (Stream xamlStream = Assembly.GetExecutingAssembly().GetManifestResourceStream("MainWindow.xaml"))
            {
                Window = (Window)XamlReader.Load(xamlStream);
            }

            using (Stream icoStream = Assembly.GetExecutingAssembly().GetManifestResourceStream("kuromi.ico"))
            {
                Window.Icon = BitmapFrame.Create(icoStream, BitmapCreateOptions.None, BitmapCacheOption.OnLoad);
            }

            using (Stream badgeStream = Assembly.GetExecutingAssembly().GetManifestResourceStream("kuromi_badge.png"))
            {
                F<Image>("AppBadgePic").Source = BitmapFrame.Create(badgeStream, BitmapCreateOptions.None, BitmapCacheOption.OnLoad);
            }

            SetupMacWindowChrome();
            ApplyTheme(prefs.Dark);

            cat = F<Image>("Cat");
            BuildChars();
            BuildToys(F<UniformGrid>("ToyButtons"), toyButtons, ask);
            BuildToys(F<UniformGrid>("HomeToyButtons"), homeToyButtons, ask);
            BuildPoses();
            BuildCompass();

            using (var laserBmp = MeowCursor.Pointer.Draw(64, false))
            {
                F<Image>("LaserPic").Source = ToSource(laserBmp);
            }

            // Links & GitHub Update Buttons
            F<Button>("CreditOriginal").Click += (o, e) => HigProgram.OpenUrl("https://www.catcursor.space/");
            F<Button>("CreditGitHub").Click += (o, e) => HigProgram.OpenUrl(prefs.RepoReleasesUrl);
            F<Button>("GitHubBtn").Click += (o, e) => HigProgram.OpenUrl(prefs.RepoHomeUrl);
            F<Button>("OpenReleaseBtn").Click += (o, e) => HigProgram.OpenUrl(prefs.RepoReleasesUrl);

            F<Button>("CheckUpdateBtn").Click += (o, e) =>
            {
                if (checkUpdateAction != null) checkUpdateAction();
            };
            F<Button>("ApplyUpdateBtn").Click += (o, e) =>
            {
                if (applyUpdateAction != null) applyUpdateAction();
            };
            F<Button>("UpdatePill").Click += (o, e) =>
            {
                if (applyUpdateAction != null) applyUpdateAction();
            };

            // Quick Interaction Buttons on Home Tab
            F<Button>("QuickVoiceBtn").Click += (o, e) =>
            {
                petting = 2.2;
                t = 0.0;
                if (ask != null) ask("voice-preview");
            };
            F<Button>("QuickCuteBtn").Click += (o, e) =>
            {
                SetAnim("please");
                if (ask != null) ask("please");
            };
            F<Button>("QuickDanceBtn").Click += (o, e) =>
            {
                SetAnim("dance");
                if (ask != null) ask("dance");
            };
            F<Button>("QuickToyBtn").Click += (o, e) =>
            {
                string[] row = HigLocale.ToyList[rng.Next(HigLocale.ToyList.Length)];
                if (ask != null) ask(row[0]);
            };

            foreach (string tn in new[] { "TabCat", "TabHow", "TabPose" })
            {
                F<RadioButton>(tn).Checked += (o, e) => ShowTab();
            }

            Bind("Enabled", v => s.Enabled = v);
            Bind("Shading", v => s.Shading = v);
            Bind("HideFull", v => s.HideFullscreen = v);
            Bind("AutoStart", v => HigProgram.SetAutoStart(v));
            Bind("Toys", v => s.Toys = v);
            Bind("Sound", v => s.Sound = v);
            Bind("PtrLaser", v => s.Laser = v);

            F<Button>("Hear").Click += (o, e) => { if (ask != null) ask("voice-preview"); };
            F<Slider>("Volume").ValueChanged += (o, e) =>
            {
                if (loading) return;
                s.Volume = (int)e.NewValue;
                Changed();
            };
            F<Slider>("Size").ValueChanged += (o, e) =>
            {
                if (loading) return;
                s.Size = (int)e.NewValue;
                Changed();
            };

            F<Button>("Lang").Click += (o, e) =>
            {
                prefs.Korean = !prefs.Korean;
                prefs.Save();
                Sync();
                if (themeOrLangChanged != null) themeOrLangChanged();
            };

            F<Button>("ThemeBtn").Click += (o, e) =>
            {
                prefs.Dark = !prefs.Dark;
                prefs.Save();
                ApplyTheme(prefs.Dark);
                Sync();
                if (themeOrLangChanged != null) themeOrLangChanged();
            };

            F<Button>("Play").Click += (o, e) => { playing = !playing; Texts(); };
            F<Button>("Prev").Click += (o, e) => StepFrame(-1);
            F<Button>("Next").Click += (o, e) => StepFrame(1);
            F<Slider>("Scrub").ValueChanged += (o, e) =>
            {
                if (!scrubbing)
                {
                    playing = false;
                    t = e.NewValue;
                    Texts();
                }
            };

            double[] speeds = new[] { 0.25, 0.5, 1.0 };
            for (int i = 0; i < 3; i++)
            {
                double spv = speeds[i];
                F<RadioButton>("Sp" + i).Checked += (o, e) => speed = spv;
            }

            Grid stage = F<Grid>("Stage");
            stage.MouseLeftButtonDown += (o, e) =>
            {
                Point pt = e.GetPosition(stage);
                if (pt.Y < 52) return;
                dragging = true;
                moved = false;
                dragFrom = pt;
                dragAim = aim;
                stage.CaptureMouse();
            };
            stage.MouseMove += (o, e) =>
            {
                if (!dragging) return;
                Point pt = e.GetPosition(stage);
                double dx = pt.X - dragFrom.X;
                if (Math.Abs(dx) > 6.0) moved = true;
                if (moved)
                {
                    aim = dragAim + dx / 70.0;
                    int nd = ((int)Math.Round(aim / (Math.PI / 4.0)) % 8 + 8) % 8;
                    dir = nd;
                    compass[nd].IsChecked = true;
                }
            };
            stage.MouseLeftButtonUp += (o, e) =>
            {
                if (dragging && !moved && !On("TabPose"))
                {
                    petting = 3.0;
                    t = 0.0;
                    if (s.Sound && s.Volume > 0 && previewRequest != null)
                        previewRequest("mew");
                }
                dragging = false;
                stage.ReleaseMouseCapture();
            };

            CompositionTarget.Rendering += (o, e) => Tick(((RenderingEventArgs)e).RenderingTime);
            Sync();
        }

        private void SetupMacWindowChrome()
        {
            chrome = new WindowChrome
            {
                CaptionHeight = 52,
                CornerRadius = new CornerRadius(12),
                GlassFrameThickness = new Thickness(1),
                ResizeBorderThickness = new Thickness(6),
                UseAeroCaptionButtons = false
            };
            WindowChrome.SetWindowChrome(Window, chrome);

            WindowChrome.SetIsHitTestVisibleInChrome(F<UIElement>("TrafficLights"), true);
            WindowChrome.SetIsHitTestVisibleInChrome(F<UIElement>("SegmentedBar"), true);
            WindowChrome.SetIsHitTestVisibleInChrome(F<UIElement>("HeaderActions"), true);

            F<Button>("LightClose").Click += (o, e) => Window.Close();
            F<Button>("LightMin").Click += (o, e) => Window.WindowState = WindowState.Minimized;
            F<Button>("LightZoom").Click += (o, e) =>
            {
                Window.WindowState = (Window.WindowState == WindowState.Maximized)
                    ? WindowState.Normal
                    : WindowState.Maximized;
            };

            Window.SourceInitialized += (o, e) =>
            {
                IntPtr hwnd = new WindowInteropHelper(Window).Handle;
                NativeDwm.ApplyWin11Chrome(hwnd, prefs.Dark);
            };

            Window.StateChanged += (o, e) =>
            {
                bool max = Window.WindowState == WindowState.Maximized;
                chrome.ResizeBorderThickness = max ? new Thickness(0) : new Thickness(6);
                F<Border>("RootFrame").Margin = max ? new Thickness(7) : new Thickness(0);
                F<Border>("RootFrame").BorderThickness = max ? new Thickness(0) : new Thickness(0.8);
            };

            Window.Activated += (o, e) => UpdateTrafficLightFocus(true);
            Window.Deactivated += (o, e) => UpdateTrafficLightFocus(false);
        }

        private void UpdateTrafficLightFocus(bool active)
        {
            if (active)
            {
                SetBrush("LightCloseFill", "#FF5F57");
                SetBrush("LightMinFill", "#FEBC2E");
                SetBrush("LightZoomFill", "#28C840");
            }
            else
            {
                string idle = prefs.Dark ? "#454549" : "#CFCFD4";
                SetBrush("LightCloseFill", idle);
                SetBrush("LightMinFill", idle);
                SetBrush("LightZoomFill", idle);
            }
        }

        private void SetBrush(string key, string hex)
        {
            Window.Resources[key] = new SolidColorBrush((Color)ColorConverter.ConvertFromString(hex));
        }

        public void ApplyTheme(bool dark)
        {
            if (!dark)
            {
                SetBrush("WindowBg", "#F5F5F7");
                SetBrush("SidebarBg", "#E9E8ED");
                SetBrush("SidebarEdge", "#D9D9E0");
                SetBrush("SidebarCardBg", "#DCFFFFFF");
                SetBrush("FloorFill", "#D5D4DE");
                SetBrush("ToolbarBg", "#F7F7F9");
                SetBrush("PanelBg", "#FFFFFF");
                SetBrush("PanelAltBg", "#F8F8FA");
                SetBrush("HoverBg", "#0D000000");
                SetBrush("LabelPrimary", "#1D1D1F");
                SetBrush("LabelSecondary", "#6E6E73");
                SetBrush("LabelTertiary", "#8E8E93");
                SetBrush("Separator", "#17000000");
                SetBrush("SepStrong", "#24000000");
                SetBrush("ControlEdge", "#24000000");
                SetBrush("ControlHoverBg", "#F3F3F6");
                SetBrush("SegBg", "#12000000");
                SetBrush("SegOnBg", "#FFFFFF");
                SetBrush("SegOnEdge", "#16000000");
                SetBrush("SegDiv", "#1F000000");
                SetBrush("TrackBg", "#24000000");
                SetBrush("AccentBlue", "#007AFF");
                SetBrush("AccentFill", "#0071E3");
                SetBrush("AccentHover", "#0062C4");
                SetBrush("AccentSoft", "#1E007AFF");
                SetBrush("AccentText", "#0066CC");
                SetBrush("GoodFill", "#28CD41");
                SetBrush("WarnFill", "#FF9500");
                SetBrush("WarnText", "#A44A00");
                SetBrush("WarnBg", "#22FF9500");
                SetBrush("WarnBorder", "#55FF9500");
                SetBrush("BadFill", "#FF3B30");
                SetBrush("ScrollThumbBg", "#38000000");
                SetBrush("ScrollThumbHoverBg", "#5C000000");
                SetBrush("LightRim", "#2E000000");
                Window.Resources["ControlGrad"] = MakeGrad("#FFFFFF", "#F8F8FA");

                F<System.Windows.Shapes.Path>("ThemeIcon").Data = Geometry.Parse("M 11.2,2.2 A 5.8,5.8 0 1 0 13.8,11.6 A 4.6,4.6 0 1 1 11.2,2.2 Z");
            }
            else
            {
                SetBrush("WindowBg", "#1E1E20");
                SetBrush("SidebarBg", "#28272C");
                SetBrush("SidebarEdge", "#141416");
                SetBrush("SidebarCardBg", "#CC34343A");
                SetBrush("FloorFill", "#1E1E23");
                SetBrush("ToolbarBg", "#252528");
                SetBrush("PanelBg", "#2A2A2E");
                SetBrush("PanelAltBg", "#323237");
                SetBrush("HoverBg", "#12FFFFFF");
                SetBrush("LabelPrimary", "#F2F2F5");
                SetBrush("LabelSecondary", "#A1A1A6");
                SetBrush("LabelTertiary", "#7C7C82");
                SetBrush("Separator", "#18FFFFFF");
                SetBrush("SepStrong", "#24FFFFFF");
                SetBrush("ControlEdge", "#22FFFFFF");
                SetBrush("ControlHoverBg", "#46464C");
                SetBrush("SegBg", "#16FFFFFF");
                SetBrush("SegOnBg", "#636368");
                SetBrush("SegOnEdge", "#22FFFFFF");
                SetBrush("SegDiv", "#20FFFFFF");
                SetBrush("TrackBg", "#2EFFFFFF");
                SetBrush("AccentBlue", "#0A84FF");
                SetBrush("AccentFill", "#0071E3");
                SetBrush("AccentHover", "#2E95FF");
                SetBrush("AccentSoft", "#330A84FF");
                SetBrush("AccentText", "#5EB0FF");
                SetBrush("GoodFill", "#30D158");
                SetBrush("WarnFill", "#FF9F0A");
                SetBrush("WarnText", "#FFB340");
                SetBrush("WarnBg", "#28FF9F0A");
                SetBrush("WarnBorder", "#66FF9F0A");
                SetBrush("BadFill", "#FF453A");
                SetBrush("ScrollThumbBg", "#38FFFFFF");
                SetBrush("ScrollThumbHoverBg", "#5CFFFFFF");
                SetBrush("LightRim", "#44000000");
                Window.Resources["ControlGrad"] = MakeGrad("#424247", "#38383D");

                F<System.Windows.Shapes.Path>("ThemeIcon").Data = Geometry.Parse("M 8,4.6 A 3.4,3.4 0 1 0 8,11.4 A 3.4,3.4 0 1 0 8,4.6 Z M 8,1.2 V 2.6 M 8,13.4 V 14.8 M 1.2,8 H 2.6 M 13.4,8 H 14.8 M 3.2,3.2 L 4.2,4.2 M 11.8,11.8 L 12.8,12.8 M 12.8,3.2 L 11.8,4.2 M 4.2,11.8 L 3.2,12.8");
            }

            UpdateTrafficLightFocus(Window.IsActive || !Window.IsVisible);
            IntPtr hwnd = new WindowInteropHelper(Window).Handle;
            if (hwnd != IntPtr.Zero) NativeDwm.ApplyWin11Chrome(hwnd, dark);
        }

        private static LinearGradientBrush MakeGrad(string topHex, string botHex)
        {
            var g = new LinearGradientBrush { StartPoint = new Point(0, 0), EndPoint = new Point(0, 1) };
            g.GradientStops.Add(new GradientStop((Color)ColorConverter.ConvertFromString(topHex), 0));
            g.GradientStops.Add(new GradientStop((Color)ColorConverter.ConvertFromString(botHex), 1));
            return g;
        }

        public T F<T>(string n)
        {
            return (T)Window.FindName(n);
        }

        private Body PickBody(string id)
        {
            Body b;
            if (cast.TryGetValue(id, out b)) return b;
            if (cast.TryGetValue("kuromi", out b)) return b;
            foreach (Body v in cast.Values) return v;
            throw new InvalidOperationException("No character models loaded.");
        }

        private bool On(string n)
        {
            var tb = (ToggleButton)Window.FindName(n);
            return tb.IsChecked.HasValue && tb.IsChecked.Value;
        }

        private void Bind(string name, Action<bool> set)
        {
            ToggleButton b = F<ToggleButton>(name);
            RoutedEventHandler h = (o, e) =>
            {
                if (loading) return;
                set(b.IsChecked.HasValue && b.IsChecked.Value);
                Changed();
            };
            b.Checked += h;
            b.Unchecked += h;
        }

        private void Changed()
        {
            Sync();
            if (changed != null) changed();
        }

        public void Sync()
        {
            loading = true;
            Body nb = PickBody(s.Character);
            if (nb != body)
            {
                body = nb;
                motion.Use(body);
                if (!body.Clips.ContainsKey(anim))
                    SetAnim("idle");
            }

            foreach (var kv in poseButtons)
            {
                bool show = body.Clips.ContainsKey(kv.Key);
                kv.Value.Visibility = show ? Visibility.Visible : Visibility.Collapsed;
            }

            F<CheckBox>("Enabled").IsChecked = s.Enabled;
            F<CheckBox>("Shading").IsChecked = s.Shading;
            F<CheckBox>("HideFull").IsChecked = s.HideFullscreen;
            F<CheckBox>("AutoStart").IsChecked = HigProgram.GetAutoStart();
            F<CheckBox>("Toys").IsChecked = s.Toys;
            F<CheckBox>("Sound").IsChecked = s.Sound;

            F<Slider>("Volume").Value = s.Volume;
            F<TextBlock>("VolumeText").Text = s.Volume + "%";
            F<StackPanel>("VolumeBox").IsEnabled = s.Sound;
            F<StackPanel>("VolumeBox").Opacity = s.Sound ? 1.0 : 0.42;

            foreach (Button tb in toyButtons) tb.IsEnabled = s.Enabled;
            foreach (Button tb in homeToyButtons) tb.IsEnabled = s.Enabled;

            F<RadioButton>(s.Laser ? "PtrLaser" : "PtrNormal").IsChecked = true;
            F<Slider>("Size").Value = s.Size;
            F<TextBlock>("SizeText").Text = s.Size + " px";

            for (int i = 0; i < chars.Count; i++)
            {
                chars[i].IsChecked = (CharacterInfo.All[i].Id == s.Character);
            }

            UpdateSegDividers();
            Texts();
            loading = false;
        }

        private void UpdateSegDividers()
        {
            bool c0 = On("TabCat");
            bool c1 = On("TabHow");
            bool c2 = On("TabPose");
            F<Border>("SegDiv1").Visibility = (!c0 && !c1) ? Visibility.Visible : Visibility.Collapsed;
            F<Border>("SegDiv2").Visibility = (!c1 && !c2) ? Visibility.Visible : Visibility.Collapsed;
        }

        public void Texts()
        {
            Translate(Window);
            F<Button>("Lang").Content = prefs.Korean ? "EN" : "한국어";
            F<Button>("Play").Content = playing ? prefs.T("일시정지", "Pause") : prefs.T("재생", "Play");

            bool hasNew = !string.IsNullOrEmpty(prefs.LatestTag);
            F<Button>("UpdatePill").Visibility = hasNew ? Visibility.Visible : Visibility.Collapsed;
            if (hasNew)
            {
                F<Button>("UpdatePill").Content = prefs.IsUpdating
                    ? prefs.T("설치 중…", "Updating…")
                    : prefs.T("v" + prefs.LatestTag + " 업데이트", "Update v" + prefs.LatestTag);
            }
            F<Button>("UpdatePill").IsEnabled = !prefs.IsUpdating;

            F<TextBlock>("VerTitle").Text = "Character Cursor v" + HigPrefs.CurrentVersion;
            F<TextBlock>("UpdateStatusText").Text = prefs.T(prefs.UpdateStateKo, prefs.UpdateStateEn);
            F<Button>("ApplyUpdateBtn").Visibility = hasNew ? Visibility.Visible : Visibility.Collapsed;
            F<Button>("ApplyUpdateBtn").IsEnabled = !prefs.IsUpdating;
            F<Button>("CheckUpdateBtn").IsEnabled = !prefs.IsUpdating;

            F<TextBlock>("Status").Text = s.Enabled
                ? prefs.T("화면 활동 중", "Active on screen")
                : prefs.T("휴식 중", "Taking a break");
            F<Ellipse>("StatusDot").SetResourceReference(Shape.FillProperty, s.Enabled ? "GoodFill" : "LabelTertiary");

            CharacterInfo cur = CharacterInfo.Find(s.Character);
            F<TextBlock>("ActiveCharSub").Text = HigLocale.CharName(cur, prefs);

            if (On("TabCat"))
            {
                F<TextBlock>("ViewTitle").Text = prefs.T("캐릭터", "Buddies");
                F<TextBlock>("ViewSub").Text = prefs.T("쿠로미 & 마이멜로디 3D 데스크톱 커서", "Kuromi & My Melody 3D desktop companions");
            }
            else if (On("TabHow"))
            {
                F<TextBlock>("ViewTitle").Text = prefs.T("동작 및 환경", "Settings");
                F<TextBlock>("ViewSub").Text = prefs.T("커서 유지 · 장난감 · 효과음 · 자동 업데이트", "Cursor, custom toys, voice & GitHub auto-update");
            }
            else
            {
                F<TextBlock>("ViewTitle").Text = prefs.T("포즈 미리보기", "Poses");
                F<TextBlock>("ViewSub").Text = prefs.T("8방향 회전 및 프레임별 모션 검사", "8-way angle & frame-by-frame motion inspector");
            }

            foreach (string[] p in HigLocale.PoseList)
            {
                RadioButton rb;
                if (poseButtons.TryGetValue(p[0], out rb))
                {
                    rb.Content = prefs.T(p[1], p[2]);
                }
                if (p[0] == anim)
                {
                    F<TextBlock>("PoseHint").Text = prefs.T(p[3], p[4]);
                }
            }

            UpdateToyLabels(toyButtons);
            UpdateToyLabels(homeToyButtons);

            for (int i = 0; i < chars.Count; i++)
            {
                CharacterInfo ci = CharacterInfo.All[i];
                string label = HigLocale.CharName(ci, prefs);
                string sub = HigLocale.CharSub(ci, prefs);
                var sp = (StackPanel)chars[i].Content;
                ((TextBlock)sp.Children[1]).Text = label;
                ((TextBlock)sp.Children[2]).Text = sub;
                AutomationProperties.SetName(chars[i], label);
            }

            F<TextBlock>("CharNoteText").Text = HigLocale.CharDesc(cur, prefs);
        }

        private void UpdateToyLabels(List<Button> list)
        {
            for (int i = 0; i < HigLocale.ToyList.Length && i < list.Count; i++)
            {
                var sp = (StackPanel)list[i].Content;
                ((TextBlock)sp.Children[1]).Text = prefs.T(HigLocale.ToyList[i][1], HigLocale.ToyList[i][2]);
            }
        }

        private void Translate(DependencyObject o)
        {
            var fe = o as FrameworkElement;
            string tag = (fe != null) ? (fe.Tag as string) : null;
            if (!string.IsNullOrEmpty(tag))
            {
                int bar = tag.IndexOf('|');
                if (bar > 0)
                {
                    string val = prefs.T(tag.Substring(0, bar), tag.Substring(bar + 1));
                    var tb = fe as TextBlock;
                    if (tb != null) tb.Text = val;
                    else
                    {
                        var cc = fe as ContentControl;
                        if (cc != null) cc.Content = val;
                    }
                }
            }
            foreach (object child in LogicalTreeHelper.GetChildren(o))
            {
                var dep = child as DependencyObject;
                if (dep != null) Translate(dep);
            }
        }

        private void ShowTab()
        {
            F<StackPanel>("PageCat").Visibility = On("TabCat") ? Visibility.Visible : Visibility.Collapsed;
            F<StackPanel>("PageHow").Visibility = On("TabHow") ? Visibility.Visible : Visibility.Collapsed;
            F<StackPanel>("PagePose").Visibility = On("TabPose") ? Visibility.Visible : Visibility.Collapsed;
            UpdateSegDividers();
            petting = 0;
            playing = true;
            SetAnim(On("TabPose") ? "idle" : "sit_loop");
            Texts();
        }

        private void BuildChars()
        {
            foreach (CharacterInfo info in CharacterInfo.All)
            {
                CharacterInfo ci = info;
                var img = new Image { Height = 138, HorizontalAlignment = HorizontalAlignment.Center };
                Body b = PickBody(ci.Id);
                var m = new Motion(b);
                double ang = (ci.Id == "kuromi") ? (-0.22) : 0.20;
                for (int k = 0; k < 40; k++) m.Preview(0.05, "idle", 12.0, ang, 0);
                Coat coat = ci.FixedCoat ?? Coat.Presets[0];
                using (var bmp = new System.Drawing.Bitmap(250, 270, System.Drawing.Imaging.PixelFormat.Format32bppPArgb))
                {
                    using (var g = System.Drawing.Graphics.FromImage(bmp))
                    {
                        float scale = (ci.Id == "kuromi") ? 192f : 190f;
                        var drawn = studio.Draw(m, coat, scale, 0, 0, false, true);
                        g.DrawImageUnscaled(drawn, 125 - studio.AX, 232 - studio.AY);
                    }
                    img.Source = ToSource(bmp);
                }
                RenderOptions.SetBitmapScalingMode(img, BitmapScalingMode.HighQuality);

                var sp = new StackPanel { HorizontalAlignment = HorizontalAlignment.Center };
                sp.Children.Add(img);
                sp.Children.Add(new TextBlock
                {
                    HorizontalAlignment = HorizontalAlignment.Center,
                    FontSize = 14.5,
                    FontWeight = FontWeights.SemiBold,
                    Margin = new Thickness(0, 6, 0, 2)
                });
                var subTbl = new TextBlock
                {
                    HorizontalAlignment = HorizontalAlignment.Center,
                    FontSize = 11.5,
                    TextTrimming = TextTrimming.CharacterEllipsis
                };
                subTbl.SetResourceReference(TextBlock.ForegroundProperty, "LabelSecondary");
                sp.Children.Add(subTbl);

                var rb = new RadioButton
                {
                    Style = (Style)Window.FindResource("Card"),
                    GroupName = "character",
                    Content = sp,
                    Padding = new Thickness(12, 12, 12, 12),
                    Margin = new Thickness(0, 0, 10, 4),
                    HorizontalContentAlignment = HorizontalAlignment.Center
                };
                rb.Click += (o, e) =>
                {
                    bool switched = (s.Character != ci.Id);
                    s.Character = ci.Id;
                    Changed();
                    if (switched && s.Sound && s.Volume > 0 && previewRequest != null)
                        previewRequest("mew");
                };

                F<UniformGrid>("Chars").Children.Add(rb);
                chars.Add(rb);
            }
        }

        private void BuildToys(UniformGrid targetGrid, List<Button> targetList, Action<string> ask)
        {
            foreach (string[] row in HigLocale.ToyList)
            {
                string tname = row[0];
                Toy kind = (Toy)Enum.Parse(typeof(Toy), tname);
                var img = new Image { Height = 48, HorizontalAlignment = HorizontalAlignment.Center };
                RenderOptions.SetBitmapScalingMode(img, BitmapScalingMode.HighQuality);

                using (var bmp = new System.Drawing.Bitmap(200, 170, System.Drawing.Imaging.PixelFormat.Format32bppPArgb))
                {
                    using (var g = System.Drawing.Graphics.FromImage(bmp))
                    {
                        float sz = (kind == Toy.Box || kind == Toy.Cushion) ? 132f : 192f;
                        float drawY = (kind == Toy.Butterfly) ? 166f : 134f;
                        float drawU = (kind == Toy.Butterfly) ? 172f : sz;
                        CustomToys.Draw(g, kind, 100f, drawY, drawU, 0.32, false, false);
                        if (kind == Toy.Box)
                            CustomToys.Draw(g, kind, 100f, drawY, drawU, 0.32, true, false);
                    }
                    img.Source = ToSource(bmp);
                }

                var sp = new StackPanel();
                sp.Children.Add(img);
                sp.Children.Add(new TextBlock
                {
                    HorizontalAlignment = HorizontalAlignment.Center,
                    FontSize = 11.5,
                    FontWeight = FontWeights.Medium,
                    Margin = new Thickness(0, 3, 0, 0),
                    TextTrimming = TextTrimming.CharacterEllipsis
                });

                var btn = new Button
                {
                    Style = (Style)Window.FindResource("ToyTile"),
                    Content = sp,
                    Margin = new Thickness(0, 0, 8, 0),
                    Cursor = Cursors.Hand
                };
                btn.Click += (o, e) => { if (ask != null) ask(tname); };
                targetGrid.Children.Add(btn);
                targetList.Add(btn);
            }
        }

        private void BuildPoses()
        {
            foreach (string[] row in HigLocale.PoseList)
            {
                string pn = row[0];
                var rb = new RadioButton
                {
                    Style = (Style)Window.FindResource("Chip"),
                    GroupName = "pose"
                };
                rb.Click += (o, e) =>
                {
                    playing = true;
                    SetAnim(pn);
                    Texts();
                    if (s.Sound && s.Volume > 0 && previewRequest != null && IsVoicedPose(pn))
                        previewRequest("preview-voice:" + pn);
                };
                poseButtons[pn] = rb;
                F<WrapPanel>("Poses").Children.Add(rb);
            }
        }

        private static bool IsVoicedPose(string pn)
        {
            return pn == "meow" || pn == "yawn" || pn == "sneeze" || pn == "iyada" || pn == "please" || pn == "dance" || pn == "cry" || pn == "wake";
        }

        private void BuildCompass()
        {
            int[] cells = new[] { 5, 4, 3, 6, -1, 2, 7, 0, 1 };
            const string arrows = "↓↘→↗↑↖←↙";
            var arr = new RadioButton[8];
            foreach (int c in cells)
            {
                if (c < 0)
                {
                    var centerDot = new Ellipse
                    {
                        Width = 6,
                        Height = 6,
                        HorizontalAlignment = HorizontalAlignment.Center,
                        VerticalAlignment = VerticalAlignment.Center
                    };
                    centerDot.SetResourceReference(Shape.FillProperty, "LabelTertiary");
                    F<UniformGrid>("Compass").Children.Add(centerDot);
                    continue;
                }
                int dd = c;
                var rb = new RadioButton
                {
                    Style = (Style)Window.FindResource("Chip"),
                    GroupName = "dir",
                    Content = arrows[dd].ToString(),
                    Padding = new Thickness(0, 4, 0, 4),
                    Margin = new Thickness(2),
                    HorizontalContentAlignment = HorizontalAlignment.Center
                };
                rb.Click += (o, e) => SetDir(dd);
                arr[dd] = rb;
                F<UniformGrid>("Compass").Children.Add(rb);
            }
            compass.AddRange(arr);
            SetDir(dir);
        }

        private void SetDir(int d)
        {
            dir = d;
            aim = angle + Motion.Wrap(d * Math.PI / 4.0 - angle);
            compass[d].IsChecked = true;
        }

        private void SetAnim(string n)
        {
            if (!body.Clips.ContainsKey(n)) n = "idle";
            anim = n;
            t = 0;
            RadioButton activeRb;
            if (poseButtons.TryGetValue(n, out activeRb)) activeRb.IsChecked = true;

            scrubbing = true;
            F<Slider>("Scrub").Maximum = Math.Max(0, body.Clips[n].Frames - 1);
            F<Slider>("Scrub").Value = 0;
            scrubbing = false;
        }

        private void StepFrame(int d)
        {
            playing = false;
            int frames = body.Clips[anim].Frames;
            t = ((Math.Floor(t) + d) % frames + frames) % frames;
            Texts();
        }

        public void Tick(TimeSpan now)
        {
            if (now == last) return;
            double dt = Math.Min(0.1, (now - last).TotalSeconds);
            last = now;
            if (!Window.IsVisible || Window.WindowState == WindowState.Minimized) return;

            clock += dt;
            bool onPose = On("TabPose");
            if (petting > 0) petting -= dt;
            Clip clip = body.Clips[(petting > 0 && !onPose) ? "purr" : anim];

            if (playing || !onPose)
            {
                t += dt * clip.Fps * (onPose ? speed : 1.0);
            }

            double endLimit = clip.Frames + (clip.Loop ? 0.0 : clip.Fps * 0.6);
            if (t >= endLimit)
            {
                t = clip.Loop ? (t % clip.Frames) : 0.0;
            }

            int frameIdx = Math.Min((int)t, clip.Frames - 1);
            if (onPose)
            {
                scrubbing = true;
                F<Slider>("Scrub").Value = frameIdx;
                scrubbing = false;
                F<TextBlock>("FrameText").Text = prefs.T("프레임 ", "Frame ") + (frameIdx + 1) + " / " + clip.Frames;
            }

            PresentationSource ps = PresentationSource.FromVisual(Window);
            double dpiScale = (ps != null && ps.CompositionTarget != null) ? ps.CompositionTarget.TransformToDevice.M11 : 1.0;
            int cw = (int)(460 * dpiScale);
            int ch = (int)(420 * dpiScale);

            if (canvas == null || canvas.Width != cw)
            {
                if (canvas != null)
                {
                    gfx.Dispose();
                    canvas.Dispose();
                }
                canvas = new System.Drawing.Bitmap(cw, ch, System.Drawing.Imaging.PixelFormat.Format32bppPArgb);
                gfx = System.Drawing.Graphics.FromImage(canvas);
                surface = new WriteableBitmap(cw, ch, 96 * dpiScale, 96 * dpiScale, PixelFormats.Pbgra32, null);
                cat.Source = surface;
            }

            Motion.Spring(ref angle, ref spin, aim, 12.0, Math.Max(0.001, dt));
            motion.Preview(Math.Max(0.001, dt), clip.Name, Math.Min(t, clip.Loop ? t : (clip.Frames - 1)), angle, spin);

            float renderScale = (float)(186.0 * dpiScale);
            var drawn = studio.Draw(motion, s.CoatFor(s.Character), renderScale, 0, 0, false, s.Shading);

            gfx.Clear(System.Drawing.Color.Transparent);
            int groundY = (int)(ch * 0.74);
            gfx.DrawImageUnscaled(drawn, cw / 2 - studio.AX, groundY - studio.AY);
            Fx.Draw(gfx, clip.Name, Math.Min(t, clip.Frames - 0.01), clip.Frames, motion, clock, cw / 2f, groundY, renderScale);

            gfx.Flush(System.Drawing.Drawing2D.FlushIntention.Sync);
            var bd = canvas.LockBits(new System.Drawing.Rectangle(0, 0, cw, ch), System.Drawing.Imaging.ImageLockMode.ReadOnly, System.Drawing.Imaging.PixelFormat.Format32bppPArgb);
            surface.WritePixels(new Int32Rect(0, 0, cw, ch), bd.Scan0, bd.Stride * ch, bd.Stride);
            canvas.UnlockBits(bd);

            F<Ellipse>("Floor").RenderTransform = new TranslateTransform(0, 88.0);
        }

        private static BitmapSource ToSource(System.Drawing.Bitmap b)
        {
            using (var ms = new MemoryStream())
            {
                b.Save(ms, System.Drawing.Imaging.ImageFormat.Png);
                ms.Position = 0;
                return BitmapFrame.Create(ms, BitmapCreateOptions.None, BitmapCacheOption.OnLoad);
            }
        }

        public void SaveShot(string path)
        {
            var root = (FrameworkElement)Window.Content;
            double scale = 1.5;
            int w = Math.Max(1, (int)(root.ActualWidth * scale));
            int h = Math.Max(1, (int)(root.ActualHeight * scale));
            var rtb = new RenderTargetBitmap(w, h, 96 * scale, 96 * scale, PixelFormats.Pbgra32);
            var dv = new DrawingVisual();
            using (DrawingContext dc = dv.RenderOpen())
            {
                Rect rect = new Rect(0, 0, root.ActualWidth, root.ActualHeight);
                var bg = (Brush)Window.Resources["WindowBg"];
                dc.DrawRectangle(bg, null, rect);
                dc.DrawRectangle(new VisualBrush(root), null, rect);
            }
            rtb.Render(dv);
            var enc = new PngBitmapEncoder();
            enc.Frames.Add(BitmapFrame.Create(rtb));
            using (FileStream fs = File.Create(path))
            {
                enc.Save(fs);
            }
        }

        public void Open(string tab)
        {
            F<RadioButton>(tab).IsChecked = true;
        }
    }

    internal static class HigProgram
    {
        private static Settings settings;
        private static HigPrefs prefs;
        private static Overlay overlay;
        private static HigMainWindow window;
        private static System.Windows.Forms.NotifyIcon tray;
        private static System.Windows.Forms.ContextMenuStrip trayMenu;
        private static Dictionary<string, Body> cast;
        private static string path;
        private static bool told;
        private static bool quitting;
        private static bool customRegistered;

        private static void RegisterDedicatedCharacters()
        {
            if (customRegistered) return;
            customRegistered = true;

            CustomToys.InstallHook();

            var kuromiInfo = new CharacterInfo(
                "kuromi",
                "쿠로미",
                "Kuromi",
                "kuromi3d.bin",
                true,
                new Coat("kuromi", "쿠로미", "Kuromi", Pattern.Solid, 0xFFFCF9, 0xF79AC1, 0x2A2430, 0x2A2430, false),
                "분홍 해골 장식의 검은 광대 후드와 악마 꼬리를 흔들며 새침하게 움직입니다.",
                "Cheeky black jester hood with pink skull emblem, wagging imp tail, and mischievous grins."
            );

            var myMelodyInfo = new CharacterInfo(
                "mymelody",
                "마이멜로디",
                "My Melody",
                "mymelody3d.bin",
                true,
                new Coat("mymelody", "마이멜로디", "My Melody", Pattern.Solid, 0xF794B8, 0xF794B8, 0x372218, 0xFFFCF9, false),
                "하얀 꽃이 달린 분홍 토끼 후드를 쓰고 폴짝폴짝 뛰어다닙니다.",
                "Sweet pink bunny hood with white flower ornament, springy hops, and gentle smiles."
            );

            // Dedicated 2-character edition: Kuromi (default) & My Melody only
            CharacterInfo.All = new[] { kuromiInfo, myMelodyInfo };
            CharacterInfo.DittoTargets = new string[0];
        }

        private static Dictionary<string, Body> LoadAllBodies()
        {
            RegisterDedicatedCharacters();
            var dict = new Dictionary<string, Body>();
            Assembly outerAsm = Assembly.GetExecutingAssembly();
            foreach (CharacterInfo ci in CharacterInfo.All)
            {
                using (Stream localStream = outerAsm.GetManifestResourceStream(ci.Resource))
                {
                    dict[ci.Id] = new Body(localStream, ci.InkRim, ci.Id);
                }
            }
            // Zero-overhead fallback pointer so Overlay.PickBody("usagiGreen") never misses
            dict["usagiGreen"] = dict["kuromi"];
            return dict;
        }

        private static void EnsureValidCharacter(Settings st, bool isFirstRun)
        {
            if (isFirstRun || (st.Character != "kuromi" && st.Character != "mymelody"))
            {
                st.Character = "kuromi";
            }
        }

        public static int Run(string[] args)
        {
            RegisterDedicatedCharacters();
            if (args.Length == 2 && args[0] == "--guard")
            {
                int pid;
                if (int.TryParse(args[1], out pid))
                {
                    MeowCursor.Pointer.Guard(pid);
                    return 0;
                }
            }
            if (args.Length == 1 && args[0] == "--restore-pointer")
            {
                MeowCursor.Pointer.Restore();
                return 0;
            }
            if (args.Length == 2 && args[0] == "--render-hig-shots")
            {
                return RenderVerificationShots(args[1]);
            }

            bool trayOnly = Array.IndexOf(args, "--tray") >= 0;
            bool createdNew;
            using (var showEvt = new EventWaitHandle(false, EventResetMode.AutoReset, @"Local\CharacterCursor.Show"))
            using (var mutex = new Mutex(true, @"Local\CharacterCursor.One", out createdNew))
            {
                if (!createdNew)
                {
                    showEvt.Set();
                    return 0;
                }

                path = HigPrefs.SettingsFilePath;
                bool firstRun = !File.Exists(path);
                settings = Settings.Load(path);
                prefs = HigPrefs.Load();

                if (firstRun)
                {
                    // Default to Kuromi, sound enabled, keep original cursor, and NEVER hide when clicking maximized apps
                    settings.Character = "kuromi";
                    settings.Laser = false;
                    settings.HideFullscreen = false;
                    settings.Sound = true;
                    settings.Toys = true;
                    prefs.FullscreenFixMigrated = true;
                    settings.Save(path);
                    prefs.Save();
                }
                else
                {
                    bool saveSettings = false;
                    if (settings.Character != "kuromi" && settings.Character != "mymelody")
                    {
                        settings.Character = "kuromi";
                        saveSettings = true;
                    }
                    if (!prefs.FullscreenFixMigrated)
                    {
                        // Turn off HideFullscreen which caused character to vanish when clicking Antigravity/Discord/Browser
                        prefs.FullscreenFixMigrated = true;
                        prefs.Save();
                        if (settings.HideFullscreen)
                        {
                            settings.HideFullscreen = false;
                            saveSettings = true;
                        }
                    }
                    if (saveSettings) settings.Save(path);
                    if (settings.Laser)
                    {
                        MeowCursor.Pointer.Restore();
                    }
                }

                cast = LoadAllBodies();

                try
                {
                    using (new Studio(cast["kuromi"])) { }
                }
                catch (NotSupportedException ex)
                {
                    MessageBox.Show(
                        prefs.T(
                            "Character Cursor를 실행하려면 OpenGL 3.3 이상을 지원하는 그래픽 드라이버가 필요합니다.\n\n",
                            "Character Cursor needs a graphics card with OpenGL 3.3. Try updating the graphics driver.\n\n") + ex.Message,
                        "Character Cursor");
                    return 1;
                }

                overlay = new Overlay(cast, settings);
                CustomVoices.InstallInto(overlay.voice);
                overlay.voice.Character = settings.Character;

                var app = new Application { ShutdownMode = ShutdownMode.OnExplicitShutdown };

                AppDomain.CurrentDomain.UnhandledException += (o, e) => MeowCursor.Pointer.Restore();
                app.SessionEnding += (o, e) =>
                {
                    quitting = true;
                    overlay.Stop();
                };

                overlay.ToggleRequested += () =>
                {
                    app.Dispatcher.BeginInvoke(new Action(() =>
                    {
                        settings.Enabled = !settings.Enabled;
                        Changed();
                        if (window != null) window.Sync();
                    }));
                };

                ThreadPool.RegisterWaitForSingleObject(showEvt, (s2, t2) =>
                {
                    app.Dispatcher.BeginInvoke(new Action(Show));
                }, null, -1, false);

                SetupTray(app);
                overlay.Start();
                NativeDwm.EnsureOverlayClassCursor(overlay);

                CheckForUpdates(app, false);

                if (!trayOnly || firstRun) Show();

                app.Run();
                overlay.Stop();
                if (tray != null) tray.Dispose();
                settings.Save(path);
                prefs.Save();
                GC.KeepAlive(mutex);
            }
            return 0;
        }

        private static void CheckForUpdates(Application app, bool manual)
        {
            HigGitHubUpdater.CheckAsync(prefs, manual, () =>
            {
                if (app != null)
                {
                    app.Dispatcher.BeginInvoke(new Action(() =>
                    {
                        if (window != null) window.Texts();
                    }));
                }
            });
        }

        private static void ApplyUpdateNow(Application app)
        {
            HigGitHubUpdater.DownloadAndApplyAsync(
                prefs,
                () =>
                {
                    if (app != null)
                    {
                        app.Dispatcher.BeginInvoke(new Action(() =>
                        {
                            if (window != null) window.Texts();
                        }));
                    }
                },
                () =>
                {
                    if (app != null)
                    {
                        app.Dispatcher.BeginInvoke(new Action(() =>
                        {
                            quitting = true;
                            app.Shutdown();
                        }));
                    }
                });
        }

        private static void DispatchCompanionAction(string cmd)
        {
            if (overlay == null || string.IsNullOrEmpty(cmd)) return;

            if (cmd == "voice-preview")
            {
                // Play voice preview immediately using current character & volume even before saving
                overlay.voice.Character = settings.Character;
                overlay.voice.Level = Math.Max(25, settings.Volume);
                overlay.voice.Play("meow");
                overlay.Ask("meow");
                return;
            }
            if (cmd == "mew")
            {
                if (settings.Sound && settings.Volume > 0)
                {
                    overlay.voice.Character = settings.Character;
                    overlay.voice.Level = settings.Volume;
                    overlay.voice.Play("mew");
                }
                return;
            }
            if (cmd.StartsWith("preview-voice:", StringComparison.Ordinal))
            {
                string pose = cmd.Substring("preview-voice:".Length);
                if (pose == "wake") pose = "mew";
                if (settings.Sound && settings.Volume > 0)
                {
                    overlay.voice.Character = settings.Character;
                    overlay.voice.Level = settings.Volume;
                    overlay.voice.Play(pose);
                }
                return;
            }

            overlay.Ask(cmd);

            // Accompany custom poses and toy spawns with character voice effects!
            if (settings.Sound && settings.Volume > 0)
            {
                overlay.voice.Character = settings.Character;
                overlay.voice.Level = settings.Volume;
                if (cmd == "iyada" || cmd == "please" || cmd == "cry")
                {
                    overlay.voice.Play(cmd);
                }
                else if (cmd == "Yarn" || cmd == "Mouse" || cmd == "Butterfly" || cmd == "Box" || cmd == "Cushion")
                {
                    overlay.voice.Play("mew");
                }
            }
        }

        private static void RenderToyShowcaseSheet(Studio st, Body kuromi, Body melody, string outPath)
        {
            int cellW = 360, cellH = 340;
            using (var sheet = new System.Drawing.Bitmap(cellW * 3, cellH * 2, System.Drawing.Imaging.PixelFormat.Format32bppPArgb))
            using (var g = System.Drawing.Graphics.FromImage(sheet))
            {
                g.Clear(System.Drawing.Color.FromArgb(244, 243, 248));
                g.SmoothingMode = System.Drawing.Drawing2D.SmoothingMode.AntiAlias;
                using (var font = new System.Drawing.Font("Malgun Gothic", 12f, System.Drawing.FontStyle.Bold))
                using (var subFont = new System.Drawing.Font("Malgun Gothic", 9.5f, System.Drawing.FontStyle.Regular))
                using (var brush = new System.Drawing.SolidBrush(System.Drawing.Color.FromArgb(40, 36, 48)))
                using (var subBrush = new System.Drawing.SolidBrush(System.Drawing.Color.FromArgb(115, 110, 126)))
                using (var cardBr = new System.Drawing.SolidBrush(System.Drawing.Color.White))
                using (var borderPen = new System.Drawing.Pen(System.Drawing.Color.FromArgb(220, 218, 228), 1.2f))
                {
                    string[] titles = new[]
                    {
                        "1. 해골 리본볼 (Skull Ribbon Ball)",
                        "2. 태엽 바쿠 인형 (Wind-up Baku)",
                        "3. 하트 리본 나비 (Heart Butterfly)",
                        "4. 리본 선물상자 (Gift Box + 마이멜로디)",
                        "5. 레이스 하트 방석 (Lace Cushion + 쿠로미)",
                        "6. 쿠로미 & 마이멜로디 투샷"
                    };
                    string[] subs = new[]
                    {
                        "굴러다니며 리본과 분홍 해골 엠블럼이 회전",
                        "황금 태엽이 돌며 아장아장 도망가는 바쿠",
                        "하트·레이스 날개를 파닥이며 날아다니는 나비",
                        "상자 속으로 폴짝 뛰어들어 빼꼼 내다보기 (2레이어)",
                        "프릴 레이스 방석 위에서 식빵 굽기 & 낮잠",
                        "슬림 2.2등신 비율 + 21종 전용 효과음·목소리"
                    };

                    for (int i = 0; i < 6; i++)
                    {
                        int col = i % 3, row = i / 3;
                        int ox = col * cellW + 12, oy = row * cellH + 12;
                        int cw = cellW - 24, ch = cellH - 24;
                        g.FillRectangle(cardBr, ox, oy, cw, ch);
                        g.DrawRectangle(borderPen, ox, oy, cw, ch);
                        g.DrawString(titles[i], font, brush, ox + 14, oy + 12);
                        g.DrawString(subs[i], subFont, subBrush, ox + 14, oy + 34);

                        float cx = ox + cw * 0.5f;
                        float gy = oy + ch * 0.78f;

                        if (i == 0)
                        {
                            CustomToys.Draw(g, Toy.Yarn, cx, gy, 300f, 0.45, false, false);
                        }
                        else if (i == 1)
                        {
                            CustomToys.Draw(g, Toy.Mouse, cx, gy, 300f, 0.35, false, false);
                        }
                        else if (i == 2)
                        {
                            CustomToys.Draw(g, Toy.Butterfly, cx, gy + 45f, 290f, 0.30, false, false);
                        }
                        else if (i == 3)
                        {
                            // My Melody sitting inside the 2-layer Ribbon Gift Box!
                            CustomToys.Draw(g, Toy.Box, cx, gy, 210f, 0.0, false, false);
                            var m = new Motion(melody);
                            for (int k = 0; k < 30; k++) m.Preview(0.04, "sit_loop", 10.0, 0.15, 0);
                            var drawn = st.Draw(m, CharacterInfo.Find("mymelody").FixedCoat, 155f, 0, 0, false, true);
                            g.DrawImageUnscaled(drawn, (int)cx - st.AX, (int)(gy - 14f) - st.AY);
                            CustomToys.Draw(g, Toy.Box, cx, gy, 210f, 0.0, true, false);
                        }
                        else if (i == 4)
                        {
                            // Kuromi resting on the Lace Heart Cushion!
                            CustomToys.Draw(g, Toy.Cushion, cx, gy, 215f, 0.0, false, false);
                            var m = new Motion(kuromi);
                            for (int k = 0; k < 30; k++) m.Preview(0.04, "sit_loop", 8.0, -0.22, 0);
                            var drawn = st.Draw(m, CharacterInfo.Find("kuromi").FixedCoat, 158f, 0, 0, false, true);
                            g.DrawImageUnscaled(drawn, (int)cx - st.AX, (int)(gy - 10f) - st.AY);
                        }
                        else
                        {
                            var mk = new Motion(kuromi);
                            for (int k = 0; k < 30; k++) mk.Preview(0.04, "please", 14.0, -0.18, 0);
                            var dk = st.Draw(mk, CharacterInfo.Find("kuromi").FixedCoat, 162f, 0, 0, false, true);
                            g.DrawImageUnscaled(dk, (int)(cx - 72f) - st.AX, (int)(gy + 8f) - st.AY);

                            var mm = new Motion(melody);
                            for (int k = 0; k < 30; k++) mm.Preview(0.04, "please", 14.0, 0.18, 0);
                            var dm = st.Draw(mm, CharacterInfo.Find("mymelody").FixedCoat, 160f, 0, 0, false, true);
                            g.DrawImageUnscaled(dm, (int)(cx + 72f) - st.AX, (int)(gy + 8f) - st.AY);
                        }
                    }
                }
                sheet.Save(outPath, System.Drawing.Imaging.ImageFormat.Png);
            }
        }

        private static int RenderVerificationShots(string outDir)
        {
            Directory.CreateDirectory(outDir);
            var s = new Settings { Character = "kuromi", Laser = false, Sound = true, Toys = true };
            var p = new HigPrefs { Korean = true, Dark = false };
            var bodies = LoadAllBodies();

            using (var st = new Studio(bodies["kuromi"]))
            {
                RenderToyShowcaseSheet(st, bodies["kuromi"], bodies["mymelody"], System.IO.Path.Combine(outDir, "00_custom_toys_sheet.png"));
            }

            var app = new Application { ShutdownMode = ShutdownMode.OnExplicitShutdown };
            var win = new HigMainWindow(s, p, bodies, () => { }, () => { }, _ => { }, () => { }, () => { });

            win.Window.WindowStartupLocation = WindowStartupLocation.Manual;
            win.Window.Left = -3200;
            win.Window.Top = -3200;
            win.Window.Show();

            Action<string> snap = fileName =>
            {
                win.Window.UpdateLayout();
                win.Tick(TimeSpan.FromSeconds(0.5));
                win.Tick(TimeSpan.FromSeconds(0.55));
                win.Window.UpdateLayout();
                win.SaveShot(System.IO.Path.Combine(outDir, fileName));
            };

            // 1. Light Korean - Home Tab (Kuromi default, 2-character cards + custom toys)
            s.Character = "kuromi";
            win.Open("TabCat");
            win.Sync();
            snap("01_light_ko_kuromi_home.png");

            // 2. Light Korean - Home Tab (My Melody selected)
            s.Character = "mymelody";
            win.Open("TabCat");
            win.Sync();
            snap("02_light_ko_mymelody_home.png");

            // 3. Light Korean - Settings Tab (Original cursor kept, custom toys, sound, GitHub auto-updater)
            s.Character = "kuromi";
            s.Laser = false;
            win.Open("TabHow");
            win.Sync();
            snap("03a_light_ko_settings_cursor.png");
            win.F<FrameworkElement>("UpdateGroupCard").BringIntoView();
            snap("03_light_ko_settings_updater.png");

            // 4. Dark Korean - Update Available Banner Preview
            p.Dark = true;
            p.LatestTag = "1.1.0";
            p.UpdateStateKo = "새 버전 v1.1.0 출시! '지금 업데이트'를 누르면 앱 안에서 자동 설치됩니다.";
            win.ApplyTheme(true);
            win.Open("TabHow");
            win.Sync();
            win.F<FrameworkElement>("UpdateGroupCard").BringIntoView();
            snap("04_dark_ko_update_ready.png");

            win.Window.Hide();
            app.Shutdown();
            return 0;
        }

        public static void Changed()
        {
            EnsureValidCharacter(settings, false);
            if (overlay != null)
            {
                overlay.voice.Character = settings.Character;
                overlay.Apply(settings);
            }
            if (settings != null && path != null) settings.Save(path);
        }

        public static void Show()
        {
            if (window == null)
            {
                Application curApp = Application.Current;
                window = new HigMainWindow(
                    settings,
                    prefs,
                    cast,
                    Changed,
                    () => { if (trayMenu != null) trayMenu.Renderer = new HigTrayRenderer(prefs.Dark); },
                    DispatchCompanionAction,
                    () => CheckForUpdates(curApp, true),
                    () => ApplyUpdateNow(curApp));

                window.Window.Closing += (o, e) =>
                {
                    if (quitting) return;
                    e.Cancel = true;
                    window.Window.Hide();
                    if (!told && tray != null)
                    {
                        told = true;
                        tray.ShowBalloonTip(
                            3500,
                            "Character Cursor",
                            prefs.T(
                                "캐릭터는 계속 활동 중입니다. 시계 옆 쿠로미 트레이 아이콘에서 설정을 열거나 종료할 수 있어요.",
                                "Your companion is still active. Click the Kuromi tray icon by the clock to open settings or quit."),
                            System.Windows.Forms.ToolTipIcon.None);
                    }
                };
            }
            window.Sync();
            window.Window.Show();
            if (window.Window.WindowState == WindowState.Minimized)
                window.Window.WindowState = WindowState.Normal;
            window.Window.Activate();
        }

        private static void SetupTray(Application app)
        {
            using (Stream ico = Assembly.GetExecutingAssembly().GetManifestResourceStream("kuromi.ico"))
            {
                tray = new System.Windows.Forms.NotifyIcon
                {
                    Text = "Character Cursor",
                    Icon = new System.Drawing.Icon(ico, System.Windows.Forms.SystemInformation.SmallIconSize),
                    Visible = true
                };
            }

            trayMenu = new System.Windows.Forms.ContextMenuStrip
            {
                Font = new System.Drawing.Font("Malgun Gothic", 9.25f),
                Renderer = new HigTrayRenderer(prefs.Dark),
                ShowImageMargin = true
            };

            tray.ContextMenuStrip = trayMenu;
            tray.MouseClick += (o, e) =>
            {
                if (e.Button == System.Windows.Forms.MouseButtons.Left) Show();
            };

            trayMenu.Opening += (o, e) =>
            {
                e.Cancel = false;
                trayMenu.Renderer = new HigTrayRenderer(prefs.Dark);
                trayMenu.Items.Clear();

                AddItem(trayMenu.Items, prefs.T("설정 열기…", "Settings…"), false, Show);
                AddItem(trayMenu.Items, prefs.T("화면에 캐릭터 표시", "Show companion"), settings.Enabled, () => settings.Enabled = !settings.Enabled);
                trayMenu.Items.Add(new System.Windows.Forms.ToolStripSeparator());

                // Direct 2-character switch right on top of tray menu!
                foreach (CharacterInfo info in CharacterInfo.All)
                {
                    CharacterInfo ci = info;
                    AddItem(trayMenu.Items, HigLocale.CharName(ci, prefs), ci.Id == settings.Character, () => settings.Character = ci.Id);
                }
                trayMenu.Items.Add(new System.Windows.Forms.ToolStripSeparator());

                var toyMenu = new System.Windows.Forms.ToolStripMenuItem(prefs.T("전용 장난감 꺼내기", "Spawn custom toy"));
                trayMenu.Items.Add(toyMenu);
                foreach (string[] row in HigLocale.ToyList)
                {
                    string tname = row[0];
                    AddItem(toyMenu.DropDownItems, prefs.T(row[1], row[2]), false, () => DispatchCompanionAction(tname));
                }

                AddItem(trayMenu.Items, prefs.T("목소리 · 인사 듣기", "Play voice chirp"), false, () => DispatchCompanionAction("voice-preview"));
                if (settings.Character == "kuromi")
                {
                    AddItem(trayMenu.Items, prefs.T("새침 엉덩이 흔들기", "Cheeky wiggle"), false, () => DispatchCompanionAction("iyada"));
                }
                AddItem(trayMenu.Items, prefs.T("양손 애교 포즈", "Cute pose"), false, () => DispatchCompanionAction("please"));
                AddItem(trayMenu.Items, prefs.T("신나는 댄스", "Happy dance"), false, () => DispatchCompanionAction("dance"));
                AddItem(trayMenu.Items, prefs.T("울먹이기", "Cry"), false, () => DispatchCompanionAction("cry"));

                trayMenu.Items.Add(new System.Windows.Forms.ToolStripSeparator());
                AddItem(trayMenu.Items, prefs.T("효과음 및 목소리", "Voice & sound"), settings.Sound, () => settings.Sound = !settings.Sound);
                AddItem(trayMenu.Items, prefs.T("원래 마우스 커서 유지", "Keep original cursor"), !settings.Laser, () => settings.Laser = false);
                AddItem(trayMenu.Items, prefs.T("빨간 레이저 점", "Red laser dot"), settings.Laser, () => settings.Laser = true);

                trayMenu.Items.Add(new System.Windows.Forms.ToolStripSeparator());
                if (!string.IsNullOrEmpty(prefs.LatestTag))
                {
                    AddItem(trayMenu.Items, prefs.T("새 버전 v" + prefs.LatestTag + " 지금 업데이트", "Install update v" + prefs.LatestTag), false, () => ApplyUpdateNow(app));
                }
                else
                {
                    AddItem(trayMenu.Items, prefs.T("업데이트 확인", "Check for updates"), false, () =>
                    {
                        Show();
                        if (window != null) window.Open("TabHow");
                        CheckForUpdates(app, true);
                    });
                }

                trayMenu.Items.Add(new System.Windows.Forms.ToolStripSeparator());
                AddItem(trayMenu.Items, prefs.T("종료", "Quit"), false, () =>
                {
                    quitting = true;
                    app.Shutdown();
                });
            };
        }

        private static void AddItem(System.Windows.Forms.ToolStripItemCollection to, string text, bool check, Action act)
        {
            var mi = new System.Windows.Forms.ToolStripMenuItem(text)
            {
                Checked = check,
                Padding = new System.Windows.Forms.Padding(4, 3, 4, 3)
            };
            mi.Click += (o, e) =>
            {
                act();
                Changed();
                if (window != null) window.Sync();
            };
            to.Add(mi);
        }

        public static void OpenUrl(string url)
        {
            try
            {
                Process.Start(new ProcessStartInfo(url) { UseShellExecute = true });
            }
            catch { }
        }

        public static bool GetAutoStart()
        {
            try
            {
                using (RegistryKey key = Registry.CurrentUser.OpenSubKey(@"Software\Microsoft\Windows\CurrentVersion\Run"))
                {
                    return key != null && key.GetValue("CharacterCursor") != null;
                }
            }
            catch
            {
                return false;
            }
        }

        public static void SetAutoStart(bool on)
        {
            try
            {
                using (RegistryKey key = Registry.CurrentUser.CreateSubKey(@"Software\Microsoft\Windows\CurrentVersion\Run"))
                {
                    if (on)
                        key.SetValue("CharacterCursor", "\"" + Assembly.GetEntryAssembly().Location + "\" --tray");
                    else
                        key.DeleteValue("CharacterCursor", false);
                }
            }
            catch { }
        }
    }
}

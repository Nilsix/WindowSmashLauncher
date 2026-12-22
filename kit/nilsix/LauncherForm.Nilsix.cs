using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.Json;
using System.Threading.Tasks;
using OpenSmash.Core;

namespace OpenSmash.Launcher
{
    // NILSIX TOOLS (top menu, between COMPETITIVE and SETTINGS): the tools of github.com/Nilsix/WindowSmashLauncher. That
    // kit builds this launcher from the release's own sources with this page added (kit\nilsix_launcher.ps1); the game
    // is the release's, so nothing here changes what is played online.
    // Mods sync: MAKE THE FILE runs mods_sync.py make (embedded, Nilsix.mods_sync.py) with the folder's Python. It writes
    // "Synchro mods\Synchro mods - <name>.bat" (English: "Mods sync\...") in the OpenSmash folder and shows it (kit
    // 5.10); a friend double-clicks it, their OpenSmash closes, and their mods become these: the same folders, switches,
    // order and versions, then checked against the set the game reports online. Its steps show in the bar at the bottom
    // (SetLoad), as OpenSmash's own jobs do on the MODS page.
    // MAKE A FUSION FILE runs make --fuse: "Fusion mods\Fusion mods - <name>.bat" ("Mods fusion\...") adds the mods
    // turned on here to the friend's, none of theirs turned off, then writes and shows in their OpenSmash folder the sync
    // file they send back. The SHOW buttons show the newest file of each kind, or its folder.
    // Friends (kit 6.0): the page's first tab, the same sync and fusion asked from launcher to launcher.
    // Updates: this launcher keeps itself and this page up to date (the kit's .bat is only needed to install). At each
    // start, kit\nilsix_launcher.ps1 with the newest kit files of GitHub, in the background: when they changed, this
    // release's launcher is built again with them, and (kit 5.9) this one closes and the new one starts, as soon as
    // nothing would be cut (NilsixRestartTick). And OpenSmash's self-update builds the new release's launcher with this
    // page instead of downloading the release's (NilsixReplaceLauncherAsync); the release's own when that fails, as before.
    public partial class LauncherForm
    {
        Process? _nilsixProc;
        readonly List<string> _nilsixLog = new();
        string? _nilsixFile, _nilsixPrint;
        bool _nilsixFailed, _nilsixWatch, _nilsixFuse;

        static bool NilsixFr => UiLocale.Language.StartsWith("fr", StringComparison.OrdinalIgnoreCase);
        static string NT(string en, string fr) => NilsixFr ? fr : en;

        // (NILSIX_KIT_URL: another place for the kit files, for tests: file:///D:/WindowSmashLauncher/kit/)
        static string NilsixKitUrl => Environment.GetEnvironmentVariable("NILSIX_KIT_URL") is { Length: > 0 } u ? u
            : "https://raw.githubusercontent.com/Nilsix/WindowSmashLauncher/main/kit/";
        static readonly string[] NilsixKitFiles = { "nilsix_launcher.ps1", "nilsix/LauncherForm.Nilsix.cs", "mods_sync.py" };
        static string NilsixWork => Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "WindowSmash-setup", "nilsix-launcher");
        static Task<int>? s_nilsixKit;   // (the start's check; an update waits for it: one build at a time)
        readonly bool _nilsixBoot = NilsixBoot();
        static System.Windows.Forms.Timer? s_nilsixRestartTimer;
        static LauncherForm? s_nilsixForm;
        static bool s_nilsixRestarting;

        static bool NilsixBoot()
        {
            // (not with OPENSMASH_UPDATE=off, nor in a git checkout: no update there; record.json: the kit built this exe)
            string repo = Path.GetDirectoryName(Updater.ExePath) ?? "";
            if (Updater.Off || s_nilsixKit != null || Directory.Exists(Path.Combine(repo, ".git"))
                || !File.Exists(Path.Combine(NilsixWork, "record.json"))) return false;
            s_nilsixKit = Task.Run(() => NilsixKit(repo, null));
            // (not in the launcher a restart started: one restart per update, never a loop)
            if (Environment.GetEnvironmentVariable("NILSIX_RESTARTED") != "1")
            {
                s_nilsixRestartTimer = new System.Windows.Forms.Timer { Interval = 1000 };
                s_nilsixRestartTimer.Tick += (_, _) => NilsixRestartTick();
                s_nilsixRestartTimer.Start();
            }
            return true;
        }

        // Each second on the window's thread, until the start's check ends: when it built the kit's update (10), this
        // launcher restarts with it once nothing would be cut. (The check is static and knows no window: the first
        // LauncherForm open, remembered before the game can hide it.)
        static void NilsixRestartTick()
        {
            s_nilsixForm ??= System.Windows.Forms.Application.OpenForms.OfType<LauncherForm>().FirstOrDefault();
            if (s_nilsixKit is not { IsCompleted: true } kit || s_nilsixForm == null) return;
            bool built = kit.IsCompletedSuccessfully && kit.Result == 10 && !s_nilsixForm.IsDisposed;
            if (built && !s_nilsixForm.NilsixIdle) return;
            s_nilsixRestartTimer?.Stop();
            s_nilsixRestartTimer?.Dispose();
            s_nilsixRestartTimer = null;
            if (built) s_nilsixForm.NilsixRestart();
        }

        // nothing a restart would cut: no game, no job (Busy: the bar at the bottom, a build, an install...), no question
        // or setting being answered, no sign-in; the window shown (minimized, it waits: no window popping up over a game)
        bool NilsixIdle => Visible && WindowState != System.Windows.Forms.FormWindowState.Minimized && !Busy && !_waitingForGame
            && !NilsixRuns(_gameProcess) && !NilsixRuns(_shaderProc) && !NilsixRuns(_maintenanceProcess) && _nilsixProc == null && !_nfWorking && _nfSignIn == null
            && _prepInflight is not { IsCompleted: false } && _editingKey == null && !_accountBusy && !_discordBusy && !NilsixPrompt;

        // a question painted over the page (OnPaint's last ones)
        bool NilsixPrompt => _newModsPrompt || _updatePrompt || _shaderPrompt || _pluginPrompt || _rebuildPrompt || _sharePrompt || _checkModsPrompt || _showSetupPrompt;

        static bool NilsixRuns(Process? p)
        {
            try { return p != null && !p.HasExited; }
            catch (InvalidOperationException) { return false; }   // (no process behind it)
            catch (System.ComponentModel.Win32Exception) { return true; }
        }

        // the bar at the bottom says it (Busy then: nothing else starts) for 2.5 s, then the folder's OpenSmash.exe (the one
        // just built) starts once this one has closed; when that cannot start, this one stays open (from the next start)
        void NilsixRestart()
        {
            s_nilsixRestarting = true;
            SetLoad(NT("NILSIX TOOLS UPDATED: THE LAUNCHER STARTS AGAIN", "NILSIX TOOLS MIS À JOUR : LE LAUNCHER REDÉMARRE"), -1);
            Invalidate();
            var wait = new System.Windows.Forms.Timer { Interval = 2500 };
            wait.Tick += (_, _) =>
            {
                wait.Stop();
                wait.Dispose();
                if (NilsixStartAgain()) { Close(); return; }
                s_nilsixRestarting = false;
                ClearLoad();
                Invalidate();
            };
            wait.Start();
        }

        // A hidden PowerShell that waits for this process to end (Program.cs's single-instance mutex would turn the new one
        // away) and then starts OpenSmash.exe as its shortcut does. Not with --updated: that would apply a pending release
        // update by itself (MaybeShowBootPrompts). NILSIX_RESTARTED: the new one does not restart again.
        static bool NilsixStartAgain()
        {
            try
            {
                var psi = new ProcessStartInfo("powershell.exe") { UseShellExecute = false, CreateNoWindow = true };
                foreach (string a in new[] { "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", NilsixStartAgainPs1 })
                    psi.ArgumentList.Add(a);
                psi.Environment["NILSIX_RESTARTED"] = "1";
                psi.Environment["NILSIX_WAIT_PID"] = Environment.ProcessId.ToString(System.Globalization.CultureInfo.InvariantCulture);
                psi.Environment["NILSIX_EXE"] = Path.Combine(Path.GetDirectoryName(Updater.ExePath) ?? "", "OpenSmash.exe");
                using var p = Process.Start(psi);
                if (p == null) return false;
                NilsixAllowForeground(-1);   // (ASFW_ANY: this window is in front, the new one may come in front too)
                return true;
            }
            catch (Exception e) when (e is System.ComponentModel.Win32Exception or InvalidOperationException or IOException) { return false; }
        }

        const string NilsixStartAgainPs1 =
            "$p = Get-Process -Id ([int]$env:NILSIX_WAIT_PID) -ErrorAction SilentlyContinue; if ($p) { [void]$p.WaitForExit(60000) }; " +
            "$exe = $env:NILSIX_EXE; Remove-Item Env:NILSIX_WAIT_PID, Env:NILSIX_EXE; " +
            "Start-Process -FilePath $exe -WorkingDirectory (Split-Path -Parent $exe)";

        [System.Runtime.InteropServices.DllImport("user32.dll", EntryPoint = "AllowSetForegroundWindow")]
        static extern bool NilsixAllowForeground(int processId);

        // kit\nilsix_launcher.ps1 with the newest kit files, for release r (null: the one this exe was built for). 0 =
        // OpenSmash.exe is already that one, 10 = built and put in place, 1 = not built (GitHub out of reach too).
        static async Task<int> NilsixKit(string repo, Release? r)
        {
            var text = new StringBuilder(DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss ") + (r == null ? "start" : "update to " + r.Version) + Environment.NewLine);
            int code = 1;
            try
            {
                var files = new List<(string Name, byte[] Bytes)>();   // (all three first: never a build from two kits)
                foreach (string f in NilsixKitFiles) files.Add((f, await Releases.GetAsync(NilsixKitUrl + f)));
                string dir = Path.Combine(NilsixWork, "kit");
                foreach (var (name, bytes) in files)
                {
                    string dst = Path.Combine(dir, name.Replace('/', Path.DirectorySeparatorChar));
                    Directory.CreateDirectory(Path.GetDirectoryName(dst)!);
                    File.WriteAllBytes(dst, bytes);
                }
                var psi = new ProcessStartInfo("powershell.exe")
                {
                    UseShellExecute = false, CreateNoWindow = true, WorkingDirectory = dir,
                    RedirectStandardOutput = true, RedirectStandardError = true,
                    StandardOutputEncoding = Encoding.UTF8, StandardErrorEncoding = Encoding.UTF8,
                };
                foreach (string a in new[] { "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", Path.Combine(dir, "nilsix_launcher.ps1"), repo })
                    psi.ArgumentList.Add(a);
                if (r != null) { psi.ArgumentList.Add(r.Version.ToString()); psi.ArgumentList.Add(r.Commit); }
                using var p = Process.Start(psi) ?? throw new InvalidOperationException("PowerShell did not start");
                try { p.PriorityClass = ProcessPriorityClass.BelowNormal; } catch (Exception e) when (e is InvalidOperationException or System.ComponentModel.Win32Exception) { }   // (dotnet too: beside the game)
                var err = p.StandardError.ReadToEndAsync();
                text.Append(await p.StandardOutput.ReadToEndAsync()).Append(await err);
                await p.WaitForExitAsync();
                code = p.ExitCode;
            }
            catch (Exception e) { text.AppendLine(e.Message); }
            text.AppendLine("code " + code);
            try
            {
                string log = Path.Combine(NilsixWork, "update.log");
                if (File.Exists(log) && new FileInfo(log).Length > 256 * 1024) File.Delete(log);
                File.AppendAllText(log, text.ToString());
            }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
            return code;
        }

        // SelfUpdateLauncherAsync's download, in this launcher: the new release's launcher built here with this page. The
        // release's own when that fails, or when this exe is not the folder's: StartUpdated starts this exe again, which
        // must then be the new release's, else it would update itself again and again (0 or 10: the script checked the
        // built exe's version; FileVersionInfo here would read this running exe's, the path's file being the new one).
        async Task NilsixReplaceLauncherAsync(Release r, string atRoot)
        {
            if (string.Equals(Path.GetFullPath(Updater.ExePath), Path.GetFullPath(atRoot), StringComparison.OrdinalIgnoreCase)
                && File.Exists(Path.Combine(NilsixWork, "record.json")))
            {
                SetLoad(NT("BUILDING THE LAUNCHER WITH NILSIX TOOLS", "COMPILATION DU LAUNCHER AVEC NILSIX TOOLS"), -1);
                if (s_nilsixKit != null) await s_nilsixKit;
                int code = await Task.Run(() => NilsixKit(_repo, r));
                if (code == 0 || code == 10)
                {
                    Updater.Log(_repo, "launcher " + r.Version + " built with NILSIX TOOLS");
                    return;
                }
                Updater.Log(_repo, $"NILSIX TOOLS: launcher {r.Version} not built (code {code}): the release's instead");
                SetLoad("UPDATING THE LAUNCHER", -1);
            }
            await Updater.ReplaceLauncherAsync(r, default, null, atRoot);
        }

        bool ActivateNilsixHit(string id)
        {
            if (id.StartsWith("nilsix:f:", StringComparison.Ordinal)) { NilsixFriendHit(id.Substring(9)); return true; }
            switch (id)
            {
                case "nilsix:tab": _nilsixFiles = !_nilsixFiles; Invalidate(); return true;
                case "nav:nilsix": GoView("nilsix"); return true;
                case "nilsix:sync-make": NilsixMakeSync(false); return true;
                case "nilsix:sync-fuse": NilsixMakeSync(true); return true;
                case "nilsix:sync-open": NilsixShow(NilsixNewest(false)); return true;
                case "nilsix:fuse-open": NilsixShow(NilsixNewest(true)); return true;
                case "nilsix:modsearch": if (_nilsixSearch is { Visible: true } box) { box.Focus(); box.SelectAll(); } return true;
                case "nilsix:modsearch-clear": _nilsixSearch?.Clear(); return true;
                case "nilsix:modfilter:0": NilsixModFilter(0); return true;
                case "nilsix:modfilter:1": NilsixModFilter(1); return true;
                case "nilsix:modfilter:2": NilsixModFilter(2); return true;
            }
            return false;
        }

        // ---- MODS page: a search of the installed mods and an ALL / ON / OFF filter (kit 5.11) ----
        // Three hooks (kit\nilsix_launcher.ps1, all or none): BuildModLines lists NilsixModsShown() (a local _mods over the
        // field), the INSTALLED label paints the field and the filter (PaintNilsixModSearch), and each paint puts the text
        // box over the field or hides it (NilsixSearchPlace). A pack (parts, colors) is shown or hidden whole: its row's
        // switch and color pick act on all of it, as without a search.
        System.Windows.Forms.TextBox? _nilsixSearch;
        bool _nilsixSearchAsked;
        bool? _nilsixCueFr;
        string _nilsixModQuery = "";
        int _nilsixModState, _nilsixModShown;   // (0 all, 1 on, 2 off; the packs shown)
        RectangleF _nilsixSearchAt;
        Font? _nilsixSearchFont;
        string _nilsixSearchFontKey = "";
        int _nilsixSearchTextH;

        static string NilsixUnit(ModInfo m) => string.IsNullOrEmpty(m.Group) ? "m:" + m.Name : "g:" + m.Group;   // (as PaintMods counts packs)

        List<ModInfo> NilsixModsShown()
        {
            if (_nilsixModQuery.Length == 0 && _nilsixModState == 0) return _mods;
            string[] words = _nilsixModQuery.Split((char[]?)null, StringSplitOptions.RemoveEmptyEntries);
            var ci = System.Globalization.CultureInfo.InvariantCulture.CompareInfo;
            const System.Globalization.CompareOptions loose = System.Globalization.CompareOptions.IgnoreCase | System.Globalization.CompareOptions.IgnoreNonSpace;
            bool Has(ModInfo p, string w) => new[] { p.Title, p.Name, p.GroupTitle, p.Group, p.Part, p.Variant, p.Author, p.Category, p.About }
                .Any(t => !string.IsNullOrEmpty(t) && ci.IndexOf(t, w, loose) >= 0);   // (é finds e: accents and case ignored)
            var keep = new HashSet<string>();
            foreach (var unit in _mods.GroupBy(NilsixUnit))
            {
                var parts = unit.ToArray();
                int on = parts.Count(p => p.Enabled);
                bool state = _nilsixModState switch
                {
                    1 => on > 0,
                    2 => parts.Any(p => p.Pick) ? on == 0 : on < parts.Length,   // (a color pack has one color on: off when none is)
                    _ => true,
                };
                if (state && parts.Any(p => words.All(w => Has(p, w)))) keep.Add(unit.Key);
            }
            _nilsixModShown = keep.Count;
            return _mods.Where(m => keep.Contains(NilsixUnit(m))).ToList();
        }

        string NilsixInstalled(int packages) => _nilsixModQuery.Length == 0 && _nilsixModState == 0
            ? $"INSTALLED  ({packages})" : $"INSTALLED  ({_nilsixModShown} / {packages})";

        void NilsixModFilter(int state)
        {
            if (_nilsixModState == state) return;
            _nilsixModState = state;
            NilsixModsRelist();
        }

        void NilsixModsRelist()
        {
            _modScroll = 0;
            BuildModLines();
            _sel = Math.Min(_sel, Math.Max(0, ModActionCount + _modLines.Count - 1));
            Invalidate();
        }

        // the header row of the list: the field (the text box sits in it), its ×, and ALL / ON / OFF, left of FILES
        void PaintNilsixModSearch(Graphics g, float x, float top, float cw, float sizeR)
        {
            float s = _s, h = 28 * s, y = top - 31 * s, fx = x + 190 * s;
            if (!_nilsixSearchAsked) { _nilsixSearchAsked = true; BeginInvoke(new Action(NilsixSearchMake)); }   // (made out of the paint)
            var cf = FM(11 * s, true);
            float sp = 11 * s * 0.12f, xw = 26 * s, gap = 4 * s;
            string[] chips = { NT("ALL", "TOUS"), NT("ON", "ACTIVÉS"), NT("OFF", "DÉSACTIVÉS") };
            float[] widths = chips.Select(c => Theme.TextWidth(g, c, cf, sp) + 26 * s).ToArray();
            float limit = sizeR - Theme.TextWidth(g, "FILES", FM(11 * s), 11 * s * 0.16f) - 24 * s;
            float fw = Math.Clamp(limit - fx - xw - 12 * s - widths.Sum() - gap * (chips.Length - 1), 120 * s, 300 * s);
            bool focused = _nilsixSearch?.Focused == true;
            float fh = Theme.Ease(Hov("nilsix:modsearch", !focused && _hover == "nilsix:modsearch"));
            using (var p = Theme.Para(fx, y, fw, h, 8 * s))
            {
                using (var b = new SolidBrush(A(Color.FromArgb(18, 18, 20)))) g.FillPath(b, p);   // (the text box's own color)
                using var pen = new Pen(A(focused ? Theme.Accent : _nilsixModQuery.Length > 0 ? White(150) : Theme.Mix(Theme.Line, White(150), fh)), Math.Max(1, s));
                g.DrawPath(pen, p);
            }
            _nilsixSearchAt = new RectangleF(fx, y, fw, h);
            AddHit("nilsix:modsearch", fx, y, fw, h);
            float cx = fx + fw;
            if (_nilsixModQuery.Length > 0)
            {
                float e = Theme.Ease(Hov("nilsix:modsearch-clear", _hover == "nilsix:modsearch-clear")), mx = cx + xw / 2, my = y + h / 2, a = 4.5f * s;
                using (var pen = new Pen(A(Theme.Mix(Theme.Muted, Theme.Text, e)), Math.Max(1.4f, 1.6f * s)))
                {
                    g.DrawLine(pen, mx - a, my - a, mx + a, my + a);
                    g.DrawLine(pen, mx + a, my - a, mx - a, my + a);
                }
                AddHit("nilsix:modsearch-clear", cx, y, xw, h);
            }
            float bx = cx + xw + 12 * s;
            for (int i = 0; i < chips.Length; i++)
            {
                string id = "nilsix:modfilter:" + i;
                bool on = _nilsixModState == i;
                float e = Theme.Ease(Hov(id, !on && _hover == id));
                using (var p = Theme.Para(bx, y + 2 * s, widths[i], h - 4 * s, 6 * s))
                {
                    if (on) using (var b = new SolidBrush(A(Theme.Text))) g.FillPath(b, p);
                    else using (var pen = new Pen(A(Theme.Mix(Theme.Line, White(150), e)), Math.Max(1, s))) g.DrawPath(pen, p);
                }
                Theme.Label(g, chips[i], cf, A(on ? Theme.Bg : Theme.Mix(Theme.Muted, Theme.Text, e)), bx, y + 2 * s, h - 4 * s, sp, StringAlignment.Center, widths[i]);
                if (!on) AddHit(id, bx, y, widths[i], h);
                bx += widths[i] + gap;
            }
            if (_modLines.Count == 0 && _mods.Count > 0)
                Theme.DrawText(g, NT("No installed mod matches.", "Aucun mod installé ne correspond."), FB(15 * s), A(Theme.Muted), x, top + 18 * s, cw, 26 * s, localize: false);
        }

        void NilsixSearchMake()
        {
            if (_nilsixSearch != null || IsDisposed) return;
            var box = new System.Windows.Forms.TextBox
            {
                Visible = false, BorderStyle = System.Windows.Forms.BorderStyle.None, AutoSize = false, MaxLength = 64,
                BackColor = Color.FromArgb(18, 18, 20), ForeColor = Theme.Text, Cursor = System.Windows.Forms.Cursors.IBeam,
                TabStop = false,   // (never given the keys by itself: when the window comes back to the front, they stay the page's)
            };
            box.TextChanged += (_, _) =>
            {
                string q = box.Text.Trim();
                if (q == _nilsixModQuery) return;
                _nilsixModQuery = q;
                NilsixModsRelist();
            };
            box.KeyDown += (_, e) =>   // (Esc empties it, then gives the keys back to the page, as Enter and Down do)
            {
                if (e.KeyCode == System.Windows.Forms.Keys.Escape && box.TextLength > 0) box.Clear();
                else if (e.KeyCode is System.Windows.Forms.Keys.Escape or System.Windows.Forms.Keys.Enter or System.Windows.Forms.Keys.Down) ActiveControl = null;
                else return;
                e.Handled = e.SuppressKeyPress = true;
                Invalidate();
            };
            box.GotFocus += (_, _) => Invalidate();   // (the field's red edge)
            box.LostFocus += (_, _) => Invalidate();
            MouseDown += (_, _) => { if (box.Focused) ActiveControl = null; };   // (a click on the page: its keys again)
            KeyDown += (_, e) =>   // (Ctrl+F on the MODS page: the field)
            {
                if (e.Control && e.KeyCode == System.Windows.Forms.Keys.F && _view == "mods" && box.Visible) { box.Focus(); box.SelectAll(); e.Handled = true; }
            };
            Controls.Add(box);
            _nilsixSearch = box;
            Invalidate();
        }

        // after the page's paint, before the header's: the text box in the field on the MODS page, hidden elsewhere and
        // under a question, the account card or an open color list (a child window would show over them)
        void NilsixSearchPlace()
        {
            var box = _nilsixSearch;
            if (box == null) return;
            if (_view != "mods" || NilsixPrompt || _discordOpen || _openDropdownKey?.StartsWith("modpick:", StringComparison.Ordinal) == true || _nilsixSearchAt.Width <= 0)
            {
                if (box.Focused) ActiveControl = null;
                if (box.Visible) box.Visible = false;
                return;
            }
            string fontKey = _s + "|" + UiLocale.Language;
            if (fontKey != _nilsixSearchFontKey)   // (its own font: the paint's are disposed on a resize or a language change)
            {
                _nilsixSearchFontKey = fontKey;
                var font = Theme.Mono(13 * _s);
                if (font.Equals(box.Font)) font.Dispose();   // (an equal font is not taken: the box keeps its own)
                else
                {
                    var old = _nilsixSearchFont;
                    box.Font = _nilsixSearchFont = font;
                    old?.Dispose();
                }
                _nilsixSearchTextH = System.Windows.Forms.TextRenderer.MeasureText("Ag", box.Font, Size.Empty, System.Windows.Forms.TextFormatFlags.NoPadding).Height + 2;
            }
            var f = _nilsixSearchAt;
            int pad = (int)Math.Ceiling(16 * _s), th = _nilsixSearchTextH;   // (inside the slanted edges)
            var r = new Rectangle((int)(f.X + pad), (int)(f.Y + (f.Height - th) / 2), Math.Max(10, (int)(f.Width - 2 * pad)), th);
            if (box.Bounds != r) box.Bounds = r;
            if (_nilsixCueFr != NilsixFr)   // (EM_SETCUEBANNER, shown while it is empty, even with the keys)
            {
                _nilsixCueFr = NilsixFr;
                SendMessageStr(box.Handle, 0x1501, (IntPtr)1, NT("Search your mods", "Rechercher un mod"));
            }
            if (!box.Visible) box.Visible = true;
        }

        // ---- Play's MOD ONLY mode: the select screen with the turned-on mods' characters only (kit 5.12) ----
        // Five hooks (kit\nilsix_launcher.ps1, all or none): the < > modes are PLAY, MOD ONLY and VANILLA, the button says
        // MOD ONLY (the header's is made wide enough), build\launch_mode.txt keeps it (NilsixLoadModOnly), and Play runs
        // mods_sync.py modonly once OpenSmash has applied the mods. That takes the game's fighters off the select screen
        // in mods\.characters' ui_chara_db.prc, but those a mod gives new moves, and writes dump\mods\nilsix_modonly.json:
        // the next start in another mode applies the mods again (NilsixModOnlyUndo), which makes the file as it was.
        // Online, the game reports the same set (it hashes no dot folder), and a player on PLAY can still pick anyone.
        string NilsixModOnlyMark => Path.Combine(_repo, "dump", "mods", "nilsix_modonly.json");

        void NilsixLoadModOnly()   // (LoadLaunchMode knows "vanilla" only)
        {
            try
            {
                if (File.ReadAllText(Path.Combine(_buildDir, "launch_mode.txt")).Trim().Equals("modonly", StringComparison.OrdinalIgnoreCase))
                    _launchMode = "modonly";
            }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
        }

        void NilsixModOnlyUndo()   // (before PrepareModsForLaunch, which applies the mods when they are not "modded")
        {
            if (_launchMode != "modonly" && File.Exists(NilsixModOnlyMark)) _modsModded = false;
        }

        async Task<bool> NilsixModOnly()   // (after PrepareModsForLaunch; false, said in a message: the game does not start)
        {
            if (_launchMode != "modonly")
            {
                try { File.Delete(NilsixModOnlyMark); } catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
                return true;
            }
            SetLoad("MOD ONLY", -1);
            try
            {
                var (code, text) = await Task.Run(() => NilsixScriptRun("modonly"));
                if (code == 0) return true;
                UiLocale.Message(text.Length > 0 ? text : NT($"MOD ONLY could not be made (code {code}).", $"MOD ONLY n'a pas pu être fait (code {code})."), "MOD ONLY");
                return false;
            }
            finally { ClearLoad(); }
        }

        // mods_sync.py (embedded, Nilsix.mods_sync.py) with the folder's Python; its output for the caller to read
        ProcessStartInfo NilsixScript(string[] args)
        {
            string dir = Path.Combine(Path.GetTempPath(), "opensmash-nilsix");
            Directory.CreateDirectory(dir);
            string script = Path.Combine(dir, "mods_sync.py");
            using (var res = typeof(LauncherForm).Assembly.GetManifestResourceStream("Nilsix.mods_sync.py")
                             ?? throw new InvalidOperationException("mods_sync.py is not in this launcher"))
            using (var f = File.Create(script))
                res.CopyTo(f);
            var psi = new ProcessStartInfo(ModManagerProcess.FindPython(_repo, _buildDir))
            {
                UseShellExecute = false, CreateNoWindow = true, WorkingDirectory = _repo,
                RedirectStandardOutput = true, RedirectStandardError = true,
                StandardOutputEncoding = Encoding.UTF8, StandardErrorEncoding = Encoding.UTF8,
            };
            foreach (string a in new[] { "-I", "-X", "utf8", script }.Concat(args).Concat(new[] { "--tree", _repo, "--lang", NilsixFr ? "fr" : "en" }))
                psi.ArgumentList.Add(a);
            return psi;
        }

        (int Code, string Text) NilsixScriptRun(params string[] args)   // (run to its end; the end of what it said)
        {
            try
            {
                using var p = Process.Start(NilsixScript(args)) ?? throw new InvalidOperationException("Python did not start");
                var err = p.StandardError.ReadToEndAsync();
                string text = (p.StandardOutput.ReadToEnd() + err.Result).Trim();
                p.WaitForExit();
                return (p.ExitCode, text.Length > 1200 ? text.Substring(text.Length - 1200) : text);
            }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException or InvalidOperationException or System.ComponentModel.Win32Exception)
            {
                return (-1, NT("Could not start the tool: ", "Impossible de lancer l'outil : ") + e.Message);
            }
        }

        // mods_sync.py's folders in the OpenSmash folder, named in either language
        IEnumerable<string> NilsixDirs(bool fuse) =>
            (fuse ? new[] { "Fusion mods", "Mods fusion" } : new[] { "Synchro mods", "Mods sync" }).Select(n => Path.Combine(_repo, n)).Where(Directory.Exists);

        string? NilsixNewest(bool fuse)   // (the newest file of that kind, else its folder)
        {
            try
            {
                return NilsixDirs(fuse).SelectMany(d => new DirectoryInfo(d).GetFiles("*.bat")).OrderBy(f => f.LastWriteTimeUtc).LastOrDefault()?.FullName
                    ?? NilsixDirs(fuse).FirstOrDefault();
            }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException) { return NilsixDirs(fuse).FirstOrDefault(); }
        }

        static void NilsixShow(string? path)   // (a file: its folder with it selected)
        {
            if (path == null) return;
            try { Process.Start(new ProcessStartInfo("explorer.exe", (File.Exists(path) ? "/select,\"" : "\"") + path + "\"") { UseShellExecute = false }); }
            catch (System.ComponentModel.Win32Exception) { }
        }

        async void NilsixMakeSync(bool fuse)
        {
            if (_nilsixProc != null || _nfWorking) return;
            _nilsixFuse = fuse;
            int code = await NilsixRun(fuse ? NT("MAKING THE FUSION FILE", "CRÉATION DU FICHIER DE FUSION") : NT("MAKING THE FILE", "CRÉATION DU FICHIER"), fuse ? new[] { "make", "--fuse" } : new[] { "make" });
            _nilsixFailed = code != 0 || _nilsixFile == null;
            if (!_nilsixFailed) NilsixShow(_nilsixFile);
            Invalidate();
        }

        // mods_sync.py to its end, its lines in the log and its steps in the bar at the bottom; its exit code (-1: not started)
        async Task<int> NilsixRun(string label, params string[] args)
        {
            lock (_nilsixLog) _nilsixLog.Clear();
            _nilsixFile = _nilsixPrint = null;
            _nilsixFailed = false;
            SetLoad(label, -1);
            int code = -1;
            try
            {
                using var p = new Process { StartInfo = NilsixScript(args) };
                p.OutputDataReceived += (_, e) => NilsixLine(e.Data);
                p.ErrorDataReceived += (_, e) => NilsixLine(e.Data);
                _nilsixProc = p;
                p.Start();
                p.BeginOutputReadLine();
                p.BeginErrorReadLine();
                await p.WaitForExitAsync();   // (the output read to its end too)
                code = p.ExitCode;
            }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException or InvalidOperationException or System.ComponentModel.Win32Exception)
            {
                NilsixLine(NT("Could not start the tool: ", "Impossible de lancer l'outil : ") + e.Message);
            }
            _nilsixProc = null;
            _nilsixFailed = code != 0;
            if (IsDisposed) return code;
            ClearLoad();
            Invalidate();
            return code;
        }

        void NilsixLine(string? line)
        {
            if (line == null) return;
            if (line.StartsWith("PROGRESS ", StringComparison.Ordinal))   // (mods_sync.py's step: "PROGRESS <0..1 or -1> <label>")
            {
                string[] p = line.Split(' ', 3);
                if (p.Length == 3 && float.TryParse(p[1], System.Globalization.NumberStyles.Float, System.Globalization.CultureInfo.InvariantCulture, out float f))
                    SetLoad(p[2], f);
                return;
            }
            if (line.StartsWith("RESULT ", StringComparison.Ordinal))   // (mods_sync.py's last line: the file and its fingerprint)
            {
                try
                {
                    using var doc = JsonDocument.Parse(line.Substring(7));
                    if (doc.RootElement.TryGetProperty("file", out var f)) _nilsixFile = f.GetString();
                    if (doc.RootElement.TryGetProperty("fingerprint", out var fp)) _nilsixPrint = fp.GetString();
                }
                catch (JsonException) { }
                return;
            }
            lock (_nilsixLog)
            {
                _nilsixLog.Add(line);
                if (_nilsixLog.Count > 400) _nilsixLog.RemoveAt(0);
            }
            try { BeginInvoke(new Action(Invalidate)); } catch (InvalidOperationException) { }
        }

        // ---- friends (kit 6.0): a sync or a fusion between two launchers, no file to send ----
        // friends-server\worker.js passes mod lists (mods_sync.py's manifests) between two players who are friends. A player
        // is a Discord account: the browser's sign-in ends on this PC (PKCE, no client secret), Discord's access token goes
        // to the server once, which checks it with Discord and answers with this launcher's own token (NilsixTokenFile);
        // Discord's is kept nowhere. A request shows as a card on every page; accepting runs mods_sync.py here, as the .bat
        // does. A fusion's result comes back by itself to the one who asked for it (kind "back").
        const string NilsixDiscordApp = "1584891958688747613";
        const int NilsixSignInPort = 47831;   // (http://127.0.0.1:47831/callback, as the Discord application has it)
        // (NILSIX_FRIENDS_URL and NILSIX_FRIENDS_FILE: another server and token file, for tests)
        static string NilsixFriendsUrl => Environment.GetEnvironmentVariable("NILSIX_FRIENDS_URL") is { Length: > 0 } u ? u : "https://nilsix-amis.nilsix.workers.dev";
        static string NilsixTokenFile => Environment.GetEnvironmentVariable("NILSIX_FRIENDS_FILE") is { Length: > 0 } f ? f
            : Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "WindowSmash-setup", "nilsix-friends.txt");
        static readonly System.Net.Http.HttpClient s_nilsixHttp = new() { Timeout = TimeSpan.FromSeconds(30) };

        sealed record NilsixFriend(string Code, string Name, string State, bool Online);   // (State: friend, asked by me, asks me)
        sealed record NilsixAsk(string Id, string Code, string Name, string Kind, string Status, string Print);
        sealed class NilsixRefused : Exception
        {
            public readonly int Status;
            public NilsixRefused(int status, string message) : base(message) { Status = status; }
        }

        System.Windows.Forms.Timer? _nfTimer;
        string _nfToken = "", _nfCode = "", _nfName = "", _nfNote = "";
        List<NilsixFriend> _nfFriends = new();
        List<NilsixAsk> _nfInbox = new();
        readonly Dictionary<string, string> _nfSent = new();   // (my requests' last known status: a change is said once)
        readonly HashSet<string> _nfSeen = new();              // (what has already rung)
        bool _nfBad, _nfPolling, _nfWorking, _nfFirst = true, _nilsixFiles;   // (_nfWorking: a request being made, or an accepted one being done)
        DateTime _nfNext = DateTime.MinValue;
        int _nfPage;
        System.Threading.CancellationTokenSource? _nfSignIn;

        void NilsixFriendsStart()   // (from the first paint, out of it)
        {
            if (_nfTimer != null || IsDisposed) return;
            _nfToken = NilsixLoadToken();
            _nfTimer = new System.Windows.Forms.Timer { Interval = 1000 };
            _nfTimer.Tick += (_, _) =>
            {
                if (_nfToken.Length > 0 && !_nfPolling && DateTime.UtcNow >= _nfNext) _ = NilsixPoll();
                if (_nfInbox.FirstOrDefault(a => a.Kind == "back") is { } back && NilsixFree) NilsixAccept(back);
            };
            _nfTimer.Start();
            FormClosed += (_, _) => { _nfTimer.Dispose(); _nfSignIn?.Cancel(); };
        }

        // nothing running that a change of mods would cut (another ssbu.exe too: started without this launcher)
        bool NilsixFree => NilsixIdle && !NilsixGameRuns();

        static bool NilsixGameRuns()
        {
            var all = Process.GetProcessesByName("ssbu");
            foreach (var p in all) p.Dispose();
            return all.Length > 0;
        }

        void NilsixSay(string text, bool bad = false) { _nfNote = text; _nfBad = bad; if (!IsDisposed) Invalidate(); }

        static string NilsixWhy(Exception e) => e switch
        {
            NilsixRefused { Status: 401 } => NT("Signed out: sign in with Discord again.", "Déconnecté : reconnecte-toi avec Discord."),
            NilsixRefused { Status: 404, Message: "never signed in" } => NT("Nobody with that Discord user name has signed in here yet.", "Personne avec ce pseudo Discord ne s'est encore connecté ici."),
            NilsixRefused { Status: 404 } => NT("That request no longer exists.", "Cette demande n'existe plus."),
            NilsixRefused { Status: 403 } => NT("You are not friends (any more).", "Vous n'êtes pas (ou plus) amis."),
            NilsixRefused { Status: 429 } => NT("Too many requests: wait a minute.", "Trop de demandes : attends une minute."),
            NilsixRefused r => NT("The friends server refused: ", "Le serveur des amis a refusé : ") + r.Message,
            System.Net.Http.HttpRequestException or TaskCanceledException => NT("The friends server does not answer.", "Le serveur des amis ne répond pas."),
            _ => e.Message,
        };

        async Task<JsonElement> NilsixPost(string path, object body, string? token = null)
        {
            using var rq = new System.Net.Http.HttpRequestMessage(System.Net.Http.HttpMethod.Post, NilsixFriendsUrl + path)
            { Content = new System.Net.Http.StringContent(JsonSerializer.Serialize(body), Encoding.UTF8, "application/json") };
            rq.Headers.TryAddWithoutValidation("Authorization", "Bearer " + (token ?? _nfToken));
            using var rs = await s_nilsixHttp.SendAsync(rq);
            string text = await rs.Content.ReadAsStringAsync();
            JsonElement v = default;
            try { using var doc = JsonDocument.Parse(text); v = doc.RootElement.Clone(); } catch (JsonException) { }
            if (rs.IsSuccessStatusCode && v.ValueKind == JsonValueKind.Object) return v;
            throw new NilsixRefused((int)rs.StatusCode, v.ValueKind == JsonValueKind.Object && v.TryGetProperty("error", out var e) ? e.ToString() : "HTTP " + (int)rs.StatusCode);
        }

        async Task NilsixPoll()
        {
            _nfPolling = true;
            string token = _nfToken;
            int next = WindowState == System.Windows.Forms.FormWindowState.Minimized || NilsixRuns(_gameProcess) ? 60 : 15;
            _nfNext = DateTime.UtcNow.AddSeconds(next);   // (before the call: a change made during it may ask for another one at once)
            try
            {
                var v = await NilsixPost("/state", new { });
                if (token != _nfToken || IsDisposed) return;   // (signed out meanwhile)
                static string S(JsonElement e, string k) => e.TryGetProperty(k, out var p) && p.ValueKind == JsonValueKind.String ? p.GetString()! : "";
                static NilsixAsk Ask(JsonElement e) => new(S(e, "id"), S(e, "code"), S(e, "name"), S(e, "kind"), S(e, "status"), S(e, "print"));
                _nfCode = S(v, "code");
                _nfName = S(v, "name");
                _nfFriends = v.GetProperty("friends").EnumerateArray().Select(e => new NilsixFriend(S(e, "code"), S(e, "name"), S(e, "state"), e.GetProperty("online").GetBoolean()))
                    .OrderBy(f => f.State == "asks" ? 0 : f.State == "friend" ? f.Online ? 1 : 2 : 3).ThenBy(f => f.Name, StringComparer.CurrentCultureIgnoreCase).ToList();
                _nfInbox = v.GetProperty("inbox").EnumerateArray().Select(Ask).ToList();
                bool ring = false;
                foreach (string id in _nfInbox.Select(a => a.Id).Concat(_nfFriends.Where(f => f.State == "asks").Select(f => "friend:" + f.Code))) ring |= _nfSeen.Add(id);
                foreach (var a in v.GetProperty("sent").EnumerateArray().Select(Ask))
                {
                    bool changed = !_nfFirst && _nfSent.TryGetValue(a.Id, out string? was) && was != a.Status;
                    _nfSent[a.Id] = a.Status;
                    if (!changed || a.Kind == "back") continue;
                    string job = a.Kind == "fuse" ? "FUSION" : NT("SYNC", "SYNCHRO");
                    switch (a.Status)
                    {
                        case "refused": NilsixSay(NT($"{a.Name} refused.", $"{a.Name} a refusé."), true); ring = true; break;
                        case "failed": NilsixSay(NT($"{job} not finished at {a.Name}'s: their NILSIX TOOLS page says why.", $"{job} pas finie chez {a.Name} : sa page NILSIX TOOLS dit pourquoi."), true); ring = true; break;
                        case "done" when a.Kind == "sync": NilsixSay(NT($"SYNC OK with {a.Name}  ·  CODE {a.Print}", $"SYNCHRO OK avec {a.Name}  ·  CODE {a.Print}")); ring = true; break;
                        case "done": break;   // (a fusion: its result is in the inbox)
                        default: NilsixSay(NT($"{a.Name} accepted: {job} in progress there.", $"{a.Name} a accepté : {job} en cours sur son PC.")); break;
                    }
                }
                _nfFirst = false;
                if (ring) { PlayPopup(); NilsixFlash(); }
            }
            catch (NilsixRefused e) when (e.Status == 401 && token == _nfToken) { NilsixForgetToken(); NilsixSay(NilsixWhy(e), true); }
            catch (Exception e) when (e is NilsixRefused or System.Net.Http.HttpRequestException or TaskCanceledException or InvalidOperationException or KeyNotFoundException) { _nfNext = DateTime.UtcNow.AddSeconds(60); }
            finally
            {
                _nfPolling = false;
                if (!IsDisposed) Invalidate();
            }
        }

        // the token, readable by this Windows account only (DPAPI, as OpenSmash's own session file)
        static void NilsixSaveToken(string token)
        {
            Directory.CreateDirectory(Path.GetDirectoryName(NilsixTokenFile)!);
            File.WriteAllBytes(NilsixTokenFile, System.Security.Cryptography.ProtectedData.Protect(Encoding.ASCII.GetBytes(token), null, System.Security.Cryptography.DataProtectionScope.CurrentUser));
        }

        static string NilsixLoadToken()   // ("" = signed out: no file, or one from another PC or account)
        {
            try
            {
                byte[] b = File.ReadAllBytes(NilsixTokenFile);
                if (b.Length == 64 && b.All(c => Uri.IsHexDigit((char)c)))   // (kit 6.0 wrote it as it is)
                {
                    string old = Encoding.ASCII.GetString(b);
                    NilsixSaveToken(old);
                    return old;
                }
                return Encoding.ASCII.GetString(System.Security.Cryptography.ProtectedData.Unprotect(b, null, System.Security.Cryptography.DataProtectionScope.CurrentUser));
            }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException or System.Security.Cryptography.CryptographicException) { return ""; }
        }

        // (delete: the account, the friends and the requests on the server too; not done = still signed in, and said)
        async void NilsixSignOut(bool delete)
        {
            string token = _nfToken;
            if (!delete)
            {
                NilsixForgetToken();
                NilsixSay(NT("Signed out.", "Déconnecté."));
                try { await NilsixPost("/signout", new { }, token); } catch (Exception) { }   // (offline: the token just stays unused)
                return;
            }
            try
            {
                await NilsixPost("/forget", new { }, token);
                if (token == _nfToken) NilsixForgetToken();
                NilsixSay(NT("Account deleted from the friends server.", "Compte supprimé du serveur des amis."));
            }
            catch (Exception e) { NilsixSay(NilsixWhy(e), true); }
        }

        void NilsixForgetToken()
        {
            _nfToken = _nfCode = _nfName = "";
            _nfFriends = new();
            _nfInbox = new();
            _nfSent.Clear();
            _nfFirst = true;
            try { File.Delete(NilsixTokenFile); } catch (Exception e) when (e is IOException or UnauthorizedAccessException) { }
        }

        [System.Runtime.InteropServices.DllImport("user32.dll", EntryPoint = "FlashWindow")]
        static extern bool NilsixFlashWindow(IntPtr window, bool invert);
        void NilsixFlash() { if (System.Windows.Forms.Form.ActiveForm == null && IsHandleCreated) NilsixFlashWindow(Handle, true); }

        static string NilsixB64(byte[] b) => Convert.ToBase64String(b).TrimEnd('=').Replace('+', '-').Replace('/', '_');

        async void NilsixSignIn()
        {
            if (_nfSignIn != null) { _nfSignIn.Cancel(); return; }   // (the button says CANCEL then)
            using var cancel = _nfSignIn = new System.Threading.CancellationTokenSource(TimeSpan.FromMinutes(5));
            NilsixSay(NT("Your browser opens: press Authorize there.", "Ton navigateur s'ouvre : clique sur Autoriser."));
            try
            {
                string access = await NilsixDiscordToken(cancel.Token);
                var v = await NilsixPost("/register", new { discord = access }, "");
                string token = v.GetProperty("token").GetString() ?? "";
                NilsixSaveToken(token);
                _nfToken = token;
                NilsixSay("");
                await NilsixPoll();
            }
            catch (OperationCanceledException) when (cancel.IsCancellationRequested) { NilsixSay(NT("Sign-in cancelled.", "Connexion annulée."), true); }
            catch (Exception e) { NilsixSay(NilsixWhy(e), true); }   // (async void: nothing may leave it)
            finally { _nfSignIn = null; if (!IsDisposed) Invalidate(); }
        }

        // Discord's sign-in in the browser, back on this PC (as OpenSmash's own DiscordAccount.SignIn): the access token
        static async Task<string> NilsixDiscordToken(System.Threading.CancellationToken cancel)
        {
            string redirect = $"http://127.0.0.1:{NilsixSignInPort}/callback";
            string verifier = NilsixB64(System.Security.Cryptography.RandomNumberGenerator.GetBytes(48));
            string state = NilsixB64(System.Security.Cryptography.RandomNumberGenerator.GetBytes(16));
            string challenge = NilsixB64(System.Security.Cryptography.SHA256.HashData(Encoding.ASCII.GetBytes(verifier)));
            var listener = new System.Net.Sockets.TcpListener(System.Net.IPAddress.Loopback, NilsixSignInPort);
            try { listener.Start(); }
            catch (System.Net.Sockets.SocketException) { throw new InvalidOperationException(NT($"Port {NilsixSignInPort} of this PC is in use: close the other OpenSmash, then try again.", $"Le port {NilsixSignInPort} de ce PC est déjà pris : ferme l'autre OpenSmash, puis réessaie.")); }
            try
            {
                Process.Start(new ProcessStartInfo($"https://discord.com/oauth2/authorize?response_type=code&client_id={NilsixDiscordApp}&scope=identify&redirect_uri={Uri.EscapeDataString(redirect)}&code_challenge={challenge}&code_challenge_method=S256&state={state}") { UseShellExecute = true })?.Dispose();
                for (;;)
                {
                    using var client = await listener.AcceptTcpClientAsync(cancel);
                    var stream = client.GetStream();
                    var buf = new byte[8192];
                    int n;
                    using (var slow = System.Threading.CancellationTokenSource.CreateLinkedTokenSource(cancel))   // (a browser's spare connection says nothing)
                    {
                        slow.CancelAfter(3000);
                        try { n = await stream.ReadAsync(buf, slow.Token); }
                        catch (Exception e) when (e is IOException || e is OperationCanceledException && !cancel.IsCancellationRequested) { continue; }
                    }
                    string[] line = Encoding.ASCII.GetString(buf, 0, n).Split('\n')[0].Split(' ');   // GET /callback?code=...&state=... HTTP/1.1
                    var q = line.Length > 1 && line[1].StartsWith("/callback?", StringComparison.Ordinal)
                        ? line[1].Substring(10).Split('&').Select(p => p.Split('=', 2)).Where(p => p.Length == 2).GroupBy(p => p[0]).ToDictionary(p => p.Key, p => Uri.UnescapeDataString(p.First()[1]))
                        : new Dictionary<string, string>();
                    bool mine = q.GetValueOrDefault("state") == state;
                    string code = q.GetValueOrDefault("code") ?? "";
                    byte[] page = Encoding.UTF8.GetBytes("<!doctype html><meta charset=utf-8><title>NILSIX TOOLS</title><body style=\"font:18px sans-serif;background:#111;color:#eee;padding:40px\">"
                        + (!mine ? "?" : code.Length > 0 ? NT("Signed in: go back to OpenSmash.", "Connecté : retourne dans OpenSmash.") : NT("Cancelled.", "Annulé.")));
                    try
                    {
                        await stream.WriteAsync(Encoding.ASCII.GetBytes($"HTTP/1.1 {(mine ? "200 OK" : "404 Not Found")}\r\nContent-Type: text/html\r\nContent-Length: {page.Length}\r\nConnection: close\r\n\r\n"), cancel);
                        await stream.WriteAsync(page, cancel);
                    }
                    catch (IOException) { }
                    if (!mine) continue;
                    if (code.Length == 0) throw new InvalidOperationException(NT("Sign-in cancelled.", "Connexion annulée."));
                    using var rs = await s_nilsixHttp.PostAsync("https://discord.com/api/v10/oauth2/token", new System.Net.Http.FormUrlEncodedContent(new Dictionary<string, string>
                    { ["client_id"] = NilsixDiscordApp, ["grant_type"] = "authorization_code", ["code"] = code, ["redirect_uri"] = redirect, ["code_verifier"] = verifier }), cancel);
                    if (!rs.IsSuccessStatusCode) throw new InvalidOperationException(NT("Discord refused the sign-in", "Discord a refusé la connexion") + $" ({(int)rs.StatusCode}).");
                    using var doc = JsonDocument.Parse(await rs.Content.ReadAsStringAsync(cancel));
                    return doc.RootElement.GetProperty("access_token").GetString() ?? "";
                }
            }
            finally { listener.Stop(); }
        }

        async void NilsixDo(string path, object body, string said = "")   // (a small request, then the page as the server has it)
        {
            try { await NilsixPost(path, body); NilsixSay(said); }
            catch (Exception e) { NilsixSay(NilsixWhy(e), true); }
            _nfNext = DateTime.MinValue;
        }

        void NilsixFriendHit(string what)   // ("nilsix:f:" hits: "<action>" or "<action>:<friend's user name or request's id>")
        {
            string[] p = what.Split(':', 2);
            string arg = p.Length > 1 ? p[1] : "";
            var friend = _nfFriends.FirstOrDefault(f => f.Code == arg);
            var ask = _nfInbox.FirstOrDefault(a => a.Id == arg);
            switch (p[0])
            {
                case "signin": NilsixSignIn(); break;
                case "signout":
                    var how = System.Windows.Forms.MessageBox.Show(this, NT("Also delete your account from the friends server (your friends and requests)?\n\nYes: delete it. No: only sign out on this PC.",
                        "Supprimer aussi ton compte du serveur des amis (tes amis et tes demandes) ?\n\nOui : tout supprimer. Non : juste te déconnecter sur ce PC."), "NILSIX TOOLS",
                        System.Windows.Forms.MessageBoxButtons.YesNoCancel, System.Windows.Forms.MessageBoxIcon.Question, System.Windows.Forms.MessageBoxDefaultButton.Button2);
                    if (how != System.Windows.Forms.DialogResult.Cancel) NilsixSignOut(how == System.Windows.Forms.DialogResult.Yes);
                    break;
                case "add":
                    string name = (AskName(NT("Your friend's Discord user name", "Pseudo Discord de ton ami (nom d'utilisateur)"), "") ?? "").Trim().TrimStart('@').ToLowerInvariant();
                    if (name.Length > 0) NilsixDo("/friend/add", new { code = name }, NT($"Request sent to {name}.", $"Demande envoyée à {name}."));
                    break;
                case "yes" when friend != null: NilsixDo("/friend/add", new { code = arg }, NT($"{friend.Name} is your friend.", $"{friend.Name} est ton ami.")); break;
                case "no" when friend != null: NilsixDo("/friend/remove", new { code = arg }); break;
                case "remove" when friend != null:
                    if (UiLocale.Message(this, NT($"Remove {friend.Name} from your friends?", $"Retirer {friend.Name} de tes amis ?"), "NILSIX TOOLS",
                            System.Windows.Forms.MessageBoxButtons.YesNo, System.Windows.Forms.MessageBoxIcon.Question) == System.Windows.Forms.DialogResult.Yes) NilsixDo("/friend/remove", new { code = arg });
                    break;
                case "sync" when friend != null: NilsixAskFriend(friend, false); break;
                case "fuse" when friend != null: NilsixAskFriend(friend, true); break;
                case "accept" when ask != null: NilsixAccept(ask); break;
                case "refuse" when ask != null: _nfInbox.Remove(ask); NilsixDo("/answer", new { id = ask.Id, status = "refused" }); break;
                case "page": _nfPage++; break;
            }
            Invalidate();
        }

        static string NilsixTemp(string name)
        {
            string dir = Path.Combine(Path.GetTempPath(), "opensmash-nilsix");
            Directory.CreateDirectory(dir);
            string file = Path.Combine(dir, name);
            File.Delete(file);   // (never one left by an earlier run)
            return file;
        }

        async void NilsixAskFriend(NilsixFriend friend, bool fuse)
        {
            if (!NilsixFree) { NilsixSay(NilsixBusyText, true); return; }
            _nfWorking = true;
            try
            {
                string file = NilsixTemp("ask.json");
                NilsixSay(NT("Reading your mods...", "Lecture de tes mods..."));
                int code = await NilsixRun(NT("READING YOUR MODS", "LECTURE DE TES MODS"), fuse ? new[] { "make", "--fuse", "--out", file } : new[] { "make", "--out", file });
                if (code != 0 || !File.Exists(file)) { NilsixSay(NilsixLogEnd(), true); return; }
                using var doc = JsonDocument.Parse(File.ReadAllText(file));
                var v = await NilsixPost("/ask", new { to = friend.Code, kind = fuse ? "fuse" : "sync", manifest = doc.RootElement });
                if (v.TryGetProperty("id", out var id)) _nfSent[id.ToString()] = "new";
                NilsixSay(NT($"Request sent to {friend.Name}: it shows in their launcher.", $"Demande envoyée à {friend.Name} : elle s'affiche dans son launcher."));
            }
            catch (Exception e) { NilsixSay(NilsixWhy(e), true); }
            finally { _nfWorking = false; _nfNext = DateTime.MinValue; }
        }

        static string NilsixBusyText => NT("Not now: close the game, or wait for the job in progress to end.", "Pas maintenant : ferme le jeu, ou attends la fin de la tâche en cours.");

        string NilsixLogEnd()   // (the log's last line that says something)
        {
            lock (_nilsixLog) return _nilsixLog.LastOrDefault(l => l.Trim().Length > 0)?.Trim() ?? NT("The tool stopped.", "L'outil s'est arrêté.");
        }

        async void NilsixAccept(NilsixAsk ask)
        {
            if (!NilsixFree) { NilsixSay(NilsixBusyText, true); return; }
            _nfWorking = true;
            _nfInbox.Remove(ask);
            bool fuse = ask.Kind == "fuse", taken = false;
            string status = "failed", job = ask.Kind == "sync" ? NT("SYNC", "SYNCHRO") : "FUSION";
            JsonElement? back = null;
            try
            {
                string list = NilsixTemp("accepted.json"), result = NilsixTemp("back.json");
                var v = await NilsixPost("/take", new { id = ask.Id });
                taken = true;
                File.WriteAllText(list, v.GetProperty("manifest").GetRawText());
                NilsixSay(NT($"{job} with {ask.Name}...", $"{job} avec {ask.Name}..."));
                int code = await NilsixRun(NT($"{job} WITH ", $"{job} AVEC ") + ask.Name.ToUpper(), "sync", "--bar", "--manifest", list, "--out", result);
                if (code == 0 && fuse)
                {
                    using var doc = JsonDocument.Parse(File.ReadAllText(result));
                    back = doc.RootElement.Clone();
                }
                if (code == 0) status = "done";
                string print = back is { } b && b.TryGetProperty("fingerprint", out var fp) ? fp.ToString() : ask.Print;
                NilsixSay(code == 0 ? $"{job} OK {NT("with", "avec")} {ask.Name}  ·  CODE {print}"
                    : NT($"{job} not finished with {ask.Name}: the FILES tab's log says why.", $"{job} pas finie avec {ask.Name} : le journal de l'onglet FICHIERS dit pourquoi."), code != 0);
                // (this set is the MODS page's own from now on: a preset's saved one must not come back at the next Play)
                _presets = LaunchPresets.Load(_repo);
                _presets.Base = null;
                _presets.Applied = null;
                _presets.Last = _presetSel = LaunchPresets.AllId;
                PresetsSave();
                await RefreshMods();
            }
            catch (Exception e) { NilsixSay(NilsixWhy(e), true); }
            for (int i = 0; taken && i < 3; i++)   // (the other side is waiting for it)
            {
                try { await NilsixPost("/answer", back is { } m ? new { id = ask.Id, status, manifest = m } : new { id = ask.Id, status }); break; }
                catch (NilsixRefused e) when (e.Status < 500 && e.Status != 429) { break; }
                catch (Exception) { await Task.Delay(5000); }
            }
            _nfWorking = false;
            _nfNext = DateTime.MinValue;
        }

        void PaintNilsixFriends(Graphics g, float x, float cw, float H)
        {
            if (_nfTimer == null && IsHandleCreated) BeginInvoke(new Action(NilsixFriendsStart));   // (PaintNilsixAsk's hook missing)
            float s = _s, cy = ContentTop * s, ch = 108 * s, cut = 22 * s, pad = 24 * s;
            bool signed = _nfToken.Length > 0, free = _nilsixProc == null && !_nfWorking && !Busy;
            float Button(string id, string label, float right, float y, float w, float h, bool main, bool on)   // (its left edge)
            {
                float px = 12 * s, bx = right - w;
                while (px > 8 * s && Theme.TextWidth(g, label, FB(px, true), px * 0.1f, false) > w - 26 * s) px -= s;
                Theme.ButtonAnimated(g, label, bx, y, w, h, s, primary: main, Hov(id, on && _hover == id), on, px, _alpha, press: Press(id));
                if (on) AddHit(id, bx, y, w, h);
                return bx;
            }
            var st = PushReveal(g, 0);
            using (var path = Theme.CutCorner(x, cy, cw, ch, cut))
            {
                using (var b = new SolidBrush(A(Theme.Bg2))) g.FillPath(b, path);
                using (var pen = new Pen(A(Theme.Line), Math.Max(1, s))) g.DrawPath(pen, path);
            }
            float right = x + cw - pad - 10 * s;
            if (signed)
            {
                right = Button("nilsix:f:signout", NT("SIGN OUT", "DÉCONNEXION"), right, cy + 35 * s, 140 * s, 38 * s, false, !_nfWorking) - 12 * s;
                right = Button("nilsix:f:add", NT("ADD A FRIEND", "AJOUTER UN AMI"), right, cy + 35 * s, 180 * s, 38 * s, true, true);
            }
            else right = Button("nilsix:f:signin", _nfSignIn != null ? NT("CANCEL", "ANNULER") : NT("SIGN IN WITH DISCORD", "SE CONNECTER AVEC DISCORD"), right, cy + 35 * s, 270 * s, 38 * s, true, true);
            float textW = right - x - pad - 20 * s;
            Theme.DrawText(g, signed ? _nfName.Length > 0 ? _nfName : NT("Connecting...", "Connexion...") : NT("Your mods at your friends', no file to send", "Tes mods chez tes amis, sans fichier à envoyer"),
                FB(20 * s, true), A(Theme.Text), x + pad, cy + 20 * s, textW, 30 * s, localize: false);
            Theme.DrawText(g, signed ? NT("Your user name, to give to your friends: ", "Ton pseudo, à donner à tes amis : ") + _nfCode
                : NT("Only your Discord name is read. Your friend needs NILSIX TOOLS too.", "Seul ton nom Discord est lu. Ton ami doit aussi avoir NILSIX TOOLS."),
                FB(14 * s), A(Theme.Muted), x + pad, cy + 54 * s, textW, 24 * s, localize: false);
            PopFade(g, st);

            st = PushReveal(g, 1);
            float top = cy + ch + 20 * s, bottom = H - StatusH * s - 24 * s, rh = 54 * s;
            if (_nfNote.Length > 0) Theme.DrawText(g, _nfNote, FB(15 * s, true), A(_nfBad ? Theme.Bad : Theme.Ready), x, top, cw, 24 * s, localize: false);
            float y = top + 34 * s;
            HLine(g, x, x + cw, y);
            if (signed && _nfFriends.Count == 0 && !_nfFirst)
                Theme.DrawText(g, NT("No friend yet: ADD A FRIEND, with their Discord user name. They sign in here first.", "Pas encore d'ami : AJOUTER UN AMI, avec son pseudo Discord. Il doit d'abord se connecter ici."),
                    FB(14 * s), A(Theme.Dim), x, y + 12 * s, cw, 24 * s, localize: false);
            int fit = Math.Max(1, (int)((bottom - y - 34 * s) / rh)), pages = Math.Max(1, (_nfFriends.Count + fit - 1) / fit);
            _nfPage %= pages;
            foreach (var f in _nfFriends.Skip(_nfPage * fit).Take(fit))
            {
                float by = y + 10 * s, bh = 34 * s, r = x + cw;
                if (f.State == "friend")
                {
                    r = Button("nilsix:f:remove:" + f.Code, NT("REMOVE", "RETIRER"), r, by, 104 * s, bh, false, true) - 10 * s;
                    r = Button("nilsix:f:fuse:" + f.Code, "FUSION", r, by, 120 * s, bh, false, free) - 10 * s;
                    r = Button("nilsix:f:sync:" + f.Code, NT("SYNC", "SYNCHRO"), r, by, 130 * s, bh, true, free);
                }
                else if (f.State == "asks")
                {
                    r = Button("nilsix:f:no:" + f.Code, NT("REFUSE", "REFUSER"), r, by, 120 * s, bh, false, true) - 10 * s;
                    r = Button("nilsix:f:yes:" + f.Code, NT("ACCEPT", "ACCEPTER"), r, by, 130 * s, bh, true, true);
                }
                else r = Button("nilsix:f:no:" + f.Code, NT("CANCEL", "ANNULER"), r, by, 120 * s, bh, false, true);
                string state = f.State == "asks" ? NT("wants to be your friend", "veut t'ajouter") : f.State == "asked" ? NT("request sent", "demande envoyée")
                    : f.Online ? NT("online", "en ligne") : NT("offline: a request waits for them", "hors ligne : une demande l'attendra");
                using (var b = new SolidBrush(A(f.Online ? Theme.Ready : Theme.Dim))) g.FillEllipse(b, x + 4 * s, y + 23 * s, 9 * s, 9 * s);
                Theme.DrawText(g, f.Name, FB(16 * s, true), A(Theme.Text), x + 28 * s, y + 6 * s, r - x - 44 * s, 22 * s, localize: false);
                Theme.DrawText(g, f.Code + "  ·  " + state, FB(13 * s), A(Theme.Muted), x + 28 * s, y + 28 * s, r - x - 44 * s, 20 * s, localize: false);
                y += rh;
                HLine(g, x, x + cw, y);
            }
            if (pages > 1) Button("nilsix:f:page", NT("NEXT", "SUITE") + $"  {_nfPage + 1} / {pages}", x + cw, y + 6 * s, 140 * s, 26 * s, false, true);
            PopFade(g, st);
        }

        // what a friend asks, on any page, at the bottom right (LauncherForm.Paint.cs paints it with the status bar); its
        // first call starts the friends' timer
        void PaintNilsixAsk(Graphics g, int W, int H)
        {
            if (_nfTimer == null) { if (IsHandleCreated) BeginInvoke(new Action(NilsixFriendsStart)); return; }
            var ask = _nfInbox.FirstOrDefault(a => a.Kind != "back");
            var friend = _view == "nilsix" && !_nilsixFiles ? null : _nfFriends.FirstOrDefault(f => f.State == "asks");   // (that page has their row)
            if (ask == null && friend == null) return;
            float s = _s, w = 470 * s, h = 148 * s, x = W - w - 24 * s, y = H - StatusH * s - h - 16 * s, pad = 22 * s;
            AddHit("nilsix:f:card", x, y, w, h);   // (nothing under the card is clicked through it)
            using (var path = Theme.CutCorner(x, y, w, h, 18 * s))
            {
                using (var b = new SolidBrush(Theme.Bg2)) g.FillPath(b, path);
                using (var pen = new Pen(Theme.Accent, Math.Max(1.5f, 1.5f * s))) g.DrawPath(pen, path);
            }
            string who = ask?.Name ?? friend!.Name;
            string title = ask == null ? NT($"{who} wants to be your friend", $"{who} veut t'ajouter en ami")
                : ask.Kind == "sync" ? NT($"{who} sends you their mods (sync)", $"{who} t'envoie ses mods (synchro)") : NT($"{who} offers a fusion", $"{who} te propose une fusion");
            string l1 = ask == null ? NT("They can then offer you their mods: only accept people you know.", "N'accepte que les personnes que tu connais vraiment.")
                : ask.Kind == "sync" ? NT("Your mods become the same as theirs.", "Tes mods deviennent les mêmes que les siens.") : NT("Their turned-on mods are added to yours.", "Ses mods activés s'ajoutent aux tiens.");
            string l2 = ask == null ? friend!.Code : ask.Kind == "sync" ? NT("Those only you have are turned off, not deleted.", "Ceux que tu es seul à avoir sont désactivés, pas supprimés.")
                : NT("You keep yours, and they get the result.", "Tu gardes les tiens, et le résultat lui revient.");
            Theme.DrawText(g, title, FB(17 * s, true), Theme.Text, x + pad, y + 14 * s, w - 2 * pad, 24 * s, localize: false);
            Theme.DrawText(g, l1, FB(13.5f * s), Theme.Muted, x + pad, y + 42 * s, w - 2 * pad, 20 * s, localize: false);
            Theme.DrawText(g, l2, FB(13.5f * s), Theme.Muted, x + pad, y + 62 * s, w - 2 * pad, 20 * s, localize: false);
            bool can = ask == null || !Busy && !_nfWorking && _nilsixProc == null;
            string yes = ask != null ? "nilsix:f:accept:" + ask.Id : "nilsix:f:yes:" + friend!.Code, no = ask != null ? "nilsix:f:refuse:" + ask.Id : "nilsix:f:no:" + friend!.Code;
            float bw = 140 * s, by = y + 96 * s, bh = 36 * s, nx = x + w - pad - bw, yx = nx - 12 * s - bw;
            Theme.ButtonAnimated(g, NT("ACCEPT", "ACCEPTER"), yx, by, bw, bh, s, primary: true, Hov(yes, can && _hover == yes), can, 12 * s, press: Press(yes));
            if (can) AddHit(yes, yx, by, bw, bh);
            Theme.ButtonAnimated(g, NT("REFUSE", "REFUSER"), nx, by, bw, bh, s, primary: false, Hov(no, _hover == no), true, 12 * s, press: Press(no));
            AddHit(no, nx, by, bw, bh);
        }

        void PaintNilsix(Graphics g, int W, int H)
        {
            float s = _s, x = Gutter * s, cw = W - 2 * x;
            PaintSectionHead(g, "04 / NILSIX TOOLS", "NILSIX TOOLS");
            {   // (FRIENDS or FILES: the button goes to the other one)
                float tw = 190 * s, tx = x + cw - tw, ty = (SectionTitleTop + 14) * s;
                Theme.ButtonAnimated(g, _nilsixFiles ? NT("FRIENDS", "AMIS") : NT("FILES", "FICHIERS"), tx, ty, tw, 34 * s, s, primary: false, Hov("nilsix:tab", _hover == "nilsix:tab"), true, 12 * s, _alpha, press: Press("nilsix:tab"));
                AddHit("nilsix:tab", tx, ty, tw, 34 * s);
            }
            if (!_nilsixFiles) { PaintNilsixFriends(g, x, cw, H); return; }
            bool running = _nilsixProc != null, canMake = !running && !Busy;   // (Busy: another job has the bar at the bottom)

            // the mods sync card: what it does, the main button and the file's folder
            float cy = ContentTop * s, ch = 208 * s, cut = 22 * s, pad = 24 * s;
            {
                var st = PushReveal(g, 0);
                using (var path = Theme.CutCorner(x, cy, cw, ch, cut))
                {
                    using (var b = new SolidBrush(A(Theme.Bg2))) g.FillPath(b, path);
                    using (var pen = new Pen(A(Theme.Line), Math.Max(1, s))) g.DrawPath(pen, path);
                }
                using (var pen = new Pen(A(Theme.Dim), Math.Max(1, 1.5f * s))) g.DrawLine(pen, x + cw - cut, cy, x + cw, cy + cut);
                float bw = 236 * s, bx = x + cw - pad - bw - 18 * s, maxW = bx - x - pad - 24 * s;
                Badge(g, NT("MODS SYNC", "SYNCHRO DES MODS"), x + pad, cy + 20 * s, Theme.Accent, Color.White);
                string title = NT("THE SAME MODS AS YOUR FRIENDS", "LES MÊMES MODS QUE TES AMIS");
                float titlePx = 30 * s;
                while (titlePx > 18 * s && Theme.TextWidth(g, title, FD(titlePx), 0.3f * s) > maxW) titlePx -= 1 * s;
                Theme.Label(g, title, FD(titlePx), A(Theme.Text), x + pad, cy + 52 * s, 26 * s, 0.3f * s);
                Theme.DrawText(g, NT("Makes a file for a friend: it installs your mods, turns on and off the same ones, in your order, at your versions.",
                                     "Crée un fichier à envoyer : il installe tes mods, active et désactive les mêmes, dans ton ordre, à tes versions."),
                    FB(14 * s), A(Theme.Muted), x + pad, cy + 84 * s, maxW, 20 * s);
                Theme.DrawText(g, NT("They double-click it: OpenSmash closes by itself. SYNC OK and the same code as here: the same game online.",
                                     "Double-clic dessus : OpenSmash se ferme tout seul. SYNCHRO OK et le même code qu'ici : le même jeu en ligne."),
                    FB(14 * s), A(Theme.Muted), x + pad, cy + 106 * s, maxW, 20 * s);
                Theme.DrawText(g, NT("Fusion: your turned-on mods join theirs (nothing is turned off), then a file comes back to you.",
                                     "Fusion : tes mods activés s'ajoutent aux siens (rien n'est désactivé), puis un fichier te revient."),
                    FB(14 * s), A(Theme.Muted), x + pad, cy + 128 * s, maxW, 20 * s);
                Theme.DrawText(g, NT("The files go in your OpenSmash folder, in Mods sync and Mods fusion (shown once made).",
                                     "Les fichiers vont dans ton dossier OpenSmash, dans Synchro mods et Fusion mods (affichés une fois créés)."),
                    FB(14 * s), A(Theme.Muted), x + pad, cy + 150 * s, maxW, 20 * s);
                // (two pairs: make, then show the newest file of that kind)
                var buttons = new (string id, string en, string fr, float y, float h, bool on)[]
                {
                    ("nilsix:sync-make", "MAKE THE FILE", "CRÉER LE FICHIER", 22, 38, canMake),
                    ("nilsix:sync-open", "SHOW THE FILE", "VOIR LE FICHIER", 68, 32, !running && NilsixDirs(false).Any()),
                    ("nilsix:sync-fuse", "MAKE A FUSION FILE", "CRÉER UNE FUSION", 114, 32, canMake),
                    ("nilsix:fuse-open", "SHOW THE FUSION FILE", "VOIR LE FICHIER DE FUSION", 154, 32, !running && NilsixDirs(true).Any()),
                };
                foreach (var b in buttons)
                {
                    bool main = b.id == "nilsix:sync-make";
                    string label = NT(b.en, b.fr);
                    float px = (main ? 13 : 12) * s;   // (smaller when the label would touch the slanted edges)
                    while (px > 9 * s && Theme.TextWidth(g, label.ToUpperInvariant(), FB(px, true), px * 0.1f, false) > bw - 34 * s) px -= 1 * s;
                    Theme.ButtonAnimated(g, label, bx, cy + b.y * s, bw, b.h * s, s, primary: main,
                        Hov(b.id, b.on && _hover == b.id), b.on, px, _alpha, press: Press(b.id));
                    if (b.on) AddHit(b.id, bx, cy + b.y * s, bw, b.h * s);
                }
                PopFade(g, st);
            }

            // what the tool says: its last lines, under the result
            float top = cy + ch + 34 * s, bottom = H - StatusH * s - 24 * s;
            {
                var st = PushReveal(g, 1);
                bool done = !running && !_nilsixFailed && _nilsixPrint != null;
                string head = running ? NT("WORKING...", "EN COURS...")
                    : done && _nilsixFuse ? NT("FUSION FILE MADE", "FICHIER DE FUSION CRÉÉ")   // (the fused set's code comes with the file sent back)
                    : done ? NT("FILE MADE  ·  CODE ", "FICHIER CRÉÉ  ·  CODE ") + _nilsixPrint
                    : _nilsixFailed ? NT("STOPPED", "ARRÊTÉ") : NT("LOG", "JOURNAL");
                Theme.Label(g, head, FM(12 * s, true), A(done ? Theme.Ready : _nilsixFailed ? Theme.Bad : Theme.Dim), x, top, 20 * s, 12 * s * 0.14f);
                if (_nilsixBoot && s_nilsixKit is { } kit)   // (the start's update check, on the right when it fits)
                {
                    string state = !kit.IsCompleted ? NT("NILSIX TOOLS: LOOKING FOR AN UPDATE...", "NILSIX TOOLS : RECHERCHE DE MISE À JOUR...")
                        : kit.Result == 10 && (s_nilsixRestartTimer != null || s_nilsixRestarting)   // (restarting, or once nothing runs)
                            ? NT("NILSIX TOOLS UPDATED: THE LAUNCHER RESTARTS", "NILSIX TOOLS MIS À JOUR : LE LAUNCHER REDÉMARRE")
                        : kit.Result == 10 ? NT("NILSIX TOOLS UPDATED: FROM THE NEXT START", "NILSIX TOOLS MIS À JOUR : AU PROCHAIN DÉMARRAGE")
                        : kit.Result == 0 ? NT("NILSIX TOOLS UP TO DATE", "NILSIX TOOLS À JOUR")
                        : NT("NILSIX TOOLS: UPDATE FAILED (update.log)", "NILSIX TOOLS : ÉCHEC DE LA MISE À JOUR (update.log)");
                    if (Theme.TextWidth(g, head, FM(12 * s, true), 12 * s * 0.14f, false) + Theme.TextWidth(g, state, FM(12 * s, true), 12 * s * 0.14f, false) + 32 * s < cw)
                        Theme.Label(g, state, FM(12 * s, true), A(kit.IsCompleted && kit.Result is not (0 or 10) ? Theme.Bad : Theme.Dim), x, top, 20 * s, 12 * s * 0.14f, StringAlignment.Far, cw);
                    if (!kit.IsCompleted && !_nilsixWatch)
                    {
                        _nilsixWatch = true;
                        kit.ContinueWith(_ => { try { BeginInvoke(new Action(Invalidate)); } catch (InvalidOperationException) { } });
                    }
                }
                HLine(g, x, x + cw, top + 28 * s);
                string[] lines;
                lock (_nilsixLog) lines = _nilsixLog.ToArray();
                float lh = 19 * s, ly = top + 38 * s;
                int fit = Math.Max(0, (int)((bottom - ly) / lh));
                if (lines.Length == 0 && !running)
                    Theme.DrawText(g, NT("Nothing yet: press MAKE THE FILE or MAKE A FUSION FILE.", "Rien pour l'instant : clique sur CRÉER LE FICHIER ou CRÉER UNE FUSION."),
                        FB(14 * s), A(Theme.Dim), x, ly, cw, 22 * s);
                foreach (string line in lines.Skip(Math.Max(0, lines.Length - fit)))
                {
                    bool sub = line.StartsWith("  ", StringComparison.Ordinal);
                    Theme.DrawText(g, line.Trim(), FM(12 * s), A(sub ? Theme.Dim : Theme.Muted), x + (sub ? 18 * s : 0), ly, cw - (sub ? 18 * s : 0), lh, localize: false);
                    ly += lh;
                }
                PopFade(g, st);
            }
        }
    }
}

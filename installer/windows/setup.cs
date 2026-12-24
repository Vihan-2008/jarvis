// JARVIS-Setup.exe: the window a person sees while JARVIS is installed on Windows.
//
// It asks nothing. It unpacks the package it carries (the same JARVIS-windows.zip, inside this program) into a temporary
// folder on several processor cores, runs that package's install.ps1, which does the installing, and shows how far it is:
// the hologram fills from the bottom. install.ps1 says where it is in lines that start with "@@" (its Tell function).
// When JARVIS's own window is there, this one goes away.
//
// Compiled by build.py with the C# compiler every Windows has (.NET Framework 4, so C# 5). Nothing is downloaded.
//
//   /Q           no window; the exit code says whether it worked (0) or not (1)
//   /C /T:DIR    only unpack the package into DIR; nothing is installed
//   JARVIS_SETUP_ARGS (environment)   other options for install.ps1 than -Friendly: how the tests install somewhere else
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Input;
using System.Windows.Interop;
using System.Windows.Media;
using System.Windows.Media.Animation;
using System.Windows.Media.Imaging;
using System.Windows.Shapes;
using System.Windows.Shell;
using IOPath = System.IO.Path;

namespace JarvisSetup
{
    public enum How { Installed, Cancelled, NoSpace, Failed }

    public sealed class Outcome
    {
        public How How;
        public string Why = "";             // (what went wrong, in the installer's words)
        public long MissingMB;
        public string Drive = "";
        public bool Updating;               // a JARVIS was there already
    }

    /// <summary>The work: unpack, run install.ps1, tidy up. It knows nothing of the window.</summary>
    public sealed class Installer
    {
        public event Action<double> At = delegate { };          // 0 to 100
        public event Action<string> Now = delegate { };
        public event Action Updating = delegate { };
        public event Action Changing = delegate { };            // from here on it cannot be cancelled

        readonly object gate = new object();
        volatile bool cancelled;
        bool changing;
        Process running;
        string folder = "";
        readonly Outcome outcome = new Outcome();
        readonly StringBuilder report = new StringBuilder();

        public static string Report { get { return IOPath.Combine(IOPath.GetTempPath(), "jarvis-setup.log"); } }

        public static Stream Package()
        {
            return Assembly.GetExecutingAssembly().GetManifestResourceStream("package.zip");
        }

        /// <summary>False when it is too late to stop.</summary>
        public bool Cancel()
        {
            lock (gate)
            {
                if (changing) return false;
                cancelled = true;
                if (running != null) KillTree(running);
                return true;
            }
        }

        public Outcome Run()
        {
            string work = IOPath.Combine(IOPath.GetTempPath(), "JARVIS-Setup-" + Guid.NewGuid().ToString("N").Substring(0, 12));
            try
            {
                Now("Getting ready");
                if (Environment.OSVersion.Version.Major < 10 || !Environment.Is64BitOperatingSystem) return Fail("JARVIS needs 64-bit Windows 10 or newer.");
                string drive = IOPath.GetPathRoot(work);
                long free = new DriveInfo(drive).AvailableFreeSpace >> 20;
                if (free < 300) { outcome.How = How.NoSpace; outcome.MissingMB = 300 - free; outcome.Drive = drive.TrimEnd('\\'); return outcome; }
                Unpack(work, true);
                if (cancelled) return Stopped();
                return Install(work);
            }
            catch (OperationCanceledException) { return Stopped(); }
            catch (AggregateException all)
            {
                if (cancelled) return Stopped();
                return Fail(all.Flatten().InnerException.Message);
            }
            catch (Exception problem)
            {
                if (cancelled) return Stopped();
                return Fail(problem.Message);
            }
            finally
            {
                try { File.WriteAllText(Report, report.ToString(), new UTF8Encoding(false)); } catch { }
                Remove(work);
            }
        }

        Outcome Fail(string why)
        {
            report.AppendLine("Not installed: " + why);
            outcome.How = How.Failed;
            outcome.Why = why;
            return outcome;
        }

        Outcome Stopped()
        {
            // Nothing that was there has been changed yet: only what was unpacked beside it has to go.
            report.AppendLine("Cancelled.");
            if (folder != "" && !outcome.Updating) Remove(folder);
            else if (folder != "")
                foreach (string name in new[] { "python.new", "desktop.new" }) Remove(IOPath.Combine(folder, "runtime", name));
            outcome.How = How.Cancelled;
            return outcome;
        }

        static void Remove(string path)
        {
            for (int i = 0; i < 20 && Directory.Exists(path); i++)
            {
                try { Directory.Delete(path, true); return; }
                catch (IOException) { }
                catch (UnauthorizedAccessException) { }
                Thread.Sleep(150);                                  // (a program just stopped lets go of its files a moment later)
            }
        }

        static void KillTree(Process process)
        {
            try
            {
                var start = new ProcessStartInfo(IOPath.Combine(Environment.SystemDirectory, "taskkill.exe"), "/T /F /PID " + process.Id);
                start.CreateNoWindow = true;
                start.UseShellExecute = false;
                using (var kill = Process.Start(start)) kill.WaitForExit(10000);
            }
            catch { }
        }

        /// <summary>The package's files into a folder, several at a time. JARVIS's own Python, a zip of its own inside the
        /// package, is unpacked in the same go.</summary>
        public void Unpack(string to, bool python)
        {
            string root = IOPath.GetFullPath(to) + "\\";
            byte[] inner = null;
            var outer = new List<string>();
            var within = new List<string>();
            long total = 0, done = 0;
            using (var zip = new ZipArchive(Package(), ZipArchiveMode.Read))
                foreach (var entry in zip.Entries)
                {
                    if (python && entry.FullName == "runtime/python.zip")
                    {
                        using (var memory = new MemoryStream((int)entry.Length))
                        using (var from = entry.Open()) { from.CopyTo(memory); inner = memory.ToArray(); }
                        continue;
                    }
                    outer.Add(entry.FullName);
                    total += entry.Length;
                }
            if (inner != null)
                using (var zip = new ZipArchive(new MemoryStream(inner, false), ZipArchiveMode.Read))
                    foreach (var entry in zip.Entries) { within.Add(entry.FullName); total += entry.Length; }
            int cores = Math.Max(2, Math.Min(8, Environment.ProcessorCount));
            Action<long> count = n => At(30.0 * Interlocked.Add(ref done, n) / Math.Max(1, total));
            Action<Func<Stream>, List<string>, string, int> all = (open, names, below, hands) =>
            {
                // (Each hand reads the zip by itself: one ZipArchive cannot be shared.)
                int next = -1;
                Parallel.For(0, hands, new ParallelOptions { MaxDegreeOfParallelism = hands }, hand =>
                {
                    using (var zip = new ZipArchive(open(), ZipArchiveMode.Read))
                    {
                        var buffer = new byte[1 << 18];
                        for (int i; (i = Interlocked.Increment(ref next)) < names.Count; )
                        {
                            string path = IOPath.GetFullPath(IOPath.Combine(root, below, names[i].Replace('/', '\\')));
                            if (!path.StartsWith(root, StringComparison.OrdinalIgnoreCase)) throw new InvalidDataException("The package holds a name it may not: " + names[i]);
                            if (names[i].EndsWith("/")) { Directory.CreateDirectory(path); continue; }
                            Directory.CreateDirectory(IOPath.GetDirectoryName(path));
                            using (var from = zip.GetEntry(names[i]).Open())
                            using (var file = new FileStream(path, FileMode.Create, FileAccess.Write, FileShare.None, 1))
                                for (int n; (n = from.Read(buffer, 0, buffer.Length)) > 0; )
                                {
                                    if (cancelled) throw new OperationCanceledException();
                                    file.Write(buffer, 0, n);
                                    count(n);
                                }
                        }
                    }
                });
            };
            if (inner != null) all(() => new MemoryStream(inner, false), within, "runtime\\python", cores);
            all(Package, outer, "", cores);
        }

        Outcome Install(string work)
        {
            string options = Environment.GetEnvironmentVariable("JARVIS_SETUP_ARGS");
            var start = new ProcessStartInfo(IOPath.Combine(Environment.SystemDirectory, @"WindowsPowerShell\v1.0\powershell.exe"),
                "-NoProfile -NonInteractive -ExecutionPolicy Bypass -File \"" + IOPath.Combine(work, "install.ps1") + "\" -Progress " +
                (string.IsNullOrEmpty(options) ? "-Friendly" : options));
            start.UseShellExecute = false;
            start.CreateNoWindow = true;
            start.RedirectStandardOutput = start.RedirectStandardError = true;
            start.StandardOutputEncoding = start.StandardErrorEncoding = Encoding.GetEncoding(CultureInfo.CurrentCulture.TextInfo.OEMCodePage);
            start.WorkingDirectory = work;
            string why = "";
            bool space = false;
            // (JARVIS, which it opens at the end, keeps these pipes open: only the end of install.ps1 itself is waited for.)
            var ended = new ManualResetEvent(false);
            using (var process = new Process { StartInfo = start, EnableRaisingEvents = true })
            {
                process.Exited += delegate { ended.Set(); };
                process.ErrorDataReceived += (s, e) => { if (e.Data != null) lock (report) report.AppendLine(e.Data); };
                process.OutputDataReceived += (s, e) =>
                {
                    if (e.Data == null) return;
                    if (!e.Data.StartsWith("@@")) { lock (report) report.AppendLine(e.Data); return; }
                    string line = e.Data.Substring(2), what = line.Split(' ')[0], rest = line.Substring(what.Length).Trim();
                    double number;
                    if (what == "at" && double.TryParse(rest, NumberStyles.Any, CultureInfo.InvariantCulture, out number)) At(number);
                    else if (what == "now") Now(rest);
                    else if (what == "folder") folder = rest;
                    else if (what == "updating") { folder = rest; outcome.Updating = true; Updating(); }
                    else if (what == "changing") { lock (gate) { if (!cancelled) changing = true; } Changing(); }
                    else if (what == "problem") why = rest;
                    else if (what == "space")
                    {
                        string[] parts = rest.Split(' ');
                        space = parts.Length == 2 && long.TryParse(parts[0], out outcome.MissingMB);
                        if (space) outcome.Drive = parts[1];
                    }
                };
                lock (gate)
                {
                    if (cancelled) return Stopped();
                    process.Start();
                    running = process;
                }
                process.BeginOutputReadLine();
                process.BeginErrorReadLine();
                ended.WaitOne();
                Thread.Sleep(100);                                   // (its last lines)
                int code = process.ExitCode;
                lock (gate) running = null;
                if (cancelled) return Stopped();
                if (code == 0) { outcome.How = How.Installed; return outcome; }
                if (space) { outcome.How = How.NoSpace; return outcome; }
                return Fail(why != "" ? why : "The installer stopped without saying why (code " + code + ").");
            }
        }
    }

    public sealed class SetupWindow : Window
    {
        static readonly bool Contrast = SystemParameters.HighContrast;
        static readonly bool Still = !SystemParameters.ClientAreaAnimation;
        static readonly Brush Back = Paint("#05070f", SystemColors.WindowBrush), Ink = Paint("#eaf0ff", SystemColors.WindowTextBrush),
            Soft = Paint("#a9b6d6", SystemColors.WindowTextBrush), Holo = Paint("#8fb0ff", SystemColors.HighlightBrush), HoloHover = Paint("#adc5ff", SystemColors.HighlightBrush),
            OnHolo = Paint("#07102a", SystemColors.HighlightTextBrush), Lift = Paint("#2a3968", SystemColors.ControlBrush), LiftHover = Paint("#354780", SystemColors.ControlBrush),
            Track = Paint("#1d2849", SystemColors.ControlBrush), Warn = Paint("#ff9d8a", SystemColors.WindowTextBrush), Hover = Paint("#17203c", SystemColors.ControlBrush);
        static readonly FontFamily Display = new FontFamily("Bahnschrift, Segoe UI Variable Display, Segoe UI"), Words = new FontFamily("Segoe UI Variable Text, Segoe UI");

        readonly TextBlock title = new TextBlock(), say = new TextBlock();
        readonly StackPanel buttons = new StackPanel { Orientation = Orientation.Horizontal, HorizontalAlignment = HorizontalAlignment.Center };
        readonly ProgressBar bar = new ProgressBar { Minimum = 0, Maximum = 100, Width = 340, Height = 4 };
        readonly LinearGradientBrush fill = new LinearGradientBrush { StartPoint = new Point(0, 1), EndPoint = new Point(0, 0) };
        readonly GradientStop solid = new GradientStop(Colors.White, 0), gone = new GradientStop(Colors.Transparent, 0);
        Installer work;
        double target, shown;
        string now = "";
        bool busy, leaving, closing;
        TimeSpan last;

        public bool Worked { get; private set; }

        static Brush Paint(string color, Brush system)
        {
            if (Contrast) return system;
            var brush = new SolidColorBrush((Color)ColorConverter.ConvertFromString(color));
            brush.Freeze();
            return brush;
        }

        public SetupWindow()
        {
            Title = "JARVIS Setup";
            Width = 560;
            Height = 520;
            WindowStyle = WindowStyle.None;
            ResizeMode = ResizeMode.CanMinimize;
            WindowStartupLocation = WindowStartupLocation.CenterScreen;
            Background = Back;
            Foreground = Ink;
            FontFamily = Words;
            FontSize = 15;
            UseLayoutRounding = true;
            TaskbarItemInfo = new TaskbarItemInfo();
            WindowChrome.SetWindowChrome(this, new WindowChrome { CaptionHeight = 40, ResizeBorderThickness = new Thickness(0), GlassFrameThickness = new Thickness(0, 0, 0, 1), CornerRadius = new CornerRadius(0), UseAeroCaptionButtons = false });

            var picture = new BitmapImage();
            picture.BeginInit();
            picture.StreamSource = Assembly.GetExecutingAssembly().GetManifestResourceStream("hologram.png");
            picture.CacheOption = BitmapCacheOption.OnLoad;
            picture.EndInit();
            var figure = new Grid { Width = 252, Height = 252 };
            figure.Children.Add(new Image { Source = picture, Opacity = 0.18 });
            fill.GradientStops.Add(solid);
            fill.GradientStops.Add(gone);
            figure.Children.Add(new Image { Source = picture, OpacityMask = fill });
            foreach (Image image in figure.Children) RenderOptions.SetBitmapScalingMode(image, BitmapScalingMode.HighQuality);

            title.FontFamily = Display;
            title.FontSize = 28;
            title.Margin = new Thickness(0, 8, 0, 0);
            title.TextAlignment = say.TextAlignment = TextAlignment.Center;
            title.TextWrapping = say.TextWrapping = TextWrapping.Wrap;
            say.Foreground = Soft;
            say.MaxWidth = 440;
            say.Margin = new Thickness(0, 8, 0, 0);
            AutomationProperties.SetLiveSetting(title, AutomationLiveSetting.Polite);
            bar.Margin = new Thickness(0, 22, 0, 0);
            bar.Template = BarLook();
            AutomationProperties.SetName(bar, "Installing");
            buttons.Margin = new Thickness(0, 20, 0, 0);

            var middle = new StackPanel { VerticalAlignment = VerticalAlignment.Top, HorizontalAlignment = HorizontalAlignment.Center, Margin = new Thickness(28, 20, 28, 8) };
            middle.Children.Add(figure);
            middle.Children.Add(title);
            middle.Children.Add(say);
            middle.Children.Add(bar);
            middle.Children.Add(buttons);

            var top = new DockPanel { Height = 40, LastChildFill = false };
            var shut = Caption("M0,0 L10,10 M10,0 L0,10", "Close", "#c42b1c");
            shut.Click += delegate { Close(); };
            var less = Caption("M0,5 L10,5", "Minimize", null);
            less.Click += delegate { WindowState = WindowState.Minimized; };
            DockPanel.SetDock(shut, Dock.Right);
            DockPanel.SetDock(less, Dock.Right);
            var name = new TextBlock { Text = "JARVIS Setup", FontSize = 12.5, Foreground = Soft, VerticalAlignment = VerticalAlignment.Center, Margin = new Thickness(16, 0, 0, 0) };
            top.Children.Add(shut);
            top.Children.Add(less);
            top.Children.Add(name);

            var page = new DockPanel();
            DockPanel.SetDock(top, Dock.Top);
            // (Last in the row for the Tab key: what the screen offers comes before the window's own buttons.)
            KeyboardNavigation.SetTabIndex(top, 2);
            KeyboardNavigation.SetTabIndex(middle, 1);
            KeyboardNavigation.SetTabNavigation(top, KeyboardNavigationMode.Local);
            KeyboardNavigation.SetTabNavigation(middle, KeyboardNavigationMode.Local);
            page.Children.Add(top);
            page.Children.Add(middle);
            Content = new Border { Child = page, Background = Back, BorderBrush = Paint("#27335a", SystemColors.WindowTextBrush), BorderThickness = new Thickness(1) };

            SourceInitialized += delegate
            {
                try { int round = 2; DwmSetWindowAttribute(new WindowInteropHelper(this).Handle, 33, ref round, 4); } catch { }      // (Windows 11: round corners)
            };
            Closing += (s, e) =>
            {
                if (!busy || leaving) return;
                if (work != null && work.Cancel()) { closing = true; Show("Cancelling", "One moment", true); }
                e.Cancel = true;                                    // (closed once it is tidied up; or, near the end, it finishes first)
            };
            CompositionTarget.Rendering += Frame;
        }

        [DllImport("dwmapi.dll")] static extern int DwmSetWindowAttribute(IntPtr window, int attribute, ref int value, int size);
        [DllImport("user32.dll")] static extern bool AllowSetForegroundWindow(int process);

        static ControlTemplate BarLook()
        {
            var look = new ControlTemplate(typeof(ProgressBar));
            var grid = new FrameworkElementFactory(typeof(Grid));
            var back = new FrameworkElementFactory(typeof(Border), "PART_Track");
            back.SetValue(Border.BackgroundProperty, Track);
            back.SetValue(Border.CornerRadiusProperty, new CornerRadius(2));
            var front = new FrameworkElementFactory(typeof(Border), "PART_Indicator");
            front.SetValue(Border.BackgroundProperty, Holo);
            front.SetValue(Border.CornerRadiusProperty, new CornerRadius(2));
            front.SetValue(HorizontalAlignmentProperty, HorizontalAlignment.Left);
            grid.AppendChild(back);
            grid.AppendChild(front);
            look.VisualTree = grid;
            return look;
        }

        static ControlTemplate ButtonLook(Brush hover, double radius)
        {
            var look = new ControlTemplate(typeof(ButtonBase));
            var border = new FrameworkElementFactory(typeof(Border), "face");
            border.SetValue(Border.CornerRadiusProperty, new CornerRadius(radius));
            border.SetValue(Border.BackgroundProperty, new TemplateBindingExtension(BackgroundProperty));
            border.SetValue(Border.PaddingProperty, new TemplateBindingExtension(PaddingProperty));
            var inside = new FrameworkElementFactory(typeof(ContentPresenter));
            inside.SetValue(HorizontalAlignmentProperty, HorizontalAlignment.Center);
            inside.SetValue(VerticalAlignmentProperty, VerticalAlignment.Center);
            border.AppendChild(inside);
            look.VisualTree = border;
            var over = new Trigger { Property = IsMouseOverProperty, Value = true };
            over.Setters.Add(new Setter(Border.BackgroundProperty, hover, "face"));
            look.Triggers.Add(over);
            var pressed = new Trigger { Property = ButtonBase.IsPressedProperty, Value = true };
            pressed.Setters.Add(new Setter(OpacityProperty, 0.8, "face"));
            look.Triggers.Add(pressed);
            return look;
        }

        static Style FocusLook(double radius)
        {
            var ring = new FrameworkElementFactory(typeof(Rectangle));
            ring.SetValue(Shape.StrokeProperty, Holo);
            ring.SetValue(Shape.StrokeThicknessProperty, 2.0);
            ring.SetValue(Rectangle.RadiusXProperty, radius + 3);
            ring.SetValue(Rectangle.RadiusYProperty, radius + 3);
            ring.SetValue(MarginProperty, new Thickness(-4));
            var style = new Style();
            style.Setters.Add(new Setter(Control.TemplateProperty, new ControlTemplate { VisualTree = ring }));
            return style;
        }

        Button Caption(string shape, string name, string hover)
        {
            var button = new Button { Width = 46, Background = Brushes.Transparent, Foreground = Soft, Template = ButtonLook(hover == null || Contrast ? Hover : Paint(hover, Hover), 0), FocusVisualStyle = FocusLook(0) };
            button.Content = new System.Windows.Shapes.Path { Data = Geometry.Parse(shape), Stroke = Soft, StrokeThickness = 1, Width = 10, Height = 10 };
            AutomationProperties.SetName(button, name);
            WindowChrome.SetIsHitTestVisibleInChrome(button, true);
            return button;
        }

        Button Add(string text, int kind, Action pressed)           // kind: 2 the one to press, 1 another, 0 only words
        {
            var button = new Button
            {
                Content = text, MinHeight = 44, Padding = new Thickness(kind == 0 ? 14 : 22, 0, kind == 0 ? 14 : 22, 0), Margin = new Thickness(5, 0, 5, 0), Cursor = Cursors.Hand,
                Background = kind == 2 ? Holo : kind == 1 ? Lift : Brushes.Transparent, Foreground = kind == 2 ? OnHolo : kind == 1 ? Ink : Soft,
                Template = ButtonLook(kind == 2 ? HoloHover : kind == 1 ? LiftHover : Hover, 11), FocusVisualStyle = FocusLook(11), IsDefault = kind == 2, FontSize = 15
            };
            button.Click += delegate { pressed(); };
            buttons.Children.Add(button);
            if (kind == 2) button.Loaded += delegate { button.Focus(); };
            return button;
        }

        public void Show(string heading, string text, bool working, bool bad = false)
        {
            title.Text = heading;
            say.Text = text;
            say.Foreground = bad ? Warn : Soft;
            bar.Visibility = working ? Visibility.Visible : Visibility.Collapsed;
            buttons.Children.Clear();
            var peer = System.Windows.Automation.Peers.UIElementAutomationPeer.FromElement(title);
            if (peer != null) peer.RaiseAutomationEvent(System.Windows.Automation.Peers.AutomationEvents.LiveRegionChanged);
        }

        // ---- the screens
        public void ShowWorking(bool updating)
        {
            Show(updating ? "Updating JARVIS" : "Installing JARVIS", updating ? "Your chats and settings stay as they are" : now, true);
            Add("Cancel", 0, delegate { if (work != null && work.Cancel()) Show("Cancelling", "One moment", true); });
        }

        public void ShowEnd(Outcome outcome)
        {
            TaskbarItemInfo.ProgressState = outcome.How == How.Cancelled ? TaskbarItemProgressState.None : TaskbarItemProgressState.Error;
            string kept = outcome.Updating ? "The JARVIS you had is still there." : "Everything copied so far was removed.";
            if (outcome.How == How.NoSpace)
            {
                Show("JARVIS needs a little more space", "Free up " + (outcome.MissingMB / 10 + 1) * 10 + " MB on drive " + outcome.Drive.TrimEnd(':') + ", then try again.", false, true);
                Add("Try again", 2, Start);
            }
            else if (outcome.How == How.Cancelled)
            {
                Show(outcome.Updating ? "JARVIS was not updated" : "JARVIS was not installed", kept, false);
                Add(outcome.Updating ? "Update JARVIS" : "Install JARVIS", 2, Start);
            }
            else
            {
                Show(outcome.Updating ? "JARVIS was not updated" : "JARVIS was not installed", Shorter(outcome.Why) + "\n" + kept, false, true);
                Add("Try again", 2, Start);
                Add("Open the report", 1, delegate { try { Process.Start(new ProcessStartInfo("notepad.exe", "\"" + Installer.Report + "\"") { UseShellExecute = false }); } catch { } });
            }
            Add("Close", 0, Close);
        }

        static string Shorter(string text) { return text.Length > 260 ? text.Substring(0, 257).TrimEnd() + "..." : text; }

        // ---- the work
        public void Start()
        {
            busy = true;
            target = shown = 0;
            now = "Getting ready";
            TaskbarItemInfo.ProgressState = TaskbarItemProgressState.Normal;
            var mine = work = new Installer();
            bool updating = false;
            ShowWorking(false);
            Action<Action> here = todo => Dispatcher.BeginInvoke(todo);
            mine.At += at => target = Math.Max(target, at);
            mine.Now += text => here(delegate { now = text; if (!updating && title.Text != "Cancelling") say.Text = text; });
            mine.Updating += () => here(delegate { updating = true; if (title.Text != "Cancelling") ShowWorking(true); });
            mine.Changing += () => here(delegate { buttons.Children.Clear(); buttons.Children.Add(new Border { Height = 44 }); });      // (nothing jumps when Cancel goes)
            Task.Factory.StartNew(() => mine.Run(), TaskCreationOptions.LongRunning).ContinueWith(done => here(delegate { Finished(done.Result); }));
        }

        void Finished(Outcome outcome)
        {
            work = null;
            if (outcome.How == How.Installed) { Worked = true; target = 100; if (outcome.Updating) say.Text = "Opening JARVIS"; Leave(); return; }
            busy = false;
            if (closing) { Close(); return; }
            target = shown = 0;
            ShowEnd(outcome);
        }

        void Leave()
        {
            // JARVIS is starting: this window stays until JARVIS's own is there, so there is never nothing on the screen.
            AllowSetForegroundWindow(-1);
            var since = Stopwatch.StartNew();
            bool opens = string.IsNullOrEmpty(Environment.GetEnvironmentVariable("JARVIS_SETUP_ARGS"));
            var look = new System.Windows.Threading.DispatcherTimer { Interval = TimeSpan.FromMilliseconds(150) };
            look.Tick += delegate
            {
                if (shown < 99.5 || opens && since.Elapsed.TotalSeconds < 25 && !JarvisIsThere()) return;
                look.Stop();
                leaving = true;
                if (Still) { Close(); return; }
                var fade = new DoubleAnimation(0, TimeSpan.FromMilliseconds(180));
                fade.Completed += delegate { Close(); };
                ((UIElement)Content).BeginAnimation(OpacityProperty, fade);
            };
            look.Start();
        }

        static bool JarvisIsThere()
        {
            foreach (var process in Process.GetProcessesByName("JARVIS"))
                using (process)
                    try { if (process.MainWindowHandle != IntPtr.Zero) return true; } catch { }
            return false;
        }

        void Frame(object sender, EventArgs e)
        {
            // What is shown follows what is done smoothly, and creeps on a little while a long step says nothing.
            var time = ((RenderingEventArgs)e).RenderingTime;
            double seconds = Math.Min(0.1, (time - last).TotalSeconds);
            last = time;
            if (seconds <= 0) return;
            if (busy && target > 0 && target < 97) target += Math.Min(0.5 * seconds, 97 - target);
            double before = shown;
            shown = Still || Math.Abs(target - shown) < 0.05 ? target : shown + (target - shown) * (1 - Math.Exp(-seconds * (target >= 100 ? 9 : 5)));
            if (shown == before && gone.Offset > 0) return;
            bar.Value = shown;
            TaskbarItemInfo.ProgressValue = shown / 100;
            solid.Offset = shown / 100 * 1.06 - 0.06;
            gone.Offset = Math.Max(0.0001, shown / 100 * 1.06);
        }

        /// <summary>For pictures of a screen: how full the hologram is.</summary>
        public void Fill(double percent) { busy = false; target = shown = percent; bar.Value = percent; solid.Offset = percent / 100 * 1.06 - 0.06; gone.Offset = Math.Max(0.0001, percent / 100 * 1.06); }
    }

    public static class Program
    {
        [DllImport("user32.dll", CharSet = CharSet.Unicode)] static extern IntPtr FindWindow(string kind, string title);
        [DllImport("user32.dll")] static extern bool SetForegroundWindow(IntPtr window);

        [STAThread]
        public static int Main(string[] given)
        {
            bool quiet = given.Any(a => a.Equals("/Q", StringComparison.OrdinalIgnoreCase));
            string to = given.Where(a => a.StartsWith("/T:", StringComparison.OrdinalIgnoreCase)).Select(a => a.Substring(3).Trim('"')).FirstOrDefault();
            if (given.Any(a => a.Equals("/C", StringComparison.OrdinalIgnoreCase)))
            {
                if (string.IsNullOrEmpty(to)) return 1;
                new Installer().Unpack(to, false);
                return 0;
            }
            bool first;
            using (var one = new Mutex(true, "JARVIS-Setup-" + Environment.UserName, out first))
            {
                if (!first) { SetForegroundWindow(FindWindow(null, "JARVIS Setup")); return 1; }
                if (quiet) return new Installer().Run().How == How.Installed ? 0 : 1;
                var app = new Application { ShutdownMode = ShutdownMode.OnMainWindowClose };
                var window = new SetupWindow();
                window.ContentRendered += delegate { window.Start(); };
                app.Run(window);
                return window.Worked ? 0 : 1;
            }
        }
    }
}

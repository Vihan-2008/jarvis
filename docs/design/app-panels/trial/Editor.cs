// A small editor for the trial: unsaved text, a right-click menu, a dialog, and it asks before it closes.
using System; using System.Drawing; using System.Runtime.InteropServices; using System.Threading; using System.Windows.Forms;
class Editor : Form {
  readonly TextBox text = new TextBox { Multiline = true, Dock = DockStyle.Fill, Font = new Font("Segoe UI", 11), Text = "Unsaved made-up text." }; readonly string log;
  [DllImport("user32.dll")] static extern bool SetProcessDpiAwarenessContext(IntPtr c);
  [DllImport("user32.dll")] static extern uint GetDpiForWindow(IntPtr h);
  Editor(string name, string log) { this.log = log; Text = name; Size = new Size(700, 480); StartPosition = FormStartPosition.Manual; Location = new Point(140, 90); Controls.Add(text);
    var menu = new ContextMenuStrip(); menu.Items.Add("Made-up command"); menu.Items.Add("Another one"); text.ContextMenuStrip = menu; FormClosing += (s, e) => { if (going) return; if (!asks) { Say("asked to close: " + e.CloseReason); e.Cancel = true; return; }
      if (tray) { e.Cancel = true; Hide(); return; } var answer = MessageBox.Show(this, new string('x', 0) + String.Join("\r\n", System.Linq.Enumerable.Repeat("Save the changes to this made-up document before it closes? It has words in it that are not saved anywhere.", lines)), "Save? " + Text, MessageBoxButtons.YesNoCancel); if (answer != DialogResult.Yes) e.Cancel = true; }; }
  bool going; public bool asks, tray; public int lines = 1;
  void Say(string what) { System.IO.File.AppendAllText(log, what + "\r\n"); }
  protected override void WndProc(ref Message m) {
    if (m.Msg == 0x8001) { BeginInvoke((Action)(() => MessageBox.Show(this, "Save the changes?", "Dialog of " + Text, MessageBoxButtons.YesNoCancel))); return; }
    if (m.Msg == 0x8002) { BeginInvoke((Action)(() => text.ContextMenuStrip.Show(text, new Point(60, 40)))); return; }
    if (m.Msg == 0x8003) { var w = m.WParam; BeginInvoke((Action)(() => { BackColor = text.BackColor = w == IntPtr.Zero ? Color.White : Color.Red; Update(); })); return; }
    if (m.Msg == 0x8004) { Thread.Sleep(15000); return; }                       // it hangs
    if (m.Msg == 0x8005) { going = true; BeginInvoke((Action)Close); return; }                  // it closes by itself
    if (m.Msg == 0x8006) { BeginInvoke((Action)(() => { var f = new Form { Text = "Second of " + Text, Size = new Size(420, 300), StartPosition = FormStartPosition.Manual, Location = new Point(60, 60) }; f.Show(); })); return; }
    if (m.Msg == 0x8007) { BeginInvoke((Action)(() => { Show(); })); return; }
    if (m.Msg == 0x0002 && !going && !asks) Say("its window was destroyed"); base.WndProc(ref m); }
  [STAThread] static void Main(string[] a) { bool first; var one = new Mutex(true, "jarvis-trial-one-" + a[0], out first); if (a.Length > 2 && a[2].Contains("one") && !first) { System.IO.File.AppendAllText(a[1], "a second start went away\r\n"); return; }
    if (a.Length > 2 && a[2].Contains("aware")) SetProcessDpiAwarenessContext(new IntPtr(-4)); Application.EnableVisualStyles(); var f = new Editor(a[0], a[1]); var flags = a.Length > 2 ? a[2] : ""; f.asks = flags.Contains("ask") || flags.Contains("tray"); f.tray = flags.Contains("tray"); if (flags.Contains("long")) f.lines = 30;
    if (flags.Contains("least")) f.MinimumSize = new Size(900, 560); if (flags.Contains("fixed")) { f.FormBorderStyle = FormBorderStyle.FixedSingle; f.MaximizeBox = false; f.Size = new Size(420, 300); } Application.Run(f); GC.KeepAlive(one); }
}

using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Threading;
using System.Windows.Forms;

class Framepick {
    static Process backend;
    static Form splash;
    static string root = AppDomain.CurrentDomain.BaseDirectory;

    [STAThread]
    static void Main() {
        Application.EnableVisualStyles();
        using (var mutex = new Mutex(true, @"Local\FramepickDesktop", out boolCreated)) {
            if (!boolCreated) {
                MessageBox.Show("Framepick is already running. Select its window on the taskbar.", "Framepick");
                return;
            }
            splash = new Form {
                Text="Framepick", StartPosition=FormStartPosition.CenterScreen,
                FormBorderStyle=FormBorderStyle.FixedDialog, MaximizeBox=false,
                ClientSize=new Size(380,150), BackColor=Color.FromArgb(16,20,20),
                Icon=Icon.ExtractAssociatedIcon(Application.ExecutablePath)
            };
            splash.Controls.Add(new PictureBox {Image=Image.FromFile(Path.Combine(root,"Framepick.png")), SizeMode=PictureBoxSizeMode.Zoom, Size=new Size(48,48), Location=new Point(24,22)});
            splash.Controls.Add(new Label {Text="Framepick", Font=new Font("Segoe UI",22,FontStyle.Bold),
                ForeColor=Color.FromArgb(136,229,187), AutoSize=true, Location=new Point(82,27)});
            splash.Controls.Add(new Label {Text="Starting offline photo review…", Font=new Font("Segoe UI",11),
                ForeColor=Color.White, AutoSize=true, Location=new Point(30,86)});
            splash.Shown += delegate {new Thread(Start){IsBackground=true}.Start();};
            try { Application.Run(splash); }
            finally { if (backend!=null) backend.StandardInput.Close(); }
        }
    }
    static bool boolCreated;
    static void Start() {
        try {
            var edge=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ProgramFilesX86),
                @"Microsoft\Edge\Application\msedge.exe");
            if(!File.Exists(edge)) throw new Exception("Microsoft Edge is required for the desktop window.");
            var info=new ProcessStartInfo("wsl.exe","-d Ubuntu -- env FRAMEPICK_DESKTOP=1 NO_BROWSER=1 bash run.sh"){
                WorkingDirectory=root, UseShellExecute=false, CreateNoWindow=true,
                RedirectStandardOutput=true, RedirectStandardInput=true, RedirectStandardError=true
            };
            backend=Process.Start(info);
            backend.BeginErrorReadLine();
            string line, url=null;
            while ((line=backend.StandardOutput.ReadLine())!=null) {
                if (line.StartsWith("Framepick ") && line.Contains(" http://127.0.0.1:")) {
                    url=line.Substring(line.LastIndexOf(' ')+1);
                    break;
                }
            }
            if(url==null) throw new Exception("Could not start the local engine. Run Framepick.cmd to see setup details.");
            string profile=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                @"Framepick\Window");
            var args="--app=\""+url+"\" --user-data-dir=\""+profile+"\" --no-first-run --no-default-browser-check --disable-background-mode --disable-sync --start-maximized";
            Process.Start(new ProcessStartInfo(edge,args){UseShellExecute=false}).Dispose();
            // Edge may hand off to another process during first-run setup.
            Process window=null;
            for(int i=0;i<80 && window==null;i++){
                Thread.Sleep(300);
                foreach(var candidate in Process.GetProcessesByName("msedge")){
                    if(candidate.MainWindowHandle==IntPtr.Zero) continue;
                    using(var query=new System.Management.ManagementObject("Win32_Process.Handle='"+candidate.Id+"'")){
                        var command=Convert.ToString(query["CommandLine"]);
                        if(command.IndexOf(profile,StringComparison.OrdinalIgnoreCase)>=0){
                            window=candidate;
                            break;
                        }
                    }
                }
            }
            if(window==null) throw new Exception("The Framepick window did not open.");
            splash.Invoke(new Action(splash.Hide));
            using(window){
                while(!window.WaitForExit(1000)){
                    window.Refresh();
                    if(window.MainWindowHandle==IntPtr.Zero) break;
                }
            }
        } catch(Exception ex) { MessageBox.Show(ex.Message,"Framepick"); }
        finally { if(!splash.IsDisposed) splash.BeginInvoke(new Action(splash.Close)); }
    }
}

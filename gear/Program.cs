using System;
using System.IO;
using System.Reflection;
using System.Threading;
using System.Windows.Forms;
using System.Runtime.InteropServices;

[assembly:AssemblyTitle("PoB2 裝備助手")]
[assembly:AssemblyVersion("0.5.0.0")]
namespace ClientGear {
    static class Program {
        [DllImport("user32")] static extern bool SetProcessDPIAware();
        [STAThread]
        static int Main(string[] args) {
            if (args.Length==1 && args[0]=="--gear-worker") return Engine.Worker();
            SetProcessDPIAware();
            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            using (var mutex=new Mutex(false,@"Local\PoB2ClientTWGear"))
            using (var signal=new EventWaitHandle(false,EventResetMode.AutoReset,@"Local\PoB2ClientTWGearShow")) {
                bool owner;
                try { owner=mutex.WaitOne(0); } catch (AbandonedMutexException) { owner=true; }
                if (!owner) { signal.Set(); return 0; }
                try {
                    Application.Run(new Desk(AppDomain.CurrentDomain.BaseDirectory,signal));
                    return 0;
                } catch (Exception ex) {
                    MessageBox.Show(ex.GetBaseException().Message,"PoB2 裝備助手");
                    return 1;
                } finally { mutex.ReleaseMutex(); }
            }
        }
    }
}

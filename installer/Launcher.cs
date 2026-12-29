using System;
using System.IO;
using System.Linq;
using System.Windows.Forms;
using System.Reflection;
using System.Text;

[assembly: AssemblyTitle("PoB2 繁體中文啟動器")]
[assembly: AssemblyVersion(BuildInfo.AssemblyVersion)]
[assembly: AssemblyInformationalVersion(BuildInfo.Version)]
internal static class Launcher {
    static bool silent;
    static string log,home;
    static string folder=AppDomain.CurrentDomain.BaseDirectory;
    static void Record(string msg){
        if(log!=null)File.AppendAllText(log,msg+Environment.NewLine,new UTF8Encoding(false));
    }
    static int Worker(string[] args,bool auto){
        string name=Feed.Installer;
        var cmd=(auto?"--auto ":"")+(args.Contains("--feed-ok")?"--feed-ok":"");
        Record("Worker "+name);
        if(silent){
            if(!args.Contains("--apply") && !args.Contains("--status") && !args.Contains("--rollback"))return 0;
            cmd=String.Join(" ",args.Where(a=>a!="--install" && a!="--play" && a!="--configure" && a!="--routed").Select(Feed.Quote));
        }
        using(var p=Feed.Open(folder,name,cmd)){
            if(silent){p.WaitForExit();return p.ExitCode;}
        }
        return 0;
    }
    [STAThread]
    static int Main(string[] args){
        silent=args.Contains("--headless");
        try{
            int i=Array.IndexOf(args,"--log");if(silent && i>=0)log=args[i+1];
            home=Feed.ToolHome();
            if(Feed.Tools(folder).version!=BuildInfo.Version)throw new InvalidDataException("元件與清單版本不符。");
            if(silent && args.Contains("--health"))return 0;
            string dir=Feed.Current(home);
            Record("Launcher "+BuildInfo.Version);
            // Pre-0.4.0 entry points start the launcher directly, after validating the
            // complete signed release. Let the new manager handle their first online launch.
            if(!args.Contains("--routed") && args.Contains("--play") && !args.Contains("--offline")){
                var flags=String.Join(" ",args.Select(Feed.Quote));
                using(var proc=Feed.Open(folder,Feed.Updater,"--legacy "+flags)){
                    if(!silent)return 0;
                    proc.WaitForExit();return proc.ExitCode;
                }
            }
            if(dir==null)return Worker(args,false);
            Entries.Install(home);
            if(args.Contains("--entries"))return 0;
            if(args.Contains("--configure"))return Configurator.Run(home,args,Record);
            if(!args.Contains("--play") || args.Contains("--apply") || args.Contains("--status") || args.Contains("--rollback"))
                return Worker(args,false);
            bool check=!args.Contains("--offline") && (Feed.CheckOnStart(home)||args.Contains("--probe"));
            int changeIndex=Array.IndexOf(args,"--changes");
            string updates=check && changeIndex>=0?args[changeIndex+1]:"";
            Record("Check "+check+"; Updates "+updates);
            if(updates!=""){
                bool auto=Feed.AutoApply(home);
                Record(auto?"Update policy automatic":"Update policy ask");
                if(auto || (!silent && MessageBox.Show("有可用更新  "+updates+"\n\n要先更新再啟動嗎？選「否」可使用目前版本。\n可在安裝目錄的「PoB2 配置器」變更更新方式。",
                                "PoB2 繁體中文",MessageBoxButtons.YesNo,MessageBoxIcon.Information)==DialogResult.Yes))
                    return Worker(args,true);
            }
            Record("Start "+Path.GetFileName(dir));
            if(!silent)Feed.StartPoB(home);
            return 0;
        }catch(Exception e){
            Record(e.GetBaseException().Message);
            if(!silent)MessageBox.Show(e.GetBaseException().Message,"PoB2 繁體中文");
            return 1;
        }
    }
}

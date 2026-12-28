using System;
using System.IO;
using System.Linq;
using System.Windows.Forms;
using System.Reflection;
using System.Text;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Collections.Generic;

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
    static string Changes(string dir,bool verified){
        var changes=new List<string>();
        string stamp=Path.Combine(dir,"clienttw.version");
        if(!File.Exists(stamp)||File.ReadAllText(stamp).Trim()!=BuildInfo.Version)changes.Add("繁中套件 "+BuildInfo.Version);
        try{
            var map=new JavaScriptSerializer().Deserialize<Dictionary<string,object>>(File.ReadAllText(Path.Combine(home,"paths.json")));
            string stampPath=Path.Combine(dir,"clienttw.game");
            if(map.ContainsKey("game") && File.Exists(stampPath)){
                string stampNow=Feed.LocalStamp(map["game"] as string);
                if(stampNow!="" && stampNow!=File.ReadAllText(stampPath))changes.Add("本機遊戲資料");
            }
            if(map.ContainsKey("track")){
                string branch=map["track"] as string;
                if(branch=="dev"||branch=="master"){
                    var check=Task.Run(()=>Feed.Branch(branch));
                    if(check.Wait(4300)){
                        Record("Git "+branch+" "+check.Result.Substring(0,10));
                        if(!map.ContainsKey("commit") || check.Result!=(map["commit"] as string))changes.Add("PoB2 "+branch);
                    }else {verified=false;Record("Git check timed out");}
                }
            }
        }catch(Exception ex){verified=false;Record("Unable to check PoB2: "+ex.GetBaseException().Message);}
        if(verified)Feed.Remember(home,BuildInfo.Version);
        return String.Join("、",changes);
    }
    static int Worker(string name,string[] args,bool auto){
        var cmd=(auto?"--auto ":"")+(args.Contains("--feed-ok")?"--feed-ok":"");
        Record("Worker "+name);
        if(silent){
            if(!args.Contains("--apply") && !args.Contains("--status") && !args.Contains("--rollback"))return 0;
            cmd=String.Join(" ",args.Where(a=>a!="--install" && a!="--play" && a!="--configure").Select(Feed.Quote));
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
            string dir=Feed.Current(home);
            Record("Launcher "+BuildInfo.Version);
            if(dir==null)return Worker(Feed.Installer,args,false);
            Entries.Install(home);
            if(args.Contains("--entries"))return 0;
            if(args.Contains("--configure"))return Configurator.Run(home,args,Record);
            if(!args.Contains("--play") || args.Contains("--apply") || args.Contains("--status") || args.Contains("--rollback"))
                return Worker(Feed.Updater,args,false);
            bool check=!args.Contains("--offline") && (Feed.CheckOnStart(home)||args.Contains("--probe"));
            string updates=check?Changes(dir,args.Contains("--feed-ok")):"";
            Record("Check "+check+"; Updates "+updates);
            if(updates!=""){
                bool auto=Feed.AutoApply(home);
                Record(auto?"Update policy automatic":"Update policy ask");
                if(auto || (!silent && MessageBox.Show("有可用更新  "+updates+"\n\n要先更新再啟動嗎？選「否」可使用目前版本。\n可在安裝目錄的「PoB2 配置器」變更更新方式。",
                                "PoB2 繁體中文",MessageBoxButtons.YesNo,MessageBoxIcon.Information)==DialogResult.Yes))
                    return Worker(Feed.Updater,args,true);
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

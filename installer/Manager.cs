using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Text;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;

[assembly: AssemblyTitle("PoB2 繁體中文更新器")]
[assembly: AssemblyProduct("PoB2 Client TW")]
[assembly: AssemblyVersion(BuildInfo.AssemblyVersion)]
[assembly: AssemblyInformationalVersion(BuildInfo.Version)]

internal static partial class Program {
    static string home,tools;
    static readonly string folder=AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\');
    static ClientRelease self;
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
    static string Active(){
        return Feed.Slot(tools,"active.txt",true)??Feed.Slot(tools,"previous.txt",true);
    }
    static byte[] Latest(bool manual){
        if(manual)return Feed.Get(Feed.Manifest,16384,15000,7);
        var request=Task.Run(()=>Feed.Get(Feed.Manifest,16384,2000,2));
        if(!request.Wait(4800))throw new IOException("更新檢查逾時");
        return request.Result;
    }
    // Only a running, verified new updater may commit its own directory.
    static string Finish(string bundle){
        string active=Active();
        if(active!=null && Feed.Tools(active).Number>=self.Number)return active;
        Record("Updater preparing launcher and installer "+self.version);
        Parallel.Invoke(
            ()=>Feed.Component(folder,self,Feed.Launcher,self.launcher_sha256,bundle),
            ()=>Feed.Component(folder,self,Feed.Installer,self.setup_sha256,bundle));
        Feed.Tools(folder);
        foreach(var name in new[]{Feed.Launcher,Feed.Installer}){
            using(var child=Feed.Open(folder,name,"--headless --health")){
                if(!child.WaitForExit(15000) || child.ExitCode!=0)
                    throw new IOException("元件啟動檢查未通過，保留原本版本。");
            }
        }
        Record("Worker checks passed");
        if(active!=null)Feed.Atomic(Path.Combine(tools,"previous.txt"),Encoding.ASCII.GetBytes(Path.GetFileName(active)));
        Feed.Atomic(Path.Combine(tools,"active.txt"),Encoding.ASCII.GetBytes(Path.GetFileName(folder)));
        Record("Activated "+Path.GetFileName(folder));
        return folder;
    }
    static int Manage(string[] args){
        bool play=args.Contains("--play");
        string role=play?"--play":args.Contains("--install")?"--install":"--settings";
        string bundle=silent?Value(args,"--bundle"):null;
        bool finishing=args.Contains("--finish");
        bool legacy=args.Contains("--legacy");
        bool manual=!play||args.Contains("--apply")||args.Contains("--probe");
        bool online=!args.Contains("--offline") && (manual || (Feed.CheckOnStart(home)&&Feed.Due(home)));
        bool verified=(finishing||legacy)&&args.Contains("--feed-ok");
        string next=null,active=null;
        Record("Online "+online);
        try{
            Exclusive(()=>{
                if(finishing){
                    active=Finish(bundle);
                    return;
                }
                active=Active();
                if(legacy)return; // Protocol 1 entry points already fetched and checked all three files.
                if(!online && bundle==null)return;
                var raw=bundle!=null?File.ReadAllBytes(Path.Combine(bundle,"update.json")):Latest(manual);
                var remote=Feed.VerifySeed(raw);
                verified=bundle==null;
                if(remote.Number<self.Number || (active!=null && Feed.Tools(active).Number>=remote.Number))return;
                next=Feed.Stage(tools,raw,bundle);
            });
            if(next!=null){
                Record("Self update "+self.version+" -> "+Path.GetFileName(next));
                return Next(next,Feed.Updater,"--finish "+Options(args,role,!online,verified,true));
            }
        }catch(Exception ex){
            verified=false;
            Record("Component update skipped: "+ex.GetBaseException().Message);
            if(bundle!=null || Feed.Current(home)==null || args.Contains("--apply"))throw;
            active=Active();
            if(manual){
                if(active==null || silent)throw;
                MessageBox.Show("無法取得最新元件，將開啟上次驗證的版本。可稍後重試。","PoB2 繁體中文");
            }
        }
        if(active==null){
            if(!play||Feed.Current(home)==null)throw new IOException("缺少已驗證的元件，請連線修復。");
            Record("Direct offline start");
            if(!silent)Feed.StartPoB(home);
            return 0;
        }
        // Another process may have completed an upgrade while this copy was starting.
        var release=Feed.Tools(active);
        var flags=Options(args,role,!online,verified,false);
        if(release.Number>self.Number)
            return Next(active,Feed.Updater,"--legacy "+flags);
        if(release.updater_api!=1)
            return Next(active,Feed.Launcher,flags);
        var dir=Feed.Current(home);
        if(play && online && dir!=null && !args.Contains("--apply") && !args.Contains("--status") && !args.Contains("--rollback")){
            var changes=Changes(dir,verified);
            if(changes!="")flags+=" --changes "+Feed.Quote(changes);
        }
        Record("Tools "+Path.GetFileName(active));
        return Next(active,Feed.Launcher,"--routed "+flags);
    }
    [STAThread]
    static int Main(string[] args){
        silent=args.Contains("--headless");
        bool service=args.Contains("--content") || args.Contains("--engine");
        try{
            if(silent)log=Value(args,"--log");
            home=Feed.ToolHome();
            tools=Feed.ToolRoot(home);
            self=Feed.ManagerInfo(folder);
            if(self.version!=BuildInfo.Version || !Path.GetFileName(folder).StartsWith(self.version+"-",StringComparison.Ordinal))
                throw new InvalidDataException("更新器版本不一致。");
            if(service)return Service(args);
            Record("Manager "+self.version);
            if(!silent){Application.EnableVisualStyles();Application.SetCompatibleTextRenderingDefault(false);}
            return Progress(args.Contains("--play")?"正在檢查 PoB2 與繁中更新…":"正在驗證安裝元件…",()=>Manage(args));
        }catch(Exception e){
            string why=e.GetBaseException().Message;
            if(service)Console.Error.WriteLine(why);
            else if(silent)Record(why);
            else MessageBox.Show(why+"\n\n未完成的下載可稍後重試。","PoB2 繁體中文",MessageBoxButtons.OK,MessageBoxIcon.Warning);
            return e is DownloadPaused?75:1;
        }
    }
}

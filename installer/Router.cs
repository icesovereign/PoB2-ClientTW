using System;
using System.IO;
using System.Drawing;
using System.Linq;
using System.Windows.Forms;
using System.Threading;
using System.Threading.Tasks;
using System.Text;
using System.Text.RegularExpressions;
using System.Reflection;
using System.Diagnostics;

internal static partial class Program {
    static string log;
    static bool silent,verified;
    static void Record(string msg){
        if(log!=null)File.AppendAllText(log,msg+Environment.NewLine,new UTF8Encoding(false));
    }
    static string Cached(string tools,string slot){
        try{
            var ptr=Path.Combine(tools,slot);
            if(!File.Exists(ptr))return null;
            var name=File.ReadAllText(ptr).Trim();
            if(!Regex.IsMatch(name,@"^\d{1,4}\.\d{1,4}\.\d{1,4}-[a-f0-9]{12}$"))return null;
            var dir=Path.Combine(tools,name);
            if((File.GetAttributes(dir)&FileAttributes.ReparsePoint)!=0)return null;
            var meta=Feed.Tools(dir);
            return name.StartsWith(meta.version+"-",StringComparison.Ordinal)?dir:null;
        }catch{return null;}
    }
    static string Resolve(string home,bool online,bool manual,string package){
        string tools=Path.Combine(home,"tools");
        if(Directory.Exists(tools) && (File.GetAttributes(tools)&FileAttributes.ReparsePoint)!=0)
            throw new IOException("請使用安裝目錄內的元件資料夾。");
        string old=Cached(tools,"active.txt")??Cached(tools,"previous.txt");
        if(!online && package==null)return old;
        try{
            byte[] raw;
            if(package!=null)raw=File.ReadAllBytes(Path.Combine(package,"update.json"));
            else if(manual)raw=Feed.Get(Feed.Manifest,16384,15000,7);
            else{
                // Do not hold up an offline launch for a full manual retry cycle.
                var query=Task.Run(()=>Feed.Get(Feed.Manifest,16384,2000,2));
                if(!query.Wait(4800))throw new IOException("更新檢查逾時");
                raw=query.Result;
            }
            var meta=Feed.Verify(raw);
            verified=package==null;
            if(old!=null && Feed.Tools(old).Number>=meta.Number)return old;
            Record("Downloading tools "+meta.version);
            string id=meta.version+"-"+Guid.NewGuid().ToString("N").Substring(0,12);
            string next=Path.Combine(tools,id);
            Directory.CreateDirectory(next);
            var names=new[]{Feed.Launcher,Feed.Installer,Feed.Updater};
            Parallel.ForEach(names,new ParallelOptions{MaxDegreeOfParallelism=3},name=>{
                string hash=name==Feed.Launcher?meta.launcher_sha256:name==Feed.Installer?meta.setup_sha256:meta.updater_sha256;
                byte[] bytes;
                if(package!=null)bytes=Feed.CheckedFile(Path.Combine(package,name),hash,8<<20);
                else{
                    string cache=Path.Combine(tools,hash+".bin");
                    try{bytes=Feed.CheckedFile(cache,hash,8<<20);}
                    catch(InvalidDataException){bytes=Feed.FetchAsset(meta,name,hash,cache,8<<20,null);}
                }
                Feed.Atomic(Path.Combine(next,name),bytes);
            });
            Feed.Atomic(Path.Combine(next,"update.json"),raw);
            Feed.Tools(next);
            if(package==null){
                foreach(string hash in new[]{meta.launcher_sha256,meta.setup_sha256,meta.updater_sha256}){
                    try{File.Delete(Path.Combine(tools,hash+".bin"));}catch(IOException){}
                }
            }
            if(old!=null)Feed.Atomic(Path.Combine(tools,"previous.txt"),Encoding.ASCII.GetBytes(Path.GetFileName(old)));
            Feed.Atomic(Path.Combine(tools,"active.txt"),Encoding.ASCII.GetBytes(id));
            return next;
        }catch(Exception e){
            verified=false;
            Record("Component update skipped: "+e.GetBaseException().Message);
            if(package!=null || (old==null && (manual || Feed.Current(home)==null)))throw;
            return old;
        }
    }
    static string Value(string[] args,string option){
        int i=Array.IndexOf(args,option);
        if(i<0)return null;
        if(i+1==args.Length)throw new ArgumentException(option);
        return args[i+1];
    }
    static int Dispatch(string[] args,string home,string role,bool offline,bool manual){
        string folder=null;
        var pack=silent?Value(args,"--bundle"):null;
        bool online=!offline && (manual || (Feed.CheckOnStart(home) && Feed.Due(home)));
        Record("Home "+home);
        Record("Online "+online);
        using(var gate=new Mutex(false,@"Local\PoB2.ClientTW.Components")){
            try{if(!gate.WaitOne(0))throw new IOException("引導程式正在執行。");}catch(AbandonedMutexException){}
            try{folder=Resolve(home,online,manual,pack);}
            finally{gate.ReleaseMutex();}
        }
        if(folder==null){
            if(Feed.Current(home)==null || manual || role=="--configure")throw new IOException("無可用的已驗證元件。請連線後再試。");
            Record("Direct offline start");
            if(!silent)Feed.StartPoB(home);
            return 0;
        }
        string switches=" "+role;
        if(!online)switches+=" --offline";
        else if(verified)switches+=" --feed-ok";
        if(silent){
            switches="--headless"+switches;
            if(log!=null)switches+=" --log "+Feed.Quote(log);
            foreach(string flag in new[]{"--apply","--probe","--database","--force","--rollback","--status"})
                if(args.Contains(flag))switches+=" "+flag;
            foreach(string option in new[]{"--game","--track","--source","--font","--policy"}){
                string v=Value(args,option);
                if(v!=null)switches+=" "+option+" "+Feed.Quote(v);
            }
        }
        Record("Tools "+Path.GetFileName(folder));
        using(var proc=Feed.Open(folder,Feed.Launcher,switches.Trim())){
            if(!silent)return 0;
            proc.WaitForExit();return proc.ExitCode;
        }
    }
    static int Route(string[] args,string home,string role){
        bool manual=role=="--settings" || role=="--install" || args.Contains("--apply") || args.Contains("--probe");
        bool offline=args.Contains("--offline") || role=="--configure";
        if(silent || offline || (!manual && (!Feed.CheckOnStart(home)||!Feed.Due(home))))
            return Dispatch(args,home,role,offline,manual);
            using(var splash=new Form{Text="PoB2 繁體中文",StartPosition=FormStartPosition.CenterScreen,MaximizeBox=false,
                ClientSize=new Size(402,100),FormBorderStyle=FormBorderStyle.FixedDialog,ControlBox=false,
                BackColor=Color.FromArgb(28,46,56),Font=new Font("Microsoft JhengHei UI",11)}){
                splash.Controls.Add(new Label{Text=manual?"正在取得並驗證安裝元件…":"正在檢查 PoB2 與繁中更新…",
                    Dock=DockStyle.Fill,TextAlign=ContentAlignment.MiddleCenter,ForeColor=Color.White});
                splash.Controls.Add(new ProgressBar{Dock=DockStyle.Bottom,Height=5,Style=ProgressBarStyle.Marquee});
                var task=Task.Run(()=>Dispatch(args,home,role,offline,manual));
                if(!task.Wait(450)){
                    splash.Shown+=async (s,e)=>{try{await task;}catch{}finally{splash.Close();}};
                    splash.ShowDialog();
                }
                return task.GetAwaiter().GetResult();
            }
    }
    [STAThread]
    static int Main(string[] args){
        silent=args.Contains("--headless");
        try{
            if(silent){
                log=Value(args,"--log");
                if(log!=null){log=Path.GetFullPath(log);File.WriteAllText(log,"");}
                var check=Value(args,"--verify-release");
                if(check!=null){Feed.TestRelease(check);Record("Signature and all release artifacts OK");return 0;}
            }else{
                Application.EnableVisualStyles();
                Application.SetCompatibleTextRenderingDefault(false);
            }
            return Run(args);
        }catch(Exception e){
            string why=e.GetBaseException().Message;
            if(silent){try{Record(why);}catch{}}
            else MessageBox.Show(why+"\n\n請檢查網路與安裝目錄。可使用更新器修復，或重新執行下載的安裝程式。","PoB2 繁體中文",MessageBoxButtons.OK,MessageBoxIcon.Warning);
            return 1;
        }
    }
}

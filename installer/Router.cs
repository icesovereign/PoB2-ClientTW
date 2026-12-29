using System;
using System.IO;
using System.Linq;
using System.Windows.Forms;

internal static partial class Program {
    // This entry point is independent of the application version. Only a first
    // installation or damaged updater requires a network request here.
    static int Route(string[] args,string home,string role){
        string tools=Feed.ToolRoot(home);
        bool offline=args.Contains("--offline") || role=="--configure";
        string package=silent?Value(args,"--bundle"):null;
        Record("Home "+home);
        string manager=Feed.Slot(tools,"active.txt");
        if(manager==null && offline && package==null)manager=Feed.Slot(tools,"previous.txt");
        if(manager!=null){
            Record("Local updater "+Path.GetFileName(manager));
            return Next(manager,Feed.Updater,"--manage "+Options(args,role,offline,false,true));
        }
        if(offline && package==null){
            if(role!="--play" || Feed.Current(home)==null)throw new IOException("請連線以修復更新器。");
            if(!silent)Feed.StartPoB(home);
            return 0;
        }
        return Progress("正在取得並驗證更新器…",()=>{
            try{
                Exclusive(()=>{
                    byte[] raw=package==null?Feed.Get(Feed.Manifest,16384,15000,7):
                        File.ReadAllBytes(Path.Combine(package,"update.json"));
                    manager=Feed.Stage(tools,raw,package);
                });
                Record("Bootstrap staged updater only "+Path.GetFileName(manager));
                return Next(manager,Feed.Updater,"--finish "+Options(args,role,offline,package==null,true));
            }catch{
                if(package!=null || role!="--play" || Feed.Current(home)==null)throw;
                if(!silent)Feed.StartPoB(home);
                return 0;
            }
        });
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

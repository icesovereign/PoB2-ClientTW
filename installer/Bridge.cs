// Stable bootstrap API 1. A signed manifest and its updater are sufficient to start.
using System;
using System.IO;
using System.Linq;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Threading.Tasks;
using System.Drawing;
using System.Windows.Forms;

internal static partial class Feed {
    public static string ToolRoot(string home){
        string tools=Path.Combine(home,"tools");
        if(Directory.Exists(tools) && (File.GetAttributes(tools)&FileAttributes.ReparsePoint)!=0)
            throw new IOException("請使用安裝目錄內的元件資料夾。");
        return tools;
    }
    public static ClientRelease ManagerInfo(string dir){
        var meta=VerifySeed(File.ReadAllBytes(Path.Combine(dir,"update.json")));
        if(meta.updater_api!=1)throw new InvalidDataException("此版本不支援獨立更新器。");
        CheckedFile(Path.Combine(dir,Updater),meta.updater_sha256,8<<20);
        return meta;
    }
    public static string Slot(string tools,string slot,bool complete=false){
        try{
            var name=File.ReadAllText(Path.Combine(tools,slot)).Trim();
            if(!Regex.IsMatch(name,@"^\d{1,4}\.\d{1,4}\.\d{1,4}-[a-f0-9]{12}\z"))return null;
            var dir=Path.Combine(tools,name);
            if((File.GetAttributes(dir)&FileAttributes.ReparsePoint)!=0)return null;
            var meta=complete?Tools(dir):ManagerInfo(dir);
            return name.StartsWith(meta.version+"-",StringComparison.Ordinal)?dir:null;
        }catch{return null;}
    }
    public static void Component(string dir,ClientRelease meta,string name,string hash,string bundle){
        string file=Path.Combine(dir,name);
        if(bundle!=null){
            Atomic(file,CheckedFile(Path.Combine(bundle,name),hash,8<<20));
            return;
        }
        try{CheckedFile(file,hash,8<<20);return;}catch(InvalidDataException){}
        FetchAsset(meta,name,hash,file,8<<20,null);
    }
    public static string Stage(string tools,byte[] raw,string bundle){
        var meta=VerifySeed(raw);
        if(meta.updater_api!=1)throw new InvalidDataException("請使用支援獨立更新器的正式版。");
        // Preserve partial downloads even if the first bootstrap itself is interrupted.
        string id=meta.version+"-"+Hash(raw).Substring(0,12);
        string dir=Path.Combine(tools,id);
        if(Directory.Exists(dir)){
            if((File.GetAttributes(dir)&FileAttributes.ReparsePoint)!=0)
                throw new IOException("更新暫存位置不能是連結。");
            // Never overwrite a mapped executable or an active tool set, including during repair.
            if(File.Exists(Path.Combine(dir,Updater)) ||
                new[]{"active.txt","previous.txt"}.Any(s=>File.Exists(Path.Combine(tools,s)) &&
                    File.ReadAllText(Path.Combine(tools,s)).Trim()==id)){
                try{
                    ManagerInfo(dir);
                    if(File.ReadAllBytes(Path.Combine(dir,"update.json")).SequenceEqual(raw)
                        && dir!=Slot(tools,"active.txt") && dir!=Slot(tools,"previous.txt"))return dir;
                }catch{}
                dir=Path.Combine(tools,meta.version+"-"+Guid.NewGuid().ToString("N").Substring(0,12));
            }
        }
        Directory.CreateDirectory(dir);
        Atomic(Path.Combine(dir,"update.json"),raw);
        Component(dir,meta,Updater,meta.updater_sha256,bundle);
        ManagerInfo(dir);
        return dir;
    }
}

internal static partial class Program {
    static string log;
    static bool silent;
    static void Record(string msg){
        if(log!=null)File.AppendAllText(log,msg+Environment.NewLine,new UTF8Encoding(false));
    }
    static string Value(string[] args,string option){
        int i=Array.IndexOf(args,option);
        if(i<0)return null;
        if(i+1==args.Length)throw new ArgumentException(option);
        return args[i+1];
    }
    static string Options(string[] args,string role,bool offline,bool verified,bool toManager){
        string cmd=role+(offline?" --offline":verified?" --feed-ok":"");
        if(!silent)return cmd;
        cmd+=" --headless";
        if(log!=null)cmd+=" --log "+Feed.Quote(log);
        foreach(string flag in new[]{"--apply","--probe","--database","--force","--rollback","--status"})
            if(args.Contains(flag))cmd+=" "+flag;
        foreach(string key in new[]{"--game","--track","--source","--font","--policy","--bundle"}){
            if(key=="--bundle" && !toManager)continue;
            var v=Value(args,key);
            if(v!=null)cmd+=" "+key+" "+Feed.Quote(key=="--bundle"?Path.GetFullPath(v):v);
        }
        return cmd;
    }
    static int Next(string dir,string name,string cmd){
        using(var proc=Feed.Open(dir,name,cmd)){
            if(!silent)return 0;
            proc.WaitForExit();
            return proc.ExitCode;
        }
    }
    static void Exclusive(Action run){
        using(var gate=new Mutex(false,@"Local\PoB2.ClientTW.Components")){
            try{if(!gate.WaitOne(0))throw new IOException("另一個更新程序正在執行。");}catch(AbandonedMutexException){}
            try{run();}finally{gate.ReleaseMutex();}
        }
    }
    static int Progress(string message,Func<int> work){
        if(silent)return work();
        var task=Task.Run(work);
        if(!task.Wait(450)){
            using(var splash=new Form{Text="PoB2 繁體中文",StartPosition=FormStartPosition.CenterScreen,MaximizeBox=false,
                ClientSize=new Size(402,100),FormBorderStyle=FormBorderStyle.FixedDialog,ControlBox=false,
                BackColor=Color.FromArgb(28,46,56),Font=new Font("Microsoft JhengHei UI",11)}){
                splash.Controls.Add(new Label{Text=message,Dock=DockStyle.Fill,TextAlign=ContentAlignment.MiddleCenter,ForeColor=Color.White});
                splash.Controls.Add(new ProgressBar{Dock=DockStyle.Bottom,Height=5,Style=ProgressBarStyle.Marquee});
                splash.Shown+=async (s,e)=>{try{await task;}catch{}finally{splash.Close();}};
                splash.ShowDialog();
            }
        }
        return task.GetAwaiter().GetResult();
    }
}

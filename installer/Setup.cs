using System;
using System.Collections.Generic;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Diagnostics;
using System.Drawing;
using System.Text;
using System.Text.RegularExpressions;
using System.Linq;
using System.Threading;
using System.Threading.Tasks;
using System.Web.Script.Serialization;
using System.Windows.Forms;
[assembly: AssemblyTitle("PoB2 繁體中文安裝與修復")]
[assembly: AssemblyProduct("PoB2 Client TW")]
[assembly: AssemblyVersion(BuildInfo.AssemblyVersion)]
[assembly: AssemblyInformationalVersion(BuildInfo.Version)]

internal sealed class BuildOptions
{
    public string Home, Source, Game, Font = "110", Action = "";
    public string Track="master", Commit="";
    public bool Database;
    public string DataHash="";
    public bool Offline;
    public static readonly string[] Sizes = {"100", "105", "110", "115", "120"};
    public static string Base = AppDomain.CurrentDomain.BaseDirectory;
    public static bool VerifiedFeed;
    public static bool IsSource(string dir) {
        if (String.IsNullOrWhiteSpace(dir) || !File.Exists(Path.Combine(dir,"manifest.xml"))) return false;
        var git = File.Exists(Path.Combine(dir,"src","GameVersions.lua"));
        return (git || File.Exists(Path.Combine(dir,"GameVersions.lua"))) && File.Exists(Path.Combine(dir,git?"runtime":"","lua51.dll"));
    }
    public static bool IsGame(string dir) {
        return GameFinder.IsGame(dir);
    }
    public static BuildOptions Detect(string home,bool skipGame=false) {
        var b = new BuildOptions { Home = Path.GetFullPath(home) };
        string cfg = Path.Combine(b.Home,"paths.json");
        if(File.Exists(cfg)) {
            var map = new JavaScriptSerializer().Deserialize<Dictionary<string,object>>(File.ReadAllText(cfg));
            if(map.ContainsKey("track")) b.Track=Convert.ToString(map["track"]);
            if(map.ContainsKey("commit")) b.Commit=Convert.ToString(map["commit"]);
            if(map.ContainsKey("local_source")) b.Source=Convert.ToString(map["local_source"]);
            else if(map.ContainsKey("source")) b.Source=Convert.ToString(map["source"]);
            if(map.ContainsKey("game")) b.Game=Convert.ToString(map["game"]);
            if(map.ContainsKey("mode")) b.Database=Convert.ToString(map["mode"])=="database";
            if(map.ContainsKey("data_hash")) b.DataHash=Convert.ToString(map["data_hash"]);
            if(map.ContainsKey("font") && Sizes.Contains(Convert.ToString(map["font"]))) b.Font=Convert.ToString(map["font"]);
        }
        if(String.IsNullOrWhiteSpace(b.Source)) {
            var parent=Directory.GetParent(b.Home.TrimEnd('\\'));
            var roots=new[]{parent==null?Base:parent.FullName,Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.ApplicationData),"Path of Building Community (PoE2)")};
            b.Source=roots.SelectMany(r=>new[]{Path.Combine(r,@"Source\PathOfBuilding-PoE2"),Path.Combine(r,"PathOfBuilding-PoE2"),Path.Combine(r,"PathOfBuildingCommunity-PoE2-Portable"),Path.Combine(r,@"PoeCharm2\PathOfBuildingCommunity-PoE2-Portable"),r}).FirstOrDefault(IsSource);
        }
        if(!skipGame && !b.Database && !IsGame(b.Game)) {
            b.Game=GameFinder.Find();
            if(!IsGame(b.Game)) b.Database=true;
        }
        return b;
    }
    public static string VersionDir(string home){return Feed.Current(home);}
    private static bool Nested(string x,string y) {
        return (Path.GetFullPath(x).TrimEnd('\\')+"\\").StartsWith(Path.GetFullPath(y).TrimEnd('\\')+"\\",StringComparison.OrdinalIgnoreCase);
    }
    private void Validate() {
        if (String.IsNullOrWhiteSpace(Home) || !Path.IsPathRooted(Home)) throw new Exception("請選擇獨立的安裝資料夾。");
        Home=Path.GetFullPath(Home);
        if(Home.StartsWith(@"\\") || Home.Length<=3) throw new Exception("請使用本機磁碟中的獨立資料夾。");
        if(Action=="--rollback") {
            if(!File.Exists(Path.Combine(Home,"previous.txt"))) throw new Exception("沒有可以回復的上一版。");
        } else {
            if(Track!="local"&&Track!="master"&&Track!="dev") throw new Exception("無效的更新分支。");
            if (Track=="local"&&!IsSource(Source)) throw new Exception("找不到完整的 PoB2。請選擇含 manifest.xml 與執行檔的原始碼或免安裝版根目錄。");
            if (!Database && !IsGame(Game)) throw new Exception("請選擇含 Bundles2 或 Content.ggpk 的遊戲目錄，或選用免客戶端資料庫。");
            Source=IsSource(Source)?Path.GetFullPath(Source):""; Game=Database?"":Path.GetFullPath(Game);
            if((!Database && (Nested(Home,Game)||Nested(Game,Home)))||(Track=="local"&&(Nested(Home,Source)||Nested(Source,Home))))
                throw new Exception("安裝位置必須和遊戲、PoB2 來源資料夾分開。");
        }
        if(!Sizes.Contains(Font)) throw new Exception("請選擇清單內的字體比例。");
        if(Directory.Exists(Home) && Directory.EnumerateFileSystemEntries(Home).Any()
            && !File.Exists(Path.Combine(Home,".clienttw")) && !File.Exists(Path.Combine(Home,"kit","update.py"))
            && !(File.Exists(Path.Combine(Home,"paths.json")) && VersionDir(Home)!=null))
            throw new Exception("此資料夾已有其他檔案。請選擇空資料夾或先前安裝的繁中版。");
    }
    private bool Payload(bool install,byte[] bytesToInstall) {
        bool changed=false;
        if(install) {
            Directory.CreateDirectory(Home);
            File.WriteAllText(Path.Combine(Home,".clienttw"),"PoB2 Client TW "+BuildInfo.Version+"\n");
        }
        const string prefix="PoB2-ClientTW/";
        using (var stream=new MemoryStream(bytesToInstall,false))
        using (var zip=new ZipArchive(stream,ZipArchiveMode.Read)) {
            foreach(var entry in zip.Entries) {
                if(!entry.FullName.StartsWith(prefix,StringComparison.Ordinal)) throw new InvalidDataException();
                var name=entry.FullName.Substring(prefix.Length);
                var file=Path.GetFullPath(Path.Combine(Home,name));
                if(!Nested(file,Home)||name.Contains("..")||name.Contains(":")||
                   (!name.StartsWith("kit/")&&!new[]{"Start.cmd","Check.cmd","Rollback.cmd","Update.cmd","README.md"}.Contains(name)))
                    throw new InvalidDataException(name);
                string dir=Path.GetDirectoryName(file);
                for(var d=new DirectoryInfo(dir); d!=null && Nested(d.FullName,Home);d=d.Parent)
                    if(d.Exists && (d.Attributes & FileAttributes.ReparsePoint)!=0) throw new IOException("無法寫入連結目錄 "+d.FullName);
                using(var ms=new MemoryStream()) {
                    using(var contents=entry.Open()) contents.CopyTo(ms);
                    var bytes=ms.ToArray();
                    if(File.Exists(file)&&File.ReadAllBytes(file).SequenceEqual(bytes)) continue;
                    changed=true;
                    if(!install) continue;
                    Directory.CreateDirectory(dir);
                    var temp=file+"."+Guid.NewGuid().ToString("N")+".tmp";
                    File.WriteAllBytes(temp,bytes);
                    if(File.Exists(file)) File.Replace(temp,file,null); else File.Move(temp,file);
                }
            }
        }
        return changed;
    }
    void Service(string task,Action<string> log){
        Feed.Tools(Base);
        var info=new ProcessStartInfo(Path.Combine(Base,Feed.Updater),"--headless "+task+(Offline?" --offline":"")){
            WorkingDirectory=Base,UseShellExecute=false,CreateNoWindow=true
        };
        info.RedirectStandardOutput=info.RedirectStandardError=info.RedirectStandardInput=true;
        info.StandardOutputEncoding=info.StandardErrorEncoding=Encoding.UTF8;
        info.EnvironmentVariables["TW_BATCH"]="1";
        info.EnvironmentVariables["PYTHONIOENCODING"]="utf-8";
        info.EnvironmentVariables["PYTHONUNBUFFERED"]="1";
        info.EnvironmentVariables["TW_INSTALL_FONT"]=Font;
        if(Action!="--rollback") {
            info.EnvironmentVariables["TW_INSTALL_SOURCE"]=Source;
            info.EnvironmentVariables["TW_INSTALL_GAME"]=Game;
            info.EnvironmentVariables["TW_DATA_MODE"]=Database?"database":"local";
            info.EnvironmentVariables["TW_DATA_SHA256"]=Database?DataHash:"";
            info.EnvironmentVariables["TW_INSTALL_TRACK"]=Track;
            info.EnvironmentVariables["TW_OFFLINE"]=Offline?"1":"0";
        }
        using(var p=new Process {StartInfo=info}) {
            var sync=new object();
            DataReceivedEventHandler pipe=(s,e)=>{if(!String.IsNullOrEmpty(e.Data)) lock(sync) log(e.Data);};
            p.OutputDataReceived+=pipe; p.ErrorDataReceived+=pipe;
            p.Start(); p.StandardInput.Close(); p.BeginOutputReadLine();p.BeginErrorReadLine();p.WaitForExit();
            if(p.ExitCode==75) throw new DownloadPaused("網路恢復後可繼續，已安裝的版本不受影響。");
            if(p.ExitCode!=0) throw new Exception("作業未完成。請檢查上方路徑、下載或相容性訊息。");
        }
    }
    public void Run(Action<string> log) {
        using (var gate=new Mutex(false,@"Local\PoB2.ClientTW.Setup")) {
            try { if(!gate.WaitOne(0)) throw new Exception("另一個安裝程序正在執行。"); } catch(AbandonedMutexException) {}
            try {
                Validate();
                bool inspect=Action=="--status"||Action=="--rollback";
                if (inspect&&!File.Exists(Path.Combine(Home,"kit","update.py"))) throw new Exception("請先安裝繁中版。");
                var meta=Feed.Tools(Base);
                byte[] selected=null;
                if(Action!="--rollback"){
                    Service("--content"+(Database&&!inspect?" --database":""),log);
                    selected=Feed.CheckedFile(Path.Combine(Home,"updates",meta.kit_sha256+".zip"),meta.kit_sha256,8<<20);
                    if(Database&&!inspect)DataHash=meta.database_sha256;
                }
                if (Action=="--status" && Payload(false,selected)) log("此安裝器與本機套件有差異，按「安裝／更新」可套用。");
                if(!inspect) {
                    log("正在準備繁中工具，保留設定與角色配置。");
                    Payload(true,selected);
                }
                log("安裝位置  "+Home);
                Service("--engine "+Action,log);
                if(!inspect&&Action!="--check-only") {
                    var ready=VersionDir(Home);
                    if(ready==null)throw new InvalidDataException("未能完成安裝。");
                    Feed.Atomic(Path.Combine(ready,"clienttw.game"),Encoding.ASCII.GetBytes(Database?"":Feed.LocalStamp(Game)));
                    Feed.Atomic(Path.Combine(ready,"clienttw.version"),Encoding.ASCII.GetBytes(BuildInfo.Version));
                    using(var process=Feed.Open(Base,Feed.Launcher,"--headless --entries")){
                        process.WaitForExit();
                        if(process.ExitCode!=0)throw new IOException("建立安裝目錄內的程式失敗。請檢查寫入權限及同名檔案後重試。");
                    }
                    if(VerifiedFeed && !Offline)Feed.Remember(Home,BuildInfo.Version);
                    log("安裝目錄已就緒。請使用 PoB2 啟動器、PoB2 配置器及 PoB2 更新器。");
                    var notice=Path.Combine(Home,"updates","notice.txt");
                    if(File.Exists(notice))File.WriteAllText(notice,"");
                }
                if(Action!="--status" && Action!="--check-only" && VersionDir(Home)==null) throw new Exception("找不到已驗證的繁中版本。");
                if(VersionDir(Home)!=null) log("目前版本  "+Path.GetFileName(VersionDir(Home)));
            } finally {gate.ReleaseMutex();}
        }
    }
}

internal static class Setup {
    public static bool Updating;
    [STAThread]
    public static int Main(string[] args) {
        bool silent=args.Contains("--headless");
        BuildOptions.VerifiedFeed=args.Contains("--feed-ok");
        StreamWriter output=null;
        try {
            if(silent && Array.IndexOf(args,"--log")>=0){
                output=new StreamWriter(args[Array.IndexOf(args,"--log")+1],true,new UTF8Encoding(false));
                output.AutoFlush=true;
            }
            var home=Feed.ToolHome();
            if(Feed.Tools(BuildOptions.Base).version!=BuildInfo.Version)throw new InvalidDataException("元件版本不一致。");
            if(silent && args.Contains("--health"))return 0;
            Updating=Feed.Current(home)!=null;
            if(!silent){
                Application.EnableVisualStyles();
                Application.SetCompatibleTextRenderingDefault(false);
                Application.Run(new SetupWindow(home,args.Contains("--auto")));
                return 0;
            }
            string source=null,game=null,size=null,action="",track=null;
            bool database=false;
            for(int i=0;i<args.Length;i++){
                switch(args[i]){
                    case "--log":i++;break;
                    case "--source":source=args[++i];break;
                    case "--game":game=args[++i];break;
                    case "--database":database=true;break;
                    case "--font":size=args[++i];break;
                    case "--track":track=args[++i];break;
                    case "--force":case "--rollback":case "--status":action=args[i];break;
                    case "--feed-ok":case "--apply":case "--offline":case "--settings":case "--headless":break;
                    default:throw new ArgumentException(args[i]);
                }
            }
            if(database && game!=null)throw new ArgumentException("Choose --database or --game.");
            var b=BuildOptions.Detect(home,database||game!=null);
            if(database||game!=null)b.Database=database;
            b.Source=source??b.Source;b.Game=game??b.Game;b.Font=size??b.Font;b.Action=action;
            b.Track=track??(source==null?b.Track:"local");b.Offline=args.Contains("--offline");
            b.Run(s=>{if(output!=null)output.WriteLine(s);});
            return 0;
        }catch(Exception e){
            if(output!=null)output.WriteLine(e.Message);
            if(!silent)MessageBox.Show(e.Message,"PoB2 繁體中文");
            return 1;
        }finally{if(output!=null)output.Dispose();}
    }
}

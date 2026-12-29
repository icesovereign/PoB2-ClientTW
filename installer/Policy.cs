using System;
using System.IO;
using System.Text;
using System.Web.Script.Serialization;

internal static partial class Feed {
    const double IntervalHours=24;
    static string CheckPath(string home){return Path.Combine(home,"updates","last-check.json");}
    static string Installed(string dir){
        string path=Path.Combine(dir,"clienttw.version");
        return File.Exists(path)?File.ReadAllText(path).Trim():"";
    }
    static string Revision(string home){
        var map=new JavaScriptSerializer().Deserialize<System.Collections.Generic.Dictionary<string,object>>(File.ReadAllText(Path.Combine(home,"paths.json")));
        return Convert.ToString(map["track"])+"/"+(map.ContainsKey("commit")?Convert.ToString(map["commit"]):"");
    }
    public static DateTime? LastCheck(string home){
        try{
            var dir=Current(home);
            if(dir==null||!File.Exists(CheckPath(home)))return null;
            var m=new JavaScriptSerializer().Deserialize<System.Collections.Generic.Dictionary<string,string>>(File.ReadAllText(CheckPath(home)));
            if(m["build"]!=Path.GetFileName(dir)||m["version"]!=Installed(dir)||m["upstream"]!=Revision(home))return null;
            var when=new DateTime(long.Parse(m["utcTicks"]),DateTimeKind.Utc);
            return when<=DateTime.UtcNow?(DateTime?)when:null;
        }catch{return null;}
    }
    public static bool Due(string home){
        DateTime? last=LastCheck(home);
        return !last.HasValue || (DateTime.UtcNow-last.Value).TotalHours>=IntervalHours;
    }
    public static void Remember(string home,string release){
        try{
            var dir=Current(home);
            if(dir==null)return;
            var now=DateTime.UtcNow;
            var info=new {version=Installed(dir),build=Path.GetFileName(dir),upstream=Revision(home),
                release=release,utcTicks=now.Ticks.ToString(),checkedUtc=now.ToString("o")};
            Atomic(CheckPath(home),Encoding.UTF8.GetBytes(new JavaScriptSerializer().Serialize(info)));
        }catch(IOException){}catch(UnauthorizedAccessException){}catch(ArgumentException){}
    }
    public static bool CheckOnStart(string home){
        return !File.Exists(Path.Combine(home,"updates","manual-only"));
    }
    public static bool AutoApply(string home){
        return CheckOnStart(home) && File.Exists(Path.Combine(home,"updates","auto-apply"));
    }
    public static string Policy(string home){
        return !CheckOnStart(home)?"manual":AutoApply(home)?"auto":"ask";
    }
    public static void SetPolicy(string home,string value){
        if(value!="auto" && value!="ask" && value!="manual")throw new ArgumentException("無效的更新方式。");
        string auto=Path.Combine(home,"updates","auto-apply");
        if(value=="auto")Atomic(auto,new byte[0]);
        else if(File.Exists(auto))File.Delete(auto);
        SetCheck(home,value!="manual");
    }
    public static string LocalStamp(string game){
        if(!String.IsNullOrWhiteSpace(game)){
            foreach(var rel in new[]{"Bundles2/_.index.bin","_.index.bin","Content.ggpk"}){
                var file=new FileInfo(Path.Combine(game,rel));
                if(file.Exists)return file.Length+"-"+file.LastWriteTimeUtc.Ticks;
            }
        }
        return "";
    }
    public static void SetCheck(string home,bool check){
        string path=Path.Combine(home,"updates","manual-only");
        if(!check)Atomic(path,new byte[0]);
        else if(File.Exists(path)) File.Delete(path);
    }
}

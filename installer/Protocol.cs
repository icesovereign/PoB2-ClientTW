using System;
using System.IO;
using System.Net;
using System.Reflection;
using System.Security.Cryptography;
using System.Web.Script.Serialization;
using System.Text;
using System.Text.RegularExpressions;

internal class Envelope {
    public string payload {get;set;}
    public string signature {get;set;}
}
internal class ClientRelease {
    public string product {get;set;}
    public string version {get;set;}
    public string kit_sha256 {get;set;}
    public string setup_sha256 {get;set;}
    public string database_sha256 {get;set;}
    public int protocol {get;set;}
    public int updater_api {get;set;}
    public string boot_sha256 {get;set;}
    public string launcher_sha256 {get;set;}
    public string updater_sha256 {get;set;}
    public Version Number { get { return Version.Parse(version); } }
}
internal class CommitInfo {
    public string sha {get;set;}
}

internal static partial class Feed {
    public const string Releases="https://github.com/icesovereign/PoB2-ClientTW/releases/";
    public const string Manifest=Releases+"latest/download/update.json";
    public const string Package="PoB2-ClientTW-Lite.zip";
    public const string Database="PoB2-ClientTW-Data.json.gz";
    static bool Allowed(Uri target) {
        return target.Scheme==Uri.UriSchemeHttps && target.IsDefaultPort && String.IsNullOrEmpty(target.UserInfo) &&
            (target.Host=="github.com" || target.Host=="api.github.com" ||
             target.Host=="release-assets.githubusercontent.com" || target.Host=="objects.githubusercontent.com");
    }
    public static byte[] Get(string url,int limit,int timeout=12000,int attempts=3){
        return Transfer.Get(new[]{url},Allowed,limit,timeout,attempts);
    }
    public static byte[] FetchAsset(ClientRelease meta,string name,string hash,string cache,int limit,Action<string> log){
        string part=cache+".part";
        byte[] bytes=Transfer.Get(new[]{Asset(meta,name)},Allowed,limit,45000,8,part,b=>Hash(b)==hash,log);
        Atomic(cache,bytes);
        File.Delete(part);
        return bytes;
    }
    public static ClientRelease VerifySeed(byte[] json) {
        var parser=new JavaScriptSerializer();
        var env=parser.Deserialize<Envelope>(Encoding.UTF8.GetString(json));
        using(var sr=new StreamReader(Assembly.GetExecutingAssembly().GetManifestResourceStream("Publisher")))
        using(var key=new RSACryptoServiceProvider(new CspParameters(24){Flags=CspProviderFlags.CreateEphemeralKey})) {
            key.PersistKeyInCsp=false;key.FromXmlString(sr.ReadToEnd());
            if(!key.VerifyData(Encoding.UTF8.GetBytes(env.payload),"SHA256",Convert.FromBase64String(env.signature)))
                throw new InvalidDataException("漢化包簽名不符，已停止更新。");
        }
        var meta=parser.Deserialize<ClientRelease>(env.payload);
        if(meta.product!="PoB2-ClientTW" || !Regex.IsMatch(meta.updater_sha256??"",@"^[0-9a-f]{64}\z"))
            throw new InvalidDataException("更新器清單格式錯誤。");
        if(meta.protocol!=1 || !Regex.IsMatch(meta.version,@"^(0|[1-9][0-9]{0,3})(\.(0|[1-9][0-9]{0,3})){2}\z"))
            throw new InvalidDataException("請至專案的 Releases 下載最新版引導程式。");
        return meta;
    }
    public static ClientRelease Verify(byte[] json) {
        var meta=VerifySeed(json);
        foreach(string hash in new[]{meta.boot_sha256,meta.kit_sha256,meta.setup_sha256,meta.launcher_sha256,meta.database_sha256})
            if(!Regex.IsMatch(hash??"",@"^[0-9a-f]{64}\z"))throw new InvalidDataException("缺少元件校驗資訊。");
        return meta;
    }
    public static string Hash(byte[] data) {
        using(var hash=SHA256.Create())return BitConverter.ToString(hash.ComputeHash(data)).Replace("-","").ToLowerInvariant();
    }
    public static void Atomic(string path,byte[] data) {
        Directory.CreateDirectory(Path.GetDirectoryName(path));
        string tmp=path+"."+Guid.NewGuid().ToString("N")+".tmp";
        try {
            File.WriteAllBytes(tmp,data);
            if(File.Exists(path))File.Replace(tmp,path,null);else File.Move(tmp,path);
        } finally { if(File.Exists(tmp))File.Delete(tmp); }
    }

    public const string BootName="PoB2-ClientTW.exe";
    public const string Installer="PoB2-ClientTW-Setup.exe";
    public const string Updater="PoB2-ClientTW-Updater.exe";
    public const string Launcher="PoB2-ClientTW-Launcher.exe";
    public static string Asset(ClientRelease meta,string name){
        return Releases+"download/v"+meta.version+"/"+name;
    }
    public static byte[] CheckedFile(string path,string hash,int limit){
        var fi=new FileInfo(path);
        if(!fi.Exists || fi.Length>limit || (fi.Attributes&FileAttributes.ReparsePoint)!=0)
            throw new InvalidDataException("檔案缺失或格式不符  "+fi.Name);
        var data=File.ReadAllBytes(path);
        if(Hash(data)!=hash)throw new InvalidDataException("檔案驗證失敗  "+fi.Name);
        return data;
    }
    public static ClientRelease Tools(string dir){
        var meta=Verify(File.ReadAllBytes(Path.Combine(dir,"update.json")));
        CheckedFile(Path.Combine(dir,Launcher),meta.launcher_sha256,8<<20);
        CheckedFile(Path.Combine(dir,Installer),meta.setup_sha256,8<<20);
        CheckedFile(Path.Combine(dir,Updater),meta.updater_sha256,8<<20);
        return meta;
    }
    public static void TestRelease(string dir){
        var meta=Tools(dir);
        CheckedFile(Path.Combine(dir,BootName),meta.boot_sha256,8<<20);
        CheckedFile(Path.Combine(dir,Package),meta.kit_sha256,8<<20);
        CheckedFile(Path.Combine(dir,Database),meta.database_sha256,16<<20);
    }
    public static string Current(string home){
        var pointer=Path.Combine(home,"current.txt");
        if(!File.Exists(pointer))return null;
        var name=File.ReadAllText(pointer).Trim();
        if(!Regex.IsMatch(name,@"^[0-9][a-zA-Z0-9.-]{4,99}$"))return null;
        var dir=Path.Combine(home,"versions",name);
        return File.Exists(Path.Combine(dir,"ready.json")) && File.Exists(Path.Combine(dir,BootName)) ? dir:null;
    }
    public static System.Diagnostics.Process Open(string dir,string name,string args){
        return System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo(Path.Combine(dir,name),args){
            WorkingDirectory=dir,UseShellExecute=false,CreateNoWindow=true
        });
    }
    public static void StartPoB(string home){
        var dir=Current(home);
        if(dir==null)throw new InvalidDataException("找不到可啟動版本，請開啟安裝器。");
        Open(dir,BootName,"");
    }
    public static string Quote(string path){
        if(path.IndexOf('"')>=0)throw new ArgumentException("Invalid path");
        return "\""+path.TrimEnd('\\')+"\"";
    }
    public static string ToolHome(){
        var dir=new DirectoryInfo(AppDomain.CurrentDomain.BaseDirectory);
        if(dir.Parent==null || dir.Parent.Name!="tools" || dir.Parent.Parent==null ||
           !File.Exists(Path.Combine(dir.Parent.Parent.FullName,".clienttw")))
            throw new InvalidOperationException("請使用安裝目錄中的啟動器。首次安裝請執行 PoB2-ClientTW.exe。");
        return dir.Parent.Parent.FullName;
    }
}

// Shared by the signed installer/updater and the standalone Update.cmd.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Net;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading.Tasks;

internal static class PythonHost {
    const string Version="3.12.10";
    const int Length=11133606;
    const string Digest="4ACBED6DD1C744B0376E3B1CF57CE906F9DC9E95E68824584C8099A63025A3C3";
    const string Archive="python-"+Version+"-embed-amd64.zip";
    static readonly string[] Sources={
        "https://www.python.org/ftp/python/"+Version+"/"+Archive,
        "https://mirrors.aliyun.com/python-release/windows/"+Archive,
        "https://mirrors.huaweicloud.com/python/"+Version+"/"+Archive,
        "https://cdn.npmmirror.com/binaries/python/"+Version+"/"+Archive
    };
    // Use the selected interpreter directly, never a second launcher lookup.
    const string Probe="import sys,struct; assert sys.implementation.name=='cpython' and sys.version_info[:2] in ((3,11),(3,12),(3,13),(3,14),(3,15)) and struct.calcsize('P')==8; "+
        "import sysconfig,ctypes,ssl,hashlib,zipfile,gzip,tarfile,json,urllib.request,subprocess,pathlib; "+
        "assert sysconfig.get_platform()=='win-amd64' and hasattr(hashlib,'file_digest'); "+
        "sys.path.insert(0,'kit');import upstream;d=json.loads(pathlib.Path('kit/upstream-index.json').read_text('utf8'));"+
        "assert upstream.bundled(d,d['master']); print(sys.version.split()[0])";
    static string Inspect(string exe,string args,string home){
        try{
            var psi=new ProcessStartInfo(exe,args){WorkingDirectory=home,UseShellExecute=false,
                CreateNoWindow=true,RedirectStandardInput=true,RedirectStandardError=true,RedirectStandardOutput=true,
                StandardOutputEncoding=Encoding.UTF8};
            psi.EnvironmentVariables["PYTHONIOENCODING"]="utf-8";
            psi.EnvironmentVariables.Remove("PYLAUNCHER_ALLOW_INSTALL");
            psi.EnvironmentVariables.Remove("PYLAUNCHER_ALWAYS_INSTALL");
            using(var p=Process.Start(psi)){
                p.StandardInput.Close();
                var output=p.StandardOutput.ReadToEndAsync();
                p.StandardError.ReadToEndAsync();
                if(!p.WaitForExit(9000)){p.Kill();return "";}
                return p.ExitCode==0 && output.Wait(1000)?output.Result.Trim():"";
            }
        }catch(Exception){return "";}
    }
    static string ProbeVersion(string exe,string home){
        if(!File.Exists(exe))return "";
        return Inspect(exe,"-I -B -X utf8 -c \""+Probe+"\"",home);
    }
    static IEnumerable<string> Candidates(string home){
        var launchers=new List<string>();
        launchers.Add(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Windows),"py.exe"));
        foreach(string item in (Environment.GetEnvironmentVariable("PATH")??"").Split(';')){
            string dir=item.Trim().Trim('"');
            if(!Regex.IsMatch(dir,@"^[A-Za-z]:[\\/]")||dir.IndexOf(@"\Microsoft\WindowsApps",StringComparison.OrdinalIgnoreCase)>=0)continue;
            string py;
            try{py=Path.Combine(dir,"py.exe");}catch(ArgumentException){continue;}
            if(File.Exists(py))launchers.Add(py);
            yield return Path.Combine(dir,"python.exe");
            yield return Path.Combine(dir,"python3.exe");
        }
        foreach(var launcher in launchers.Distinct(StringComparer.OrdinalIgnoreCase)){
            if(!File.Exists(launcher))continue;
            foreach(string line in Inspect(launcher,"-0p",home).Split('\n')){
                var m=Regex.Match(line.Trim(),@"[a-zA-Z]:\\.+\\python(?:3(?:\.\d+)?)?\.exe$",RegexOptions.IgnoreCase);
                if(m.Success)yield return m.Value;
            }
        }
    }
    static HttpWebRequest Request(string url,int timeout){
        var r=(HttpWebRequest)WebRequest.Create(url);
        r.Timeout=r.ReadWriteTimeout=timeout;
        r.AllowAutoRedirect=false;
        r.UserAgent="PoB2-ClientTW/Python";
        return r;
    }
    static bool Sample(string url){
        try{
            var r=Request(url,3500);
            r.AddRange(0,65535);
            using(var response=(HttpWebResponse)r.GetResponse())
            using(var input=response.GetResponseStream()){
                if((int)response.StatusCode!=206 && (int)response.StatusCode!=200)return false;
                byte[] block=new byte[65536];
                for(int pos=0;pos<block.Length;){
                    int n=input.Read(block,pos,block.Length-pos);
                    if(n==0)return false;
                    pos+=n;
                }
                return block[0]=='P' && block[1]=='K';
            }
        }catch{return false;}
    }
    static IEnumerable<string> Ranked(){
        // Race small range requests only. Do not download several complete packages.
        var pending=Sources.Select(url=>Task.Run(()=>Sample(url)?url:null)).ToList();
        var tried=new HashSet<string>();
        var clock=Stopwatch.StartNew();
        while(pending.Count>0 && clock.ElapsedMilliseconds<4000){
            int i=Task.WaitAny(pending.ToArray(),Math.Max(0,4000-(int)clock.ElapsedMilliseconds));
            if(i<0)break;
            string url=pending[i].Result;
            pending.RemoveAt(i);
            if(url!=null && tried.Add(url))yield return url;
        }
        foreach(string url in Sources)if(tried.Add(url))yield return url;
    }
    static bool Valid(byte[] data){
        using(var hash=SHA256.Create())return data.Length==Length && BitConverter.ToString(hash.ComputeHash(data)).Replace("-","")==Digest;
    }
    static byte[] Fetch(string file,bool offline,Action<string> log){
        if(File.Exists(file)&&new FileInfo(file).Length==Length){
            byte[] saved=File.ReadAllBytes(file);
            if(Valid(saved)){log("已驗證本機 Python 安裝包。");return saved;}
        }
        if(offline)throw new IOException("找不到相容的 Python 或已驗證的快取。請連線安裝一次。");
        log("正在比較 Python 下載來源…");
        ServicePointManager.SecurityProtocol|=SecurityProtocolType.Tls12;
        foreach(string url in Ranked()){
            byte[] data=new byte[Length];
            log("正在下載私有 Python "+Version+"  "+new Uri(url).Host);
            try{
                using(var response=(HttpWebResponse)Request(url,25000).GetResponse())
                using(var input=response.GetResponseStream()){
                    if(response.StatusCode!=HttpStatusCode.OK || (response.ContentLength>=0 && response.ContentLength!=Length))throw new InvalidDataException();
                    var clock=Stopwatch.StartNew();
                    for(int pos=0;pos<Length;){
                        int n=input.Read(data,pos,Length-pos);
                        if(n==0 || clock.Elapsed.TotalSeconds>150)throw new IOException();
                        pos+=n;
                    }
                    if(input.ReadByte()!=-1 || !Valid(data))throw new InvalidDataException();
                }
            }catch(Exception){log("無法下載或校驗未通過，嘗試其他來源。");continue;}
            File.WriteAllBytes(file,data);
            return data;
        }
        throw new IOException("Python 下載失敗。請檢查網路，或將官方 "+Archive+" 存為 kit\\deps\\python.zip 後重試。");
    }
    static void Install(string folder,byte[] data){
        Directory.CreateDirectory(folder);
        using(var zip=new ZipArchive(new MemoryStream(data,false),ZipArchiveMode.Read)){
            foreach(var entry in zip.Entries){
                if(entry.Name!=entry.FullName || entry.Name.Length==0)throw new InvalidDataException();
                string path=Path.Combine(folder,entry.Name);
                using(var input=entry.Open())
                using(var output=File.Create(path))input.CopyTo(output);
            }
        }
        File.WriteAllLines(Path.Combine(folder,"python312._pth"),new[]{"python312.zip",".",@"..\.."},Encoding.ASCII);
    }
    internal static string Resolve(string home,bool offline,Action<string> log,IEnumerable<string> candidates=null){
        foreach(string exe in (candidates??Candidates(home)).Distinct(StringComparer.OrdinalIgnoreCase)){
            string version=ProbeVersion(exe,home);
            if(Regex.IsMatch(version,@"^3\.1[1-5]\.\d+[a-z0-9.]*$")){
                log("使用相容的本機 Python "+version+" x64");
                return exe;
            }
        }
        string deps=Path.Combine(home,"kit","deps"),dir=Path.Combine(deps,"py");
        string priv=Path.Combine(dir,"python.exe"),ready=Path.Combine(dir,"ready");
        if(File.Exists(ready) && File.ReadAllText(ready).Trim()==Version && ProbeVersion(priv,home)==Version){
            log("使用私有 Python "+Version+" x64");return priv;
        }
        Directory.CreateDirectory(deps);
        byte[] data=Fetch(Path.Combine(deps,"python.zip"),offline,log);
        Install(dir,data);
        if(ProbeVersion(priv,home)!=Version)throw new InvalidDataException("私有 Python 自我檢查未通過。");
        File.WriteAllText(ready,Version);
        log("已驗證並安裝私有 Python "+Version+" x64");
        return priv;
    }
    internal static ProcessStartInfo Start(string home,string exe,string args){
        var info=new ProcessStartInfo(exe,"-s -B -u -X utf8 kit\\update.py "+args){
            WorkingDirectory=home,UseShellExecute=false,CreateNoWindow=true
        };
        foreach(string key in new[]{"PYTHONHOME","PYTHONPATH","PYTHONSAFEPATH"})info.EnvironmentVariables.Remove(key);
        info.EnvironmentVariables["PYTHONUTF8"]="1";
        info.EnvironmentVariables["PYTHONNOUSERSITE"]="1";
        info.EnvironmentVariables["PYTHONIOENCODING"]="utf-8";
        return info;
    }
#if STANDALONE
    static int Main(string[] args){
        try{
            string home=Directory.GetCurrentDirectory();
            var exe=Resolve(home,args.Contains("--offline")||Environment.GetEnvironmentVariable("TW_OFFLINE")=="1",Console.WriteLine);
            var flags=String.Join(" ",args.Select(s=>"\""+Regex.Replace(s,@"(\\+)$","$1$1")+"\""));
            using(var p=Process.Start(Start(home,exe,flags))){p.WaitForExit();return p.ExitCode;}
        }catch(Exception e){Console.Error.WriteLine(e.Message);return 1;}
    }
#endif
}

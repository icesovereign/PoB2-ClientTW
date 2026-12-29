using System;
using System.IO;
using System.Net;
using System.Reflection;
using System.Security.Cryptography;
using System.Web.Script.Serialization;
using System.Text;
using System.Text.RegularExpressions;

internal static partial class Feed {
    static byte[] Content(string home,bool offline,ClientRelease meta,string name,string hash,string suffix,int limit,Action<string> log){
        string cache=Path.Combine(home,"updates",hash+suffix);
        if(File.Exists(cache)){
            try{return CheckedFile(cache,hash,limit);}
            catch(InvalidDataException){if(offline)throw;}
        }
        string beside=Path.Combine(home,"downloads",name);
        if(File.Exists(beside)){
            try{
                var local=CheckedFile(beside,hash,limit);
                Atomic(cache,local);
                log("已驗證  "+name);
                return local;
            }catch(InvalidDataException){
                if(offline)throw;
                log("本機下載檔與本版清單不符，重新取得  "+name);
            }
        }
        if(offline)throw new IOException("尚未快取此版本，請先連線更新。");
        log("正在下載  "+name);
        var data=FetchAsset(meta,name,hash,cache,limit,log);
        log("已驗證  "+name);
        return data;
    }
    public static void Prepare(string home,bool offline,ClientRelease meta,bool database,Action<string> log){
        if(database)Content(home,offline,meta,Database,meta.database_sha256,".json.gz",16<<20,log);
        Content(home,offline,meta,Package,meta.kit_sha256,".zip",8<<20,log);
    }
}

internal static partial class Program {
    // The signed installer holds the setup mutex and inherits the worker output pipes.
    static int Service(string[] args){
        if(!silent)throw new ArgumentException("請使用安裝器或更新器。");
        Console.SetOut(new StreamWriter(Console.OpenStandardOutput(),new UTF8Encoding(false)){AutoFlush=true});
        Console.SetError(new StreamWriter(Console.OpenStandardError(),new UTF8Encoding(false)){AutoFlush=true});
        Feed.Tools(folder);
        bool offline=Array.IndexOf(args,"--offline")>=0;
        if(Array.IndexOf(args,"--content")>=0){
            Feed.Prepare(home,offline,self,Array.IndexOf(args,"--database")>=0,Console.WriteLine);
            return 0;
        }
        string action="";
        foreach(string flag in new[]{"--rollback","--status","--force"})
            if(Array.IndexOf(args,flag)>=0)action=flag;
        var python=PythonHost.Resolve(home,offline,Console.WriteLine);
        var info=PythonHost.Start(home,python,action);
        info.RedirectStandardOutput=info.RedirectStandardError=true;
        info.StandardOutputEncoding=info.StandardErrorEncoding=Encoding.UTF8;
        using(var process=new System.Diagnostics.Process{StartInfo=info}){
            process.OutputDataReceived+=(s,e)=>{if(e.Data!=null)Console.WriteLine(e.Data);};
            process.ErrorDataReceived+=(s,e)=>{if(e.Data!=null)Console.Error.WriteLine(e.Data);};
            process.Start();
            process.BeginOutputReadLine();
            process.BeginErrorReadLine();
            process.WaitForExit();
            return process.ExitCode;
        }
    }
}

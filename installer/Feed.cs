using System;
using System.IO;
using System.Net;
using System.Reflection;
using System.Security.Cryptography;
using System.Web.Script.Serialization;
using System.Text;
using System.Text.RegularExpressions;

internal static partial class Feed {
    static byte[] Content(BuildOptions b,ClientRelease meta,string name,string hash,string suffix,int limit,Action<string> log){
        string cache=Path.Combine(b.Home,"updates",hash+suffix);
        if(File.Exists(cache)){
            try{return CheckedFile(cache,hash,limit);}
            catch(InvalidDataException){if(b.Offline)throw;}
        }
        string beside=Path.Combine(b.Home,"downloads",name);
        byte[] data;
        if(File.Exists(beside))data=CheckedFile(beside,hash,limit);
        else{
            if(b.Offline)throw new IOException("尚未快取此版本，請先連線更新。");
            log("正在下載  "+name);
            data=Get(Asset(meta,name),limit,120000);
        }
        if(Hash(data)!=hash)throw new InvalidDataException("下載檔案與簽名不符。");
        Atomic(cache,data);
        log("已驗證  "+name);
        return data;
    }
    public static byte[] Choose(BuildOptions b,bool inspect,Action<string> log){
        var meta=Tools(BuildOptions.Base);
        if(meta.version!=BuildInfo.Version)throw new InvalidDataException("元件版本不一致。");
        if(b.Database && !inspect){
            b.DataHash=meta.database_sha256;
            Content(b,meta,Database,b.DataHash,".json.gz",16<<20,log);
        }
        return Content(b,meta,Package,meta.kit_sha256,".zip",8<<20,log);
    }
}

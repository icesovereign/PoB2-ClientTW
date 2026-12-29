using System;
using System.IO;
using System.Reflection;
using System.Text;

internal static class Entries {
    public const string Player="PoB2 啟動器.exe";
    public const string Settings="PoB2 配置器.exe";
    public const string Maintenance="PoB2 更新器.exe";

    public static void Install(string home){
        Deploy(home,Player,"Play");
        Deploy(home,Settings,"Config");
        Deploy(home,Maintenance,"Update");
        // A manually installed preview without a management record belongs to the user.
        // Never block PoB startup over a conflict with the optional companion.
        try { Deploy(home,"PoB2 裝備助手.exe","Gear"); }
        catch(IOException) { }
        catch(UnauthorizedAccessException) { }
    }
    static void Deploy(string home,string name,string resource){
        string path=Path.Combine(home,name);
        string record=Path.Combine(home,"tools","entry-"+resource+".sha256");
        byte[] bytes;
        using(var input=Assembly.GetExecutingAssembly().GetManifestResourceStream(resource))
        using(var stream=new MemoryStream()){
            input.CopyTo(stream);
            bytes=stream.ToArray();
        }
        string expected=Feed.Hash(bytes);
        string previous=File.Exists(record)?File.ReadAllText(record):"";
        if(File.Exists(path)){
            var info=new FileInfo(path);
            if((info.Attributes&FileAttributes.ReparsePoint)!=0 || info.Length>(8<<20))
                throw new IOException("安裝位置內有同名檔案，請先移走  "+name);
            string hash=Feed.Hash(File.ReadAllBytes(path));
            if(hash==expected){
                if(previous!=hash)Feed.Atomic(record,Encoding.ASCII.GetBytes(hash));
                return;
            }
            if(previous!=hash)throw new IOException("安裝位置內有同名檔案，請先移走  "+name);
            // A running front end may be locked. It already routes to the active workers.
            try { Feed.Atomic(path,bytes); }
            catch(IOException){if(hash==previous)return;throw;}
            catch(UnauthorizedAccessException){if(hash==previous)return;throw;}
        }else Feed.Atomic(path,bytes);
        Feed.Atomic(record,Encoding.ASCII.GetBytes(expected));
    }
}

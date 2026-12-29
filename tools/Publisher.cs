// Maintainer tool only. Windows keeps this account's signing key in its local CSP.
using System;
using System.IO;
using System.Text;
using System.Security.Cryptography;
using System.Web.Script.Serialization;
internal static class Publisher {
    static int Main(string[] args) {
        try { return Run(args); }
        catch(Exception ex) { Console.Error.WriteLine(ex.GetType().Name+" "+ex.Message); return 1; }
    }
    static int Run(string[] args) {
        if(args.Length!=8) throw new ArgumentException("Usage: Publisher VERSION ZIP EXE OUTPUT DATABASE BOOT LAUNCHER UPDATER");
        var settings=new CspParameters(24) { KeyContainerName="PoB2-ClientTW-icesovereign-v3",
            Flags=CspProviderFlags.UseExistingKey | CspProviderFlags.NoPrompt };
        string path=Path.Combine("installer","publisher.xml");
        using(var key=new RSACryptoServiceProvider(3072,settings)) {
            key.PersistKeyInCsp=true;
            string pub=key.ToXmlString(false);
            if(File.ReadAllText(path).Trim()!=pub) throw new Exception("Unexpected publisher");
            var payload=new {
                product="PoB2-ClientTW",version=args[0],protocol=1,updater_api=1,database_sha256=Hash(args[4]),
                boot_sha256=Hash(args[5]),launcher_sha256=Hash(args[6]),updater_sha256=Hash(args[7]),
                kit_sha256=Hash(args[1]),setup_sha256=Hash(args[2])
            };
            var json=new JavaScriptSerializer();
            var message=Encoding.UTF8.GetBytes(json.Serialize(payload));
            var signature=key.SignData(message,"SHA256");
            var meta=new {payload=Encoding.UTF8.GetString(message),signature=Convert.ToBase64String(signature)};
            File.WriteAllText(args[3],json.Serialize(meta)+"\n",new UTF8Encoding(false));
        }
        return 0;
    }
    static string Hash(string path) {
        using(var h=SHA256.Create()) return BitConverter.ToString(h.ComputeHash(File.ReadAllBytes(path))).Replace("-","").ToLowerInvariant();
    }
}

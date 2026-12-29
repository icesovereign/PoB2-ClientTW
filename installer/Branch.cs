using System;
using System.IO;
using System.Net;
using System.Reflection;
using System.Security.Cryptography;
using System.Web.Script.Serialization;
using System.Text;
using System.Text.RegularExpressions;

internal static partial class Feed {
    public static string Branch(string branch) {
        if(branch!="master" && branch!="dev")throw new ArgumentException("Unknown branch");
        string sha="";
        try {
            var refs=Get("https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2.git/info/refs?service=git-upload-pack",8*1024*1024);
            sha=Regex.Match(Encoding.ASCII.GetString(refs),@"([a-f0-9]{40}) refs/heads/"+branch+@"(?:\x00|\n)").Groups[1].Value;
        }catch(WebException){}catch(IOException){}
        if(sha==""){
            var json=Get("https://api.github.com/repos/PathOfBuildingCommunity/PathOfBuilding-PoE2/commits/"+branch,12*1024*1024);
            sha=new JavaScriptSerializer{MaxJsonLength=12*1024*1024}.Deserialize<CommitInfo>(Encoding.UTF8.GetString(json)).sha;
        }
        if(!Regex.IsMatch(sha,"^[0-9a-f]{40}$")) throw new InvalidDataException();
        return sha;
    }

}

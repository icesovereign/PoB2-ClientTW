using System;
using System.Collections.Generic;
using System.IO;
using System.Reflection;
using System.Text;
using System.Text.RegularExpressions;
using Microsoft.Win32;

internal static class GameFinder {
    static readonly string[] Names={"Path of Exile 2","Path of Exile 2 Early Access","流亡黯道2","流放之路2"};
    static bool Related(string label) {
        return Regex.IsMatch(label??"",@"path\s*of\s*exile\s*(2|ii)\b|poe\s*2\b|流亡黯道\s*2|流放之路\s*2|流放之路[：:]降临",RegexOptions.IgnoreCase);
    }
    static string Local(string value) {
        try {
            string clean=Environment.ExpandEnvironmentVariables((value??"").Trim().Trim('"'));
            if(!Regex.IsMatch(clean,@"^[a-zA-Z]:[\\/]"))return null;
            string path=Path.GetFullPath(clean);
            var drive=new DriveInfo(path.Substring(0,3));
            return drive.DriveType==DriveType.Fixed || drive.DriveType==DriveType.Removable ? path : null;
        }catch{return null;}
    }
    public static bool IsGame(string dir) {
        if(String.IsNullOrWhiteSpace(dir)) return false;
        try {
            return File.Exists(Path.Combine(dir,"Bundles2","_.index.bin")) ||
                   File.Exists(Path.Combine(dir,"_.index.bin")) || File.Exists(Path.Combine(dir,"Content.ggpk"));
        }catch{return false;}
    }
    static string Small(string file) {
        try {
            var f=new FileInfo(file);
            if(f.Exists && f.Length<=4*1024*1024)return File.ReadAllText(file,Encoding.UTF8);
        }catch{}
        return "";
    }
    public static IEnumerable<string> Libraries(string steam) {
        yield return steam;
        foreach(var file in new[]{"steamapps","config"}) {
            var raw=Small(Path.Combine(steam,file,"libraryfolders.vdf"));
            foreach(Match m in Regex.Matches(raw,"\"(?:path|[0-9]+)\"\\s*\"([^\"\\r\\n]+)\"",RegexOptions.IgnoreCase)){
                string path=Local(m.Groups[1].Value.Replace(@"\\",@"\"));
                if(path!=null)yield return path;
            }
        }
    }
    public static string SteamGame(string library) {
        string apps=Path.Combine(library,"steamapps");
        var raw=Small(Path.Combine(apps,"appmanifest_2694490.acf"));
        string folder=Regex.Match(raw,"\"installdir\"\\s*\"([^\"\\\\/:\\r\\n]+)\"",RegexOptions.IgnoreCase).Groups[1].Value;
        if(folder.Length>0 && folder!="." && folder!=".."){
            string installed=Path.Combine(apps,"common",folder);
            if(IsGame(installed))return installed;
        }
        return Path.Combine(apps,"common","Path of Exile 2");
    }
    static void Add(List<string> dest,string value) {
        string path=Local(value);
        if(path!=null && !dest.Exists(x=>String.Equals(path,x,StringComparison.OrdinalIgnoreCase)))dest.Add(path);
    }
    static void RegistryPaths(List<string> games,List<string> steam) {
        foreach(var hive in new[]{RegistryHive.CurrentUser,RegistryHive.LocalMachine})
        foreach(var view in new[]{RegistryView.Registry64,RegistryView.Registry32})try {
            using(var reg=RegistryKey.OpenBaseKey(hive,view)){
                using(var s=reg.OpenSubKey(@"SOFTWARE\Valve\Steam"))
                    if(s!=null)foreach(string v in new[]{"SteamPath","InstallPath"})Add(steam,s.GetValue(v) as string);
                foreach(var name in Names)
                foreach(var vendor in new[]{"GrindingGearGames","Grinding Gear Games"})
                using(var g=reg.OpenSubKey(@"SOFTWARE\"+vendor+@"\"+name))
                    if(g!=null)foreach(string v in new[]{"InstallLocation","InstallPath","InstallDir"})Add(games,g.GetValue(v) as string);
                using(var apps=reg.OpenSubKey(@"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall")){
                    if(apps==null)continue;
                    foreach(string id in apps.GetSubKeyNames())try{
                        using(var app=apps.OpenSubKey(id)){
                            if(app==null || (id!="Steam App 2694490" && !Related(app.GetValue("DisplayName") as string)))continue;
                            Add(games,app.GetValue("InstallLocation") as string);
                            var icon=(app.GetValue("DisplayIcon") as string??"").Split(',')[0].Trim('"',' ');
                            if(icon.EndsWith(".exe",StringComparison.OrdinalIgnoreCase))Add(games,Path.GetDirectoryName(icon));
                        }
                    }catch{}
                }
            }
        }catch{}
    }
    // Read shortcut properties only. Never run a shortcut or its arguments.
    static void Shortcuts(List<string> games){
        try{
            var type=Type.GetTypeFromProgID("WScript.Shell");
            if(type==null)return;
            object shell=Activator.CreateInstance(type);
            foreach(var folder in new[]{Environment.SpecialFolder.DesktopDirectory,Environment.SpecialFolder.CommonDesktopDirectory,
                Environment.SpecialFolder.Programs,Environment.SpecialFolder.CommonPrograms})try{
                string root=Local(Environment.GetFolderPath(folder));
                if(root==null)continue;
                var dirs=new List<string>{root};
                foreach(string d in Directory.GetDirectories(root))
                    if(Related(Path.GetFileName(d))||Path.GetFileName(d).IndexOf("Grinding Gear",StringComparison.OrdinalIgnoreCase)>=0)dirs.Add(d);
                foreach(string dir in dirs) {
                    if((File.GetAttributes(dir)&FileAttributes.ReparsePoint)!=0)continue;
                    foreach(string file in Directory.GetFiles(dir,"*.lnk"))try{
                        if(!Related(Path.GetFileNameWithoutExtension(file)))continue;
                        var link=type.InvokeMember("CreateShortcut",BindingFlags.InvokeMethod,null,shell,new object[]{file});
                        string target=link.GetType().InvokeMember("TargetPath",BindingFlags.GetProperty,null,link,null) as string;
                        if(!String.IsNullOrEmpty(target))Add(games,Path.GetDirectoryName(target));
                        Add(games,link.GetType().InvokeMember("WorkingDirectory",BindingFlags.GetProperty,null,link,null) as string);
                    }catch{}
                }
            }catch{}
        }catch{}
    }
    public static string Find(){
        var games=new List<string>();
        var steam=new List<string>();
        RegistryPaths(games,steam);
        foreach(var drive in DriveInfo.GetDrives()){
            if(drive.DriveType!=DriveType.Fixed)continue;
            foreach(var lib in new[]{"SteamLibrary",@"Program Files (x86)\Steam","Steam"})Add(steam,Path.Combine(drive.Name,lib));
        }
        foreach(var baseDir in steam)foreach(var library in Libraries(baseDir))Add(games,SteamGame(library));
        foreach(string dir in games)if(IsGame(dir))return dir;
        Shortcuts(games);
        foreach(var drive in DriveInfo.GetDrives()){
            if(drive.DriveType!=DriveType.Fixed)continue;
            foreach(string root in new[]{"","Games","Game","Program Files","Program Files (x86)",@"Program Files\Grinding Gear Games",@"Program Files (x86)\Grinding Gear Games"})
            foreach(string name in Names)Add(games,Path.Combine(drive.Name,root,name));
        }
        return games.Find(IsGame);
    }
}

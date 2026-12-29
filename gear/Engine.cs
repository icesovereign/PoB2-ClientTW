using System;
using System.Diagnostics;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text.RegularExpressions;

namespace ClientGear {
    internal sealed class Request {
        public string Home, Xml;
        public Gear[] Items;
        public bool Fill;
    }
    internal sealed class Result {
        public string id {get;set;}
        public string slot {get;set;}
        public string target {get;set;}
        public string note {get;set;}
        public string change {get;set;}
        public double?[] before {get;set;}
        public double?[] raw {get;set;}
        public double?[] after {get;set;}
    }
    internal static class Engine {
        public static string Current(string home) {
            string pointer=Path.Combine(home,"current.txt");
            if (!File.Exists(pointer)) throw new IOException("請將裝備助手放在有 current.txt 的 PoB2-ClientTW 安裝目錄。");
            string name=File.ReadAllText(pointer).Trim();
            if (!Regex.IsMatch(name,@"^[0-9][a-zA-Z0-9.-]{4,99}$")) throw new InvalidDataException("版本指標無效。");
            string dir=Path.Combine(home,"versions",name);
            foreach (string file in new[]{"ready.json","lua51.dll","Launch.lua","ClientTW/base.lua","ClientTW/pattern.lua"})
                if (!File.Exists(Path.Combine(dir,file))) throw new FileNotFoundException("缺少 PoB2 元件 "+file);
            return dir;
        }
        public static Request Input(string home,string file,Gear[] items,bool fill) {
            Current(home);
            if (items.Length==0) throw new InvalidOperationException("請先錄入裝備。");
            if (!File.Exists(file) || new FileInfo(file).Length>8*1024*1024) throw new InvalidDataException("請選擇一份 PoB2 角色 XML。");
            string xml=File.ReadAllText(file);
            if (!xml.Contains("<PathOfBuilding2") || !xml.Contains("<Build ") || !xml.Contains("<Items"))
                throw new InvalidDataException("未找到 PoB2 角色與物品，請確認選取的 XML。");
            return new Request { Home=home, Xml=xml, Items=items, Fill=fill };
        }
        public static Result[] Compare(Request input) {
            // Separate process keeps Lua's working directory, globals and DLLs away from the tray UI.
            var psi=new ProcessStartInfo(Assembly.GetExecutingAssembly().Location,"--gear-worker") {
                UseShellExecute=false,CreateNoWindow=true,RedirectStandardInput=true,RedirectStandardOutput=true,
                RedirectStandardError=true,StandardOutputEncoding=Library.Utf8,StandardErrorEncoding=Library.Utf8
            };
            using (var p=Process.Start(psi)) {
                var output=p.StandardOutput.ReadToEndAsync();
                var errors=p.StandardError.ReadToEndAsync();
                try {
                    byte[] bytes=Library.Utf8.GetBytes(Library.Json().Serialize(new {
                        input.Home,input.Xml,input.Fill,Items=input.Items.Select(g=>new {g.Id,g.Text}).ToArray()
                    }));
                    p.StandardInput.BaseStream.Write(bytes,0,bytes.Length);
                    p.StandardInput.Close();
                    if (!p.WaitForExit(90000+Math.Min(1800000,input.Items.Length*4000)))
                        throw new TimeoutException("計算逾時，請分批比對。");
                    if (p.ExitCode!=0) throw new InvalidOperationException("PoB2 計算失敗 "+errors.Result);
                    return Library.Json().Deserialize<Result[]>(output.Result);
                } finally { if (!p.HasExited) p.Kill(); }
            }
        }

        [DllImport("kernel32",CharSet=CharSet.Unicode,SetLastError=true)] static extern IntPtr LoadLibraryEx(string file,IntPtr reserved,uint mode);
        const string Lua="lua51.dll";
        [DllImport(Lua)] static extern IntPtr luaL_newstate();
        [DllImport(Lua)] static extern void luaL_openlibs(IntPtr s);
        [DllImport(Lua)] static extern int luaL_loadbuffer(IntPtr s,byte[] b,UIntPtr n,string name);
        [DllImport(Lua)] static extern int lua_pcall(IntPtr s,int args,int results,int err);
        [DllImport(Lua)] static extern IntPtr lua_tolstring(IntPtr s,int idx,out UIntPtr size);
        [DllImport(Lua)] static extern void lua_pushlstring(IntPtr s,byte[] b,UIntPtr n);
        [DllImport(Lua)] static extern void lua_setfield(IntPtr s,int idx,string name);
        [DllImport(Lua)] static extern void lua_close(IntPtr s);
        static string Top(IntPtr s) {
            UIntPtr size;
            IntPtr data=lua_tolstring(s,-1,out size);
            if (data==IntPtr.Zero) throw new InvalidDataException("PoB2 未回傳資料。");
            var bytes=new byte[checked((int)size.ToUInt64())];
            Marshal.Copy(data,bytes,0,bytes.Length);
            return Library.Utf8.GetString(bytes);
        }
        static void Run(IntPtr s,string name,string script,int returns=0) {
            byte[] bytes=Library.Utf8.GetBytes(script);
            if (luaL_loadbuffer(s,bytes,(UIntPtr)bytes.Length,name)!=0 || lua_pcall(s,0,returns,0)!=0)
                throw new InvalidDataException(Top(s));
        }
        static string Source(string name) {
            using (var input=Assembly.GetExecutingAssembly().GetManifestResourceStream(name))
            using (var reader=new StreamReader(input)) return reader.ReadToEnd().Replace("\r\n","\n");
        }
        static void Write(Stream s,string text) {
            var data=Library.Utf8.GetBytes(text);
            s.Write(data,0,data.Length); s.Flush();
        }
        internal static int Worker() {
            try {
                string raw;
                using (var r=new StreamReader(Console.OpenStandardInput(),Library.Utf8)) raw=r.ReadToEnd();
                var req=Library.Json().Deserialize<Request>(raw);
                string dir=Current(req.Home);
                Environment.CurrentDirectory=dir;
                if (LoadLibraryEx(Path.Combine(dir,Lua),IntPtr.Zero,8)==IntPtr.Zero)
                    throw new System.ComponentModel.Win32Exception(Marshal.GetLastWin32Error());
                IntPtr s=luaL_newstate();
                if (s==IntPtr.Zero) throw new OutOfMemoryException();
                try {
                    luaL_openlibs(s);
                    Run(s,"startup","package.path='./lua/?.lua;./lua/?/init.lua;./?.lua'; package.cpath='./?.dll'; arg={}; io.read=function() end; print=function() end");
                    Run(s,"stubs",Source("stubs"));
                    Run(s,"isolated","function GetScriptPath() return './isolated/gear' end; GetRuntimePath=GetScriptPath");
                    Run(s,"headless",Source("wrapper").Replace("#@\n","").Replace("dofile(\"_SimpleGraphic.def.lua\")","")
                        .Replace("dofile(\"Launch.lua\")","dofile('Launch.lua'); function launch:CheckForUpdate() end"));
                    byte[] payload=Library.Utf8.GetBytes(raw);
                    lua_pushlstring(s,payload,(UIntPtr)payload.Length);
                    lua_setfield(s,-10002,"gearInput");
                    Run(s,"items","GearItems=(function()\n"+Source("items")+"\nend)()");
                    Run(s,"compare",Source("compare"),1);
                    Write(Console.OpenStandardOutput(),Top(s));
                } finally { lua_close(s); }
                return 0;
            } catch (Exception ex) {
                Write(Console.OpenStandardError(),ex.GetBaseException().Message); return 1;
            }
        }
    }
}

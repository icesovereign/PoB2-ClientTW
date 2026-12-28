using System;
using System.IO;
using System.Reflection;
using System.Linq;

[assembly: AssemblyProduct("PoB2 Client TW")]
[assembly: AssemblyVersion("0.3.0.0")]
#if PLAY
[assembly: AssemblyTitle("PoB2 啟動器")]
#elif CONFIG
[assembly: AssemblyTitle("PoB2 配置器")]
#else
[assembly: AssemblyTitle("PoB2 更新器")]
#endif

// Stable entry points. Resolve the installation only from this executable's own folder.
internal static partial class Program {
    static int Run(string[] args){
        string home=AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\');
        if(!File.Exists(Path.Combine(home,".clienttw")))
            throw new InvalidOperationException("請在原安裝目錄內執行。若要在桌面啟動，請建立捷徑。");
#if PLAY
        return Route(args,home,"--play");
#elif CONFIG
        return Route(args,home,"--configure");
#else
        return Route(args,home,"--settings");
#endif
    }
}

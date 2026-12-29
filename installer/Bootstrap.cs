using System;
using System.IO;
using System.Drawing;
using System.Linq;
using System.Windows.Forms;
using System.Threading;
using System.Threading.Tasks;
using System.Text;
using System.Text.RegularExpressions;
using System.Reflection;
using System.Diagnostics;

[assembly: AssemblyTitle("PoB2 繁體中文安裝與修復")]
[assembly: AssemblyVersion("0.4.0.0")]
internal static partial class Program {
    static readonly string Root=AppDomain.CurrentDomain.BaseDirectory;
    static readonly string Default=Path.Combine(Root,"PoB2-ClientTW");
    static readonly string Link=Path.Combine(Root,"PoB2-ClientTW.path");
    static bool Known(string dir){
        return File.Exists(Path.Combine(dir,".clienttw")) ||
            (File.Exists(Path.Combine(dir,"kit","update.py")) && Feed.Current(dir)!=null);
    }
    static string Valid(string value){
        if(String.IsNullOrWhiteSpace(value) || !Regex.IsMatch(value,@"^[A-Za-z]:[\\/]"))
            throw new IOException("請選擇本機磁碟上的安裝資料夾。");
        string dir=Path.GetFullPath(value).TrimEnd('\\');
        if(dir.Length<4 || File.Exists(dir) || String.Equals(dir,Root.TrimEnd('\\'),StringComparison.OrdinalIgnoreCase))
            throw new IOException("請使用獨立的子資料夾。");
        if(Directory.Exists(dir) && Directory.EnumerateFileSystemEntries(dir).Any() && !Known(dir))
            throw new IOException("此位置已有其他檔案。請選擇空資料夾或已安裝的 PoB2-ClientTW 目錄。");
        foreach(var item in new[]{dir,Path.Combine(dir,"tools"),Path.Combine(dir,"updates")})
            if(Directory.Exists(item) && (File.GetAttributes(item)&FileAttributes.ReparsePoint)!=0)
                throw new IOException("請選擇真實目錄，避免使用連結。");
        return dir;
    }
    static int Run(string[] args){
            string chosen=silent?Value(args,"--select-home"):null;
            string initial=chosen??(File.Exists(Link)?File.ReadAllText(Link).Trim():Default);
            bool explicitChoice=chosen!=null;
            if(!silent){
                using(var dlg=new LocationDialog(initial,Valid)){
                    if(dlg.ShowDialog()!=DialogResult.OK)return 0;
                    initial=dlg.Selection;explicitChoice=true;
                }
            }
            string home=Valid(initial);
            if(!Known(home)){
                Directory.CreateDirectory(home);
                Feed.Atomic(Path.Combine(home,".clienttw"),Encoding.ASCII.GetBytes("PoB2 Client TW\n"));
            }else if(!File.Exists(Path.Combine(home,".clienttw"))){
                Feed.Atomic(Path.Combine(home,".clienttw"),Encoding.ASCII.GetBytes("PoB2 Client TW\n"));
            }
            if(explicitChoice){
                if(String.Equals(Default,home,StringComparison.OrdinalIgnoreCase)){
                    if(File.Exists(Link))File.Delete(Link);
                }else Feed.Atomic(Link,Encoding.UTF8.GetBytes(home));
            }
            string toggle=silent?Value(args,"--check"):null;
            if(toggle!=null){
                if(toggle!="on" && toggle!="off")throw new ArgumentException("--check on|off");
                string flag=Path.Combine(home,"updates","manual-only");
                if(toggle=="off")Feed.Atomic(flag,new byte[0]);
                else if(File.Exists(flag))File.Delete(flag);
            }
            return Route(args,home,Feed.Current(home)==null?"--install":"--settings");
    }
}

internal class LocationDialog:Form {
    public string Selection;
    public LocationDialog(string initial,Func<string,string> validate){
        Text="PoB2  ·  安裝位置與設定";
        Font=new Font("Microsoft JhengHei UI",10);
        AutoScaleMode=AutoScaleMode.Dpi;AutoScaleDimensions=new SizeF(96,96);
        ClientSize=new Size(624,262);StartPosition=FormStartPosition.CenterScreen;
        FormBorderStyle=FormBorderStyle.FixedDialog;MaximizeBox=false;
        BackColor=Color.FromArgb(246,249,250);
        var dark=Color.FromArgb(28,46,56);
        Controls.Add(new Label{Text="   PoB2    繁體中文",BackColor=dark,ForeColor=Color.White,Font=new Font(Font.FontFamily,16,FontStyle.Bold),
            TextAlign=ContentAlignment.MiddleLeft,Dock=DockStyle.Top,Height=65});
        Controls.Add(new Label{Text="安裝位置    可使用預設子目錄，或選擇原本含 current.txt 的資料夾。",Left=22,Top=82,Width=584,Height=26});
        var path=new TextBox{Text=initial,Left=24,Top=113,Width=479};
        var browse=new Button{Text="瀏覽…",Left=513,Top=110,Width=86,Height=32};
        var hint=new Label{Text="完成後請用安裝目錄內的啟動器、配置器與更新器。此安裝程式可刪除。",Left=22,Top=151,Width=581,Height=44};
        var ok=new Button{Left=421,Top=204,Width=178,Height=40,BackColor=Color.FromArgb(0,103,99),ForeColor=Color.White,FlatStyle=FlatStyle.Flat};
        Action label=()=>{ok.Text=Feed.Current(path.Text.Trim().Trim('"'))==null?"下一步  ·  安裝":"更新或重新安裝";};
        path.TextChanged+=(s,e)=>{try{label();}catch{ok.Text="下一步";}};label();
        browse.Click+=(s,e)=>{
            using(var picker=new FolderBrowserDialog{Description="選擇獨立安裝目錄或已有的 PoB2-ClientTW 資料夾",SelectedPath=path.Text}){
                if(picker.ShowDialog(this)!=DialogResult.OK)return;
                string target=picker.SelectedPath;
                if(!File.Exists(Path.Combine(target,".clienttw")) && !File.Exists(Path.Combine(target,"current.txt")) &&
                   Directory.EnumerateFileSystemEntries(target).Any())target=Path.Combine(target,"PoB2-ClientTW");
                path.Text=target;
            }
        };
        ok.Click+=(s,e)=>{
            try{Selection=validate(path.Text.Trim().Trim('"'));DialogResult=DialogResult.OK;}
            catch(Exception ex){hint.ForeColor=Color.Firebrick;hint.Text=ex.Message;}
        };
        Controls.AddRange(new Control[]{path,browse,hint,ok});AcceptButton=ok;
    }
}

using System;
using System.Collections.Generic;
using System.IO;
using System.Drawing;
using System.Text;
using System.Threading;
using System.Web.Script.Serialization;
using System.Windows.Forms;
using Map=System.Collections.Generic.Dictionary<string,object>;

internal static class Configurator {
    static readonly int[] Sizes={100,105,110,115,120};
    static readonly int[] Ascenders={1087,1069,1029,1015,975};
    static readonly JavaScriptSerializer Json=new JavaScriptSerializer();
    static readonly Color Ink=Color.FromArgb(28,46,56),Teal=Color.FromArgb(0,103,99);
    static byte[] Encode(object o){return Encoding.UTF8.GetBytes(Json.Serialize(o)+"\n");}
    static Map Read(string file){return Json.Deserialize<Map>(File.ReadAllText(file));}

    // Match kit/baseline.py on the pinned original font. Keep the line height unchanged.
    static uint Word(byte[] b,int p){
        return ((uint)b[p]<<24)|((uint)b[p+1]<<16)|((uint)b[p+2]<<8)|b[p+3];
    }
    static void Put(byte[] b,int p,uint value){
        for(int i=3;i>=0;i--){b[p+i]=(byte)(value&255);value>>=8;}
    }
    static uint Sum(byte[] b,int offset,int length){
        uint total=0;
        for(int i=offset;i<offset+length;i+=4)total=unchecked(total+Word(b,i));
        return total;
    }
    static byte[] Fit(string home,int asc,bool game){
        var b=game ? Feed.CheckedFile(Path.Combine(home,"work/cache/art/2dart/fonts/notosanscjktc-regular.ttf"),BuildInfo.GameFontHash,32<<20)
            : Feed.CheckedFile(Path.Combine(home,"kit/deps/i18n","runtime","SimpleGraphic","Fonts","NotoSansCJKtc-Regular.otf"),BuildInfo.FontHash,32<<20);
        int hhea=0,head=0,limit=12+16*((b[4]<<8)+b[5]);
        for(int i=12;i<limit;i+=16){
            string name=Encoding.ASCII.GetString(b,i,4);
            if(name=="head")head=(int)Word(b,i+8);
            if(name=="hhea")hhea=i;
        }
        int pos=(int)Word(b,hhea+8);
        if(head==0 || hhea==0 || Word(b,pos+4)!=((1160u<<16)|0xfee0u))
            throw new InvalidDataException("字型版本不符，請先執行更新器。");
        Put(b,pos+4,((uint)asc<<16)|(uint)((asc-1448)&65535));
        Put(b,hhea+4,Sum(b,pos,(int)Word(b,hhea+12)));
        Put(b,head+8,0);
        Put(b,head+8,unchecked(0xb1b0afbAu-Sum(b,0,b.Length)));
        if(Sum(b,0,b.Length)!=0xb1b0afbAu)throw new IOException("字型驗證失敗。");
        return b;
    }
    static void Save(string home,int? font,string policy){
        int index=font.HasValue?Array.IndexOf(Sizes,font.Value):-1;
        if(font.HasValue && index<0)throw new ArgumentException("請選擇 100% 至 120% 的字級。");
        using(var gate=new Mutex(false,@"Local\PoB2.ClientTW.Setup")){
            try{if(!gate.WaitOne(0))throw new IOException("正在安裝或更新，請稍後再試。");}catch(AbandonedMutexException){}
            try{
                var writes=new List<KeyValuePair<string,byte[]>>();
                if(font.HasValue){
                    string cfg=Path.Combine(home,"paths.json");
                    string dir=Feed.Current(home);
                    string ready=Path.Combine(dir,"ready.json");
                    var settings=Read(cfg);
                    var meta=Read(ready);
                    var state=(Map)meta["state"];
                    if(Convert.ToInt32(state["font"])!=font.Value){
                        var summary=(Map)meta["summary"];
                        var folder=Path.Combine(dir,"SimpleGraphic","Fonts");
                        int asc=Ascenders[index];
                        bool game=summary.ContainsKey("font_file") && (string)summary["font_file"]=="ClientTW-Game.ttf";
                        string filename=game?"ClientTW-Game.ttf":"ClientTW-Fallback.otf";
                        var bytes=Fit(home,asc,game);
                        var tgf=new {fonts=new[]{new {file=filename,scale=font.Value/100.0}}};
                        state["font"]=summary["font_percent"]=font.Value;
                        summary["font_ascender"]=asc;
                        writes.Add(new KeyValuePair<string,byte[]>(Path.Combine(folder,filename),bytes));
                        writes.Add(new KeyValuePair<string,byte[]>(Path.Combine(folder,"UnicodeFallback.tgf"),Encode(tgf)));
                        writes.Add(new KeyValuePair<string,byte[]>(ready,Encode(meta)));
                    }
                    if(Convert.ToInt32(settings["font"])!=font.Value){
                        settings["font"]=font.Value;
                        writes.Add(new KeyValuePair<string,byte[]>(cfg,Encode(settings)));
                    }
                }
                string oldPolicy=Feed.Policy(home);
                var backup=new Stack<KeyValuePair<string,byte[]>>();
                try{
                    foreach(var item in writes){
                        var old=File.ReadAllBytes(item.Key);
                        Feed.Atomic(item.Key,item.Value);
                        backup.Push(new KeyValuePair<string,byte[]>(item.Key,old));
                    }
                    if(policy!=null && oldPolicy!=policy)Feed.SetPolicy(home,policy);
                }catch{
                    foreach(var item in backup)Feed.Atomic(item.Key,item.Value);
                    if(Feed.Policy(home)!=oldPolicy)Feed.SetPolicy(home,oldPolicy);
                    throw;
                }
            }finally{gate.ReleaseMutex();}
        }
    }
    static Label TextAt(Form w,string text,int x,int y,int width,int height,float size,bool bold=false){
        var l=new Label{Text=text,ForeColor=Ink,Left=x,Top=y,Width=width,Height=height,
            Font=new Font(w.Font.FontFamily,size,bold?FontStyle.Bold:FontStyle.Regular),TextAlign=ContentAlignment.MiddleLeft};
        w.Controls.Add(l);return l;
    }
    static Form Panel(string home){
        var map=Read(Path.Combine(home,"paths.json"));
        int size=Convert.ToInt32(map["font"]);
        var policy=Feed.Policy(home);
        var w=new Form{Text="PoB2 配置器",StartPosition=FormStartPosition.CenterScreen,
            Font=new Font("Microsoft JhengHei UI",10),ForeColor=Ink,BackColor=Color.FromArgb(246,249,250),
            AutoScaleDimensions=new SizeF(96,96),AutoScaleMode=AutoScaleMode.Dpi,
            ClientSize=new Size(576,443),FormBorderStyle=FormBorderStyle.FixedDialog,MaximizeBox=false};
        w.Icon=Icon.ExtractAssociatedIcon(Path.Combine(home,Entries.Settings));
        var title=TextAt(w,"     PoB2    配置器",0,0,576,64,16,true);
        title.ForeColor=Color.White;title.BackColor=Ink;
        var version=TextAt(w,"v"+BuildInfo.Version,442,0,134,64,10);
        version.BackColor=Ink;version.ForeColor=Color.FromArgb(151,228,212);version.BringToFront();
        TextAt(w,"繁中文字大小",28,81,180,36,11,true);
        var scale=new ComboBox{Left=424,Top=84,Width=122,DropDownStyle=ComboBoxStyle.DropDownList};
        foreach(int n in Sizes)scale.Items.Add(n+"%");
        var sample=TextAt(w,"繁體中文預覽",28,126,239,59,13,true);
        sample.TextAlign=ContentAlignment.MiddleRight;sample.BackColor=Color.White;
        var reference=TextAt(w,"   PoB2   /   1,234 DPS",267,126,279,59,13,true);
        reference.BackColor=Color.White;
        scale.SelectedIndexChanged+=(s,e)=>{
            if(scale.SelectedIndex<0)return;
            var before=sample.Font;
            sample.Font=new Font(w.Font.FontFamily,13f*Sizes[scale.SelectedIndex]/100f,FontStyle.Bold);
            before.Dispose();
        };
        scale.SelectedIndex=Array.IndexOf(Sizes,size);
        bool gameFont=File.Exists(Path.Combine(Feed.Current(home),"SimpleGraphic/Fonts/ClientTW-Game.ttf"));
        TextAt(w,(gameFont?"遊戲字型":"後備字型")+" · Noto Sans CJK TC。預覽僅供參考，儲存後請重開 PoB2。",28,188,522,31,9);
        TextAt(w,"啟動與更新",28,229,170,33,11,true);
        var last=Feed.LastCheck(home);
        TextAt(w,last.HasValue?"上次檢查  "+last.Value.ToLocalTime().ToString("yyyy-MM-dd HH:mm"):"手動更新不受時間限制",248,229,300,33,9);
        var check=new CheckBox{Text="啟動前檢查 PoB2 與繁中更新（每 24 小時一次）",Left=29,Top=266,Width=500,Height=28,Checked=policy!="manual"};
        var auto=new CheckBox{Text="發現更新時自動安裝並啟動，不再詢問",Left=51,Top=298,Width=479,Height=28,Checked=policy=="auto",Enabled=check.Checked};
        check.CheckedChanged+=(s,e)=>{auto.Enabled=check.Checked;if(!check.Checked)auto.Checked=false;};
        var status=TextAt(w,"變更遊戲目錄、資料庫或 PoB2 版本，請開啟「PoB2 更新器」。",28,329,521,44,9);
        var ok=new Button{Text="儲存設定",BackColor=Teal,ForeColor=Color.White,FlatStyle=FlatStyle.Flat,Left=401,Top=383,Width=145,Height=39};
        var close=new Button{Text="關閉",Left=280,Top=383,Width=107,Height=39,DialogResult=DialogResult.Cancel};
        ok.Click+=(s,e)=>{
            try{
                Save(home,Sizes[scale.SelectedIndex],!check.Checked?"manual":auto.Checked?"auto":"ask");
                status.ForeColor=Teal;status.Text="已儲存設定。下次開啟 PoB2 時生效。";
            }catch(Exception ex){status.ForeColor=Color.Firebrick;status.Text="無法儲存。"+ex.Message;}
        };
        w.Controls.AddRange(new Control[]{scale,check,auto,close,ok});
        w.AcceptButton=ok;w.CancelButton=close;
        return w;
    }
    public static int Run(string home,string[] args,Action<string> log){
        if(Array.IndexOf(args,"--headless")>=0){
            int f=Array.IndexOf(args,"--font"),p=Array.IndexOf(args,"--policy");
            if(f>=0 || p>=0)Save(home,f>=0?Int32.Parse(args[f+1]):(int?)null,p>=0?args[p+1]:null);
            log("Policy "+Feed.Policy(home));
            string cfg=Path.Combine(home,"paths.json");
            if(File.Exists(cfg))log("Font "+Read(cfg)["font"]);
            return 0;
        }
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        using(var window=Panel(home))Application.Run(window);
        return 0;
    }
}

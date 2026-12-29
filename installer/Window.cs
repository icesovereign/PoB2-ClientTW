using System;
using System.IO;
using System.Text;
using System.Drawing;
using System.Windows.Forms;
using System.Threading.Tasks;
using System.Diagnostics;

internal sealed class SetupWindow : Form {
    readonly Color ink=Color.FromArgb(28,46,56),accent=Color.FromArgb(0,103,99), faint=Color.FromArgb(80,99,109);
    TextBox home,source,game,output;
    ComboBox percent,channel,mode;
    Button localBrowse,gameBrowse;
    Label status;
    Button install,scan,undo,launch;
    CheckBox force;
    ProgressBar bar;
    Panel fields;
    bool busy;
    T At<T>(Control parent,T c,int x,int y,int w,int h) where T:Control {
        c.SetBounds(x,y,w,h);parent.Controls.Add(c);return c;
    }
    Label Caption(Control parent,string text,int x,int y,int w,int h,Color color,float size=10,bool bold=false) {
        return At(parent,new Label{Text=text,TextAlign=ContentAlignment.MiddleLeft,ForeColor=color,
            Font=new Font("Microsoft JhengHei UI",size,bold?FontStyle.Bold:FontStyle.Regular)},x,y,w,h);
    }
    Button Btn(Control parent,string text,int x,int y,int w,int h,bool primary=false) {
        var b=At(parent,new Button{Text=text,FlatStyle=FlatStyle.Flat,Cursor=Cursors.Hand,
            BackColor=primary?accent:Color.White,ForeColor=primary?Color.White:ink},x,y,w,h);
        b.FlatAppearance.BorderColor=primary?accent:Color.FromArgb(193,205,209);
        return b;
    }
    TextBox Row(string name,int y,bool target=false) {
        Caption(fields,name,0,y,105,30,ink,10,true);
        var box=At(fields,new TextBox{BorderStyle=BorderStyle.FixedSingle},113,y+3,474,29);
        if(target){
            box.ReadOnly=true;
            var open=Btn(fields,"開啟",598,y,72,31);
            open.Click+=(s,e)=>{try{Process.Start("explorer.exe",Feed.Quote(box.Text));}catch(Exception ex){Error(ex);}};
            return box;
        }
        var browse=Btn(fields,"瀏覽",598,y,72,31);
        if(name=="本機來源") localBrowse=browse;
        if(name=="遊戲目錄") gameBrowse=browse;
        browse.Click+=(s,e)=>{
            using(var dlg=new FolderBrowserDialog{Description=name,SelectedPath=box.Text,ShowNewFolderButton=target}) {
                if(dlg.ShowDialog(this)!=DialogResult.OK) return;
                string path=dlg.SelectedPath;
                box.Text=path;
            }
        };
        return box;
    }
    public SetupWindow(string installFolder,bool auto) {
        SuspendLayout();
        Text=Setup.Updating?"PoB2  ·  更新與修復":"PoB2  ·  首次安裝";
        Font=new Font("Microsoft JhengHei UI",10);
        ForeColor=ink;BackColor=Color.FromArgb(245,248,249);
        AutoScaleDimensions=new SizeF(96,96);AutoScaleMode=AutoScaleMode.Dpi;
        StartPosition=FormStartPosition.CenterScreen;FormBorderStyle=FormBorderStyle.FixedSingle;
        MaximizeBox=false;ClientSize=new Size(736,658);
        Icon=Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        var top=At(this,new Panel{BackColor=ink},0,0,736,96);
        Caption(top,"PoB2   繁體中文",30,10,470,45,Color.White,19,true);
        Caption(top,"可讀取 Steam、獨立版遊戲或下載繁中資料庫。保留原始檔案與角色配置。",32,54,665,28,Color.FromArgb(199,219,222));
        Caption(top,(Setup.Updating?"更新":"安裝")+"   /   "+BuildInfo.Version,501,16,214,30,Color.FromArgb(143,221,207),10,true);
        fields=At(this,new Panel(),32,106,672,241);
        home=Row("安裝位置",0,true);
        Caption(fields,"資料來源",0,41,105,30,ink,10,true);
        mode=At(fields,new ComboBox{DropDownStyle=ComboBoxStyle.DropDownList},113,43,390,30);
        mode.Items.AddRange(new object[]{"本機遊戲  ·  Steam 或獨立版","免客戶端  ·  下載繁中資料庫"});
        var search=Btn(fields,"搜尋本機遊戲",515,41,155,31);
        game=Row("遊戲目錄",82);
        mode.SelectedIndexChanged+=(s,e)=>{game.Enabled=gameBrowse.Enabled=mode.SelectedIndex==0;};
        mode.SelectedIndex=0;
        search.Click+=(s,e)=>{
            var found=GameFinder.Find();
            if(found!=null){game.Text=found;mode.SelectedIndex=0;Log("找到遊戲  "+found);}
            else Log("未找到遊戲。可手動瀏覽遊戲目錄，或選擇免客戶端資料庫。");
        };
        Caption(fields,"PoB2 版本",0,123,105,30,ink,10,true);
        channel=At(fields,new ComboBox{DropDownStyle=ComboBoxStyle.DropDownList},113,125,327,30);
        channel.Items.AddRange(new object[]{"自動下載  ·  穩定版  master","自動下載  ·  開發版  dev","使用本機的 PoB2"});
        Caption(fields,"自動模式不需要安裝 Git",455,123,209,30,faint,9);
        source=Row("本機來源",164);
        channel.SelectedIndexChanged+=(s,e)=>{source.Enabled=localBrowse.Enabled=channel.SelectedIndex==2;};
        channel.SelectedIndex=0;
        Caption(fields,"繁中字體",0,205,106,31,ink,10,true);
        percent=At(fields,new ComboBox{DropDownStyle=ComboBoxStyle.DropDownList},113,207,94,30);
        foreach(string value in BuildOptions.Sizes) percent.Items.Add(value+"%");
        percent.SelectedItem="110%";
        Caption(fields,"建議 110%     ·     100% 為原大小",222,205,260,31,faint,9.5f);
        force=At(fields,new CheckBox{Text=Setup.Updating?"重裝／修復":"強制重建",AutoSize=false},554,205,116,31);
        install=Btn(this,Setup.Updating?"更新並啟動":"安裝並啟動",32,355,175,41,true);
#if UPDATER
        force.CheckedChanged+=(s,e)=>install.Text=force.Checked?"重裝並啟動":"更新並啟動";
#endif
        scan=Btn(this,"檢查變動",218,355,128,41);
        undo=Btn(this,"回復上一版",357,355,132,41);
        launch=Btn(this,"啟動繁中版",554,355,148,41);
        status=Caption(this,"",32,400,672,32,accent,10,true);
        bar=At(this,new ProgressBar{Style=ProgressBarStyle.Blocks},32,435,670,5);
        output=At(this,new TextBox{ReadOnly=true,Multiline=true,BackColor=Color.White,BorderStyle=BorderStyle.FixedSingle,
            ScrollBars=ScrollBars.Vertical,WordWrap=true,ForeColor=faint,Font=new Font("Microsoft JhengHei UI",9.5f)},32,448,670,132);
        Caption(this,"安裝完成後，請用「PoB2 啟動器」開啟。字級與自動更新可在「PoB2 配置器」調整。",32,588,678,29,faint,9);
        Caption(this,"首次下載約 550 MB，建議預留 3 GB。作業期間請勿關閉本程式。",32,619,680,29,faint,9);
        install.Click+=(s,e)=>StartJob(force.Checked?"--force":"");
        scan.Click+=(s,e)=>StartJob("--status");
        undo.Click+=(s,e)=>StartJob("--rollback");
        launch.Click+=(s,e)=>{try{Feed.StartPoB(home.Text);Close();}catch(Exception ex){Error(ex);}};
        FormClosing+=(s,e)=>{if(busy){e.Cancel=true;status.Text="作業尚未結束，請稍候。";}};
        try{
            home.Text=installFolder;Detect(true);
            if(auto && Setup.Updating)Shown+=(s,e)=>StartJob("");
        }catch(Exception e){Error(e);}
        ResumeLayout(true);
    }
    void Detect(bool reset) {
        try {
            var b=BuildOptions.Detect(home.Text);
            if(reset||File.Exists(Path.Combine(home.Text,"paths.json"))) {
                source.Text=b.Source;game.Text=b.Game;mode.SelectedIndex=b.Database?1:0;
                percent.SelectedItem=b.Font+"%";channel.SelectedIndex=b.Track=="local"?2:b.Track=="dev"?1:0;
            }
            var dir=BuildOptions.VersionDir(home.Text);
            status.Text=dir==null?"準備安裝":"目前版本   "+Path.GetFileName(dir);
            status.ForeColor=accent;output.Clear();
            Log("本機模式使用目前遊戲譯文。免客戶端模式只在需要時下載對應版本的資料庫。");
            Log("此位置只管理一份繁中版。安裝或更新完成後會自動啟動。");
            Log("按安裝位置右方的「開啟」可找到三個程式。下載的引導程式用完可刪除。");
            RefreshButtons();
        } catch(Exception e){Error(e);}
    }
    void RefreshButtons() {
        fields.Enabled=install.Enabled=!busy;
        try {
            launch.Enabled=!busy && BuildOptions.VersionDir(home.Text)!=null;
            scan.Enabled=launch.Enabled;
            undo.Enabled=launch.Enabled && File.Exists(Path.Combine(home.Text,"previous.txt"));
        }catch(Exception){scan.Enabled=launch.Enabled=undo.Enabled=false;}
    }
    void Error(Exception e) {
        status.Text="作業未完成，請查看下方訊息。";status.ForeColor=Color.FromArgb(156,63,36);
        Log(e.Message);
    }
    void Log(string text) {
        if(IsDisposed||Disposing)return;
        if(InvokeRequired){BeginInvoke(new Action<string>(Log),text);return;}
        output.AppendText(text+Environment.NewLine);
    }
    async void StartJob(string action) {
        if(busy)return;
        busy=true;RefreshButtons();output.Clear();status.ForeColor=accent;
#if UPDATER
        install.Text=force.Checked?"重裝並啟動":"更新並啟動";
#else
        install.Text="安裝並啟動";
#endif
        bar.Style=ProgressBarStyle.Marquee;
        status.Text=action=="--rollback"?"正在切換版本…":action=="--status"?"正在檢查本機變動…":"正在準備並驗證繁中版，首次安裝可能需要幾分鐘…";
        var b=new BuildOptions{Home=home.Text.Trim().Trim('"'),Source=source.Text.Trim().Trim('"'),Game=game.Text.Trim().Trim('"'),
                Track=channel.SelectedIndex==2?"local":channel.SelectedIndex==1?"dev":"master",Font=percent.Text.TrimEnd('%'),Action=action,Database=mode.SelectedIndex==1};
        try {
                if(b.Database && action=="--status") {
                    var previous=BuildOptions.Detect(b.Home,true);
                    if(!previous.Database){Log("已改用免客戶端模式，按「更新並啟動」套用。");status.Text="資料來源已變更";return;}
                    b.DataHash=previous.DataHash;
                }
            await Task.Run(()=>b.Run(Log));
            status.Text=action=="--rollback"?"已回復上一版，下次啟動時生效。":action=="--status"?"檢查完成，請查看下方的變動項目。":"繁中版已就緒，可按「啟動繁中版」。";
            if(action==""||action=="--force"){
                Feed.StartPoB(b.Home);
                busy=false;Close();
            }
        } catch(DownloadPaused e){
            if(action=="--status")status.Text="下載暫停，網路恢復後請按「檢查變動」。";
            else{
                status.Text="下載暫停，已保留進度。網路恢復後請按「繼續下載」。";
                install.Text="繼續下載";
            }
            Log(e.Message);
        } catch(Exception e){Error(e);}
        finally {busy=false;if(!IsDisposed){bar.Style=ProgressBarStyle.Blocks;RefreshButtons();}}
    }
}

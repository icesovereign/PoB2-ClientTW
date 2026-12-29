using System;
using System.IO;
using System.Linq;
using System.Media;
using System.Drawing;
using System.Collections.Generic;
using System.Diagnostics;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;

namespace ClientGear {
    internal sealed class Desk : Form {
        readonly string home;
        readonly Library library;
        readonly EventWaitHandle signal;
        readonly NotifyIcon tray=new NotifyIcon();
        readonly System.Windows.Forms.Timer bring=new System.Windows.Forms.Timer { Interval=500 };
        readonly Label state=new Label(), message=new Label();
        readonly TextBox section=new TextBox(), search=new TextBox(), binding=new TextBox();
        readonly TextBox build=new TextBox(), text=new TextBox(), note=new TextBox();
        readonly CheckBox enabled=new CheckBox(), sound=new CheckBox();
        readonly ComboBox mode=new ComboBox();
        readonly ComboBox bucket=new ComboBox();
        readonly ComboBox day=new ComboBox();
        string SelectedDay { get { return day.SelectedIndex>0 ? (string)day.SelectedItem : null; } }
        string CompareLabel { get { return SelectedDay==null?"比對全部":"比對當日"; } }
        bool InDay(Gear item) { return SelectedDay==null || item.Day==SelectedDay; }
        readonly Button archiveButton=new Button(),deleteButton=new Button();
        readonly Label selectionCount=TagLine("");
        List<Gear> CurrentItems { get { return bucket.SelectedIndex==2?library.Deleted:bucket.SelectedIndex==1?library.Archived:library.Items; } }
        Gear[] SelectedItems() {
            return list.SelectedRows.Cast<DataGridViewRow>().Select(r=>r.Tag as Entry).Where(e=>e!=null)
                .Select(e=>e.Item).Distinct().ToArray();
        }
        readonly DataGridView list=Grid(), metrics=Grid();
        readonly Dictionary<string,List<Result>> results=new Dictionary<string,List<Result>>();
        readonly Color teal=Color.FromArgb(0,112,105), ink=Color.FromArgb(28,47,59), pale=Color.FromArgb(237,244,244);
        readonly Button run=new Button();
        Hotkey key;
        bool quitting, busy;
        string lastRun="";
        class Entry { public Gear Item; public Result Row; }
        Entry Selection { get { return list.CurrentRow==null ? null : list.CurrentRow.Tag as Entry; } }

        static DataGridView Grid() {
            var g=new DataGridView {Dock=DockStyle.Fill,BackgroundColor=Color.White,
                BorderStyle=BorderStyle.None,AllowUserToAddRows=false,AllowUserToDeleteRows=false,
                AllowUserToResizeRows=false,MultiSelect=false,RowHeadersVisible=false,ReadOnly=true,
                AutoSizeColumnsMode=DataGridViewAutoSizeColumnsMode.Fill,ColumnHeadersHeightSizeMode=DataGridViewColumnHeadersHeightSizeMode.DisableResizing,
                SelectionMode=DataGridViewSelectionMode.FullRowSelect,CellBorderStyle=DataGridViewCellBorderStyle.SingleHorizontal,
                GridColor=Color.FromArgb(228,234,238),EnableHeadersVisualStyles=false,Margin=new Padding(0)};
            g.ColumnHeadersDefaultCellStyle=new DataGridViewCellStyle { BackColor=Color.FromArgb(227,237,239),ForeColor=Color.FromArgb(39,66,77),Alignment=DataGridViewContentAlignment.MiddleLeft };
            g.DefaultCellStyle=new DataGridViewCellStyle { SelectionBackColor=Color.FromArgb(208,241,233),SelectionForeColor=Color.FromArgb(0,72,65) };
            g.AlternatingRowsDefaultCellStyle.BackColor=Color.FromArgb(248,250,252);
            g.RowTemplate.Height=30; g.ColumnHeadersHeight=34;
            return g;
        }
        static void Columns(DataGridView g,string[] headers,int[] widths) {
            for (int i=0;i<headers.Length;i++) {
                int n=g.Columns.Add("col"+i,headers[i]);
                g.Columns[n].FillWeight=widths[i];
                g.Columns[n].MinimumWidth=50;
            }
        }
        static TableLayoutPanel Bar(params int[] widths) {
            var row=new TableLayoutPanel { Dock=DockStyle.Fill,ColumnCount=widths.Length,RowCount=1,Margin=Padding.Empty,Padding=Padding.Empty };
            foreach (int n in widths) row.ColumnStyles.Add(n==0 ? new ColumnStyle(SizeType.Percent,100) : new ColumnStyle(SizeType.Absolute,n));
            row.RowStyles.Add(new RowStyle(SizeType.Percent,100));
            return row;
        }
        static Label TagLine(string s) {
            return new Label { Text=s, Dock=DockStyle.Fill,AutoEllipsis=true,TextAlign=ContentAlignment.MiddleLeft,Margin=new Padding(4,0,0,0) };
        }
        Button ActionButton(string title,Action click,bool primary=false,Button b=null) {
            b=b??new Button();
            b.Text=title; b.FlatStyle=FlatStyle.Flat; b.FlatAppearance.BorderSize=0;
            b.BackColor=primary ? teal : Color.FromArgb(224,234,237); b.ForeColor=primary?Color.White:ink;
            b.Dock=DockStyle.Fill; b.Margin=new Padding(3,5,3,5);
            b.Click+=delegate { try { click(); } catch (Exception ex) { Fail(ex.GetBaseException().Message); } };
            return b;
        }
        static void Edit(TextBox box) { box.Anchor=AnchorStyles.Left|AnchorStyles.Right; box.Margin=new Padding(4); }
        public Desk(string root,EventWaitHandle show) {
            home=root; signal=show;
            library=new Library(home);
            Text="PoB2 裝備助手"; Font=new Font("Microsoft JhengHei UI",10);
            BackColor=Color.FromArgb(243,247,248); ForeColor=ink;
            Icon=Icon.ExtractAssociatedIcon(Application.ExecutablePath);
            StartPosition=FormStartPosition.CenterScreen;
            AutoScaleDimensions=new SizeF(96,96); AutoScaleMode=AutoScaleMode.Dpi;
            MinimumSize=new Size(920,635); ClientSize=new Size(1130,800);
            var layout=new TableLayoutPanel { Dock=DockStyle.Fill,ColumnCount=1,RowCount=8,Padding=new Padding(14,10,14,8) };
            foreach (int n in new[]{54,44,45,43,0,66,-1,33})
                layout.RowStyles.Add(n>0?new RowStyle(SizeType.Absolute,n):new RowStyle(SizeType.Percent,n==0?48:52));
            layout.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,100)); Controls.Add(layout);
            var head=Bar(214,0,75,147,126);
            head.BackColor=ink; head.ForeColor=Color.White; head.Padding=new Padding(9,2,6,2);
            var title=TagLine("PoB2   裝備助手"); title.Font=new Font(Font.FontFamily,15,FontStyle.Bold);
            head.Controls.Add(title);
            state.Dock=DockStyle.Fill; state.TextAlign=ContentAlignment.MiddleLeft;
            head.Controls.Add(state); head.Controls.Add(TagLine("錄入日"));
            day.DropDownStyle=ComboBoxStyle.DropDownList;
            day.Anchor=AnchorStyles.Left|AnchorStyles.Right;
            day.SelectedIndexChanged+=delegate { if (!drawing) Redraw(); };
            head.Controls.Add(day); head.Controls.Add(ActionButton("縮至系統匣",Hide,true)); layout.Controls.Add(head);
            var capture=Bar(63,70,103,87,65,0,123,105);
            capture.Controls.Add(TagLine("錄入鍵"));
            binding.ReadOnly=true; binding.TextAlign=HorizontalAlignment.Center; binding.BackColor=Color.White;
            binding.Text=Hotkey.Label((Keys)library.Settings.Key);
            Edit(binding); capture.Controls.Add(binding);
            binding.Enter+=delegate { Info("按下新單鍵即可變更。可用字母、數字、= 或 F1–F11，Esc 取消。"); };
            binding.KeyDown+=delegate(object sender,KeyEventArgs e) {
                e.SuppressKeyPress=true;
                if (e.KeyCode==Keys.Escape) { list.Focus(); return; }
                if (!Hotkey.Valid(e.KeyData)) { Info("請選其他單鍵，不支援組合鍵與系統保留鍵。"); return; }
                library.Settings.Key=(int)e.KeyData; binding.Text=Hotkey.Label(e.KeyData);
                key.Set(e.KeyData,enabled.Checked); Save(); list.Focus();
            };
            enabled.Text="啟用錄入"; enabled.Checked=true; enabled.Dock=DockStyle.Fill; capture.Controls.Add(enabled);
            sound.Text="提示音"; sound.Checked=library.Settings.Sound; sound.Dock=DockStyle.Fill; capture.Controls.Add(sound);
            capture.Controls.Add(TagLine("分組"));
            section.MaxLength=48; section.Text=library.Settings.Section; Edit(section); capture.Controls.Add(section);
            section.Leave+=delegate { library.Settings.Section=section.Text.Trim(); Save(); };
            capture.Controls.Add(ActionButton("從剪貼簿錄入",()=>ReceiveText(Clipboard.GetText())));
            capture.Controls.Add(ActionButton("開啟資料夾",OpenFolder));
            layout.Controls.Add(capture);
            var options=Bar(78,0,92,209,115);
            options.Controls.Add(TagLine("角色 XML"));
            Edit(build); build.ReadOnly=true; build.BackColor=Color.White;
            string file=library.Settings.Build, dir=Path.Combine(home,"Builds");
            if (!File.Exists(file) && Directory.Exists(dir))
                file=Directory.GetFiles(dir,"*.xml").OrderByDescending(File.GetLastWriteTimeUtc).FirstOrDefault();
            build.Text=file??""; options.Controls.Add(build);
            options.Controls.Add(ActionButton("選擇角色",ChooseBuild));
            mode.DropDownStyle=ComboBoxStyle.DropDownList; mode.Anchor=AnchorStyles.Left | AnchorStyles.Right;
            mode.Items.AddRange(new object[]{"沿用身上品質與孔位","補滿常規品質與孔位"});
            mode.SelectedIndex=library.Settings.Fill?1:0;
            mode.SelectedIndexChanged+=delegate { library.Settings.Fill=mode.SelectedIndex==1; Save(); InvalidateResults(); };
            options.Controls.Add(mode);
            options.Controls.Add(ActionButton("比對全部",Compare,true,run)); layout.Controls.Add(options);
            var tools=Bar(102,49,0,81,90,87,94,93);
            bucket.DropDownStyle=ComboBoxStyle.DropDownList;
            bucket.Items.AddRange(new[]{"裝備庫","已封存","回收區"}); bucket.SelectedIndex=0;
            bucket.Anchor=AnchorStyles.Left|AnchorStyles.Right; tools.Controls.Add(bucket);
            tools.Controls.Add(TagLine("搜尋")); Edit(search); tools.Controls.Add(search);
            tools.Controls.Add(selectionCount);
            tools.Controls.Add(ActionButton("複製原文",()=>{ if (Selection!=null) Clipboard.SetText(Selection.Item.Text); }));
            tools.Controls.Add(ActionButton("封存",()=>Organize(false),false,archiveButton));
            tools.Controls.Add(ActionButton("刪除",()=>Organize(true),false,deleteButton));
            tools.Controls.Add(ActionButton("匯出比對",Export));
            layout.Controls.Add(tools);
            list.MultiSelect=true;
            Columns(list,new[]{"裝備","分組","替換部位","原樣 DPS","補強 DPS","補強 EHP","補強內容 / 待核對","種類","稀有度","物等","品質 %","最近錄入"},new[]{22,10,9,8,8,8,20,10,8,5,6,15});
            foreach(int i in new[]{9,10}) list.Columns[i].ValueType=typeof(int);
            for (int i=3;i<=5;i++) {
                list.Columns[i].ValueType=typeof(double);
                list.Columns[i].DefaultCellStyle.Format="+0.0'%';-0.0'%';0.0'%'";
                list.Columns[i].DefaultCellStyle.NullValue="—";
            }
            list.SelectionChanged+=delegate { if (!drawing) Detail(); };
            bucket.SelectedIndexChanged+=delegate {
                archiveButton.Text=bucket.SelectedIndex==0?"封存":"還原";
                deleteButton.Text=bucket.SelectedIndex==2?"永久刪除":"刪除";
                run.Enabled=bucket.SelectedIndex==0; Redraw();
            };
            search.TextChanged+=delegate { Redraw(); };
            layout.Controls.Add(list);
            note.Multiline=true; note.ReadOnly=true; note.BackColor=pale; note.BorderStyle=BorderStyle.None;
            note.Dock=DockStyle.Fill; note.Margin=new Padding(6,8,6,4); note.ScrollBars=ScrollBars.Vertical; layout.Controls.Add(note);
            var details=new TableLayoutPanel { Dock=DockStyle.Fill,ColumnCount=2,RowCount=1,Margin=Padding.Empty };
            details.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,38)); details.ColumnStyles.Add(new ColumnStyle(SizeType.Percent,62));
            text.Multiline=true; text.ReadOnly=true; text.ScrollBars=ScrollBars.Vertical;
            text.Dock=DockStyle.Fill; text.BackColor=Color.White; text.BorderStyle=BorderStyle.None; text.Margin=new Padding(0,0,9,0);
            details.Controls.Add(text);
            Columns(metrics,new[]{"角色數值","目前","原樣換上","補強換上","補強後差值"},new[]{24,18,20,19,19});
            foreach (DataGridViewColumn col in metrics.Columns) col.SortMode=DataGridViewColumnSortMode.NotSortable;
            details.Controls.Add(metrics); layout.Controls.Add(details);
            message.Dock=DockStyle.Fill; message.TextAlign=ContentAlignment.MiddleLeft; message.AutoEllipsis=true; layout.Controls.Add(message);
            tray.Icon=Icon; tray.Text=Text;
            var menu=new ContextMenuStrip();
            menu.Items.Add("開啟裝備助手",null,delegate { Restore(); });
            menu.Items.Add("暫停 / 恢復錄入",null,delegate { enabled.Checked=!enabled.Checked; });
            menu.Items.Add("結束助手",null,delegate { quitting=true; Close(); });
            tray.ContextMenuStrip=menu; tray.DoubleClick+=delegate { Restore(); };
            bring.Tick+=delegate { if (signal.WaitOne(0)) Restore(); };
            Shown+=delegate {
                key=new Hotkey(Handle,(raw,at)=>Receive(raw,"遊戲快捷鍵",at),Fail,Status);
                key.Set((Keys)library.Settings.Key,true);
                enabled.CheckedChanged+=delegate { key.Set((Keys)library.Settings.Key,enabled.Checked); };
                sound.CheckedChanged+=delegate { library.Settings.Sound=sound.Checked; Save(); };
                tray.Visible=true; bring.Start(); Redraw(); list.Focus();
                Info(library.Damaged==0?"遊戲內指向裝備，按 "+binding.Text+" 取得一次物品文字。關閉視窗會留在系統匣，按右鍵可結束。":"有 "+library.Damaged+" 筆記錄異常，已略過且未覆蓋。");
            };
            Resize+=delegate { if (WindowState==FormWindowState.Minimized) Hide(); };
            FormClosing+=delegate(object sender,FormClosingEventArgs e) {
                if (!quitting && e.CloseReason==CloseReason.UserClosing) { e.Cancel=true; Hide(); }
            };
            FormClosed+=delegate {
                if (key!=null) key.Dispose();
                bring.Dispose(); tray.Visible=false; tray.Dispose(); menu.Dispose();
            };
        }
        protected override void WndProc(ref Message m) {
            if (key!=null && (m.Msg==0x312 || m.Msg==0x31D)) key.Receive(m);
            base.WndProc(ref m);
        }
        void Restore() { Redraw(); Show(); WindowState=FormWindowState.Normal; Activate(); }
        void Save() { try { library.SaveSettings(); } catch (Exception ex) { Fail(ex.Message); } }
        string activity;
        void Status(string s) {
            activity=s;
            state.Text=String.Format("{0}    ·    {1} 鍵    ·    {2} 件",s,binding.Text,library.Items.Count);
        }
        void Info(string s) { message.ForeColor=teal; message.Text=s; }
        void Fail(string s) {
            message.ForeColor=Color.Firebrick; message.Text=s;
            if (library.Settings.Sound) SystemSounds.Hand.Play();
        }
        void ReceiveText(string raw) { Receive(raw,"剪貼簿"); }
        void OpenFolder() {
            var path=Path.Combine(library.Root,bucket.SelectedIndex==2?"trash":bucket.SelectedIndex==1?"archive":"items");
            if (SelectedDay!=null && Directory.Exists(Path.Combine(path,SelectedDay))) path=Path.Combine(path,SelectedDay);
            Process.Start("explorer.exe","\""+(Directory.Exists(path)?path:library.Root)+"\"");
        }
        void Receive(string raw,string source,DateTime? at=null) {
            try {
                var item=Library.Parse(raw,section.Text,source,at);
                if (item==null) { Fail("沒有辨識到裝備，未存入任何資料。"); return; }
                if (!library.Add(item)) {
                    Info("已更新最近錄入時間及次數  "+item.Name);
                    if (Visible) Redraw();
                    if (library.Settings.Sound) SystemSounds.Beep.Play();
                    return;
                }
                if (library.Settings.Sound) SystemSounds.Asterisk.Play();
                Status(activity); Info("已錄入  "+item.Name+"    ·    "+item.When);
                if (Visible) Redraw();
            } catch (Exception e) { Fail(e.GetBaseException().Message); }
        }

        void ChooseBuild() {
            using (var dlg=new OpenFileDialog { Filter="PoB2 角色 (*.xml)|*.xml",InitialDirectory=Path.Combine(home,"Builds") }) {
                if (dlg.ShowDialog(this)!=DialogResult.OK) return;
                library.Settings.Build=build.Text=dlg.FileName; Save(); InvalidateResults();
            }
        }
        void InvalidateResults() { results.Clear(); lastRun=""; Redraw(); Info("比對條件已更新，請重新計算。"); }
        async void Compare() {
            if (busy) return;
            try {
                busy=true;
                build.Parent.Enabled=false;
                run.Text="計算中…";
                Info("正在使用已儲存的角色進行模擬。可以切回遊戲繼續錄入。");
                var input=Engine.Input(home,build.Text,library.Items.Where(InDay).ToArray(),library.Settings.Fill);
                results.Clear();
                lastRun="";
                Redraw();
                var rows=await Task.Run(()=>Engine.Compare(input));
                if (IsDisposed) return;
                foreach (var group in rows.GroupBy(r=>r.id)) results[group.Key]=group.ToList();
                lastRun=DateTime.Now.ToString("HH:mm:ss")+"  "+Path.GetFileName(build.Text);
                Redraw();
                Info(lastRun+"    ·    "+input.Items.Length+" 件，"+rows.Count(x=>x.after!=null)+" 組換裝，"+
                    rows.Count(x=>x.after==null)+" 筆待核對。DPS 與 EHP 均相對目前裝備。");
            } catch (Exception e) { Fail(e.GetBaseException().Message); }
            finally { busy=false; if (!IsDisposed) { build.Parent.Enabled=true; run.Text=CompareLabel; } }
        }
        void Organize(bool delete) {
            var selected=SelectedItems();
            if (selected.Length==0) { Info("請以 Ctrl 或 Shift 選擇一件或多件裝備。"); return; }
            var from=CurrentItems;
            bool purge=delete && from==library.Deleted;
            string action=purge?"永久刪除":delete?"移至回收區":from==library.Items?"封存":"還原";
            if ((delete || selected.Length>1) && MessageBox.Show(this,
                "確定要"+action+"選取的 "+selected.Length+" 件裝備嗎？"+(purge?" 此操作無法復原。":"")+
                "\r\n只處理裝備助手的記錄，不會影響 PoB2 或遊戲物品。","裝備助手",
                MessageBoxButtons.YesNo,MessageBoxIcon.Question,MessageBoxDefaultButton.Button2)!=DialogResult.Yes) return;
            int success=0; string problem="";
            foreach (var item in selected) {
                try {
                    if (purge) library.Purge(item);
                    else library.Move(item,delete?library.Deleted:from==library.Items?library.Archived:library.Items);
                    if (from==library.Items) results.Remove(item.Id);
                    success++;
                } catch (Exception e) { problem=e.GetBaseException().Message; }
            }
            Redraw();
            string summary=action+" "+success+" 件。";
            if (success!=selected.Length) Fail(summary+" 已略過 "+(selected.Length-success)+" 件。"+problem);
            else Info(summary);
        }
        void Export() {
            var compared=library.Items.Where(x=>InDay(x) && results.ContainsKey(x.Id)).ToArray();
            if (bucket.SelectedIndex!=0 || compared.Length==0) { Info("請先比對所選日期的裝備。"); return; }
            var report=new {
                character=Path.GetFileName(build.Text), at=lastRun, mode=mode.Text,
                columns=labels,
                items=compared.Select(x=>new {
                    item=x, results=results[x.Id]
                }).ToArray()
            };
            using (var dlg=new SaveFileDialog { Filter="裝備比對 (*.json)|*.json", FileName="Gear-"+DateTime.Now.ToString("yyyyMMdd-HHmmss")+".json" }) {
                if (dlg.ShowDialog(this)!=DialogResult.OK) return;
                File.WriteAllText(dlg.FileName,Library.Json().Serialize(report),Library.Utf8); Info("已匯出至 "+dlg.FileName);
            }
        }
        static string Slot(string s) {
            if (s==null) return "待核對";
            return s.Replace("Body Armour","胸甲").Replace("Helmet","頭部").Replace("Gloves","手套").Replace("Boots","鞋子")
                .Replace("Weapon 1","主手").Replace("Weapon 2","副手").Replace("Swap","副組").Replace("Ring","戒指")
                .Replace("Belt","腰帶").Replace("Amulet","項鍊").Replace("Charm","護符").Replace("Flask","藥劑");
        }
        static double? Delta(double?[] baseline,double?[] after,int i) {
            if (baseline==null || after==null || !baseline[i].HasValue || baseline[i]==0 || !after[i].HasValue) return null;
            return Math.Round((after[i].Value/baseline[i].Value-1)*100,2);
        }
        bool drawing;
        void Redraw() {
            drawing=true;
            var selected=SelectedDay;
            var dates=library.Items.Concat(library.Archived).Concat(library.Deleted)
                .Select(x=>x.Day).Distinct().OrderByDescending(x=>x,StringComparer.Ordinal).ToList();
            // Keep the selected date even after removing its last item.
            if (selected!=null && !dates.Contains(selected)) dates.Add(selected);
            dates.Insert(0,"全部日期");
            if (!dates.SequenceEqual(day.Items.Cast<string>())) {
                day.Items.Clear(); day.Items.AddRange(dates.ToArray());
                day.SelectedIndex=selected==null ? 0 : dates.IndexOf(selected);
            }
            if (!busy) run.Text=CompareLabel;
            Status(activity);
            list.SuspendLayout();
            list.Rows.Clear();
            var query=search.Text.Trim();
            bool compared=CurrentItems==library.Items && library.Items.Any(x=>InDay(x) && results.ContainsKey(x.Id));
            for (int j=2;j<=6;j++) list.Columns[j].Visible=compared;
            for (int j=7;j<=11;j++) list.Columns[j].Visible=!compared;
            foreach (var item in CurrentItems) {
                if (!InDay(item) || !item.Matches(query)) continue;
                List<Result> rows;
                if (!compared || !results.TryGetValue(item.Id,out rows)) rows=new List<Result>{null};
                foreach (var r in rows) {
                    int i=r==null ? list.Rows.Add(item.Name,item.Section,"未比對")
                      : list.Rows.Add(item.Name,item.Section,Slot(r.slot),Delta(r.before,r.raw,0),Delta(r.before,r.after,0),Delta(r.before,r.after,1),
                           String.IsNullOrEmpty(r.note)?r.change:r.note);
                    var line=list.Rows[i];
                    line.Tag=new Entry { Item=item, Row=r };
                    line.Cells[7].Value=item.ItemClass; line.Cells[8].Value=item.Rarity; line.Cells[9].Value=item.ItemLevel;
                    line.Cells[10].Value=item.Quality; line.Cells[11].Value=item.LastSeen;
                    line.Cells[0].ToolTipText=item.Summary()+"\r\n"+Path.GetFileName(item.FilePath);
                    if (r!=null && !String.IsNullOrEmpty(r.note)) line.DefaultCellStyle.ForeColor=Color.FromArgb(166,77,13);
                }
            }
            list.ResumeLayout();
            if (list.Rows.Count>0) list.CurrentCell=list.Rows[0].Cells[0];
            drawing=false;
            Detail();
        }
        static readonly string[] labels={"主技能 DPS","有效生命池","生命","能量護盾","護甲","閃避值","火焰總抗 %","冰冷總抗 %","閃電總抗 %","混沌總抗 %","剩餘精魂","移動速度 %","力量","敏捷","智慧"};
        static string Num(double? n) { return n.HasValue?n.Value.ToString("#,0.##"):"—"; }
        void Detail() {
            selectionCount.Text="選取 "+SelectedItems().Length+" 件";
            var selection=Selection;
            metrics.Rows.Clear(); text.Text="";
            bool showStats=selection!=null && selection.Row!=null && selection.Row.after!=null;
            metrics.Columns[0].HeaderText=showStats?"角色數值":"物品資料";
            metrics.Columns[1].HeaderText=showStats?"目前":"記錄內容";
            metrics.Columns[1].FillWeight=showStats?18:55;
            for (int j=2;j<metrics.Columns.Count;j++) metrics.Columns[j].Visible=showStats;
            if (selection==null) {
                note.Text="在遊戲中指向裝備，按 "+binding.Text+" 即可錄入。點選上方按鍵框後，按新鍵即可修改。\r\n同日同分組的相同文字只存一次。日期篩選不影響新錄入的日期。";
                return;
            }
            var item=selection.Item;
            text.Text=item.Text.Replace("\n",Environment.NewLine);
            var r=selection.Row;
            if (r==null) {
                note.Text=item.Summary()+"\r\n首次 "+item.When+"   ·   "+Path.GetFileName(item.FilePath);
                metrics.Rows.Add("裝備名稱",item.Name);
                metrics.Rows.Add("需求",item.Requirements);
                foreach (var prop in item.Properties) metrics.Rows.Add(prop.Key,prop.Value);
                metrics.Rows.Add("詞綴與描述",item.Modifiers.Length+" 行");
                metrics.Rows.Add("首次錄入",item.When);
                metrics.Rows.Add("最近錄入",item.LastSeen);
                metrics.Rows.Add("來源",item.Source);
                metrics.Rows.Add("錄入次數",item.SeenCount);
                if (item.ChangedAt!=null) metrics.Rows.Add("最近移動",item.ChangedAt);
                metrics.ClearSelection();
                return;
            }
            if (r.after==null) { note.Text=item.Name+"    ·    待核對\r\n"+r.note; return; }
            note.Text=Slot(r.slot)+"    ·    "+r.target+"  →  "+item.Name+"    ·    "+lastRun+
                "\r\n"+(String.IsNullOrEmpty(r.note)?"":r.note+"    ·    ")+r.change;
            for (int i=0;i<labels.Length;i++) {
                var diff=r.after[i]-r.before[i];
                int j=metrics.Rows.Add(labels[i],Num(r.before[i]),Num(r.raw[i]),Num(r.after[i]),
                    diff.HasValue?diff.Value.ToString("+#,0.##;-#,0.##;0"):"—");
                if (diff>0.005 || diff< -0.005) metrics.Rows[j].Cells[4].Style.ForeColor=diff>0?teal:Color.Firebrick;
            }
            metrics.ClearSelection();
        }
    }
}

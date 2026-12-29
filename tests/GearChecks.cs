using System;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Threading;
using System.Windows.Forms;
using ClientGear;

internal class GearChecks {
    static void Check(bool pass,string msg) { if (!pass) throw new Exception(msg); }
    const string Bow="物品種類: 弓\n稀有度: 稀有\n惡魔 之弓\n雙弦弓\n--------\n物品等級: 50\n--------\n增加 80% 物理傷害\n附加 10 至 20 物理傷害";
    const string En="Item Class: Bows\nRarity: Rare\nDread Shot\nDualstring Bow\n--------\nItem Level: 50\n--------\n80% increased Physical Damage\nAdds 10 to 20 Physical Damage";
    const string Hat="物品種類: 頭部\n稀有度: 稀有\n厄運 頭盔\n堅固之面\n--------\n物品等級: 52\n--------\n+91 點最大生命\n+30% 冰冷抗性\n增加 43% 閃避值和能量護盾";
    const string Ring="物品種類: 戒指\n稀有度: 稀有\n測試 指環\n藍玉戒指\n--------\n物品等級: 52\n--------\n+23% 冰冷抗性 (implicit)\n--------\n+30 點最大生命\n+17 點敏捷";
    static BindingFlags hidden=BindingFlags.NonPublic|BindingFlags.Instance;
    static T Field<T>(Desk desk,string field) { return (T)typeof(Desk).GetField(field,hidden).GetValue(desk); }
    static void Draw(Desk desk,string file) {
        var body=desk.Controls[0];
        typeof(Control).GetMethod("CreateControl",hidden,null,new[]{typeof(bool)},null).Invoke(body,new object[]{true});
        body.PerformLayout();
        using (var bmp=new Bitmap(body.Width,body.Height)) {
            body.DrawToBitmap(bmp,new Rectangle(Point.Empty,bmp.Size));
            bmp.Save(file);
        }
    }
    [STAThread]
    static int Main(string[] args) {
        if (args.Length==1 && args[0]=="--gear-worker") return Engine.Worker();
        try {
            var root=args[0];
            Check(!Hotkey.Matches("notepad","Path of Exile 2",""),"non-game");
            Check(!Hotkey.Matches("PathOfExile","Path of Exile",@"C:\Path of Exile\PathOfExile.exe"),"PoE1");
            Check(Hotkey.Matches("PathOfExile_x64Steam","Path of Exile 2",""),"Steam");
            Check(Hotkey.Matches("PathOfExile","PoE",@"E:\Games\Path of Exile 2\PathOfExile.exe"),"standalone");
            Check(Hotkey.Valid(Keys.Oemplus) && Hotkey.Valid(Keys.F8) && !Hotkey.Valid(Keys.ControlKey),"keys");
            Library lib=new Library(root);
            Check(Hotkey.Label((Keys)lib.Settings.Key)=="=","default");
            Check(Library.Parse("not an item","")==null,"non-item clipboard");
            Check(Library.Parse("Rarity: Currency\nOrb\n--------\nStack Size: 1/10","")==null,"currency");
            Check(lib.Add(Library.Parse(Bow,"")) && !lib.Add(Library.Parse(Bow.Replace("\n","\r\n")+"\r\n","")),"dedup");
            Check(lib.Items[0].SeenCount==2 && lib.Items[0].ItemClass=="弓" && lib.Items[0].ItemLevel==50 && lib.Items[0].Modifiers.Length==2,"metadata");
            var rich=Library.Parse(Hat.Replace("物品等級: 52","品質: +17%\n需求: 等級 45, 32 力量\n插槽: S S\n物品等級: 52")+"\n已汙染","頭盔");
            Check(rich.RequiredLevel==45 && rich.Quality==17 && rich.SocketCount==2 && rich.Flags.Contains("已汙染") && rich.Matches("頭盔 17 52"),"query");
            var old=lib.Items[0];
            File.Delete(old.FilePath);
            const string legacyId="c94dfd83383c4a7c28dfacb2ce726d0aaa372c9860ee0d006a6d8f7ccabd8059";
            File.WriteAllText(Path.Combine(lib.Root,"items",legacyId+".json"),Library.Json().Serialize(new {old.When,old.Text,old.Name,old.Section,Id=legacyId}));
            lib=new Library(root);
            Check(lib.Items.Single().ItemLevel==50 && lib.Items.Single().SeenCount==1,"legacy metadata");
            Check(!lib.Add(Library.Parse(Bow,"")) && new Library(root).Items.Single().SeenCount==2,"legacy dedup");
            Check(lib.Add(Library.Parse(Bow,"分頁二")),"duplicate in other tab");
            Check(lib.Add(Library.Parse(Bow.Replace("80%","81%"),"")),"distinct roll");
            lib.Archive(lib.Items[0]);
            lib.Settings.Sound=false; lib.Settings.Key=(int)Keys.F8;
            lib.SaveSettings();
            lib.SaveSettings();
            var check=new Library(root);
            Check(check.Items.Count==2 && check.Settings.Key==(int)Keys.F8 && check.Items.All(x=>x.Text==Bow),"restore");
            var saved=check.Archived.Single();
            check.Move(saved,check.Items);
            check.Move(saved,check.Deleted);
            check=new Library(root);
            saved=check.Deleted.Single();
            check.Move(saved,check.Items);
            Check(check.Items.Count==3 && check.Deleted.Count==0,"restore from trash");
            check.Move(saved,check.Deleted);
            check.Purge(saved);
            Check(!File.Exists(saved.FilePath) && check.Deleted.Count==0,"purge");
            Application.EnableVisualStyles();
            var split=Path.Combine(root,"日期測試");
            var archive=new Library(split);
            var at=new DateTime(2026,12,31,23,59,59);
            var first=Library.Parse(Bow,"A","test",at);
            var second=Library.Parse(Bow,"A","test",at.AddSeconds(1));
            Check(archive.Add(first) && archive.Add(second) && first.Id!=second.Id,"midnight");
            Check(!archive.Add(Library.Parse(Bow,"A","test",at.AddHours(2))) && second.SeenCount==2,"same day");
            Check(archive.Add(Library.Parse(Hat,"A","test",at.AddHours(3))),"day two");
            Check(Path.GetDirectoryName(first.FilePath)==Path.Combine(archive.Root,"items","2026-12-31"),"daily path");
            archive.Archive(first);
            Check(Path.GetDirectoryName(first.FilePath)==Path.Combine(archive.Root,"archive","2026-12-31"),"archive by original day");
            archive.Move(first,archive.Deleted);
            archive=new Library(split);
            archive.Move(archive.Deleted.Single(),archive.Items);
            Check(new Library(split).Items.Count==3,"dated restore");
            using (var signal=new EventWaitHandle(false,EventResetMode.AutoReset))
            using (var desk=new Desk(split,signal)) {
                typeof(Desk).GetMethod("Redraw",hidden).Invoke(desk,null);
                var day=Field<ComboBox>(desk,"day");
                var table=Field<DataGridView>(desk,"list");
                Check(day.Items.Count==3 && table.Rows.Count==3,"all days");
                day.SelectedIndex=1;
                Check((string)day.SelectedItem=="2027-01-01" && table.Rows.Count==2,"newest day first");
                day.SelectedIndex=2;
                Check(table.Rows.Count==1 && Field<Button>(desk,"run").Text=="比對當日","date filter");
            }
            using (var signal=new EventWaitHandle(false,EventResetMode.AutoReset))
            using (var desk=new Desk(root,signal)) {
                // This form is never shown. No clipboard, game input or tray interactions.
                var add=typeof(Desk).GetMethod("ReceiveText",hidden);
                add.Invoke(desk,new object[]{En});
                add.Invoke(desk,new object[]{Hat});
                add.Invoke(desk,new object[]{Ring});
                var library=Field<Library>(desk,"library");
                Check(library.Items.Count==5,"form ingestion");
                if (args.Length>1) {
                    var example=new[]{Bow,En,Hat,Ring,Bow+"\n--------\n已汙染",En+"\n--------\nMirrored",En+"\n--------\nSanctified",
                        Bow+"\n未知詞綴 21%",Hat.Replace("物品等級: 52","品質: +20% (augmented)\n物品等級: 52"),
                        En.Replace("Item Level: 50","Sockets: S S\nRune: Greater Iron Rune\nRune: Greater Iron Rune\nItem Level: 50"),
                        Hat.Replace("物品等級: 52","插槽: S\n物品等級: 52").Replace("+91 點最大生命","+18% 冰冷抗性 (rune)\n+91 點最大生命")
                    }.Select(x=>Library.Parse(x,"")).ToArray();
                    var data=Engine.Input(args[1],args[2],example,false);
                    var result=Engine.Compare(data);
                    Func<int,Result> row=n=>result.First(x=>x.id==example[n].Id);
                    foreach (var r in result) Console.WriteLine(r.slot+" "+r.change+" "+r.note);
                    Check(row(0).after.SequenceEqual(row(1).after) && row(0).raw.SequenceEqual(row(1).raw),"TW/EN");
                    Check(row(0).after[0]>row(0).raw[0] && row(0).change.Contains("0→2") && row(0).change.Contains("0→20%"),"quality + sockets");
                    Check(row(2).after[8]-row(2).raw[8]==18 && row(2).change.Contains("0→10%"),"helmet rune");
                    Check(result.Count(x=>x.id==example[3].Id && x.after!=null)==2,"both ring slots");
                    foreach(int i in new[]{4,5,6}) Check(row(i).after.SequenceEqual(row(i).raw) && row(i).change.Contains("受限"),"locked");
                    Check(row(7).after==null && row(7).note.Contains("未知"),"unmatched");
                    Check(!row(8).change.Contains("品質"),"higher quality remains");
                    Check(row(9).after.SequenceEqual(row(0).after),"no double stacking");
                    Check(row(10).after[7]==row(2).after[7] && row(10).after[8]==row(2).after[8],"existing rune replaced");
                    var map=Field<System.Collections.Generic.Dictionary<string,System.Collections.Generic.List<Result>>>(desk,"results");
                    foreach (var group in result.GroupBy(r=>r.id)) map.Add(group.Key,group.ToList());
                    data.Fill=true;
                    data.Items=new[]{example[2]};
                    Check(Engine.Compare(data).Single().change.Contains("0→20%"),"fill option");
                }
                typeof(Desk).GetMethod("Redraw",hidden).Invoke(desk,null);
                var grid=Field<DataGridView>(desk,"list");
                Check(grid.Rows.Count>=5,"grid");
                grid.SelectAll();
                Check(((Gear[])typeof(Desk).GetMethod("SelectedItems",hidden).Invoke(desk,null)).Length==5,"distinct multi-select");
                grid.ClearSelection();
                grid.Rows[0].Selected=true;
                Draw(desk,Path.Combine(root,"desk.png"));
            }
            Console.WriteLine("Gear checks OK"); return 0;
        } catch (Exception ex) { Console.Error.WriteLine(ex); return 1; }
    }
}

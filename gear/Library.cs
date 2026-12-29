using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Web.Script.Serialization;
using System.Windows.Forms;

namespace ClientGear {
    internal sealed class Preferences {
        public int Key = (int)Keys.Oemplus;
        public bool Sound = true;
        public string Section = "";
        public string Build = "";
        public bool Fill = false;
    }

    internal sealed partial class Gear {
        public string Id, Text, Name, Section, When;
        internal string FilePath;
    }

    internal sealed class Library {
        public static readonly Encoding Utf8 = new UTF8Encoding(false);
        public static JavaScriptSerializer Json() {
            return new JavaScriptSerializer { MaxJsonLength = 64 * 1024 * 1024 };
        }
        public readonly string Root;
        public readonly List<Gear> Items = new List<Gear>();
        public readonly List<Gear> Archived = new List<Gear>(), Deleted = new List<Gear>();
        public int Damaged;
        public Preferences Settings;
        readonly string records, config;
        static readonly Regex Rarity = new Regex(
            @"^(?:Rarity|稀有度|稀有性|稀有程度|物品稀有度|物品稀有性)\s*[:：]\s*(?:Normal|Magic|Rare|Unique|Relic|普通|一般|魔法|稀有|罕見|罕见|傳奇|传奇|獨特|独特|遺物|遗物|暗金)$",
            RegexOptions.IgnoreCase | RegexOptions.CultureInvariant);
        static readonly Regex Class = new Regex(@"^(?:Item Class|物品種類|物品类别|物品類別|物品种类|物品分類|物品类型|物品類型)\s*[:：]",RegexOptions.IgnoreCase);
        public Library(string home) {
            Root = Path.Combine(home,"Gear");
            records = Path.Combine(Root,"items");
            config = Path.Combine(Root,"settings.json");
            Directory.CreateDirectory(records);
            Settings = File.Exists(config) ? Json().Deserialize<Preferences>(File.ReadAllText(config)) : new Preferences();
            if (Settings == null || !Hotkey.Valid((Keys)Settings.Key)) throw new InvalidDataException("請檢查 Gear/settings.json 的快捷鍵。");
            Read(records,Items);
            Read(Path.Combine(Root,"archive"),Archived);
            Read(Path.Combine(Root,"trash"),Deleted);
        }
        internal static bool IsDay(string day) {
            DateTime parsed;
            return DateTime.TryParseExact(day,"yyyy-MM-dd",CultureInfo.InvariantCulture,DateTimeStyles.None,out parsed);
        }
        static bool Linked(string path) { return (File.GetAttributes(path)&FileAttributes.ReparsePoint)!=0; }
        static string DailyFolder(string parent,string day) {
            if (!IsDay(day)) throw new InvalidDataException("錄入日期無效。");
            string dir=Path.Combine(parent,day);
            if ((Directory.Exists(parent) && Linked(parent)) || (Directory.Exists(dir) && Linked(dir)))
                throw new IOException("無法將裝備寫入連結資料夾。");
            Directory.CreateDirectory(dir);
            return dir;
        }
        void Read(string dir,List<Gear> bucket) {
            if (!Directory.Exists(dir) || Linked(dir)) return;
            ReadFolder(dir,bucket,null); // Pre-dated libraries stored records at the root.
            foreach (string folder in Directory.EnumerateDirectories(dir)) {
                var day=Path.GetFileName(folder);
                if (IsDay(day) && !Linked(folder)) ReadFolder(folder,bucket,day);
            }
            bucket.Sort((a,b) => String.CompareOrdinal(b.ChangedAt??b.When,a.ChangedAt??a.When));
        }
        void ReadFolder(string dir,List<Gear> bucket,string day) {
            foreach (var file in Directory.GetFiles(dir,"*.json")) {
                try {
                    if (Linked(file) || new FileInfo(file).Length>1024*1024) throw new InvalidDataException();
                    var item = Json().Deserialize<Gear>(File.ReadAllText(file));
                    if (item==null || !IsDay(item.Day) || (day!=null && item.Day!=day) ||
                        Parse(item.Text,item.Section)==null) throw new InvalidDataException();
                    var id=Fingerprint(item.Text,item.Section,item.Day);
                    if (item.Id!=id && (item.Schema>=3 || item.Id!=Fingerprint(item.Text,item.Section,null)))
                        throw new InvalidDataException();
                    item.Id=id;
                    item.FilePath=file;
                    item.Describe();
                    bucket.Add(item);
                } catch (Exception) { Damaged++; }
            }
        }
        [DllImport("kernel32",CharSet=CharSet.Unicode,SetLastError=true)]
        static extern bool MoveFileEx(string from,string to,uint flags);
        static void Save(string path, object data) {
            string tmp = path+"."+Guid.NewGuid().ToString("N")+".tmp";
            try {
                File.WriteAllText(tmp,Json().Serialize(data),Utf8);
                if (!MoveFileEx(tmp,path,0x1|0x8))
                    throw new System.ComponentModel.Win32Exception(Marshal.GetLastWin32Error());
            } finally { if (File.Exists(tmp)) File.Delete(tmp); }
        }
        public void SaveSettings() { Save(config,Settings); }
        static string Fingerprint(string text,string section,string day) {
            // The same equipment can be recorded on different local days.
            using (var sha = SHA256.Create()) {
                var canonical = (day==null?"":day+"\n") + section + "\n" + Regex.Replace(text.Trim(),@"[ \t]+"," ");
                return BitConverter.ToString(sha.ComputeHash(Utf8.GetBytes(canonical))).Replace("-","").ToLowerInvariant();
            }
        }
        public static Gear Parse(string text,string section,string source="手動",DateTime? localTime=null) {
            if (String.IsNullOrWhiteSpace(text) || text.Length>32768 || text.IndexOf('\0')>=0) return null;
            var lines = text.TrimStart('\uFEFF').Replace("\r","").Split('\n').Select(s=>s.Trim()).Where(s=>s.Length>0).ToArray();
            if (lines.Length<3 || lines.Length>250 || lines.Any(s=>s.Length>1600)) return null;
            int i = Class.IsMatch(lines[0]) ? 1 : 0;
            if (!Rarity.IsMatch(lines[i])) return null;
            int end = Array.IndexOf(lines,"--------",i+1);
            if (end<i+2 || end>i+3 || end==lines.Length-1) return null;
            string name = String.Join(" · ",lines.Skip(i+1).Take(end-i-1));
            if (name.Length>175) return null;
            string raw = String.Join("\n",lines);
            section = (section??"").Trim();
            var gear=new Gear { Text=raw, Name=name, Section=section, When=Gear.Now(localTime), Source=source };
            gear.Id=Fingerprint(raw,section,gear.Day);
            gear.Describe();
            return gear;
        }
        public bool Add(Gear item) {
            var old=Items.Find(x=>x.Id==item.Id);
            if (old!=null) {
                old.SeenCount++; old.LastSeen=item.When;
                Save(old.FilePath,old);
                return false;
            }
            var path = Path.Combine(DailyFolder(records,item.Day),item.FileName());
            if (File.Exists(path)) throw new IOException("記錄檔已存在，請檢查 Gear/items。");
            Save(path,item);
            item.FilePath=path;
            Items.Insert(0,item);
            return true;
        }
        public void Archive(Gear item) { Move(item,Archived); }
        public void Move(Gear item,List<Gear> to) {
            var from=Items.Contains(item)?Items:Archived.Contains(item)?Archived:Deleted.Contains(item)?Deleted:null;
            if (from==null || from==to) throw new InvalidOperationException("無效的裝備來源。");
            if (to==Items && Items.Exists(x=>x.Id==item.Id)) throw new IOException("相同分組中已有這件裝備，保留舊記錄。");
            if (to!=Items && to!=Deleted && to!=Archived) throw new InvalidOperationException("無效的裝備目錄。");
            var target=Path.Combine(Root,to==Items?"items":to==Archived?"archive":"trash");
            target=DailyFolder(target,item.Day);
            string dest=Path.Combine(target,item.FileName());
            if (File.Exists(dest)) dest=Path.Combine(target,DateTime.UtcNow.Ticks+"_"+item.FileName());
            string previous=item.ChangedAt;
            item.ChangedAt=Gear.Now();
            try {
                Save(item.FilePath,item);
                File.Move(item.FilePath,dest);
            } catch { item.ChangedAt=previous; throw; }
            item.FilePath=dest;
            from.Remove(item); to.Insert(0,item);
        }
        public void Purge(Gear item) {
            if (!Deleted.Contains(item)) throw new InvalidOperationException("只能永久刪除回收區的物品。");
            File.Delete(item.FilePath);
            Deleted.Remove(item);
        }
    }
}

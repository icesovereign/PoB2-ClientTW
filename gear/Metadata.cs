using System;
using System.IO;
using System.Globalization;
using System.Linq;
using System.Collections.Generic;
using System.Text.RegularExpressions;

namespace ClientGear {
    internal sealed partial class Gear {
        public int Schema, SeenCount;
        public string Source, LastSeen, ChangedAt, ItemClass, Rarity, Title, Base, Requirements, Sockets;
        public int? ItemLevel, RequiredLevel, Quality, SocketCount;
        public string[] Flags, Runes, Modifiers;
        public Dictionary<string,string> Properties;
        public static string Now(DateTime? localTime=null) { return (localTime??DateTime.Now).ToString("yyyy-MM-dd HH:mm:ss.fff",CultureInfo.InvariantCulture); }
        internal string Day { get { return When!=null && When.Length>=10 ? When.Substring(0,10) : null; } }
        static int? Number(string value) {
            int n;
            return int.TryParse(Regex.Match(value??"",@"\d+").Value,out n) ? (int?)n : null;
        }
        static readonly Regex property=new Regex(@"^([^:：]{1,60})\s*[:：]\s*(.*)$");
        static readonly Regex status=new Regex(@"^(Corrupted|Twice Corrupted|Mirrored|Sanctified|Unidentified|Fractured Item|Synthesised Item|已污染|已汙染|已腐化|已聖化|已複製|已鏡像|已二次汙染|已二次腐化|未鑑定|未鉴定|複製品|已破裂|已合成|已圣化|已镜像)$",RegexOptions.IgnoreCase);
        internal void Describe() {
            Schema=3; SeenCount=Math.Max(1,SeenCount); LastSeen=LastSeen??When; Source=Source??"舊版";
            var lines=Text.Split('\n');
            int start=Regex.IsMatch(lines[0],"^(?:Rarity|稀有|物品稀有)",RegexOptions.IgnoreCase)?0:1;
            int end=Array.IndexOf(lines,"--------",start+1);
            ItemClass=start==1 ? property.Match(lines[0]).Groups[2].Value : "";
            Rarity=property.Match(lines[start]).Groups[2].Value;
            Title=end==start+3 ? lines[start+1] : "";
            Base=lines[end-1]; Name=string.Join(" · ",lines.Skip(start+1).Take(end-start-1));
            Properties=new Dictionary<string,string>();
            var flags=new List<string>(); var mods=new List<string>(); var runes=new List<string>();
            var reqs=new List<string>();
            bool inReq=false, levelSeen=false;
            Quality=ItemLevel=RequiredLevel=SocketCount=null; Sockets="";
            foreach (string line in lines.Skip(end+1)) {
                if (line=="--------") { inReq=false; continue; }
                if (status.IsMatch(line)) { flags.Add(line); continue; }
                var match=property.Match(line);
                string key=match.Groups[1].Value.Trim(), value=match.Groups[2].Value;
                if (match.Success) Properties[key]=Properties.ContainsKey(key)?Properties[key]+"\n"+value:value;
                switch (key.ToLowerInvariant()) {
                    case "item level":case "物品等級":case "物品等级":
                        ItemLevel=Number(value);levelSeen=true;continue;
                    case "requirements":case "requires":case "需求":case "需求條件":case "需要":case "能力需求":
                        inReq=true;
                        if (value!="") reqs.Add(value);
                        var m=Regex.Match(value,@"(?:level|等級|等级)\s*(\d+)",RegexOptions.IgnoreCase);
                        if (m.Success) RequiredLevel=Number(m.Groups[1].Value);
                        continue;
                    case "level":case "requires level":case "等級":case "等级":case "需求等級":
                        RequiredLevel=Number(value); reqs.Add(line);continue;
                    case "quality":case "品質":case "品质": Quality=Number(value);continue;
                    case "sockets":case "插槽":case "鑲孔":case "凹槽":case "洞數":
                        Sockets=value; SocketCount=Regex.Matches(value,@"[SJ]").Count;
                        if (SocketCount==0) SocketCount=Number(value);
                        continue;
                    case "rune":case "符文":runes.Add(value);continue;
                }
                if (inReq) { reqs.Add(line); continue; }
                if (Regex.IsMatch(line,@"\((rune|符文)\)",RegexOptions.IgnoreCase)) runes.Add(line);
                if (levelSeen || Regex.IsMatch(line,@"\((implicit|enchant|固定|附魔|rune|符文)\)",RegexOptions.IgnoreCase)) mods.Add(line);
            }
            Requirements=string.Join(" / ",reqs);
            Runes=runes.ToArray(); Modifiers=mods.ToArray(); Flags=flags.ToArray();
        }
        static string Segment(string s,int length) {
            var cleaned=new string((s??"").Where(c=>!char.IsControl(c) && !char.IsSurrogate(c) && !Path.GetInvalidFileNameChars().Contains(c)).ToArray());
            return cleaned.Substring(0,Math.Min(cleaned.Length,length)).Trim(' ','.');
        }
        public string FileName() {
            string date=Regex.Replace(When??"",@"\D","");
            if (date.Length==0) date="Gear";
            return String.Join("_",new[]{Segment(date,14),Segment(Section,12),Segment(ItemClass,14),
                Segment(Rarity,8),Segment(Name,30),ItemLevel.HasValue?"L"+ItemLevel:"",Id.Substring(0,16)}.Where(x=>x.Length>0))+".json";
        }
        public string Summary() {
            return String.Join(" · ",new[]{ItemClass,Rarity,ItemLevel.HasValue?"物等 "+ItemLevel:"",
                RequiredLevel.HasValue?"需求 "+RequiredLevel:"", Quality.HasValue?"品質 "+Quality+"%":"",
                SocketCount.HasValue?SocketCount+" 孔":"",string.Join(" ",Flags),Source, "錄入 "+SeenCount+" 次", "最近 "+LastSeen}
                .Where(x=>!String.IsNullOrEmpty(x)));
        }
        public bool Matches(string filter) {
            var haystack=Text+" "+Section+" "+When+" "+ChangedAt+" "+Summary();
            return filter.Split(new[]{' ','　'},StringSplitOptions.RemoveEmptyEntries)
                .All(x=>haystack.IndexOf(x,StringComparison.OrdinalIgnoreCase)>=0);
        }
    }
}

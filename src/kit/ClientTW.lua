-- Local display adapter for the portable PoB2 copy. Inputs and PoB data stay English.
local TW = { enabled = true, rawDraw = DrawString, rawWidth = DrawStringWidth }
local transparent=LoadModule("Modules/Transparent")
if transparent then TW.rawDraw=transparent(TW.rawDraw,TW.rawWidth) end
local D = {}
for name in ("exact lower custom ui legacy skill gemID base unique node nodeID tag keywords keywordID stat pattern oldpattern oldstat oldskill olditem oldnode monster affix rare1 rare2 joined derived lore origin itemtype league review variants dynamic calc story popup"):gmatch("%S+") do
    D[name] = LoadModule("ClientTW/"..name)
end
TW.tables = D
local gearImport
function TW.openGear(tab)
    local ok,err=pcall(function()
        gearImport=gearImport or LoadModule("Modules/GearImport")
        gearImport.open(tab)
    end)
    if not ok then
        main:OpenMessagePopup(TW.enabled and "裝備匯入失敗" or "Import failed",tostring(err))
    end
end
D.override=LoadModule("ClientTW/override")
local function trim(s)
    return s:match("^%s*(.-)%s*$")
end
local function normalize(s)
    return (s:gsub("\r",""):gsub("’","'"):gsub("‘","'"):gsub("–","-"):gsub("—","-"):gsub("−","-"):gsub(" "," "):gsub("%s+"," "))
end
local function numkey(s)
    local numbers, parts = {}, {}
    local pos=1
    while true do
        local i=s:find("[+%-]?%d",pos)
        local r=s:find("[+%-]?%(%-?%d",pos)
        if r and (not i or r<i) then
            local range=s:match("^[+%-]?%(%-?%d+%.?%d*%-%-?%d+%.?%d*%)",r)
            if range then i=r else r=nil end
        end
        if not i then break end
        local v
        if i==r then v=s:match("^[+%-]?%(%-?%d+%.?%d*%-%-?%d+%.?%d*%)",i)
        else v=s:match("^[+%-]?%d+%.%d+",i) or s:match("^[+%-]?%d+",i) end
        parts[#parts+1]=s:sub(pos,i-1).."#"
        numbers[#numbers+1]=v
        pos=i+#v
    end
    parts[#parts+1]=s:sub(pos)
    return table.concat(parts),numbers
end
local function pattern(s,tab)
    if not s:find("%d") then return end
    local k,nums=numkey(s)
    local patterns=tab[k]
    if not patterns then return end
    for row in patterns:gmatch("[^\t]+") do
        local guard,template=row:match("^(.-)~(.*)$")
        local ok=true
        for i,v in guard:gmatch("(%d+)=([^;]+)") do
            if nums[tonumber(i)]~=v then ok=false break end
        end
        if ok then return (template:gsub("@(%d+)@",function(i) return nums[tonumber(i)] end)) end
    end
end
function TW.stat(s)
    s=normalize(trim(s))
    local skill=s:match("^Grants Skill: (.+)")
    if skill and D.skill[skill] then return D.exact["Grants Skill"]..": "..D.skill[skill] end
    return D.stat[s] or pattern(s,D.pattern)
end
function TW.group(lines,i)
    if not TW.enabled then return end
    for count=6,2,-1 do
        if i+count-1<=#lines then
            local keys={}
            for k=i,i+count-1 do keys[#keys+1]=normalize(trim(lines[k])) end
            local z=D.joined[table.concat(keys,"\t")]
            if z then return z,count end
        end
    end
end
function TW.nodeLines(lines)
    if not TW.enabled or #lines<2 then return lines end
    local i,out=1,{}
    while i<=#lines do
        local z,n=TW.group(lines,i)
        if z then
            local parts={}
            for v in z:gmatch("[^\n]+") do parts[#parts+1]=v end
            if #parts>n then parts[n]=table.concat(parts,"\n",n) end
            for k=1,n do out[#out+1]=parts[k] or " " end
            i=i+n
        else out[#out+1]=lines[i];i=i+1 end
    end
    return out
end
function TW.gem(g)
    if not g then return "" end
    if not TW.enabled then return g.name end
    return D.override[g.name] or D.gemID[g.id] or D.skill[g.name] or TW.text(g.name)
end
function TW.node(n)
    if not TW.enabled then return n.dn end
    return D.override[n.dn] or D.nodeID[tostring(n.id).."|"..n.dn] or D.node[n.dn] or TW.text(n.dn)
end
-- Only apply contextual labels at the display site. IDs, filters and saved values stay English.
local function reviewed(s)
    return D.review[s] or pattern(s,D.dynamic)
end
local function listLabels(s,domain)
    if not TW.enabled or not s then return s end
    local out={}
    for raw in s:gmatch("[^,]+") do
        local word=trim(raw)
        out[#out+1]=D.override[word] or domain[word] or TW.text(word)
    end
    return table.concat(out,"，")
end
function TW.tags(s) return listLabels(s,D.tag) end
local weapons={["Parrying Shield"]="招架盾牌",["Dual Daggers"]="雙持匕首"}
function TW.weapons(s)
    if not TW.enabled or not s then return s end
    return (s:gsub("[^,&]+",function(part)
        local w=trim(part)
        return D.override[w] or D.itemtype[w] or weapons[w] or TW.text(w)
    end):gsub("&","與"):gsub(",","、"))
end
function TW.variant(s)
    if not TW.enabled or type(s)~="string" then return s end
    local name,v=s:match("^(.+) %(Pre ([%d%.]+%a?)%s*%)$")
    if name then return TW.variant(name).."（"..v.." 以前）" end
    return D.override[s] or D.variants[s] or D.node[s] or D.monster[s] or D.exact[s] or listLabels(s,D.variants)
end
function TW.keyword(id,s)
    if not TW.enabled then return s end
    return D.override[s] or D.popup[id] or s
end
function TW.keywordName(id,s)
    if not TW.enabled then return s end
    return D.override[s] or D.keywordID[id] or TW.text(s)
end
function TW.story(value)
    if not TW.enabled or not value then return value end
    local list=type(value)=="table"
    local raw=list and table.concat(value," ") or value
    local key=normalize(trim(raw:gsub("<i>{(.-)}","%1"))):gsub("í","i"):gsub("ó","o")
    local z=D.override[raw] or D.override[key] or D.story[key] or D.exact[key]
    if not z then return value end
    if not list then return z end
    local lines={}
    for line in z:gmatch("[^\n]+") do lines[#lines+1]=line end
    return lines
end
local function flat(s)
    return D.override[s] or D.custom[s] or D.review[s] or D.exact[s] or D.derived[s] or TW.stat(s) or D.ui[s] or D.lower[s:lower()]
        or D.oldstat[s] or pattern(s,D.oldpattern) or D.oldskill[s] or D.olditem[s] or D.oldnode[s] or D.legacy[s]
end
function TW.itemLabel(s,category)
    if not TW.enabled then return s end
    return D.override[s] or D[category][s] or TW.text(s)
end
function TW.lore(id,lines)
    if not TW.enabled or not D.lore[id] then return lines end
    local text=D.override[table.concat(lines," ")] or D.lore[id]
    local out={}
    for line in text:gmatch("[^\n]+") do out[#out+1]=line end
    return out
end
function TW.itemType(origin,kind)
    if not TW.enabled then return origin and origin.." "..kind or kind end
    local label=D.override[kind] or D.itemtype[kind] or flat(kind) or kind
    if origin then
        local template=D.origin[origin] or (TW.text(origin).." {0}")
        return (template:gsub("{0}",function() return label end))
    end
    return label
end
-- Rune dropdowns send fragments separately. Only combine neighbours when
-- the whole stat exists in the client, never assign a number to a suffix.
function TW.runeLines(lines)
    if not TW.enabled or #lines<2 then return lines end
    local out,i={},1
    while i<=#lines do
        local left,right=lines[i],lines[i+1]
        local z
        if right and not D.override[left] and not D.override[right]
            and not left:match("^Bonded:") and not right:match("^Bonded:") then
            local full=left.." "..right
            z=D.override[full] or TW.stat(full)
        end
        if z then
            for part in z:gmatch("[^\n]+") do out[#out+1]=part end
            i=i+2
        else
            out[#out+1]=left
            i=i+1
        end
    end
    return out
end
-- PoB sorts some split stats out of order. Match whole client sentences only.
function TW.joinMods(item,list,dbMode,scale)
    if not TW.enabled or scale~=1 or #list<2 then return end
    local rows,joined={},{}
    for i,mod in ipairs(list) do
        if mod.extra and item:GetModLineVariantCount(mod)==1 then
            local s=itemLib.formatModLine(mod,dbMode) or ""
            local colour,body=s:match("^(%^x%x%x%x%x%x%x)(.+)$")
            if body then
                local a,suffix=body:match("^(.-)( %^8%(Not supported in PoB yet%))$")
                if not D.override[a or body] then rows[#rows+1]={i=i,text=a or body,colour=colour,suffix=suffix or ""} end
            end
        end
    end
    for _,a in ipairs(rows) do
        for _,b in ipairs(rows) do
            if a.i~=b.i and joined[a.i]==nil and joined[b.i]==nil and a.colour==b.colour and a.suffix==b.suffix then
                local full=a.text.." "..b.text
                local z=D.override[full] or TW.stat(full)
                if z then joined[a.i]=a.colour..z..a.suffix;joined[b.i]=false;break end
            end
        end
    end
    return joined
end
local function randomName(s)
    local a,b=s:match("^([^ ]+) (.+)$")
    if a and D.rare1[a] and D.rare2[b] then return D.rare1[a].." "..D.rare2[b] end
    local stem,suffix=s:match("^(.+) (of .+)$")
    if suffix and not D.affix[suffix] then return end
    stem=stem or s
    local pre,base=stem:match("^([^ ]+) (.+)$")
    local tail=suffix and D.affix[suffix] or ""
    if suffix and D.base[stem] then return tail..D.base[stem] end
    if pre and D.affix[pre] and D.base[base] then return D.affix[pre]..tail..D.base[base] end
end
-- ImportTab stores the API league ID. Resolve aliases only for display, and
-- only when the client recognises the league (private names are user data).
local function leagueName(s)
    local key=s:lower()
    local result=D.override[s] or D.custom[s] or D.league[key] or D.lower[key]
    if result then return result end
    if key=="hc ssf" or key=="ssf hc" or key=="hardcore ssf" then return D.lower["ssf hardcore"] end
    local hc,ssf=false,false
    for i=1,2 do
        local mode,base=key:match("^(%a+) (.+)$")
        if mode=="hc" or mode=="hardcore" then hc=true
        elseif mode=="ssf" then ssf=true
        else break end
        key=base
    end
    if not hc and not ssf then return end
    local solo=D.lower[(hc and "ssf hc " or "ssf ")..key]
    if solo and ssf then return solo end
    if solo and solo:find("「自力」$") then return (solo:gsub("「自力」$","")) end
    local name=D.league[key] or (key=="early access" and D.lower[key])
    if name then return name..(hc and "（專家）" or "")..(ssf and "「自力」" or "") end
end
local prefixes={ ["Spectre"]="幽魂", ["Command"]="號令", ["Companion"]="盟友", ["Soul Crystal"]="靈魂水晶" }
local function phrase(s,depth)
    if #s<2 or not s:find("%a") or depth>5 then return s end
    local t=s:match("^Logging in%.%.%. %((%d+)%) %- URL copied to clipboard$")
    if t then return "正在登入（剩餘 "..t.." 秒）· 授權網址已複製" end
    t=s:match("^Requests are being sent too fast, try again in (%d+) seconds%.$")
    if t then return "請求過於頻繁，請在 "..t.." 秒後重試。" end
    t=s:match("^Items and skills imported, but (%d+) unrecognised gem")
    if t then return "已匯入物品與技能，略過 "..t.." 顆無法辨識的寶石。" end
    local err=s:match("^Error retrieving character list, try again %((.+)%)$")
    if err then return "無法取得角色清單，請重試（"..phrase(err,depth+1).."）" end
    err=s:match("^Error importing character data, try again %((.+)%)$")
    if err then return "無法匯入角色資料，請重試（"..phrase(err,depth+1).."）" end
    if D.override[s] or D.custom[s] then return D.override[s] or D.custom[s] end
    local manual=reviewed(s)
    if manual then return manual end
    if s:match("^HC ") or s:match("^Hardcore ") or s:match("^SSF ") then
        return leagueName(s) or s
    end
    local level,realm=s:match("^lvl (%d+) in (.+)$")
    if level then return "等級 "..level.." · "..(leagueName(realm) or realm) end
    local stat=s:match('^"(.-)" not supported%.%s+Select a specific stat from the dropdown%.$')
    if stat then
        return (stat~="" and "不支援「"..phrase(stat,depth+1).."」。" or "").."請從下拉選單選擇單一屬性。"
    end
    local class=s:match("^The file has no ascendancy, so the class was guessed from the tree as (.+)%.$")
    if class then return "檔案未指定昇華職業，依天賦樹推測職業為"..phrase(class,depth+1).."。" end
    local needed=s:match("^Requires allocation of node: (.+)$")
    if needed then return "需要先配置天賦："..(D.node[needed] or TW.text(needed)) end
    local version=s:match("^Pre ([%d%.]+%a?)%s*$")
    if version then return version.." 以前" end
    local slot=s:match("^Removing this item from (.-) will give you:$")
    if slot then return "移除"..phrase(slot,depth+1).."的物品後，屬性變化如下：" end
    slot=s:match("^Equipping this item in (.-) will give you:$")
    if slot then return "將此物品裝備於"..phrase(slot,depth+1).."後，屬性變化如下：" end
    local minion=s:match("^Minion (.*)$")
    if minion and (flat(minion) or minion:match("Max Hit$")) then return "召喚物"..phrase(minion,depth+1) end
    local seconds,category=s:match("^([+%-]?[%d.]+)s (.+)$")
    if seconds and flat(category) then return seconds.." 秒 "..flat(category) end
    local set=s:match("^Set (%d+)$")
    if set then return "組合 "..set end
    local hand,line=s:match("^([MO]H) (.+)$")
    if hand then return (hand=="MH" and "主手" or "副手")..phrase(line,depth+1) end
    local ms=s:match("^([%d.]+) ms$")
    if ms then return ms.." 毫秒" end
    local key=s:match("^Passives in radius of (.+) can be Allocated without being connected to your tree$")
    if key and D.node[key] then return "範圍"..D.node[key].."內的天賦可以在沒有連結你的天賦樹下被配置" end
    local kind,bonus=s:match("^(%a+) Passive Skills in Radius also grant (.+)$")
    if (kind=="Small" or kind=="Notable") and not TW.stat(s) then
        local z=flat(bonus) or flat(bonus:gsub("Shock duration","Shock Duration"))
        if z then return (kind=="Small" and "範圍內小型天賦也會賦予" or "範圍內核心天賦也會賦予")..z end
    end
    local v=flat(s) or randomName(s)
    if v then return v end
    local league=s:match("^Exclusive to: (.+)$")
    if league then return "限定聯盟："..(D.league[league:lower()] or phrase(league,depth+1)) end
    local allocated=s:match("^Allocates (.+)$")
    if allocated and D.node[allocated] then return "配置"..D.node[allocated] end
    local affinity=s:match("^Grants (.+ Affinity)$")
    if affinity and flat(affinity) then return "賦予"..flat(affinity) end
    local value,res=s:match("^Small Passive Skills in Radius also grant ([+%d().%%%-]+) to (.+ Resistance)$")
    if value and flat(res) then return "範圍內小型天賦也會賦予"..value..flat(res) end
    local inc,skillName=s:match("^([+%d().%-]+) to Level of all (.+) Skills$")
    if inc and D.skill[skillName] then return "所有"..D.skill[skillName].."技能等級"..inc end
    local prop,total=s:match("^Per Equipped Item with a (.+) modifier %((%d+)%):$")
    if prop then return "每件具有"..(({Speed="速度",Critical="暴擊",Caster="施法者",Resistance="抗性",Ailment="異常狀態"})[prop] or TW.text(prop)).."詞綴的裝備（"..total.."）：" end
    local label,which=s:match("^(Variants?): (.*)$")
    if label then
        local choice,n=which:match("^(.-) %((%d+) variants%)$")
        if which:match("^Max Res: ") then
            return "變體："..which:gsub("Max Res: ","最大抗性："):gsub("Level: ","等級："):gsub("Fire","火焰"):gsub("Cold","冰冷"):gsub("Lightning","閃電"):gsub(", ","，")
        end
        return "變體："..TW.variant(choice or which)..(n and ("（共 "..n.." 種）") or "")
    end
    local lv,name=s:match("^Level ([%d().%-]+) (.+)$")
    if lv then return lv.." 級 "..phrase(name,depth+1) end
    local intro,id,colon=s:match("^(.-) #(%d+)(:?)$")
    if intro and flat(intro) then return flat(intro).." #"..id..(colon==":" and "：" or "") end
    local granted,gn=s:match("^Grants Skill: Level ([%d().%-]+) (.+)$")
    if granted then return "賦予技能："..granted.." 級 "..(D.override[gn] or D.skill[gn] or phrase(gn,depth+1)) end
    local a,b=s:match("^([^:]+):%s*(.*)$")
    if a then
        local l=prefixes[a] or flat(a)
        local r=phrase(b,depth+1)
        if l or r~=b then return (l or a).."："..r end
    end
    a,b=s:match("^(.-)%s+(%b())$")
    if a then
        local m=phrase(a,depth+1)
        local t=phrase(b:sub(2,-2),depth+1)
        if m~=a or t~=b:sub(2,-2) then return m.." ("..t..")" end
    end
    a,b=s:match("^(.-),%s+(.+)$")
    if a then
        local left=D.unique[a] or phrase(a,depth+1)
        local right=D.base[b] or phrase(b,depth+1)
        if left~=a or right~=b then return left.."，"..right end
    end
    a,b=s:match("^(.+) / (.+)$")
    if a then return phrase(a,depth+1).." / "..phrase(b,depth+1) end
    a,b=s:match("^([+%-]?[%d.,%%/()%-]+)%s+(.+)$")
    if a then
        local label=phrase(b,depth+1)
        if label~=b then return a.." "..label end
    end
    a,b=s:match("^(.-)%s+([%+%-]?[%d.,%%/()%-]+)$")
    if a and flat(a) then return flat(a).." "..b end
    a,b=s:match("^(.-) (%d+%.?%d*%%?) of base$")
    if a then return phrase(a,depth+1).." 基礎值的 "..b end
    a=s:match("^([%d%(%)%.%+%-]+%%?) of base$")
    if a then return "基礎值的 "..a end
    a=s:match("^([%d%.%-%(%)]+) sec$")
    if a then return a.." 秒" end
    a=s:match("^%((.-)%)$")
    if a then return "("..phrase(a,depth+1)..")" end
    a,b=s:match("^(%b[])%s*(.*)$")
    if a then return "["..phrase(a:sub(2,-2),depth+1).."] "..phrase(b,depth+1) end
    a,b=s:match("^(.-)([%.!%?]+)$")
    if a and flat(a) then return flat(a)..b end
    return s
end
local function part(s)
    if not s:find("%a") then return s end
    local pre,body,post=s:match("^(%s*)(.-)(%s*)$")
    local k=normalize(body)
    local v=phrase(k,0)
    return v==k and s or (pre..v..post)
end
-- Split on display colours, never on punctuation in a formatted number.
local function runs(s,fn)
    local result,pos={},1
    while true do
        local a,b=s:find("%^x%x%x%x%x%x%x",pos)
        local i,j=s:find("%^%d",pos)
        if i and (not a or i<a) then a,b=i,j end
        if not a then break end
        result[#result+1]=fn(s:sub(pos,a-1))..s:sub(a,b)
        pos=b+1
    end
    result[#result+1]=fn(s:sub(pos))
    return table.concat(result)
end

-- The same English word may mean something else outside a calculation
-- ("Value", "Pool", "Guard"). Keep this dictionary out of the item database.
local function calcLookup(k)
    local z=D.calc[k]
    if z and z:sub(1,1)~="~" then return z end
    return pattern(k,D.calc)
end
local calcPrefixes={
    ["base "]="基礎", ["additional "]="額外", ["total "]="總",
    ["increased/reduced "]="增加／減少", ["more/less "]="更多／更少",
    ["maximum "]="最大", ["base from "]="基礎值來自", ["damage taken as "]="承受時視為",
    ["damage from "]="傷害來源為", ["total from "]="總計來自",
    ["cull against "]="撲殺門檻：", ["critical cull against "]="暴擊撲殺門檻：",
}
local calcSuffixes={
    [" cost"]="消耗", [" cost efficiency"]="消耗效率", [" damage"]="傷害",
    [" damage reduction"]="傷害減免", [" damage taken"]="承受傷害", [" guard charge"]="守護充能",
    [" aegis charge"]="神盾充能", [" uptime"]="覆蓋率", [" enemy"]="敵人",
    [" duration"]="持續時間", [" cast rate"]="施放頻率", [" speed"]="速度", [" rate"]="頻率",
    [" per second"]="每秒", [" damage multiplier"]="傷害倍率", [" cooldown"]="冷卻時間",
}
local function calcPhrase(s,depth)
    local k=s:lower()
    local z=D.override[s] or calcLookup(k)
    if z then return z end
    if depth>=4 then return end
    if k:sub(-1)==":" then
        local label=calcPhrase(s:sub(1,-2),depth+1)
        if label then return label.."：" end
    end
    local amount=k:match("^(%d[^%a]-) remaining$")
    if amount then return "剩餘 "..amount end
    -- Source totals combine a formatted value and a PascalCase stat. Reuse
    -- the same localized stat as the cell, keeping the sign and precision.
    local num,op,stat=s:match("^([+%-]?[%d.,]+%%?) (%a+) (.+)$")
    if num then
        local verb=({base="基礎",increased="增加",reduced="減少",more="更多",less="更少"})[op]
        if verb then
            local noun=calcPhrase(stat,depth+1)
            if noun then return num.." "..verb..noun end
        end
    end
    local cooldown=s:match("^(.+) has no base cooldown or cooldown override$")
    if cooldown then return (D.skill[cooldown] or phrase(cooldown,0)).."沒有基礎冷卻時間，也未覆寫冷卻時間" end
    local lhs,cmp,rhs=s:match("^If (.+) ([<>]=) (.+)$")
    if lhs then
        return "若"..(calcPhrase(lhs,depth+1) or lhs).." "..cmp.." "..(calcPhrase(rhs,depth+1) or rhs)
    end
    local share,pool=s:match("^([+%-]?[%d.,]+%%+) of (.+)$")
    if share then
        local name=calcPhrase(pool,depth+1)
        if name then return name.."的 "..share:gsub("%%%%","%%") end
    end
    local attack,ailment=k:match("^(.-) (%a+) buildup$")
    if attack and D.calc[ailment] then
        local prefix=({["regular hit"]="一般擊中",crit="暴擊",average="平均"})[attack]
        if prefix then return prefix..D.calc[ailment].."累積" end
    end
    local event,skill=s:match("^base Energy per (.-) from (.+)$")
    if event and D.calc[event:lower()] then return (D.skill[skill] or phrase(skill,0)).."每次"..D.calc[event:lower()].."提供的基礎能量" end
    event=k:match("^base energy per (.+)$")
    if event and D.calc[event] then return "每次"..D.calc[event].."的基礎能量" end
    event=k:match("^energy per (.-), rounded down to 0%.01$")
    if event and D.calc[event] then return "每次"..D.calc[event].."的能量，無條件捨去至小數點後兩位" end
    event=k:match("^(.+)s per second$")
    if event and D.calc[event] then return "每秒"..D.calc[event].."次數" end
    event=k:match("^average over (.+)s inflicted$")
    if event and D.calc[event] then return "依施加的"..D.calc[event].."次數取平均" end
    local action,target,unit,note=k:match("^(.-)s to reach (%d+) ([^,]+)(.*)$")
    if action and D.calc[unit] then
        local name=action:gsub("^average ","")
        if D.calc[name] then
            local extra=note:gsub(", ([^,]+)",function(t) return "，"..(calcLookup(t) or t) end)
            return "達到"..D.calc[unit].." "..target.." 所需的"..(name~=action and "平均" or "")..D.calc[name].."次數"..extra
        end
    end
    skill=s:match("^Energy generated by (.+)$")
    if skill then return (D.skill[skill] or phrase(skill,0)).."產生的能量" end
    local trigger,cap=s:match("^(.+) can store up to (%d+) Energy$")
    if trigger then return (D.skill[trigger] or phrase(trigger,0)).."最多可儲存 "..cap.." 點能量" end
    local hit=k:match("^of damage taken from an? (.+) hit$")
    if hit and D.calc[hit] then return (hit=="average" and "平均" or D.calc[hit]).."擊中承受的傷害比例" end
    hit=k:match("^chance to be hit by an? (.+) hit$")
    if hit and D.calc[hit] then return hit=="average" and "平均被擊中機率" or "被"..D.calc[hit].."擊中的機率" end
    local kind=k:match("^total (%a+) damage taken during ehp calcs$")
    if kind and D.calc[kind] then return "計算有效生命時承受的"..D.calc[kind].."總傷害" end
    local tag,value=s:match("^([^:]+): (.+)$")
    if tag and D.calc[tag:lower()] then
        local neg=value:match("^Not (.+)$")
        return D.calc[tag:lower()].."："..(neg and "非" or "")..(calcPhrase(neg or value,depth+1) or phrase(neg or value,0))
    end
    local n,source=s:match("^([%+%-=x*/ %d.,%%]+) (.+)$")
    if n and not source:match("^per ") then
        local label=calcPhrase(source,depth+1)
        if label then return n.." "..label end
    end
    local id=s:match("^When in slot #(%d+)$")
    if id then return "位於插槽 #"..id.." 時" end
    local a,b=s:match("^(.-) per (.+)$")
    if a then
        local rate=calcPhrase(b,depth+1)
        if rate then return "每 "..rate.." "..(calcPhrase(a,depth+1) or a) end
    end
    if s:find(" / ",1,true) and s:match("^[%a][%a%d /]+$") then
        local names={}
        for word in s:gmatch("[^/]+") do
            word=trim(word)
            names[#names+1]=calcLookup(word:lower()) or flat(word) or word
        end
        return table.concat(names,"／")
    end
    for prefix,word in pairs(calcPrefixes) do
        if k:sub(1,#prefix)==prefix then
            local noun=calcPhrase(s:sub(#prefix+1),depth+1)
            if noun then return word..noun end
        end
    end
    for suffix,word in pairs(calcSuffixes) do
        if k:sub(-#suffix)==suffix then
            local noun=calcPhrase(s:sub(1,-#suffix-1),depth+1)
            if noun then return suffix==" per second" and word..noun or noun..word end
        end
    end
    return flat(s)
end
local function calcRun(run)
    if not run:find("%a%a") then return run end
    local pre,body,post=run:match("^(%s*)(.-)(%s*)$")
    -- Some upstream pseudo-recoup lines omit the outer closing parenthesis.
    if body:match("^%(total time of the recoup %(survival time %+ %d+ seconds%)$") then body=body..")" end
    local wrapped=body:match("^%b()$")
    local key=wrapped and body:sub(2,-2) or body
    local z=calcPhrase(normalize(key),0)
    if z then return pre..(wrapped and "（"..z.."）" or z)..post end
    if body:find("min(",1,true) or body:find("max(",1,true) then
        return pre..body:gsub("min%(","取較小值("):gsub("max%(","取較大值(")..post
    end
    return part(run)
end
local detailMemo,detailCount={},0
function TW.breakdown(s)
    if not TW.enabled or type(s)~="string" or not s:find("%a%a") or #s>12000 then return s end
    if D.override[s] then return D.override[s] end
    if detailMemo[s] then return detailMemo[s] end
    local z=s:gsub("[^\n]+",function(line) return runs(line,calcRun) end)
    if detailCount>6000 then detailMemo,detailCount={},0 end
    detailMemo[s]=z
    detailCount=detailCount+1
    return z
end
function TW.calcCell(key,s)
    if not TW.enabled or type(s)~="string" then return s end
    if key=="flags" or key=="tags" then
        return (s:gsub("[^,]+",TW.breakdown))
    end
    if key=="name" or key=="displayValue" then return TW.breakdown(s) end
    return s
end
-- These are internal crafting tags. Only translate inside the affix tooltip.
local modTags={
    ailment="異常狀態",armour="護甲",attack="攻擊",attribute="能力值",aura="光環",
    bleed="流血",block="格擋",blue_herring="藍鯡魚",caster="法術",caster_critical="法術暴擊",
    caster_damage="法術傷害",caster_speed="施放速度",chaos="混沌",chaos_damage="混沌傷害",
    chaos_resistance="混沌抗性",chaos_warband="混沌戰亂",charm="禮器",cold="冰冷",
    cold_resistance="冰冷抗性",critical="暴擊",curse="詛咒",damage="傷害",defences="防禦",
    dexterity="敏捷",dot_multi="持續傷害加成",drop="掉落",elemental="元素",
    elemental_damage="元素傷害",elemental_resistance="元素抗性",endurance_charge="耐力球",
    energy_shield="能量護盾",evasion="閃避值",fire="火焰",fire_resistance="火焰抗性",
    flask="藥劑",flat_life_regen="固定生命再生",frenzy_charge="狂怒球",gem="寶石",
    has_attack_mod="具有攻擊詞綴",intelligence="智慧",life="生命",lightning="閃電",
    lightning_resistance="閃電抗性",mana="魔力",melee="近戰",minion="召喚物",
    minion_damage="召喚物傷害",minion_resistance="召喚物抗性",minion_speed="召喚物速度",
    mutatedunique_vaal="瓦爾變異傳奇",physical="物理",physical_damage="物理傷害",
    poison="中毒",power_charge="暴擊球",resistance="抗性",resource="資源",
    runic_ward="符文保護",skill="技能",speed="速度",strength="力量",
}
-- Crafting groups replace even fixed numbers with #. Use a concrete mod
-- to look up the correct client sentence before masking its numeric rolls.
local tiers={}
local function crafting(s)
    local mod=tiers[s]
    if mod then
        local result={}
        for _,line in ipairs(TW.runeLines(mod)) do
            if not line:find("#",1,true) then
                local z=TW.text(line):gsub("%(%-?[%d%.]+%-%-?[%d%.]+%)","#"):gsub("%-?%d+%.?%d*","#")
                result[#result+1]=z
            end
        end
        local label=table.concat(result,"/")
        if #result>0 and select(2,label:gsub("#",""))==select(2,s:gsub("#","")) then return label end
    end
    if not s:find("Tags: ",1,true) and not s:find("Affix: ",1,true) and not s:find("^8[",1,true) then return end
    local tags=s:match("^Tags: (.+)$")
    if tags then return "標籤："..listLabels(tags,modTags) end
    local label=s:match("^Affix: (.+)$")
    if label then
        local tier,affix=label:match("^Tier (%d+) %((.*)%)$")
        local key=affix or label
        local word=D.override[key] or D.affix[key] or TW.text(key)
        return "詞綴："..(tier and ("階級 "..tier.."（"..word.."）") or word)
    end
    local name,stats,tail=s:match("^(.-)%s+%^8%[(.-)%](.*)$")
    if name and (name=="" or D.affix[name]) then
        local z=TW.stat(stats) or stats:gsub("[^/]+",TW.text)
        return (D.override[name] or D.affix[name] or "").."   ^8["..z.."]"..TW.text(tail)
    end
end
-- Confirmation labels are constructed at run time. Translate the frame,
-- leaving user-defined set names (including apostrophes) and paths intact.
local function prompt(s)
    if s=="This build has unsaved changes." then return "此配置有尚未儲存的變更。" end
    if s=="Do you want to save them before exiting?" then return "要在離開前儲存變更嗎？" end
    if s=="Do you want to save them before updating?" then return "要在更新前儲存變更嗎？" end
    if s=="Do you want to save them now?" then return "要現在儲存變更嗎？" end
    local function title(name) return name=="Default" and "預設" or name end
    local item=s:match("^Are you sure you want to remove '(.*)' from the shared item list%?$")
    if item then return "確定要從共用物品清單移除「"..TW.text(item).."」嗎？" end
    local name=s:match("^Are you sure you want to delete '(.*)' from the shared item set list%?$")
    if name then return "確定要從共用物品套裝清單刪除「"..title(name).."」嗎？" end
    name=s:match("^Are you sure you want to delete '(.*)'%?$")
    if name then return "確定要刪除「"..title(name).."」嗎？" end
    local gear,slot=s:match("^(.-) is currently equipped in (.+)%.$")
    if gear then
        local loc,set=slot:match("^(.-) in set '(.*)'$")
        loc=loc or slot
        local tree=loc:match("^passive tree '(.*)'$")
        local where=tree and ("天賦樹「"..title(tree).."」") or (loc=="a Socket" and "插槽" or TW.text(loc))
        return "「"..TW.text(gear).."」目前裝備於"..(set and ("套裝「"..title(set).."」的") or "")..where.."。"
    end
    local class=s:match("^Changing class to (.+) will reset your passive tree%.$")
    if class then return "變更職業為"..TW.text(class).."會重置你的天賦樹。" end
    class=s:match("^This can be avoided by connecting one of the (.+) starting nodes to your tree%.$")
    if class then return "先將天賦樹連接到任一"..TW.text(class).."起始天賦，即可保留原有配置。" end
    local path=s:match("^The default location is: '(.*)'$")
    if path then return "預設位置為「"..path.."」" end
    local index=s:match("^Active Skill #(%d+)'s Main Minion Skill:$")
    if index then return "主動技能 #"..index.." 的主要召喚物技能：" end
    local effect=s:match("^Enable (.+):$")
    if effect then return "啟用"..(D.skill[effect] or TW.text(effect)).."：" end
    local version=s:match("^The tree has been converted to (.+)%.$")
    if version then return "天賦樹已轉換為 "..version.."。" end
    if s:sub(1,9)=="Couldn't " then
        local action,from,to,err=s:match("^Couldn't (%a+) '(.-)' to '(.*)': (.*)$")
        if action=="move" or action=="rename" then
            return "無法將「"..from.."」"..(action=="move" and "移至" or "重新命名為").."「"..to.."」："..err
        end
        action,from,err=s:match("^Couldn't (%a+) '(.*)': (.*)$")
        if action=="create" or action=="delete" then
            return (action=="create" and "無法建立" or "無法刪除").."「"..from.."」："..err
        end
        from=s:match("^Couldn't open '(.*)'%.$")
        if from then return "無法開啟「"..from.."」。" end
        err=s:match("^Couldn't copy build: (.*)$")
        if err then return "無法複製構築："..err end
    end
end
local function convert(s)
    if not s:find("%a") or #s>12000 then return s end
    local direct=D.override[s] or D.custom[s] or D.review[s] or D.exact[s]
    if direct then return direct end
    -- Some breakdown lines are also sent to ordinary Tooltip controls.
    if s:find("^8(increased/reduced)",1,true) or s:find("^8(more/less)",1,true)
        or s:find("^8(used pool)",1,true) or s:find("^8maximum survivable enemy damage",1,true)
        or s:find("%^7%(%d[^%a]- remaining%)") then return TW.breakdown(s) end
    -- Keep leading/trailing PoB colour escapes. Try whole lines before runs.
    local first,last=1,#s
    while first<=last do
        local esc=s:match("^%^x%x%x%x%x%x%x",first) or s:match("^%^%d",first)
        if not esc then break end
        first=first+#esc
    end
    while last>=first+1 and s:sub(last-1,last):match("^%^%d$") do last=last-2 end
    local core=s:sub(first,last)
    if not core:find("%a") then return s end
    if not core:find("\n",1,true) then
        local dialog=crafting(core) or prompt(core)
        if dialog then return s:sub(1,first-1)..dialog..s:sub(last+1) end
    end
    local unsupported=core:match("^(.-) %^8%(Not supported in PoB yet%)$")
    if unsupported then return s:sub(1,first-1)..TW.text(unsupported).." ^8（PoB 尚未支援）"..s:sub(last+1) end
    local plain=core:gsub("%^x%x%x%x%x%x%x",""):gsub("%^%d","")
    local k=normalize(trim(plain))
    -- formatNumSep uses the player's separator. Keep the original digits and
    -- move the gold colour with the price when changing the word order.
    if not D.override[k] and not D.custom[k] and k:find(" Gold required to unallocate ",1,true) then
        local amount,target=plain:match("^(%d[^%a]-) Gold required to unallocate (.+)$")
        if target=="this node" or target=="these nodes" then
            local normal=core:match("Gold%s+(%^%d)") or core:match("Gold%s+(%^x%x%x%x%x%x%x)") or ""
            local action=target=="this node" and "取消配置此天賦需要 " or "取消配置這些天賦需要 "
            return normal..action..s:sub(1,first-1)..amount.." "..(D.exact.Gold or "金幣")..normal..s:sub(last+1)
        end
    end
    local manual=reviewed(k)
    if plain~=core and (D.override[k] or D.custom[k] or manual) then
        local z=D.override[k] or D.custom[k] or manual
        for color,words in core:gmatch("(%^x%x%x%x%x%x%x)([^^]+)") do
            local noun=flat(trim(words):gsub("[:?]$","")) or flat(words:match("^([A-Za-z]+)") or "")
            if noun then
                local i,j=z:find(noun,1,true)
                if i then z=z:sub(1,i-1)..color..noun.."^7"..z:sub(j+1) end
            end
        end
        return s:sub(1,first-1)..plain:match("^%s*")..z..s:sub(last+1)
    end
    if k:match("^Source: Drops from ") then
        local boss,place=core:match("^Source: Drops from (.+) in (%^x.+)$")
        boss=boss or core:match("^Source: Drops from (.+)$")
        if boss then return s:sub(1,first-1).."來源："..(place and TW.text(place).." · " or "")..TW.text(boss).."掉落"..s:sub(last+1) end
    end
    local whole=D.override[k] or D.custom[k] or manual or D.custom[trim(plain)] or D.exact[k] or pattern(k,D.pattern)
    if whole and (core:find("\n",1,true) or (plain~=core and k:find("%d") and not k:find("[\194-\244]"))) then
        return s:sub(1,first-1)..plain:match("^%s*")..whole..s:sub(last+1)
    end
    if core:find("\n",1,true) then
        return s:sub(1,first-1)..core:gsub("[^\n]+",function(line) return TW.text(line) end)..s:sub(last+1)
    end
    if core:find("^",1,true) then
        return s:sub(1,first-1)..runs(core,part)..s:sub(last+1)
    end
    return s:sub(1,first-1)..part(core)..s:sub(last+1)
end
local memo,count={},0
function TW.registerTier(label,mod)
    if label:find("#",1,true) and not tiers[label] then
        tiers[label]=mod
        memo[label]=nil
    end
end
function TW.clear() memo,count={},0;detailMemo,detailCount={},0 end
function TW.text(s)
    if not TW.enabled or type(s)~="string" or #s<2 then return s end
    if memo[s] then return memo[s] end
    if count>48000 then memo,count={},0 end
    local v=convert(s):gsub(" per point%]"," 每點]")
    memo[s]=v
    count=count+1
    if TW.observe then TW.observe(s,v) end
    return v
end
function TW.alias(s,translated)
    if type(s)~="string" then return s end
    local v=translated or TW.text(s)
    return v~=s and (s.."\n"..v) or s
end
function TW.item(item)
    if not TW.enabled then return item.name end
    local a,b=item.title,item.baseName
    if a and b and item.name==a..", "..b then
        return (D.unique[a] or TW.text(a)).."，"..(D.base[b] or TW.text(b))
    end
    return TW.text(item.name)
end
function TW.wrap(s,height,width)
    -- UTF-8 tokens and PoB colour sequences stay intact even on narrow tooltips.
    local out,first,pos,w={},1,1,0
    while pos<=#s do
        local token=s:match("^%^x%x%x%x%x%x%x",pos) or s:match("^%^%d",pos)
        local tw=0
        if not token then
            token=s:match("^[%w_./%%+%-]+",pos) or s:match("^[\194-\244][\128-\191]*",pos) or s:sub(pos,pos)
            tw=TW.rawWidth(height,"VAR",token)
        end
        if w>0 and w+tw>width then
            out[#out+1]=s:sub(first,pos-1)
            first=pos
            w=0
        end
        pos=pos+#token
        w=w+tw
    end
    out[#out+1]=s:sub(first)
    return out
end
function DrawString(x,y,align,size,font,s,...)
    return TW.rawDraw(x,y,align,size,font,TW.text(s),...)
end
function DrawStringWidth(size,font,s,...)
    return TW.rawWidth(size,font,TW.text(s),...)
end
return TW

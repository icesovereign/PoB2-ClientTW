-- Turn a *copy* into PoB input. Preserve the original clipboard text in the library.
local function dictionary(name)
    return ClientTW and ClientTW.tables[name] or dofile("ClientTW/"..name..".lua")
end
local function trim(s) return (s:gsub("^%s+",""):gsub("%s+$","")) end
local function compact(s)
    return (s:gsub("　",""):gsub("%s",""):gsub("，",","):gsub("％","%%"):gsub("點",""):gsub("＋","+"))
end
local function put(t,k,v)
    if t[k]==nil then t[k]=v
    elseif t[k] and t[k]:lower()~=v:lower() then t[k]=false end
end
local function reverse(src)
    local out={}
    for en,tw in pairs(src) do put(out,compact(tw),en) end
    return out
end
local gearBase=dictionary("base")
local bases=reverse(gearBase)
local uniques=reverse(dictionary("unique"))
local first,last=reverse(dictionary("rare1")),reverse(dictionary("rare2"))
local function rareName(s)
    local title=compact(s)
    for prefix,word in pairs(first) do
        if word and title:sub(1,#prefix)==prefix and last[title:sub(#prefix+1)] then
            return word.." "..last[title:sub(#prefix+1)]
        end
    end
    return "Recorded Item"
end
local static=reverse(dictionary("stat"))
local lore={}
for _,text in pairs(dictionary("lore")) do
    for line in text:gmatch("[^\r\n]+") do lore[compact(line)]=true end
end
local indexed={}
-- Index numeric templates by their translated fixed text. Guards preserve
-- literal numbers, reordered parameters and repeated capture references.
local function numbers(line)
    local values={}
    local key=compact(line):gsub("[+-]?%d+%.?%d*",function(n)
        values[#values+1]=n
        return "#"
    end)
    return key,values
end
for en,patterns in pairs(dictionary("pattern")) do
    for row in patterns:gmatch("[^\t]+") do
        local guard,template=row:match("^(.-)~(.*)$")
        if template then
            local positions,defaults={},{}
            for i,v in guard:gmatch("(%d+)=([^;]+)") do defaults[tonumber(i)]=v end
            local key=compact(template):gsub("[+-]?@?%d+%.?%d*@?",function(token)
                local index=token:match("@(%d+)@")
                positions[#positions+1]=index and tonumber(index) or token
                return "#"
            end)
            local bucket=indexed[key] or {}
            indexed[key]=bucket
            bucket[#bucket+1]={en,positions,defaults}
        end
    end
end
local simple={
    ["最大生命"]="maximum Life",["最大魔力"]="maximum Mana",["最大能量護盾"]="maximum Energy Shield",
    ["力量"]="Strength",["敏捷"]="Dexterity",["智慧"]="Intelligence",["全能力"]="all Attributes",
    ["護甲值"]="Armour",["閃避值"]="Evasion Rating",["命中值"]="Accuracy Rating",["精魂"]="Spirit",
    ["火焰抗性"]="Fire Resistance",["冰冷抗性"]="Cold Resistance",["閃電抗性"]="Lightning Resistance",
    ["混沌抗性"]="Chaos Resistance",["全元素抗性"]="all Elemental Resistances",
}
local damage={["物理"]="Physical",["火焰"]="Fire",["冰冷"]="Cold",["閃電"]="Lightning",["混沌"]="Chaos"}
local inc={
    ["護甲值"]="Armour",["閃避值"]="Evasion Rating",["能量護盾"]="Energy Shield",["物理傷害"]="Physical Damage",
    ["移動速度"]="Movement Speed",["攻擊速度"]="Attack Speed",["施放速度"]="Cast Speed",["暴擊率"]="Critical Hit Chance",
    ["閃避和能量護盾"]="Evasion and Energy Shield",["閃避值和能量護盾"]="Evasion and Energy Shield",
    ["護甲值和閃避"]="Armour and Evasion",["護甲值和閃避值"]="Armour and Evasion",["護甲值和能量護盾"]="Armour and Energy Shield",
}
local function translate(line)
    if not line:find("[\128-\255]") then return line end
    local s=compact(line)
    local a,b=s:match("^([+-]?%d+%%?)(.+)$")
    if not a then b,a=s:match("^(.+)([+-]%d+%%?)$") end
    if simple[b] then return a.." to "..simple[b] end
    local n,stat=s:match("^增加(%d+%%)(.+)$")
    if not n then stat,n=s:match("^(.+)增加(%d+%%)$") end
    if inc[stat] then return n.." increased "..inc[stat] end
    local lead,lo,hi,kind=s:match("^(.-)附加(%d+)至(%d+)(.+)傷害$")
    if damage[kind] and (lead=="" or lead=="攻擊" or lead=="法術") then
        return "Adds "..lo.." to "..hi.." "..damage[kind].." Damage"..(lead=="" and "" or lead=="攻擊" and " to Attacks" or " to Spells")
    end
    local key,values=numbers(line)
    local answer
    for _,rule in ipairs(indexed[key] or {}) do
        local params={}
        for k,v in pairs(rule[3]) do params[k]=v end
        local valid=true
        for j,idx in ipairs(rule[2]) do
            if type(idx)=="number" then
                if params[idx] and params[idx]~=values[j] then valid=false end
                params[idx]=values[j]
            elseif values[j]~=idx then valid=false end
        end
        local p=0
        local text=rule[1]:gsub("#",function()
            p=p+1
            if not params[p] then valid=false end
            return params[p]
        end)
        if valid then
            if answer and answer:lower()~=text:lower() then return nil end
            answer=text
        end
    end
    return answer or static[s]
end
local rarity={
    ["普通"]="Normal",["一般"]="Normal",["魔法"]="Magic",["稀有"]="Rare",["罕見"]="Rare",
    ["傳奇"]="Unique",["獨特"]="Unique",["遺物"]="Relic",
}
local props={
    ["物品等級"]="Item Level",["品質"]="Quality",["插槽"]="Sockets",["鑲孔"]="Sockets",["凹槽"]="Sockets",
    ["洞數"]="Sockets",["符文"]="Rune",["等級"]="Level",["需求等級"]="Requires Level",
    ["護甲值"]="Armour",["護甲"]="Armour",["閃避值"]="Evasion Rating",["閃避"]="Evasion Rating",
    ["能量護盾"]="Energy Shield",["符文保護"]="Runic Ward",["符文保護值"]="Runic Ward",
}
local status={
    ["已污染"]="Corrupted",["已汙染"]="Corrupted",["已腐化"]="Corrupted",["已腐敗"]="Corrupted",
    ["已二次汙染"]="Twice Corrupted",["已二次腐化"]="Twice Corrupted",["已雙重腐化"]="Twice Corrupted",
    ["已複製"]="Mirrored",["複製品"]="Mirrored",["已鏡像"]="Mirrored",["已鏡像複製"]="Mirrored",
    ["已聖化"]="Sanctified",["已神聖化"]="Sanctified",["未鑑定"]="Unidentified",["未鑒定"]="Unidentified",
}
local displayOnly={
    ["物理傷害"]=true,["元素傷害"]=true,["混沌傷害"]=true,["火焰傷害"]=true,["閃電傷害"]=true,["冰冷傷害"]=true,
    ["每秒攻擊次數"]=true,["攻擊速度"]=true,["暴擊率"]=true,["暴擊機率"]=true,["暴擊傷害加成"]=true,
    ["格擋率"]=true,["格擋機率"]=true,["精魂"]=true,["武器範圍"]=true,["裝填時間"]=true,["力量"]=true,["敏捷"]=true,["智慧"]=true,
}
local function resolveBase(line,magic)
    local s=compact(line)
    if bases[s] then return bases[s] end
    if magic then
        local length,answer=0
        for tw,en in pairs(bases) do
            if en and #tw>=length and s:find(tw,1,true) and data.getItemBase(en) then
                if #tw==length then answer=nil else answer=en; length=#tw end
            end
        end
        return answer
    end
end
local function convert(raw)
    if not raw:find("[\128-\255]") or raw:match("^Item Class:") or raw:match("^Rarity:") then return raw end
    local lines={}
    for line in raw:gmatch("[^\r\n]+") do
        lines[#lines+1]=trim(line:gsub("：",":"):gsub("（","("):gsub("）",")"):gsub("％","%%"))
    end
    local i=lines[1]:find("稀有") and 1 or 2
    local r=rarity[trim(lines[i]:match(":(.*)$") or "")]
    assert(r,"此語言或稀有度暫不支援比對")
    local out={"Rarity: "..r}
    local named=r=="Rare" or r=="Unique" or r=="Relic"
    if named then
        local name=uniques[compact(lines[i+1])]
        if r~="Rare" then assert(name,"無法確認傳奇名稱 "..lines[i+1]) end
        out[#out+1]=r=="Rare" and rareName(lines[i+1]) or name
        i=i+1
    end
    local base=resolveBase(lines[i+1]:gsub("^精良的%s*",""),r=="Magic")
    assert(base,"找不到基底 "..lines[i+1])
    out[#out+1]=base
    local itemLevel=false
    for j=i+2,#lines do
        local s=lines[j]
        local key,value=s:match("^([^:]+):%s*(.*)$")
        if s=="--------" or status[s] then
            out[#out+1]=status[s] or s
        elseif props[key] then
            local k=props[key]
            if k=="Item Level" then itemLevel=true end
            if k=="Rune" then value=bases[compact(value)] or value end
            out[#out+1]=k..": "..value
        elseif key=="需求" or key=="需求條件" or key=="能力需求" or key=="需要" then
            local req=value:match("等級%s*(%d+)")
            if req then out[#out+1]="Requires Level: "..req end
        elseif not itemLevel and (displayOnly[key] or (j==i+3 and not key and not s:find("%d") and #s<28)) then
            -- Property headers (e.g. 弓) are already described by the base.
        elseif (r=="Unique" or r=="Relic") and lore[compact(s)] then
            -- Only skip positively identified flavour text.
        elseif s:match("^%(.+%)$") then
            -- Parenthesized game reminder.
        else
            s=s:gsub("%(符文%)","(rune)"):gsub("%(固定%)","(implicit)"):gsub("%(固定詞綴%)","(implicit)"):gsub("%(附魔%)","(enchant)")
            local plain,tag=s:match("^(.-)%s*(%([a-z]+%))$")
            local translated=translate(plain or s)
            assert(translated,"待核對詞綴 "..s)
            out[#out+1]=translated..(tag and " "..tag or "")
        end
    end
    return table.concat(out,"\n")
end

local function gearParse(raw)
    local input=convert(raw)
    assert(not input:find("Unidentified",1,true),"未鑑定物品無法完整比對")
    local item=new("Item"):Item(input)
    assert(item and item.base,"PoB2 無法辨識裝備基底")
    for _,list in ipairs({item.implicitModLines,item.explicitModLines,item.runeModLines,item.enchantModLines}) do
        for _,m in ipairs(list) do
            if m.extra and m.extra~="" and not m.bonded then error("PoB2 未識別 "..m.line) end
        end
    end
    return item,input
end
return {parse=gearParse,bases=gearBase}

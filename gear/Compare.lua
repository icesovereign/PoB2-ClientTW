local json=require("dkjson")
local gearParse,gearBase=GearItems.parse,GearItems.bases
local req=assert(json.decode(gearInput))
assert(build and not launch.promptMsg,launch.promptMsg or "無法啟動 PoB2")
loadBuildFromXML(req.Xml,"Equipment")
assert(not launch.promptMsg,launch.promptMsg)
local tab=build.itemsTab
local calc,base=build.calcsTab:GetMiscCalculator()
assert(calc and base and tab.activeItemSet,"無法讀取角色裝備")
local stats={"CombinedDPS","TotalEHP","Life","EnergyShield","Armour","Evasion","FireResistTotal","ColdResistTotal","LightningResistTotal","ChaosResistTotal","SpiritUnreserved","MovementSpeedMod","Str","Dex","Int"}
local function project(o)
    local values={}
    for i,key in ipairs(stats) do
        local v=o[key]
        if type(v)=="number" and math.abs(v)<math.huge then
            values[i]=key=="MovementSpeedMod" and (v-1)*100 or v
        else values[i]=json.null end
    end
    return values
end
local function describe(i)
    return gearBase[i.baseName] or i.baseName or i.name
end
local function sockets(i)
    -- base.socketLimit includes exceptional socket sources. Do not assume
    -- corruption, extra sockets from rolls, or sockets on jewellery.
    local b=i.base
    local count=0
    if b.type=="Body Armour" or (b.weapon and b.tags.twohand) then count=2
    elseif b.armour or b.weapon then count=1 end
    if b.tags.wand or b.tags.staff or b.tags.sceptre or b.tags.focus then count=0 end
    return math.min(count,b.socketLimit or 0)
end
local function augment(i,target,fill)
    if i.corrupted or i.doubleCorrupted or i.sanctified or i.mirrored then return "受限物品，保留原樣",false end
    if i.jewelSocketCount>0 or i.inferredSocketCount or i.name=="Tabula Rasa, Garment" then
        return "特殊插槽，保留原樣",false
    end
    local log={}
    local function add(s) log[#log+1]=s end
    local oldQuality=i.quality or 0
    local cap=math.min(tonumber(i.base.quality) or 0,20)
    local q=math.min(fill and cap or (target.quality or 0),cap)
    local changed=false
    if q>oldQuality and (i.base.weapon or i.base.armour) then
        i.quality=q
        add("品質 "..oldQuality.."→"..q.."%")
        changed=true
    end
    local current=#i.sockets
    local limit=sockets(i)
    local count=math.max(current,math.min(limit,fill and limit or #target.sockets))
    local unknown=false
    local named=0
    for _,name in ipairs(i.runes) do
        if name~="None" then
            named=named+1
            if not data.itemMods.Runes[name] then unknown=true end
        end
    end
    if #i.runeModLines>0 and named==0 or named>current then unknown=true end
    if unknown then return "原有鑲嵌物無法確認，保留原樣",false end
    if count>current then
        for k=current+1,count do i.sockets[k]={group=k}; i.runes[k]="None" end
        i.itemSocketCount=count
        add("孔位 "..current.."→"..count)
        changed=true
    end
    if #target.sockets>count then add("未假設額外孔位") end
    local wanted={}
    for _,name in ipairs(target.runes) do
        if name~="None" then wanted[#wanted+1]=name end
    end
    if #target.runeModLines>0 and #wanted==0 then add("目標鑲嵌物不明") end
    if count>0 and #wanted>0 then
        local allowed=tab:GetValidRunesForItem(i)
        local valid={}
        for _,v in ipairs(allowed) do valid[v.name]=v end
        local free,used={},{}
        local function mark(name)
            if name and name~="None" then used[name]=(used[name] or 0)+1 end
        end
        -- A limit applies across the equip set, with the old target removed.
        for _,s in ipairs(tab.orderedSlots) do
            local ref=tab.activeItemSet[s.slotName]
            local other=ref and tab.items[ref.selItemId]
            if other and other~=target and not s.inactive and (not s.weaponSet or s.weaponSet==build.calcsTab.mainEnv.weaponSet) then
                for _,name in ipairs(other.runes or {}) do mark(name) end
            end
        end
        for k=1,count do
            local old=i.runes[k] or "None"
            mark(old)
            if old~="None" and (not valid[old] or tab:IsSocketBoundRune(i,old,allowed)) then
                add("保留綁定或特殊鑲嵌物")
            else free[#free+1]=k end
        end
        local nextFree=1
        for _,name in ipairs(wanted) do
            local translated=gearBase[name] or name
            local k=free[nextFree]
            if not valid[name] then add("不相容 "..translated)
            elseif not k then add("無空位 "..translated)
            elseif valid[name].limit and i.runes[k]~=name and (used[name] or 0)>=valid[name].limit then add("已達鑲嵌上限 "..translated)
            else
                local old=i.runes[k] or "None"
                if old~=name then
                    if old~="None" then add((gearBase[old] or old).."→"..translated)
                    else add("鑲入 "..translated) end
                    if used[old] then used[old]=used[old]-1 end
                    i.runes[k]=name; mark(name)
                    changed=true
                end
                nextFree=nextFree+1
            end
        end
    end
    if changed then
        i:UpdateRunes()
        i:BuildAndParseRaw()
        assert(i.base,"無法重建補強物品")
    end
    if #log==0 then return "無需補強",false end
    return table.concat(log,"、"),changed
end
local function warnings(item,o)
    local warn={}
    if (item.requirements.level or 0)>(build.characterLevel or 0) then table.insert(warn,"等級不足") end
    for _,v in ipairs({{"Str","力量"},{"Dex","敏捷"},{"Int","智慧"}}) do
        if (o["Req"..v[1]] or 0)>(o[v[1]] or 0) then table.insert(warn,v[2].."不足") end
    end
    if (o.SpiritUnreserved or 0)<0 then table.insert(warn,"精魂不足") end
    return table.concat(warn,"、")
end
local function trial(item,input,slot,current)
    local raw=calc({repSlotName=slot,repItem=item})
    local row={slot=slot,before=project(base),raw=project(raw),target=describe(current)}
    local copy=new("Item"):Item(input)
    local change,changed=augment(copy,current,req.Fill)
    row.change=change
    if changed then
        local output=calc({repSlotName=slot,repItem=copy})
        row.after=project(output)
        row.note=warnings(copy,output)
    else row.after=row.raw; row.note=warnings(item,raw) end
    return row
end
local weaponSet=build.calcsTab.mainEnv.weaponSet or tab.activeItemSet.weaponSet
local rows={}
local function compare(g)
    local item,input=gearParse(g.Text)
    local found=false
    for _,s in ipairs(tab.orderedSlots) do
        local slot=s.slotName
        local info=tab.activeItemSet[slot]
        local target=info and tab.items[info.selItemId]
        if target and not s.inactive and (not s.weaponSet or s.weaponSet==weaponSet)
          and not slot:find("Jewel") and tab:IsItemValidForSlot(item,slot) then
            local row=trial(item,input,slot,target)
            row.id=g.Id
            rows[#rows+1]=row
            found=true
        end
    end
    assert(found,"使用中的裝備組沒有相容且已穿戴的欄位")
end
for _,g in ipairs(req.Items) do
    local ok,errorText=pcall(compare,g)
    if not ok then rows[#rows+1]={id=g.Id,note=tostring(errorText):gsub("^.-:%d+: ","")} end
end
return json.encode(rows)

-- Imported objects only enter a list after the user chooses a destination.
local json=require("dkjson")
local picker=LoadModule("Modules/GearPicker")
local M={}
local parser
local function tr(tw,en) return ClientTW.enabled and tw or en end
local function visible(s)
    return (tostring(s):gsub("[%c%^]"," "))
end
local function short(s)
    local out,n={},0
    for c in visible(s):gmatch("[\1-\127\194-\244][\128-\191]*") do
        n=n+1
        if n>48 then return table.concat(out).."…" end
        out[#out+1]=c
    end
    return table.concat(out)
end
local function read(file)
    local raw=picker.read(file)
    if file:lower():match("%.json$") then
        local record,stop,err=json.decode(raw)
        assert(not err and type(record)=="table" and type(record.Text)=="string" and not raw:sub(stop):find("%S"),
            tr("請選擇單件裝備 JSON","Select a single-item JSON file"))
        raw=record.Text
    end
    raw=raw:gsub("\r",""):match("^%s*(.-)%s*$")
    assert(#raw>0 and #raw<=65536 and not raw:find("%z"),tr("裝備文字無效","Invalid item text"))
    local head=raw:match("^(.-)\n%-%-%-%-%-%-%-%-\n")
    assert(head and #head<1024 and (head:find("稀有度") or head:find("稀有性") or head:find("Rarity:")),
        tr("缺少裝備標頭","Missing item header"))
    for line in raw:gmatch("[^\n]+") do
        assert(#line<=3200 and not line:match("^%s*{") and not line:match("^Unique ID:"),
            tr("請使用一般複製的裝備文字","Use normal item copy text"))
    end
    if not parser then parser=LoadModule("Modules/GearItems").parse end
    local item=parser(raw)
    -- Re-parse PoB's own serialization before adding it. No normalise quality,
    -- auto equip, or migration of augments from the current build.
    local value=new("Item"):Item(item:BuildRaw())
    assert(value.base and value.baseName==item.baseName and value.rarity==item.rarity and
        value.quality==item.quality and #value.sockets==#item.sockets and
        value.corrupted==item.corrupted and value.mirrored==item.mirrored and
        value.sanctified==item.sanctified,tr("PoB 轉換後資料不符","PoB round trip failed"))
    return value
end
local function key(raw)
    return (raw:gsub("\r",""):gsub("[ \t]+\n","\n"):gsub("%s+$",""))
end
function M.prepare(files)
    local batch={items={},duplicate=0,failures={},total=#files}
    local seen={}
    for _,file in ipairs(files) do
        local ok,item=pcall(read,file)
        if ok then
            local k=key(item.raw)
            if seen[k] then batch.duplicate=batch.duplicate+1
            else seen[k]=true; table.insert(batch.items,item) end
        else
            local name=file:match("[^/\\]+$") or file
            table.insert(batch.failures,short(name).."\n"..short(tostring(item):gsub("^.-:%d+: ","")))
        end
    end
    return batch
end
function M.apply(tab,batch,shared)
    local seen={}
    for _,item in pairs(shared and main.sharedItemList or tab.items) do
        if item.raw then seen[key(item.raw)]=true end
    end
    local count=0
    for _,item in ipairs(batch.items) do
        local k=key(item.raw)
        if not seen[k] then
            local copy=new("Item"):Item(item.raw)
            if shared then
                table.insert(main.sharedItemList,copy)
            else
                -- A brand-new unsaved build may not yet have an undo baseline.
                if not tab.undo[1] then tab:ResetUndo() end
                tab:AddItem(copy,true)
            end
            seen[k]=true
            count=count+1
        end
    end
    if count>0 and not shared then
        tab:PopulateSlots()
        tab:AddUndoState()
        tab.build.buildFlag=true
        tab.controls.itemList.controls.loadoutFilter:SetSel(1)
        tab.controls.itemList:UpdateList()
    end
    return count,batch.duplicate+#batch.items-count
end
local limit=500
local function preview(tab,title,files)
    if #files==0 then return end
    if #files>limit then
        main:OpenMessagePopup(title,tr("請分批選取，每次最多 500 件。","Select up to 500 files at a time."))
        return
    end
    local batch=M.prepare(files)
    local summary=string.format(tr("可匯入 %d 件，已去重 %d 件，無法辨識 %d 件。","Ready %d, duplicates %d, unreadable %d."),
        #batch.items,batch.duplicate,#batch.failures)
    for n=1,math.min(3,#batch.failures) do summary=summary.."\n"..batch.failures[n] end
    if #batch.items==0 then main:OpenMessagePopup(title,summary); return end
    local function add(shared)
        local added,duplicates=M.apply(tab,batch,shared)
        local destination=shared and tr("共用物品","Shared items") or tr("目前配置","Current build")
        main:OpenMessagePopup(title,destination.."\n"..string.format(tr("新增 %d 件，略過重複 %d 件，未匯入 %d 件。","Added %d, duplicates %d, unreadable %d."),
            added,duplicates,#batch.failures).."\n"..(shared and tr("將隨 PoB 設定儲存。","Saved with PoB settings.") or tr("請儲存目前配置以保留物品。","Save this build to keep the items.")))
    end
    main:OpenConfirmPopup(title,summary.."\n"..tr("選擇目的地。只加入原有物品，不會自動裝備。","Choose a list. Items will not be equipped."),
        tr("目前配置","Current build"),function() add(false) end,tr("共用物品","Shared items"),function() add(true) end)
end
function M.open(tab)
    local title=tr("批量匯入裝備","Import equipment")
    local root=main.userPath.."Gear/items"
    local days=picker.days(root)
    if #days==0 then return preview(tab,title,picker.choose(root,title)) end
    local controls={}
    controls.label=new("LabelControl"):LabelControl(nil,{-105,25,0,16},tr("錄入日期","Recorded on"))
    controls.day=new("DropDownControl"):DropDownControl(nil,{53,23,190,20},days)
    local function selectFiles(whole)
        local folder=root.."/"..days[controls.day.selIndex]
        local ok,err=pcall(function()
            local files=whole and picker.files(folder,limit) or picker.choose(folder,title)
            if #files==0 then
                if whole then main:OpenMessagePopup(title,tr("此日期已無裝備。","No items left for this day.")) end
                return
            end
            main:ClosePopup()
            preview(tab,title,files)
        end)
        if not ok then main:OpenMessagePopup(title,short(err)) end
    end
    controls.all=new("ButtonControl"):ButtonControl(nil,{-118,68,110,22},tr("預覽整天","Preview day"),function() selectFiles(true) end)
    controls.pick=new("ButtonControl"):ButtonControl(nil,{0,68,110,22},tr("挑選檔案","Select files"),function() selectFiles(false) end)
    controls.cancel=new("ButtonControl"):ButtonControl(nil,{118,68,110,22},tr("取消","Cancel"),function() main:ClosePopup() end)
    main:OpenPopup(380,110,title,controls,nil,nil,"cancel")
end
return M

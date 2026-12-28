local json=require("dkjson")
local f=assert(io.open(OUT_AUDIT or "report/unique-tips.jsonl","w"))
local previous=build.itemsTab.showStatDifferences
build.itemsTab.showStatDifferences=false
main.showFlavourText=true
local count=0
local function check(name,item,db)
    local tooltip=new("Tooltip"):Tooltip()
    local add=tooltip.AddLine
    local lines={}
    tooltip.AddLine=function(self,size,text,font,bg,mod)
        local start=#self.lines
        local result=add(self,size,text,font,bg,mod)
        local display={}
        for j=start+1,#self.lines do display[#display+1]=self.lines[j].text or "" end
        if text then lines[#lines+1]={mod and "mod" or font=="FONTIN SC ITALIC" and "lore" or "info",text,table.concat(display,"")} end
        return result
    end
    build.itemsTab:AddItemTooltip(tooltip,item,nil,db,600)
    if db then
        -- Audit inactive variant modifiers independently, without changing the selected item.
        for _,mods in ipairs({item.enchantModLines,item.runeModLines,item.implicitModLines,item.explicitModLines}) do
            for _,mod in ipairs(mods) do
                if item:GetModLineVariantCount(mod)==0 then
                    local text=itemLib.formatModLine(mod,true)
                    if text then lines[#lines+1]={"variant_mod",text,ClientTW.text(text)} end
                end
            end
        end
    end
    count=count+1
    f:write(json.encode({name,lines,db and "database" or "normal"}),"\n")
end
for name,item in pairsSortByKey(main.uniqueDB.list) do
    check(name,item,true)
    check(name,item,false)
end
f:close()
build.itemsTab.showStatDifferences=previous
print("Unique tooltips checked",count)

"""Exercise the PoB2 import button offscreen, with selected test files in a disposable folder."""
import ctypes as ct
import json
import os
from pathlib import Path
import sys

kit=Path(__file__).resolve().parents[1]/'src'/'kit'
home=Path(sys.argv[1]).resolve()
dist=home/'versions'/(home/'current.txt').read_text('ascii').strip()
work=Path(sys.argv[2]).resolve()
files=sorted((work/'Gear'/'items').rglob('*.json'))
assert len(files)==5
example=work/'物品 另一件.txt'
example.write_text("Item Class: Helmets\nRarity: Rare\nExtra Mask\nSolid Mask\n--------\nItem Level: 48\n--------\n+63 to maximum Life\n","utf8")
bad=work/'不合法.json'
bad.write_text('{"invalid":true}','utf8')
files.extend([example,bad])
os.environ.update(TW_SOURCE=str(dist),TW_REPORT=str(work/'report'))
sys.path.insert(0,str(kit))
from package_tw import gear_button

def q(s):return json.dumps(str(s),ensure_ascii=False)
def support(name):return (kit/'support'/name).read_text('utf8').removeprefix('#@\n')
os.chdir(dist)
dll=os.add_dll_directory(str(dist))
lib=ct.CDLL(str(dist/'lua51.dll'))
lib.luaL_newstate.restype=ct.c_void_p
L=ct.c_void_p(lib.luaL_newstate())
lib.luaL_openlibs(L)
lib.lua_tolstring.restype=ct.c_char_p
def run(code):
    if lib.luaL_loadstring(L,code.encode()) or lib.lua_pcall(L,0,0,0):
        raise RuntimeError(lib.lua_tolstring(L,-1,None).decode('utf8','replace'))

run('package.path="./lua/?.lua;./lua/?/init.lua;"..package.path;package.cpath="./?.dll;"..package.cpath;arg={};io.read=function()end')
run(support('_SimpleGraphic.def.lua'))
run('function GetScriptPath() return "./isolated/check" end; GetRuntimePath=GetScriptPath')
control=Path("Classes/SharedItemListControl.lua").read_text('utf8')
if '--installed' not in sys.argv:
    if 'self.controls.gearBatch' not in control: control=gear_button(control)
    scripts={'Classes/SharedItemListControl.lua':control}
    for name in ('ClientTW','GearImport','GearPicker','GearItems'):
        scripts['Modules/'+name+'.lua']=(kit/(name+'.lua')).read_text('utf8')
    run("local original=loadfile; local sources={"+",".join("["+q(k)+"]="+q(v) for k,v in scripts.items())+
        "}; function loadfile(path,...) if sources[path] then return loadstring(sources[path],path) end;return original(path,...) end")
run(support('HeadlessWrapper.lua').replace('dofile("_SimpleGraphic.def.lua")','').replace('dofile("Launch.lua")','dofile("Launch.lua");function launch:CheckForUpdate()end'))
run('files={'+','.join(q(p) for p in files)+'}; dated='+q((work/'日期測試').as_posix()+'/'))
run(r'''
assert(build and not launch.promptMsg,launch.promptMsg)
function main:SaveSettings() error("Settings write blocked") end
function launch:DownloadPage() error("Network blocked") end
local tab=build.itemsTab
build.viewMode="ITEMS"
runCallback("OnFrame")
assert(not launch.promptMsg,launch.promptMsg)
local button=assert(tab.controls.sharedItemList.controls.gearBatch)
assert(button:GetProperty("label")=="批量匯入")
local x,y=button:GetPos()
local delX=tab.controls.sharedItemList.controls.delete:GetPos()
assert(x+button.width<delX and y>=0,"button position")
for ending,expected in pairs({["before exiting?"]="離開前",["before updating?"]="更新前",["now?"]="現在"}) do
    local original="^7This build has unsaved changes.\nDo you want to save them "..ending
    local text=ClientTW.text(original)
    assert(text:find("尚未儲存") and text:find(expected) and not text:find("%a"),text)
    ClientTW.enabled=false
    assert(ClientTW.text(original)==original)
    ClientTW.enabled=true
end
local picker=LoadModule("Modules/GearPicker")
local ffi=require("ffi")
local options,storage=picker.prepare("./","物品")
assert(options.size==152 and bit.band(options.flags,0x200)~=0)
local multi=ffi.new("wchar_t[20]",{68,58,92,102,0,97,0,98,0,0})
local parts=picker.paths(multi,20)
assert(parts[1]=="D:\\f\\a" and parts[2]=="D:\\f\\b")
local chosen,fromFolder={}
function picker.choose(folder,title)
    assert(folder:find("Gear/items",1,true))
    fromFolder=folder
    return chosen
end
local load=LoadModule
function LoadModule(name,...)
    if name=="Modules/GearPicker" then return picker end
    return load(name,...)
end
local confirm,share,summary
function main:OpenConfirmPopup(title,msg,label,onOk,label2,onShared) confirm=onOk; share=onShared; summary=msg end
function main:OpenMessagePopup(title,msg) summary=msg end
local start=#tab.itemOrderList
local shared=#main.sharedItemList
button:Click()
assert(not summary and #tab.itemOrderList==start,"cancel")
chosen=files
button:Click()
assert(confirm and share,summary or "No dialog")
assert(#tab.itemOrderList==start and #main.sharedItemList==shared,"no writes before confirmation")
assert(summary:find("可匯入 5 件，已去重 1 件，無法辨識 1 件。",1,true),summary)
confirm()
assert(#tab.itemOrderList==start+5 and #main.sharedItemList==shared,summary)
assert(tab.modFlag and tab.build.buildFlag)
for _,s in ipairs(tab.orderedSlots) do assert(not s.selItemId or s.selItemId==0,"auto equip") end
for k=start+1,#tab.itemOrderList do
    local item=tab.items[tab.itemOrderList[k]]
    assert(#item.sockets==0 and (item.quality or 0)==0)
end
button:Click();confirm()
assert(#tab.itemOrderList==start+5 and summary:find("新增 0 件",1,true),summary)
local xml=assert(build:SaveDB("in-memory test"))
tab:Undo()
assert(#tab.itemOrderList==start,"undo")
button:Click(); share()
assert(#main.sharedItemList==shared+5 and #tab.itemOrderList==start,summary)
button:Click(); share()
assert(#main.sharedItemList==shared+5,summary)
loadBuildFromXML(xml,"In-memory test")
assert(not launch.promptMsg,launch.promptMsg)
tab=build.itemsTab
assert(#tab.itemOrderList==start+5,"saved XML roundtrip")
tab.controls.sharedItemList.controls.gearBatch:Click(); confirm()
assert(#tab.itemOrderList==start+5 and summary:find("新增 0 件",1,true),summary)
main.userPath=dated
local button2=tab.controls.sharedItemList.controls.gearBatch
local popupCount=#main.popups
button2:Click()
local c=main.popups[1].controls
assert(#c.day.list==2 and c.day.list[1]=="2027-01-01" and c.day.list[2]=="2026-12-31","local dates")
runCallback("OnFrame")
assert(not launch.promptMsg,launch.promptMsg)
c.cancel:Click()
assert(#main.popups==popupCount,"cancel date")
button2:Click()
c=main.popups[1].controls
chosen={}
c.day:SetSel(2)
c.pick:Click()
assert(fromFolder==dated.."Gear/items/2026-12-31" and #main.popups==popupCount+1,"pick within date")
c.all:Click()
assert(#main.popups==popupCount and summary:find("可匯入 1 件",1,true),summary)
button2:Click()
main.popups[1].controls.all:Click()
assert(summary:find("可匯入 2 件",1,true) and #tab.itemOrderList==start+5,summary)
confirm()
assert(#tab.itemOrderList==start+5 and summary:find("新增 0 件",1,true),summary)
print("Save prompts, date selection, whole-day preview, TW/EN import, cancel, both lists, de-duplication and undo OK")
''')
lib.lua_close(L)

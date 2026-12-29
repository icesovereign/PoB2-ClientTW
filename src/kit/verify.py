"""Smoke-test the real packaged LuaJIT and every new tree row before publishing."""
from package_tw import *
from compile_tw import writecsv
import ctypes as ct,csv,itertools
os.chdir(DIST)
if not (DIST/'PoB2-ClientTW.exe').is_file():raise FileNotFoundError('Missing PoB runtime')
dllDir=os.add_dll_directory(str(DIST))
lib=ct.CDLL(str(DIST/'lua51.dll'))
lib.luaL_newstate.restype=ct.c_void_p
L=ct.c_void_p(lib.luaL_newstate())
lib.luaL_openlibs(L)
lib.lua_tolstring.restype=ct.c_char_p
def run(code):
    if lib.luaL_loadstring(L,code.encode()) or lib.lua_pcall(L,0,0,0):
        msg=lib.lua_tolstring(L,-1,None)
        raise RuntimeError(msg.decode('utf8','replace'))
def support(name):
    p=SRC/name
    if not p.is_file():p=HERE/'support'/name
    return p.read_text('utf8').removeprefix('#@\n')
def must(ok,msg):
    if not ok:raise ValueError(msg)
def q(s):return json.dumps(s,ensure_ascii=False)
def batch(cmds):
    for i in range(0,len(cmds),250):run('\n'.join(cmds[i:i+250]))
for name in ('Modules','Classes','ClientTW'):
    batch(['assert(loadfile('+q(p.relative_to(DIST).as_posix())+'))' for p in (DIST/name).rglob('*.lua')])
run('package.path="./lua/?.lua;./lua/?/init.lua;"..package.path; package.cpath="./?.dll;"..package.cpath; arg={}; io.read=function() end')
run(support('_SimpleGraphic.def.lua'))
wrapper=support('HeadlessWrapper.lua').replace('dofile("_SimpleGraphic.def.lua")','')
must('dofile("Launch.lua")' in wrapper,'Review upstream headless entry point')
run('function GetScriptPath() return "./isolated/smoke" end; GetRuntimePath=GetScriptPath')
run(wrapper.replace('dofile("Launch.lua")','dofile("Launch.lua"); function launch:CheckForUpdate() end'))
run('qaFont='+str(int(os.environ.get('TW_FONT','110'))))
run('''assert(not launch.promptMsg,launch.promptMsg);assert(build and ClientTW)
for _,v in ipairs({"TREE","SKILLS","ITEMS","CALCS","CONFIG","IMPORT","NOTES","COMPARE","PARTY"}) do
 build.viewMode=v
 runCallback("OnFrame");assert(not launch.promptMsg,launch.promptMsg)
end
assert(ClientTW.tags("Spell, Strike")=="法術，打擊")
assert(build.itemsTab.controls.sharedItemList.controls.gearBatch)
for ending,expected in pairs({["before exiting?"]="離開前",["before updating?"]="更新前",["now?"]="現在"}) do
 local text=ClientTW.text("^7This build has unsaved changes.\\nDo you want to save them "..ending)
 assert(text:find("尚未儲存") and text:find(expected) and not text:find("%a"),text)
end
for _,gem in pairs(data.gems) do
 if gem.name=="Soul Crystal: {0}" then assert(not ClientTW.gem(gem):find("{0}")) end
end
assert(ClientTW.weapons("One Hand Sword, Two Hand Mace")=="單手劍、雙手錘")
assert(ClientTW.text("Variant: Mings Heart 1 Big Range (88 variants)"):find("明恩的慧心"))
assert(not ClientTW.text("You take {0:+%}% of damage from Blocked Hits while Blocking"):find("{0"))
assert(ClientTW.text("Recovers 971 Mana instantly"):find("971 魔力"))
assert(ClientTW.text("Flask uptime: 31% average, 19% minimum"):find("31%%.-19%%"))
assert(not ClientTW.keyword("PrismaticRune",""):find("<"))
do
 local old,oldScale=DrawImage,GetScreenScale
 for _,scale in ipairs({1,1.25,1.5,1.75,2,2.25,2.5,1}) do
  GetScreenScale=function() return scale end
  for _,height in ipairs({14,16,20}) do
   local count=0
   local physical=math.floor(height*scale+0.5)
   local px=math.ceil((physical+physical%2)*qaFont*10/1448)
   DrawImage=function(tex,x,y,w,h,l,t,r,b)
    assert(tex and w>0 and h==w and l>=0 and t>=0 and r<1.0001 and b<1.0001)
    local function snapped(v) return math.abs(v*scale-math.floor(v*scale+0.5))<0.00001 end
    assert(snapped(x) and snapped(y),"Fractional glyph placement")
    assert(math.abs(w*scale-px-(px>32 and 6 or 4))<0.00001,"Unexpected UI scaling")
    count=count+1
   end
   DrawString(100.3,30.5,"CENTER_X",height,"VAR","^7匯入／^xDD0022匯出配置")
   assert(count==7,"RGBA draw count "..count)
  end
 end
 DrawImage,GetScreenScale=old,oldScale
end
assert(ClientTW.text("Ice Shot"):find("[\\194-\\244]"))
assert(ClientTW.text("+123 to maximum Life"):find("123"))
assert(ClientTW.text("Ice Shot^x60C060 (Active)"):find(ClientTW.text("Ice Shot"),1,true))
local tip=new("Tooltip"):Tooltip()
assert(tip:CheckForUpdate("hover") and not tip:CheckForUpdate("hover"))
local queued=#main.toastMessages
runCallback("OnKeyDown","F9")
runCallback("OnKeyDown","F9")
assert(tip:CheckForUpdate("hover") and not tip:CheckForUpdate("hover"))
assert(main.controls.forkLabel.label():find("English"))
runCallback("OnFrame")
assert(not launch.promptMsg,launch.promptMsg)
runCallback("OnKeyUp","F9")
assert(ClientTW.text("Ice Shot")=="Ice Shot")
assert(ClientTW.tags("Spell, Strike")=="Spell, Strike")
assert(ClientTW.variant("Damage As Cold")=="Damage As Cold")
runCallback("OnKeyDown","F9")
runCallback("OnKeyUp","F9")
assert(tip:CheckForUpdate("hover") and not tip:CheckForUpdate("hover"))
assert(main.controls.forkLabel.label():find("繁中") and #main.toastMessages==queued)
assert(ClientTW.enabled)
local g=build.skillsTab.gemSlots[1].nameSpec
g:PopulateGemList()
g.sortCache={canSupport={},dps={}}
for _,s in ipairs({"Ice Shot","Lightning Arrow","Arc"}) do
 g:BuildList(ClientTW.text(s))
 assert(not g.noMatches and g.gems[g.list[1]].name==s,"Gem search: "..s)
end
file=assert(io.open("report/stat-runtime.jsonl","w"))
json=require("dkjson")
function test(t)
 local out=ClientTW.nodeLines(t)
 assert(#out==#t)
 for i,s in ipairs(t) do
  local z=(s~=out[i] and out[i]) or ClientTW.stat(s) or ClientTW.tables.exact[s]
  local rendered=ClientTW.text(out[i])
  local source=z and "client" or (rendered==s and "unmatched" or "other")
  if rendered:find("@%d+@") then error(rendered) end
  file:write(json.encode({rendered,source}),"\\n")
 end
end''')
def rows(d):
    with (REPORT/(d+'.csv')).open(encoding='utf-8-sig',newline='') as f:return list(csv.reader(f))[1:]
stats=rows('node_stats')
batch(['test({'+','.join(q(r[1]) for r in items)+'})' for _,items in itertools.groupby(stats,key=lambda r:r[0])])
run('file:close()')
results=[json.loads(r) for r in (REPORT/'stat-runtime.jsonl').read_text('utf8').splitlines()]
must(len(results)==len(stats)>1000,'Tree layout changed')
writecsv('node_stats_result.csv',[['id','en','tw','source'],*[[r[0],r[1],*z] for r,z in zip(stats,results)]])
counts=Counter(r[1] for r in results)
must(counts['client']/len(results)>.95,'Tree coverage regression')
summary=json.loads((REPORT/'coverage.json').read_text('utf8'))
must((DIST/'LaunchServer.lua').read_text('utf8')==localize_auth((SRC/'LaunchServer.lua').read_text('utf8')),'Authorization helper differs from upstream')
run('''do
    local sub,open,openURL,clipboard=LaunchSubScript,io.open,OpenURL,Copy
    local calls=0
    function OpenURL() error("Unexpected browser launch") end
    function Copy() error("Unexpected clipboard access") end
    local socket=require("socket")
    assert(type(socket.tcp4)=="function")
    local file=assert(open("LaunchServer.lua","r"))
    local expected=file:read("*a");file:close()
    assert(loadstring(expected))
    function LaunchSubScript(script)
        assert(script==expected)
        calls=calls+1
        return -9801
    end
    local api=new("PoEAPI"):PoEAPI()
    api:FetchAuthToken(function() error("Unexpected completion") end)
    assert(calls==1 and launch.subScripts[-9801].callback)
    launch.subScripts[-9801]=nil
    io.open=function(name,...) if name~="LaunchServer.lua" then return open(name,...) end end
    local err
    assert(api:FetchAuthToken(function(_,msg) err=msg end)==false)
    assert(calls==1 and err and err:find("helper missing",1,true))
    LaunchSubScript,io.open,OpenURL,Copy=sub,open,openURL,clipboard
end''')
summary['auth_helper']='localized HTML + socket + stubbed launch + missing-file handling OK'
from audit_ui import scan,scan_calculations,scan_generated
summary['ui']=scan(SRC,REPORT,run)
summary['node_stats']=dict(counts)
run('savedOverrides=ClientTW.tables.override;ClientTW.tables.override={};ClientTW.clear()')
summary['calculations']=scan_calculations(SRC,REPORT,run)
summary['generated']=scan_generated(REPORT,run)
run(r'''do
 local tab=build.calcsTab
 local actor=tab.calcsEnv.player
 local panel=new("CalcBreakdownControl"):CalcBreakdownControl(tab)
 local lines={"2017 ^8(used pool)","= 2017 ^8maximum survivable enemy damage",
     "\t495 "..colorCodes.ES.."Energy Shield ^7(0 remaining)",
     "\t1431 "..colorCodes.LIFE.."Life ^7(0 remaining)",
     "\t91 "..colorCodes.WARD.."Runic Ward ^7(0 remaining)",
     "563 ^8(base)","x 1.05 ^8(increased/reduced)","x 1.20 ^8(more/less)",
     "= 2541 ^8maximum survivable enemy damage (approximate)",
     "\t310 "..colorCodes.MANA.."Mana ^7(1234 remaining)"}
 lines.colList={{key="value",label="Value"},{key="pool",label="Pool"}}
 lines.rowList={{value="1431",pool="2017"}}
 actor.breakdown.QAExample=lines
 local oldDraw=ClientTW.rawDraw
 local enabled,sep,dec=main.showThousandsSeparators,main.thousandsSeparator,main.decimalSeparator
 main.showThousandsSeparators,main.thousandsSeparator,main.decimalSeparator=true,",","."
 local view={x=0,y=0,width=1920,height=1080}
 local source={{breakdown="QAExample"},x=40,y=5,width=80}
 local function render()
    local seen={}
    ClientTW.rawDraw=function(x,y,align,size,font,s)
        if type(s)=="string" then seen[#seen+1]=s end
    end
    panel:Draw(view)
    return table.concat(seen,"\n")
 end
 panel:SetBreakdownData(source,true,"player")
 local text=render()
 for _,s in ipairs({"2,017 ^8（消耗的資源總量）","= 2,017 ^8可承受的敵人最大傷害",
     "495 "..colorCodes.ES.."能量護盾 ^7（剩餘 0）","1,431 "..colorCodes.LIFE.."生命 ^7（剩餘 0）",
     "91 "..colorCodes.WARD.."符文保護 ^7（剩餘 0）","x 1.05 ^8（增加／減少）","x 1.20 ^8（更多／更少）",
     "2,541 ^8可承受的敵人最大傷害（估計值）","魔力 ^7（剩餘 1,234）","數值","資源總量"}) do
    assert(text:find(s,1,true),s.."\n"..text)
 end
 runCallback("OnKeyDown","F9")
 runCallback("OnKeyUp","F9")
 local en=render()
 assert(en:find("2,017 ^8(used pool)",1,true) and en:find("Value",1,true),en)
 runCallback("OnKeyDown","F9")
 runCallback("OnKeyUp","F9")
 assert(render()==text and lines[1]=="2017 ^8(used pool)")
 main.thousandsSeparator,main.decimalSeparator=".",","
 local alt=render()
 assert(alt:find("2.017 ^8（消耗的資源總量）",1,true) and alt:find("1,05 ^8（增加／減少）",1,true),alt)
 main.showThousandsSeparators=false
 assert(render():find("2017 ^8（消耗的資源總量）",1,true))
 ClientTW.rawDraw=oldDraw
 main.showThousandsSeparators,main.thousandsSeparator,main.decimalSeparator=enabled,sep,dec
 actor.breakdown.QAExample=nil
end''')
run(r'''do
 local text=ClientTW.text
 local league="HC Conquerors of Wraeclast"
 local chars={lastCharList={{name="A",class="Witch",league=league,level=53},
     {name="B",class="Witch",league="Standard",level=10}},controls={charSelect={list={}}}}
 build.importTab.BuildCharacterList(chars,nil)
 local detail=text(chars.controls.charSelect.list[1].detail)
 assert(detail:find("等級 53",1,true),detail)
 if ClientTW.tables.league["conquerors of wraeclast"] then
    assert(text(league):find("專家",1,true) and not text(league):find("自力",1,true),text(league))
    assert(detail:find(text(league),1,true),detail)
    assert(text("HC SSF Conquerors of Wraeclast")==text("SSF "..league))
 end
 assert(text("HC Private League")=="HC Private League")
 assert(text("HC SSF")==text("SSF Hardcore"))
 build.importTab.BuildCharacterList(chars,league)
 assert(#chars.controls.charSelect.list==1 and chars.controls.charSelect.list[1].char.league==league)
 local tip=new("Tooltip"):Tooltip()
 tip:AddLine(14,"^762 points gained from unallocating these nodes")
 assert(tip.lines[1].text=="^7取消配置這些天賦可取回 62 點",tip.lines[1].text)
 for _,amount in ipairs({"75,330","1.250.000","75 330","500"}) do
    for _,target in ipairs({"this node","these nodes"}) do
        local raw="^xFFD700"..amount.." Gold ^7required to unallocate "..target
        tip:AddLine(14,raw)
        local line=tip.lines[#tip.lines].text
        local expected=target=="this node" and "此天賦" or "這些天賦"
        assert(line=="^7取消配置"..expected.."需要 ^xFFD700"..amount.." 金幣^7",line)
        assert(text(line)==line,line)
    end
 end
 local report=build.treeTab.controls.powerReportList
 report:SetReport({label="Offence/Defence"},nil)
 local label=text(report.label)
 assert(label:find("不支援「攻擊／防禦」",1,true) and label:find("下拉選單",1,true),label)
 assert(report:GetColumnProperty(report.colList[4],"label")=="點數")
 runCallback("OnKeyDown","F9")
 runCallback("OnKeyUp","F9")
 assert(text(league)==league and text(report.label)==report.label)
 assert(report:GetColumnProperty(report.colList[4],"label")=="Points")
 runCallback("OnKeyDown","F9")
 runCallback("OnKeyUp","F9")
 assert(text(report.label)==label)
end''')
for d,minimum in [('nodes',2000),('classes',20),('gems',500),('bases',700),('uniques',200),('descriptions',500)]:
    data=rows(d)
    actual=sum(r[3] in ('id','class','node','skill','base','unique','desc') for r in data)
    must(len(data)>=minimum and actual/len(data)>.97,'Review '+d+' schema or coverage')
    if d=='gems':
        batch(['assert(ClientTW.gem({id='+q(i)+',name='+q(s)+'})=='+q(z)+','+q(s)+')' for i,s,z,t in data if z and t=='id'])
    if d=='nodes':
        batch(['assert(ClientTW.node({id='+q(i)+',dn='+q(s)+'})=='+q(z)+','+q(i)+')' for i,s,z,t in data if z and t=='id'])
    if d=='uniques':
        batch(['assert(ClientTW.tables.unique['+q(s)+']=='+q(z)+','+q(s)+')' for i,s,z,t in data if z and t=='unique'])
run('ClientTW.tables.override=savedOverrides;ClientTW.clear()')
run((HERE/'audit.lua').read_text('utf8'))
from audit import audit
summary['unique_tips']=tips=audit(REPORT)
must(tips['items']>=len(rows('uniques'))*.95 and tips['tooltips']==2*tips['items'],'Missing unique tooltips')
must(tips['lines'].get('lore',0)>500 and tips['lines'].get('mod',0)>2000,'Tooltip content missing')
must(tips['flagged_items']<tips['items']*.1,'Check report/unique-review.csv before publishing')
# Last UI fixture uses a disposable build, never open a saved character.
run(r'''do
 newBuild()
 ClientTW.tables.override={}
 ClientTW.clear()
 local text=ClientTW.text
 local list=build.itemsTab.controls.sharedItemList
 local name="Radius Jewel, Time-Lost Emerald"
 list:OnSelDelete(1,{name=name})
 local expected="確定要從共用物品清單移除「範圍珠寶，時迭綠寶石」嗎？"
 local found=false
 for _,c in pairs(main.popups[1].controls) do
    if type(c.label)=="string" and text(c.label)==expected then found=true end
 end
 main:ClosePopup()
 assert(found,expected)
 assert(text("Are you sure you want to delete 'QA's Test'?")=="確定要刪除「QA's Test」嗎？")
 assert(text("Affix: Tier 3 (of the Fox)"):find("狐狸",1,true))
 assert(text("Tags: cold_resistance, elemental_resistance")=="標籤：冰冷抗性，元素抗性")
 assert(text("Level: 2 to 5")=="等級：2 至 5")
 assert(text("Active Skill #2's Main Minion Skill:")=="主動技能 #2 的主要召喚物技能：")
 assert(ClientTW.breakdown("+9 base Elemental Resist")=="+9 基礎元素抗性")
 local ring=new("Item"):Item("Rarity: RARE\nDoom Eye\nTwo-Stone Ring\n+9% to all Elemental Resistances\n+24% to Cold Resistance")
 build.itemsTab:AddItem(ring)
 build.viewMode="CALCS"
 build.buildFlag=true
 runCallback("OnFrame")
 runCallback("OnFrame")
 assert(not launch.promptMsg,launch.promptMsg)
 local panel=new("CalcBreakdownControl"):CalcBreakdownControl(build.calcsTab)
 panel:SetBreakdownData({{modName={"ColdResist","ElementalResist"}},x=30,y=1,width=160},true,"player")
 local old=ClientTW.rawDraw
 local function draw()
    local rows={}
    ClientTW.rawDraw=function(x,y,align,size,font,s) rows[#rows+1]=s end
    panel:Draw({x=0,y=0,width=1920,height=1080})
    ClientTW.rawDraw=old
    return table.concat(rows,"|")
 end
 local tw=draw()
 assert(tw:find("+9 基礎值|^7元素抗性",1,true) and tw:find("+24 基礎值|^7冰冷抗性",1,true),tw)
 runCallback("OnKeyDown","F9")
 runCallback("OnKeyUp","F9")
 assert(draw():find("Elemental Resist",1,true))
 runCallback("OnKeyDown","F9")
 runCallback("OnKeyUp","F9")
 assert(draw()==tw)
 ClientTW.tables.override=savedOverrides
 ClientTW.clear()
end''')
summary['font_percent']=int(os.environ.get('TW_FONT','110'))
from baseline import check
face=json.loads((DIST/'SimpleGraphic/Fonts/UnicodeFallback.tgf').read_text('utf8'))['fonts'][0]['file']
must(face in ('ClientTW-Game.ttf','ClientTW-Fallback.otf'),'Bad font path')
summary['font_file']=face
atlas_dir=DIST/'SimpleGraphic/Fonts/ClientTW'
chars=(atlas_dir/'index.txt').read_text('utf8')
summary['transparent_glyphs']=len(chars)
must(len(set(chars))==len(chars)>10000 and set('匯入／匯出配置')<=set(chars),'Missing glyphs')
import math
common=(atlas_dir/'ui.txt').read_text('utf8')
must(set('匯入／匯出配置天賦樹技能物品暴擊傷害')<=set(common)<=set(chars),'Missing UI glyphs')
summary['ui_glyphs']=len(common)
for size in range(8,43):
    with (atlas_dir/f'ui{size}.png').open('rb') as stream:
        header=stream.read(26)
        side=math.ceil(math.sqrt(len(common)))*(size+(6 if size>32 else 4))
        must(header[25]==6 and struct.unpack('>II',header[16:24])==(side,side),'Incorrect UI texture')
for page in range((len(chars)+7055)//7056):
    with (atlas_dir/f'page{page}.png').open('rb') as stream:
        header=stream.read(26)
        must(header[12:16]==b'IHDR' and header[25]==6,'Non-RGBA glyphs')
summary['font_ascender']=check(DIST/'SimpleGraphic/Fonts'/face,summary['font_percent'])
must(json.loads((DIST/'SimpleGraphic/Fonts/UnicodeFallback.tgf').read_text('utf8'))['fonts'][0]['scale']==summary['font_percent']/100,'Font scale mismatch')
lib.lua_close(L)
summary.update(tree=LATEST,smoke='OK')
(REPORT/'checks.json').write_text(json.dumps(summary,indent=2,ensure_ascii=False),'utf8')
print('Smoke OK',summary)

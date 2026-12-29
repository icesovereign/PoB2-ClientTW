"""Inspect PoB's literal control and option labels against the actual Lua renderer."""
import re,json,sys,csv
from pathlib import Path
from audit import plain,english
def labels(src):
    found={}
    for file in [src/'Launch.lua',*sorted((src/'Modules').glob('*.lua')),*sorted((src/'Classes').glob('*.lua'))]:
        for row in file.read_text('utf8').splitlines():
            row=row.strip()
            if row.startswith('--'):continue
            for s in re.findall(r'(?:\b(?:label|section|tooltipText|charImportStatus|title|prompt|placeholder|header|buttonLabel|emptyText)\s*=\s*(?:colorCodes\.\w+\s*\.\.\s*)?|:\w+Control\(\{[^}]*\},\s*\{[^}]*\},\s*|:Open\w*Popup\(\s*|:AddLine\(\w+,\s*(?:colorCodes\.\w+\s*\.\.\s*)?)"([^"\\]+)"',row):
                if english(plain(s)) and len(s)<190 and not re.search(r'%[dsf]',s):
                    found.setdefault(s,file.stem)
    return list(found.items())
def scan(src,report,run):
    data=labels(src)
    run('uiout=assert(io.open("report/ui-results.jsonl","w"));uijson=require("dkjson")')
    for start in range(0,len(data),120):
        run('\n'.join('uiout:write(uijson.encode(ClientTW.text('+json.dumps(k,ensure_ascii=False)+')),"\\n")' for k,f in data[start:start+120]))
    run('uiout:close()')
    output=[json.loads(line) for line in (report/'ui-results.jsonl').read_text('utf8').splitlines()]
    if len(data)!=len(output):raise ValueError('UI report row mismatch')
    rows=[]
    for (s,srcname),z in zip(data,output):
        if english(plain(z)):rows.append((srcname,plain(s),plain(z)))
    with (report/'ui-review.csv').open('w',encoding='utf-8-sig',newline='') as f:
        csv.writer(f).writerows([['module','text','display'],*rows])
    return {'checked':len(data),'review':len(rows)}
def scan_generated(report,run):
    # Inspect generated names independently of the selected character.
    run(r'''do
 local out=assert(io.open("report/generated-results.jsonl","w"))
 local seen={}
 local function emit(area,s,z)
    local id=area.."\t"..s
    if seen[id] then return end
    seen[id]=true
    out:write(uijson.encode({area,s,ClientTW.text(z or s)}),"\n")
 end
 local panel=new("CalcBreakdownControl"):CalcBreakdownControl(build.calcsTab)
 local function cell(key,s) emit(key,s,ClientTW.calcCell(key,s)) end
 local function modName(name) cell("name",panel:FormatModName(name)) end
 local walked={}
 local function visit(t)
    if type(t)~="table" or walked[t] then return end
    walked[t]=true
    if type(t.modName)=="string" then modName(t.modName)
    elseif type(t.modName)=="table" then
        for _,name in ipairs(t.modName) do modName(name) end
    end
    for _,entry in pairs(t) do visit(entry) end
 end
 visit(LoadModule("Modules/CalcSections"))
 for k in pairs(SkillType or {}) do
    if type(k)=="string" then cell("tags","Skill type: "..panel:FormatModName(k)) end
 end
 for _,flags in ipairs({ModFlag,KeywordFlag}) do
    for k in pairs(flags) do if type(k)=="string" then cell("flags",k) end end
 end
 local function inspect(list)
    for _,m in ipairs(list or {}) do
        if m.name and type(m.value)=="number" then modName(m.name) end
    end
 end
 for _,node in pairs(build.spec.nodes) do inspect(node.modList) end
 local affixes={}
 for _,db in ipairs({main.rareDB,main.uniqueDB}) do
    for _,item in pairs(db.list) do
        inspect(item.baseModList)
        for id,m in pairs(item.affixes or {}) do
            if not affixes[id] and type(m)=="table" and m.affix and m[1] then
                affixes[id]=true
                if m.affix~="" then emit("affix","Affix: "..m.affix) end
                local label=table.concat(m,"/"):gsub("%(%-?[%d%.]+%-%-?[%d%.]+%)","#"):gsub("%-?%d+%.?%d*","#")
                if label:find("#",1,true) then ClientTW.registerTier(label,m);emit("tier",label) end
                if m.modTags and #m.modTags>0 then emit("modTags","Tags: "..table.concat(m.modTags,", ")) end
            end
        end
    end
 end
 for _,db in ipairs({build.itemsTab.controls.uniqueDB,build.itemsTab.controls.rareDB}) do
    for _,key in ipairs({"type","sort"}) do
        for _,v in ipairs(db.controls[key] and db.controls[key].list or {}) do
            local s=type(v)=="table" and v.label or v
            if type(s)=="string" then emit("itemDB",s) end
        end
    end
 end
 out:close()
end''')
    totals,rows={},[]
    for line in (report/'generated-results.jsonl').read_text('utf8').splitlines():
        area,s,z=json.loads(line)
        totals[area]=totals.get(area,0)+1
        if not plain(z) or english(plain(z)) or re.search(r'@\d+@',z) or (area=='tier' and s.count('#')!=z.count('#')):
            rows.append([area,s,z])
    with (report/'generated-review.csv').open('w',encoding='utf-8-sig',newline='') as f:
        csv.writer(f).writerows([['source','text','display'],*rows])
    return {'checked':sum(totals.values()),'by_area':totals,'review':len(rows)}

def scan_calculations(src,report,run):
    # Include formulas that are absent on a new character.
    samples={}
    # A few concatenated labels use a resource, damage type or condition
    # supplied by the active skill. Exercise both common and uncommon values.
    for stat in ('Mana','Life','Energy Shield','Spirit','Rage','ES','Runic Ward','Soul','Mana/s','Life/s','ES/s','Runic Ward/s'):
        for prefix in ('base','additional','increased/reduced','more/less','total'):
            samples[f'1.05 ^8({prefix} {stat} cost)']='cost'
        samples[f'2017 ^8({stat} cost efficiency)']='cost'
        if stat in ('Mana','Life','Energy Shield','Runic Ward'):
            samples[f'\t1431 ^xE05030{stat} ^7(1234 remaining)']='resource'
    for effect in ('Poison','Bleed','Ignite','Shock'):
        samples[f'Total base DPS per {effect}:']='ailment'
        samples[f'Average DPS for all {effect}s:']='ailment'
    for attribute in ('Strength','Dexterity','Intelligence'):
        samples[f'1 ^xE05030{attribute} Support Gems']='requirements'
    samples['^x5CF0BBIf hitting constantly, your average strongest ailment currently achieves ^750.00%^x5CF0BB of its max damage']='ailment'
    for stat in ('Physical','Fire','Cold','Lightning','Chaos'):
        samples[f"You can't deal {stat} damage"]='damage'
        for suffix in ('Damage','damage taken','damage reduction','Guard charge','Aegis charge'):
            samples[f'2017 ^8({stat} {suffix})']='damage'
    for event in ('Critical Hit','Block','Elemental Ailment','melee Hit','Charm Charge','dodge roll metre'):
        for label in ('base Energy per {}','{}s per second','Energy per {}, rounded down to 0.01'):
            samples['1.05 ^8('+label.format(event)+')']='trigger'
    for suffix in ('',' (approximate)'):
        samples['= 2017 ^8maximum survivable enemy damage'+suffix]='maximum hit'
    for file in sorted((src/'Modules').glob('Calc*.lua')):
        for line in file.read_text('utf8').splitlines():
            if line.lstrip().startswith('--'):continue
            for s in re.findall(r'"([^"]*\^8[^"]*)"',line):
                # Fragments concatenated with skill names need a live example.
                if '%s' in s or s.rstrip().endswith(('^8','^7')) or s.count('(')>s.count(')')+1:continue
                if s.endswith(' '):continue
                def sample(m):
                    token=m[0]
                    if token=='%%':return '%'
                    return '1.05' if token[-1]=='f' else '2017'
                s=re.sub(r'%%|%[-+.0-9]*[dfg]',sample,s).replace(r'\n','\n').replace(r'\t','\t')
                if english(plain(s)):samples.setdefault(s,file.stem)
    run(r'''qaCalcOut=assert(io.open("report/calc-results.jsonl","w"))
function qaCalc(key,s,source)
 if type(s)~="string" then return end
 local value=source=='table' and ClientTW.text(s) or ClientTW.text((formatNumSep(ClientTW.breakdown(s))))
 qaCalcOut:write(uijson.encode({source,key,s,value}),"\n")
end
for k,t in pairs(build.calcsTab.calcsEnv.player.breakdown) do
 if type(t)=="table" then
    for _,s in ipairs(t) do qaCalc(k,s,"character") end
    qaCalc(k,t.label,"character")
    qaCalc(k,t.footer,"character")
    for _,c in ipairs(t.colList or {}) do
        qaCalc(k,c.label,"character")
        for _,row in ipairs(t.rowList or {}) do
            local v=row[c.key]
            if type(v)=="string" and v:find("%a%a") then
                qaCalc(k,ClientTW.calcCell(c.key,v),"table")
            end
        end
    end
 end
end''')
    items=list(samples.items())
    for start in range(0,len(items),100):
        run('\n'.join('qaCalc('+json.dumps(module)+','+json.dumps(s,ensure_ascii=False)+',"formula")'
                      for s,module in items[start:start+100]))
    run('qaCalcOut:close();qaCalcOut=nil;qaCalc=nil')
    rows=[];observed=set()
    for line in (report/'calc-results.jsonl').read_text('utf8').splitlines():
        source,key,s,value=json.loads(line)
        if (source,s) in observed:continue
        observed.add((source,s))
        if english(plain(value)) or re.search(r'@\d+@',value):
            rows.append((source,key,s,value))
    with (report/'calc-review.csv').open('w',encoding='utf-8-sig',newline='') as f:
        csv.writer(f).writerows([['source','stat','text','display'],*rows])
    return {'character':len(observed)-len(samples),'formulas':len(samples),'review':len(rows)}
if __name__=='__main__':
    from tables import SRC
    from collections import Counter
    import ctypes as ct,os
    root=Path.cwd().parent/'PoB2-ClientTW';os.chdir(root)
    dll=os.add_dll_directory(str(root))
    lib=ct.CDLL(str(root/'lua51.dll'))
    lib.luaL_newstate.restype=ct.c_void_p
    L=ct.c_void_p(lib.luaL_newstate());lib.luaL_openlibs(L);lib.lua_tolstring.restype=ct.c_char_p
    def run(s):
        if lib.luaL_loadstring(L,s.encode()) or lib.lua_pcall(L,0,0,0):raise RuntimeError(lib.lua_tolstring(L,-1,None))
    run('package.path="./lua/?.lua;"..package.path;function LoadModule(name) return dofile(name..".lua") end;ClientTW=LoadModule("Modules/ClientTW")')
    print(scan(SRC,root/'report',run))
    lib.lua_close(L)
    miss=list(csv.reader((root/'report/ui-review.csv').open(encoding='utf-8-sig')))[1:]
    print(Counter(r[0] for r in miss).most_common(18))

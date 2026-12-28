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

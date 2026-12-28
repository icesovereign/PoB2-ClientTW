from tables import *
from functools import lru_cache
def write(f,*args):
    print(json.dumps(args,ensure_ascii=False),file=f)
def collect():
    counts=Counter()
    with (CACHE/'pairs.jsonl').open('w',encoding='utf8') as f:
        for path in sorted(TW.glob('*.datc64')):
            a,b,cols=pair(path); name=path.stem
            counts[name]=0
            ident=next((i for i,k in cols.items() if k=='Id'),None)
            for j in range(a.n):
                key=str(j) if ident is None else a.get(j,ident)
                if ident!=None and key!=b.get(j,ident):continue
                for k,v in cols.items():
                    if k==ident:continue
                    s=a.get(j,k); z=b.get(j,k)
                    if not s or not z or s==z or not re.search('[a-zA-Z]',s) or not re.search('[\u3400-\u9fff]',z):continue
                    if '\0' in s+z or '[DNT' in s:continue
                    if name=='passiveskills':key=a.get(j,0)+'|'+str(struct.unpack_from('<H',a.b,4+j*a.width+48)[0])
                    write(f,name,v or '@'+str(k),key,s,z)
                    counts[name]+=1
    print('Tables',len(counts),'pairs',sum(counts.values()),'zero:',[k for k,v in counts.items() if not v])
    (REPORT/'tables.json').write_text(json.dumps(counts,indent=2),'utf8')
    counts=Counter()
    with (CACHE/'stats.jsonl').open('w',encoding='utf8') as f:
        folder=CACHE/'data'/'statdescriptions'
        for csd in sorted(folder.rglob('*.csd')):
            counts['files']+=1
            chunk=csd.read_text('utf-16-le').lstrip('\ufeff')
            for block in re.split(r'(?m)^[ \t]*(?:handed_)?description\b[^\n]*\n',chunk)[1:]:
                parts=re.split(r'(?m)^\s*lang "([^"]+)"',block)
                if 'Traditional Chinese' not in parts:continue
                en=parts[0];zh=parts[parts.index('Traditional Chinese')+1]
                key=' '.join(en.strip().splitlines()[0].split()[1:])
                def lines(part):
                    rows=defaultdict(list)
                    for c,t,fmt in re.findall(r'(?m)^[ \t]*([#0-9|! \t\w-]+?)\s+"((?:[^"\\\n]|\\.)*)"(.*)$',part):
                        c=' '.join(c.split())
                        if c.startswith('lang') or 'table_only' in c:continue
                        rows[c].append((t,' '.join(fmt.replace('canonical_line','').split())))
                    return rows
                l=lines(en);r=lines(zh)
                for c,vals in l.items():
                    for i,(s,fmt) in enumerate(vals):
                        counts['english']+=1
                        if i>=len(r[c]): counts['different condition']+=1;continue
                        z,fmt2=r[c][i]
                        if fmt!=fmt2: counts['different formatting']+=1;continue
                        if not re.search('[\u3400-\u9fff]',z):continue
                        counts['aligned']+=1
                        write(f,csd.relative_to(folder).as_posix(),key,c,s,z)
    print(counts)
    (REPORT/'csd.json').write_text(json.dumps(counts,indent=2),'utf8')
if __name__=='__main__':collect()

from tables import *
import csv,unicodedata
from functools import lru_cache
OUT=Path(os.environ.get('TW_DICT',HERE/'compiled'))
OUT.mkdir(exist_ok=True)
def lua(s):
    return json.dumps(s,ensure_ascii=False).replace(r'\u001b',r'\027')
def emit(name,d):
    with (OUT/(name+'.lua')).open('w',encoding='utf8') as f:
        print('local t = {}',file=f)
        for i,(k,v) in enumerate(sorted(d.items())):
            if i%3500==0:print(';(function()',file=f)
            print('t['+lua(k)+']='+lua(v),file=f)
            if i%3500==3499 or i==len(d)-1:print('end)()',file=f)
        print('return t',file=f)
def read(name):
    with (CACHE/(name+'.jsonl')).open(encoding='utf8') as f:
        for line in f:yield json.loads(line)
_keyword_labels={}
def _link(m):
    term=m[1]
    if '|' in term:return term.rsplit('|',1)[-1]
    # Several client strings omit the separator, e.g. [Totem圖騰].
    return re.sub(r'^[A-Za-z]+(?=[\u3400-\u9fff])','',term)
def clean(s):
    s=s.replace('<<support_context_attack>>','Attack' if not zh(s) else '攻擊').replace('<<support_context_spell>>','Spell' if not zh(s) else '法術')
    tw=zh(s)
    s=re.sub(r'<<[a-zA-Z0-9_]+>>','',s)
    while True:
        s,n=re.subn(r'<[a-zA-Z_/][^<>]*>\{([^{}]*)\}',r'\1',s)
        if not n:break
    s=re.sub(r'<[a-zA-Z_/][^<>]*>', '',s)
    if tw:
        s=re.sub(r'\[([A-Za-z]+)\]',lambda m:_keyword_labels.get(m[1],m[0]),s)
    while True:
        s,n=re.subn(r'\[([^\[\]\r\n]+)\]',_link,s)
        if not n:break
    if tw:
        s=re.sub(r'\[[A-Za-z]+\|','',s)
        s=re.sub(r'[A-Za-z]+\|([^\[\]\r\n]+)\]',r'\1',s)
        s=s.replace('Chill持續時間','冰緩持續時間').replace('Slow強度','緩速強度')
    s=s.replace('\r','').replace('\\n','\n').replace('\\b','').replace('\ufeff','').replace('\xa0',' ').replace('\u200b','')
    s=s.replace('%%','%').replace('\\"','"')
    return s.strip()
def key(s):
    s=re.sub(r'[‐‑‒–—―−]','-',clean(s)).replace('’',"'").replace('‘',"'").replace('•','')
    return ' '.join(s.replace('í','i').replace('ó','o').split())
def zh(s):
    return bool(re.search('[\u3400-\u9fff]',s))
def lines(s,z):
    yield key(s),clean(z)
    a=clean(s).split('\n');b=clean(z).split('\n')
    if len(a)==len(b)>1:
        for x,y in zip(a,b):
            if key(x) and zh(y):yield key(x),y.strip()
def dictonly(s):
    return not any(x in s for x in ['\x00','\x01','\x02','\x03','\x04','\x05','\x06','\x07','\x08','\x0b','\x0c','\x0e','\x0f'])
def loadold(name):
    raw=(I18N/'src/Data/Lang/zh_TW'/(name+'.lua')).read_text('utf8')
    for a,b in re.findall(r'^\s*\[(".*?")\] = (".*"),$',raw,re.M):
        try:s,z=json.loads(a),json.loads(b)
        except ValueError:continue
        if s.strip() and zh(z):yield s.strip(),z.strip()
def writecsv(path,rows):
    with (REPORT/path).open('w',encoding='utf-8-sig',newline='') as f:
        csv.writer(f).writerows(rows)
# Extract an equivalent pattern from PoB's formatted numbers, preserving signs,
# ranges, value order and constants. Don't infer changed game mechanics.
ph=re.compile(r'{(\d*)(?::[+-]?d?)?}')
num=r'[+-]?(?:\(-?\d+(?:\.\d+)?--?\d+(?:\.\d+)?\)|\d+(?:\.\d+)?)'
token=re.compile(ph.pattern+'|'+num)
def template(s,z):
    s=s.replace('+{','{').replace('-{','{')
    z=z.replace('+{','{').replace('-{','{')
    ids={};const=[];i=0
    def en(m):
        nonlocal i
        i+=1
        if m[1]!=None:ids[m[1] or '0']=i
        else:const.append(str(i)+'='+m[0])
        return '#'
    def tw(m):
        return '@'+str(ids.get(m[1] or '0',0))+'@'
    k=token.sub(en,s); val=ph.sub(tw,z)
    if '@0@' in val or set(ids)!=set((x or '0') for x in ph.findall(z)):return
    guard=';'.join(const)
    return k,guard,val
def client_terms():
    domains=defaultdict(dict); mapped=defaultdict(dict)
    a,b,_=pair(TW/'words.datc64')
    for j in range(a.n):
        slot=struct.unpack_from('<i',a.b,4+a.width*j)[0]
        if slot in (1,2):
            en,tw=a.get(j,48).strip(),b.get(j,48).strip()
            if en and zh(tw):domains['rare'+str(slot)][en]=tw
    ambiguity=defaultdict(lambda:defaultdict(Counter))
    treeID={};baseID={};keywords={}
    def add(d,s,z,p=1):
        if not s or not z or not zh(z) or not dictonly(s+z) or len(s)>5000:return
        if not re.search('[a-zA-Z]',s):return
        if s not in mapped[d] or p>mapped[d][s]:
            mapped[d][s]=p;ambiguity[d][s].clear()
        if p==mapped[d][s]:ambiguity[d][s][z]+=1
    fields={'characters':'class','ascendancy':'class','keywordpopups':'keywords','gemtags':'tag','itemclasses':'tag','supportgemfamily':'skill','grantedeffectlabels':'skill','monstervarieties':'monster','activeskills':'skill','gemeffects':'skill','passiveskills':'node','baseitemtypes':'base','words':'unique','flavourtext':'flavour','clientstrings':'client','clientstrings2':'client','mods':'affix','buffdefinitions':'buff','alternatepassiveskills':'node','shapeshiftforms':'skill','costtypes':'tag','skillgemsforuniquestat':'skill','soulcoretypes':'tag','currencyitems':'flavour','characterpanelstats':'panel','characterpaneltabs':'panel','characterpaneldescriptionmodes':'panel','endgamemaps':'world','worldareas':'world','npcs':'world','leaguenames':'world','passivekeystonelist':'node','uniquestashtypes':'unique','skillgemsearchterms':'tag','passiveskillstatcategories':'tag'}
    variants=defaultdict(lambda:defaultdict(Counter));flags=[]
    _keyword_labels.clear()
    _keyword_labels.update({ident:clean(b) for n,col,ident,a,b in read('pairs')
        if n=='keywordpopups' and col=='Name' and zh(b)})
    for n,col,id,a,b in read('pairs'):
        if n=='keywordpopups' and col=='Description' and zh(b) and dictonly(b):
            domains['popup'][id]=clean(b)
        if (col=='FlavourText' or n=='flavourtext' and col=='Text') and zh(b) and dictonly(b):
            domains['story'][key(a)]=clean(b)
        if n=='flavourtext' and col=='Text' and zh(b) and dictonly(b):
            domains['lore'][id]=clean(b)
        if n=='origin' and col=='Format' and '{0}' in b:domains['origin'][id]=clean(b)
        if n=='affinities' and col=='Name':add('tag',key(a),clean(b))
        if n=='leaguenames' and col=='Name1':domains['league'][key(a).lower()]=clean(b)
        if n=='itemclasses' and col=='@8' and a.endswith('s'):
            domains['itemtype'][key(a[:-1])]=clean(b)
        if n not in fields:continue
        if n in ('clientstrings','clientstrings2') and col=='Text' and id.startswith(('ItemDisplay','Gem','Skill','CharacterPanel','Passive','ItemStats')):
            en,tw=key(a),clean(b)
            if ph.search(en) and not re.search('[{}]',ph.sub('',en+tw)) and re.search('[a-zA-Z]{3}',en):
                t=template(en,tw)
                if t:
                    variants[t[0]][t[1]][t[2]]+=1
                    if id=='PassiveNodeGrantsPassivePoints':variants[t[0].removesuffix('s')][t[1]][t[2]]+=1
        d=fields[n]
        if n=='passiveskills' and col=='Name':
            sid,nid=id.rsplit('|',1)
            treeID[sid]=(key(a),clean(b),nid)
            domains['nodeID'][nid+'|'+key(a)]=clean(b)
        if n=='baseitemtypes' and col=='Name':
            baseID[id]=(key(a),clean(b))
            domains['baseID'][id]=clean(b)
            if '/Gem' in id:d='skill'
        if n=='keywordpopups' and col=='Name':keywords[id]=clean(b)
        if col in ('Description','ShortDescription','FlavourText','Flavour'):d='desc'
        p=5 if n in ('baseitemtypes','passiveskills','words') else (3 if col in ('Name','DisplayName','Text','Description') else 1)
        if n=='itemclasses' and col!='@8':continue
        if n=='activeskills' and col not in ('DisplayName','Description','ShortDescription'):continue
        if n=='words' and col!='Text2':continue
        if n in ('monstervarieties','mods') and col!='Name':continue
        for s,z in lines(a,b):
            if d=='skill' and '{0}' in s and '{0}' in z:add('skill',s,z,p)
            if '{' in s+z or '}' in z:continue
            add(d,s,z,p)
    domains['keywordID']=keywords
    def numbers_ok(s,z):
        # English "per", "an additional" etc. often become an explicit 1 in Chinese.
        raw=ph.sub('',s)
        for word,i in [('eight','8'),('five','5'),('ten','10'),('one','1')]:
            raw=re.sub(r'\b'+word+r'\b',i,raw)
        ns=Counter(re.findall(r'\d+(?:\.\d+)?',raw))
        nz=Counter(re.findall(r'\d+(?:\.\d+)?',ph.sub('',z)))
        return not (set(ns-nz)-{'1'}) and not (set(nz-ns)-{'1'})
    for file,idx,cond,a,b in read('stats'):
        if '[MartialWeapon|MartialWeapon]' in b:
            b=b.replace('[MartialWeapon|MartialWeapon]',keywords.get('MartialWeapon','軍用武器'))
        for line_index,(s,z) in enumerate(lines(a,b)):
            if not s or not zh(z) or not dictonly(s+z):continue
            if not ph.search(s+z):
                if not numbers_ok(s,z):
                    flags.append([file,idx,s,z,'fixed number'])
                    if line_index:continue
                add('stat',s,z)
                continue
            if not numbers_ok(s,z):
                flags.append([file,idx,s,z,'fixed number'])
                if line_index:continue
            t=template(s,z)
            if t:
                k,guard,v=t
                if k!='#':variants[k][guard][v]+=1
            else:flags.append([file,idx,s,z,'placeholder'])
    writecsv('format-review.csv',[['file','id','en','tw','issue'],*flags])
    for k,guards in variants.items():
        v=[]
        for g,opts in sorted(guards.items(),key=lambda kv:-len(kv[0])):
            v.append(g+'~'+opts.most_common(1)[0][0])
        domains['pattern'][k]='\t'.join(v)
    conflicts=[]
    for d,t in ambiguity.items():
        for s,choices in t.items():
            if len(choices)>1:conflicts.append([d,s,' / '.join(choices)])
            domains[d][s]=choices.most_common(1)[0][0]
    for english,tw in list(domains['unique'].items()):
        simple=unicodedata.normalize('NFKD',english).encode('ascii','ignore').decode()
        if simple and simple!=english and len(simple)>3:
            domains['unique'].setdefault(simple,tw)
    for el in ('Cold','Fire','Lightning'):
        domains['derived']['Support'+el+'PenetrationPlayer']=domains['node'][el+' Penetration']+'（輔助）'
    writecsv('ambiguous.csv',[['domain','en','tw'],*conflicts])
    first={k:next(iter(v)) for k,v in ambiguity['stat'].items() if len(v)>1}
    return domains,baseID,treeID,first

def compile_all():
    from database import read_snapshot,write_snapshot
    snapshot=os.environ.get('TW_DATABASE')
    if snapshot:
        data=read_snapshot(snapshot,os.environ['TW_DATA_SHA256'])
        domains=defaultdict(dict,data['domains'])
        baseID,treeID,first=data['bases'],data['tree'],data['first']
    else:
        domains,baseID,treeID,first=client_terms()
        if os.environ.get('TW_EXPORT_DATABASE'):
            write_snapshot(os.environ['TW_EXPORT_DATABASE'],os.environ['TW_INDEX_HASH'],domains,baseID,treeID,first)
            return
    # A PoB export can split a single CSD sentence into separate node rows.
    # Reconstruct and render from the whole pair, not word-by-word fragments.
    tree=(SRC/'TreeData'/LATEST/'tree.lua').read_text('utf8')
    sequences=defaultdict(list)
    for block in re.findall(r'^\t\t\tstats=\{(.*?)^\t\t\t\}',tree,re.M|re.S):
        arr=[key(x) for x in re.findall(r'\[\d+\]="((?:[^"\\]|\\.)*)"',block)]
        for i in range(len(arr)):
            for size in (2,3,4,5,6):
                vals=arr[i:i+size]
                if len(vals)==size:sequences[re.sub(num,'#',' '.join(vals))].append(vals)
    def render(k,vals):
        nums=re.findall(num,' '.join(vals))
        for choice in domains['pattern'].get(k,'').split('\t'):
            if not choice:continue
            guard,template=choice.split('~',1)
            if all(nums[int(i)-1]==v for i,v in re.findall(r'(\d+)=([^;]+)',guard)):
                return re.sub(r'@(\d+)@',lambda m:nums[int(m[1])-1],template)
    for k,groups in sequences.items():
        for vals in groups:
            full=' '.join(vals).replace(' nSkills used by Overgrown Totems',' Skills used by Overgrown Totems')
            k=re.sub(num,'#',full)
            result=render(k,vals) or first.get(full) or domains['stat'].get(full)
            if result:
                domains['joined']['\t'.join(vals)]=result
    for table in ('review','variants','dynamic','calc'):
        for line in (HERE/(table+'.tsv')).read_text('utf8').splitlines():
            if not line or line.startswith('//'):continue
            original,tw=line.split('\t')
            if original in domains[table]:raise ValueError('Duplicate '+table+' key: '+original)
            if table=='calc' and original!=original.lower():
                raise ValueError('Expected lowercase calculation label: '+original)
            if table=='dynamic' or (table=='calc' and '#' in original):
                if sorted(map(int,re.findall(r'@(\d+)@',tw)))!=list(range(1,original.count('#')+1)):
                    raise ValueError('Bad numeric template: '+original)
                tw='~'+tw
            domains[table][original]=tw.replace(r'\n','\n')
    # Only expose translations from PoB-related domains to the rendering hook.
    # Short generic verbs are resolved as UI labels, not as game item titles.
    for d in 'class skill base unique tag keywords node stat desc panel client monster buff flavour world'.split():
        for s,z in domains[d].items():
            if len(s)>1:domains['exact'].setdefault(s,z)
    for d in 'skill base unique node class tag keywords stat desc exact'.split():
        for s,z in domains[d].items():
            if s.isascii() and len(s)>1:domains['lower'].setdefault(s.lower(),z)
    # Fallback UI translations are deliberately kept separate.
    for s,z in loadold('pob'):
        if not any(c in s for c in '%{}'):domains['ui'][s]=z
    charm=ROOT/'PoeCharm2/Data/Translate/zh-rTW'
    for file in ['GUI.csv','Z.csv']:
        if not (charm/file).is_file():continue
        with (charm/file).open(encoding='utf-8-sig',errors='replace',newline='') as f:
            next(f)
            for row in csv.reader(f):
                if len(row)!=2:continue
                s,z=[a.strip().replace('\\n','\n') for a in row]
                if len(s)>1 and zh(z) and '{' not in s+z and dictonly(s+z) and not re.search(r'%[sdif]',s+z):
                    domains['legacy'].setdefault(s,z)
    for fn,d in [('items','olditem'),('passives','oldnode'),('skills','oldskill'),('stats','oldstat')]:
        for s,z in loadold(fn):
            if not dictonly(s+z):continue
            if '{' not in s+z:
                if sorted(re.findall(num,s))==sorted(re.findall(num,z)):domains[d][s]=z
            elif fn=='stats':
                t=template(s,z)
                if t and not t[1] and t[0] not in domains['pattern']:domains['oldpattern'][t[0]]='~'+t[2]
    for custom in (HERE/'ui.tsv',HERE/'items.tsv',HERE/'screens.tsv',HERE/'interface.tsv',Path(os.environ.get('TW_OVERRIDES',HERE/'overrides.tsv'))):
        if not custom.exists():continue
        for line in custom.read_text('utf-8-sig').splitlines():
            if '\t' in line:
                s,z=line.split('\t',1)
                if s and z:domains['override' if custom.name=='overrides.tsv' else 'custom'][s]=z
    # Inventory PoB data by stable IDs and exact source text.
    checks=defaultdict(list)
    def check(d,ident,s,z,kind):
        if s:checks[d].append([ident,s,z or '',kind if z else 'unmatched'])
    def checkkey(d,ident,s,order):
        s=key(s)
        for cat in order.split():
            if s in domains[cat]:return check(d,ident,s,domains[cat][s],cat)
        check(d,ident,s,None,'')
    for gid,s,block in re.findall(r'^\t\["([^"]+)"\] = \{\s+name = "([^"]+)"(.*?)^\t\}',(SRC/'Data/Gems.lua').read_text('utf8'),re.M|re.S):
        game=re.search(r'gameId = "([^"]+)"',block)
        real=game[1] if game else gid
        if real in baseID and baseID[real][0]==key(s):
            label=baseID[real][1]
            # PoB can expose an unbound game parameter as a standalone gem or variant.
            if '{0}' in label and s in domains['review']:label=domains['review'][s]
            check('gems',gid,s,label,'id')
            domains['gemID'][gid]=domains['skill'][s]=domains['exact'][s]=label
        else:checkkey('gems',gid,s,'skill base oldskill')
        if s in domains['skill']:
            for effect in re.findall(r'additionalGrantedEffectId\d+ = "([^"]+)"',block):
                if 'Support' in effect:
                    domains['derived'][effect]=domains['skill'][s]+'（輔助）'
    for file in (SRC/'Data/Bases').glob('*.lua'):
        for ident,s in re.findall(r'itemBases\["([^"]+)"\] = \{\s+name = "([^"]+)"',file.read_text('utf8')):
            if ident in baseID and baseID[ident][0]==key(s):check('bases',ident,s,baseID[ident][1],'id')
            elif ident in baseID and s.startswith('Energy Blade '):
                domains['exact'][s]=domains['base'][s]=baseID[ident][1]
                check('bases',ident,s,baseID[ident][1],'id')
            else:checkkey('bases',ident,s,'base olditem')
    for file in (SRC/'Data/Uniques').glob('*.lua'):
        for s in re.findall(r'\[\[\s*\n([^\n]+)',file.read_text('utf8')):
            checkkey('uniques',file.stem,s,'unique base olditem')
    for file in (SRC/'Data/Skills').glob('*.lua'):
        for ident,block in re.findall(r'^skills\["([^"]+)"\] = \{(.*?)^\}',file.read_text('utf8'),re.M|re.S):
            for k,s in re.findall(r'^\t(name|description) = "((?:[^"\\]|\\.)*)"',block,re.M):
                if k=='name':checkkey('skills',ident,s,'skill base monster derived oldskill custom')
                else:checkkey('descriptions',ident,s,'desc custom')
    data=tree
    for s in re.findall(r'\bname="([^"]+)"',data.split('\n\tconstants=')[0]):checkkey('classes','',s,'class')
    for i,bl in re.findall(r'^\t\t\[(\d+)\]=\{(.*?)^\t\t\}',data.split('\n\tnodes={')[1],re.M|re.S):
        def val(field):
            m=re.search(r'^\t\t\t'+field+r'="([^"]+)"',bl,re.M)
            return m[1] if m else ''
        s=val('name');uid=val('stringId')
        if uid in treeID and treeID[uid][0]==key(s) and treeID[uid][2]==i:
            domains['nodeID'][i+'|'+s]=treeID[uid][1]
            check('nodes',i,s,treeID[uid][1],'id')
        else:checkkey('nodes',i,s,'node class oldnode')
        for block in re.findall(r'^\t\t\tstats=\{(.*?)^\t\t\t\}',bl,re.M|re.S):
            for a in re.findall(r'\[\d+\]="((?:[^"\\]|\\.)*)"',block):
                for line in clean(a).split('\n'):checkkey('node_stats',i,line,'stat desc')
    totals={}
    for d,entries in checks.items():
        totals[d]=dict(Counter(e[-1] for e in entries))
        writecsv(d+'.csv',[['id','English','繁體中文','source'],*entries])
        print(d,len(entries),totals[d])
    (REPORT/'coverage.json').write_text(json.dumps(totals,indent=2),'utf8')
    for d in 'exact lower override custom ui legacy skill gemID base unique node nodeID tag keywords keywordID stat pattern oldpattern oldstat oldskill olditem oldnode monster affix rare1 rare2 joined derived lore origin itemtype league review variants dynamic calc story popup'.split():
        m=domains[d]
        emit(d,m)
    print({k:len(v) for k,v in domains.items()})
if __name__=='__main__':compile_all()

import json,csv,re,sys
from pathlib import Path
from collections import Counter
def plain(s):
    return re.sub(r'\^(?:x[0-9a-fA-F]{6}|\d)','',s).strip()
def english(s):
    return re.search(r'[A-Za-z]{2,}',re.sub(r'(?<![a-zA-Z])(?:PoB|DPS|CTRL|Ctrl|Shift|II|III|IV|VI|VII|VIII|IX|ES|XP)(?![a-zA-Z])','',s))
def audit(p,display=False):
    n=0;tot=Counter();bad=Counter();hits=set();names=set();rest=[];missing=Counter()
    for row in (p/'unique-tips.jsonl').read_text('utf8').splitlines():
        name,arr,*mode=json.loads(row);n+=1;names.add(name)
        for domain,en,res in arr:
            tot[domain]+=1
            s=plain(en);z=plain(res)
            if not english(z) and (z or not english(s)) and not re.search(r'@\d+@',z):continue
            bad[domain]+=1;hits.add(name)
            rest.append([domain,name,s,z,*mode]);missing[(domain,s)]+=1
    with (p/'unique-review.csv').open('w',encoding='utf-8-sig',newline='') as fp:
        csv.writer(fp).writerows([['type','item','en','display','mode'],*rest])
    result={'items':len(names),'tooltips':n,'lines':dict(tot),'flagged_items':len(hits),'flagged_lines':dict(bad)}
    print(result)
    if display:
        for d in tot:
            rows=[(s,count) for (v,s),count in missing.most_common() if v==d]
            print(d,len(rows))
            for s,count in rows[:(8 if d=='lore' else 40)]:print(count,s[:115])
    return result
if __name__=='__main__':audit(Path('report'),True)

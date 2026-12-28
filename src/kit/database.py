"""A versioned, data-only snapshot generated before local overrides and PoB-specific joins."""
from pathlib import Path
import gzip,hashlib,json,re

NAME='PoB2-ClientTW-Data.json.gz'
DOMAINS=set('rare1 rare2 pattern lore story popup origin league itemtype nodeID baseID keywordID class skill base unique tag keywords node stat desc panel client monster buff flavour world affix derived'.split())
LIMIT=64*1024**2


def validate(data):
    if set(data)!={'schema','index','domains','bases','tree','first'} or data['schema']!=1:
        raise ValueError('Unsupported database. Please update the installer.')
    if not re.fullmatch('[0-9a-f]{64}',data['index']):raise ValueError('Invalid index identifier')
    domains=data['domains']
    if not isinstance(domains,dict) or not set(domains)<=DOMAINS:raise ValueError('Unexpected domain')
    for name,count in [('pattern',1000),('node',500),('skill',500),('base',500),('stat',500)]:
        if len(domains.get(name,{}))<count:raise ValueError('Incomplete translation database: '+name)
    for mapping in [*domains.values(),data['first']]:
        if not isinstance(mapping,dict) or any(not isinstance(x,str) for x in mapping.values()):
            raise ValueError('Unexpected dictionary data')
    for name,width in [('bases',2),('tree',3)]:
        mapping=data[name]
        if not isinstance(mapping,dict) or len(mapping)<500:raise ValueError('Incomplete database')
        for row in mapping.values():
            if not isinstance(row,(tuple,list)) or len(row)!=width or not all(isinstance(x,str) for x in row):
                raise ValueError('Invalid database row')
    return data


def write_snapshot(dest,index,domains,bases,tree,first):
    # No game files, third-party fallback dictionaries, local configuration or override values.
    filtered={k:v for k,v in domains.items() if k in DOMAINS and k!='baseID'}
    data=validate(dict(schema=1,index=index,domains=filtered,bases=bases,tree=tree,first=first))
    raw=json.dumps(data,ensure_ascii=False,separators=(',',':')).encode('utf8')
    if len(raw)>LIMIT:raise ValueError('Database too large')
    with Path(dest).open('wb') as out:
        with gzip.GzipFile(fileobj=out,filename='',mode='wb',mtime=0,compresslevel=8) as z:
            z.write(raw)


def read_snapshot(path,expected):
    with Path(path).open('rb') as f:
        if not re.fullmatch('[a-f0-9]{64}',expected) or hashlib.file_digest(f,'sha256').hexdigest()!=expected:
            raise ValueError('Database SHA-256 mismatch')
        f.seek(0)
        with gzip.GzipFile(fileobj=f,mode='rb') as z:
            raw=z.read(LIMIT+1)
        if len(raw)>LIMIT:raise ValueError('Database too large')
    return validate(json.loads(raw))

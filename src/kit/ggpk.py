"""Read the Bundles2 file locations in a standalone PC installation without unpacking the game."""
from pathlib import Path
import hashlib, struct


def index_pack(pack):
    size=pack.stat().st_size
    with pack.open('rb') as stream:
        def take(offset,n):
            if offset<0 or n<0 or offset+n>size:
                raise ValueError('GGPK record outside the file')
            stream.seek(offset)
            block=stream.read(n)
            if len(block)!=n:raise ValueError('Truncated GGPK record')
            return block
        length,kind,version,root=struct.unpack('<I4sIQ',take(0,20))
        if kind!=b'GGPK' or version not in (3,4) or not 28<=length<=size:
            raise ValueError('Unsupported Content.ggpk. Select the downloadable database instead.')
        width=4 if version==4 else 2
        encoding='utf-32-le' if width==4 else 'utf-16-le'
        seen=set()
        def record(offset):
            if offset<length or offset in seen or len(seen)>250000:
                raise ValueError('Invalid GGPK directory')
            seen.add(offset)
            n,kind,chars=struct.unpack('<I4sI',take(offset,12))
            head=48 if kind==b'PDIR' else 44
            pos=head+chars*width
            if kind not in (b'PDIR',b'FILE') or not 1<=chars<=1024 or pos>n or offset+n>size:
                raise ValueError('Invalid GGPK entry')
            name=take(offset+head,chars*width).decode(encoding)
            if not name.endswith('\0') or any(c in name[:-1] for c in '/\\\0:') or name[:-1] in ('.','..'):
                raise ValueError('Unexpected GGPK entry name')
            name=name[:-1].lower()
            if kind==b'FILE':return name,(offset+pos,n-pos),()
            count,=struct.unpack('<I',take(offset+12,4))
            if count>200000 or pos+12*count!=n:raise ValueError('Invalid GGPK directory length')
            return name,None,[off for _,off in struct.iter_unpack('<IQ',take(offset+pos,12*count))]
        files={}
        def walk(children,prefix='',depth=0):
            if depth>16:raise ValueError('Excessive directory depth')
            for offset in children:
                name,span,entries=record(offset)
                rel=prefix+name
                if span is None:
                    walk(entries,rel+'/',depth+1)
                elif rel=='_.index.bin' or rel.endswith('.bundle.bin'):
                    if rel in files or not 0<span[1]<=1024**3:raise ValueError('Invalid GGPK bundle')
                    files[rel]=span
        for offset in record(root)[2]:
            name,span,entries=record(offset)
            if name=='bundles2' and span is None:
                walk(entries)
                break
        if '_.index.bin' not in files:raise ValueError('Bundles2 index missing in Content.ggpk')
        return files


def game_source(folder):
    folder=Path(folder)
    for base in (folder/'Bundles2',folder):
        if (base/'_.index.bin').is_file():return base, None
    pack=folder/'Content.ggpk'
    if not pack.is_file():raise FileNotFoundError('No Bundles2 or Content.ggpk')
    return pack,index_pack(pack)


def game_hash(source,spans):
    h=hashlib.sha256()
    path=source if spans else source/'_.index.bin'
    offset,size=spans['_.index.bin'] if spans else (0,path.stat().st_size)
    with path.open('rb') as f:
        f.seek(offset)
        while size:
            b=f.read(min(size,2**20))
            if not b:raise ValueError('Incomplete game index')
            h.update(b)
            size-=len(b)
    return h.hexdigest()

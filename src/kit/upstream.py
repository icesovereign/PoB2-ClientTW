"""Manage separate read-only snapshots of the public PoB2 repository without installing Git."""
import hashlib,http.client,json,mmap,os,re,shutil,struct,urllib.error,urllib.parse,zipfile,uuid,zlib
from concurrent.futures import ThreadPoolExecutor,as_completed
from transfer import fetch
from pathlib import Path,PurePosixPath
REPO='PathOfBuildingCommunity/PathOfBuilding-PoE2'
API='https://api.github.com/repos/'+REPO+'/'
MAX_SIZE=1500*1024**2
BRANCHES=('master','dev')
def read(url,limit,timeout=20):
    return fetch(url,limit,timeout,attempts=3)
def latest(branch):
    if branch not in BRANCHES:raise ValueError('Unknown branch')
    try:
        refs=read('https://github.com/'+REPO+'.git/info/refs?service=git-upload-pack',8*1024**2)
        head=re.search(rb'([a-f0-9]{40}) refs/heads/'+branch.encode()+rb'(?:\x00|\n)',refs)
        if head:return head[1].decode()
    except (OSError,http.client.HTTPException):pass
    sha=json.loads(read(API+'commits/'+branch,12*1024**2))['sha']
    if not re.fullmatch('[0-9a-f]{40}',sha):raise ValueError('Invalid commit id')
    return sha
def bundled(index,sha):
    if sha not in (index['master'],index['dev']):return
    entries=dict(index['files'])
    if sha==index['dev']:entries.update(index['changes'])
    return parse_tree({'sha':sha,'tree':[dict(type='blob',mode='100644',path=k,size=n,sha=h) for k,(n,h) in entries.items()]},sha)
def required(key):
    return key in ('manifest.xml','help.txt','changelog.txt','LICENSE.md','src/GameVersions.lua','src/Launch.lua','src/LaunchServer.lua','src/HeadlessWrapper.lua','src/_SimpleGraphic.def.lua','src/Export/spec.lua') or key.startswith(('runtime/','src/Data/','src/Assets/','src/TreeData/','src/Classes/','src/Modules/'))
# Git paths are POSIX names, but the snapshots are always installed on Windows.
# Python 3.15 removed Path.is_reserved(). Also check parent components on older hosts.
_DEVICE=re.compile(r'(?:CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|(?:COM|LPT)[1-9¹²³])',re.I|re.ASCII)
def reserved_component(name):
    check=getattr(os.path,'isreserved',None)
    if check is not None:return check(name)
    # Python 3.11/3.12 and non-Windows build hosts.
    return (name.endswith(('.', ' ')) or bool(re.search(r'[\x00-\x1f<>:"/\\|?*]',name))
            or _DEVICE.fullmatch(name.partition('.')[0].rstrip(' ')) is not None)
def parse_tree(obj,sha):
    if obj.get('truncated') or obj['sha']!=sha:raise ValueError('Incomplete/incorrect GitHub tree')
    files={}
    for row in obj['tree']:
        key=row['path']
        if not required(key) or row['type']=='tree':continue
        if row['type']!='blob' or row['mode'] not in ('100644','100755') or not re.fullmatch('[0-9a-f]{40}',row['sha']):
            raise ValueError('Unexpected Git entry: '+key)
        path=PurePosixPath(key)
        if (path.is_absolute() or key!=path.as_posix() or '..' in path.parts or '\\' in key
                or any(reserved_component(part) for part in path.parts)):
            raise ValueError('Invalid Git path: '+key)
        if not isinstance(row['size'],int) or row['size']<0:raise ValueError('Invalid blob size')
        files[key]=(row['size'],row['sha'])
    if len({k.casefold() for k in files})!=len(files) or sum(v[0] for v in files.values())>MAX_SIZE:raise ValueError('Unexpected file tree')
    for k in ('manifest.xml','src/Launch.lua','src/LaunchServer.lua','src/GameVersions.lua','runtime/lua51.dll','runtime/socket.dll'):
        if k not in files:raise ValueError('Missing upstream file: '+k)
    return files
def good(data,meta):
    return len(data)==meta[0] and hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()==meta[1]
def write(dest,data):
    dest.parent.mkdir(exist_ok=True,parents=True)
    dest.write_bytes(data)
def download(sha,dest):
    print('正在從官方 GitHub 下載 PoB2 原版，首次約 500 MB…',flush=True)
    url='https://codeload.github.com/'+REPO+'/zip/'+sha
    return fetch(url,MAX_SIZE,part=dest,valid=zipfile.is_zipfile,archive=True,attempts=3)

def salvage(archive,sha,missing,files,parts):
    """A streaming ZIP may lack a central directory. Keep only exact Git blobs.

    Read only local headers with known paths and sizes bounded by the Git tree.
    Never use an archive-provided path for writes. Any unknown format is skipped.
    """
    if not archive.exists() or not archive.stat().st_size:return
    prefix=('PathOfBuilding-PoE2-'+sha+'/').encode()
    todo=set(missing)
    with archive.open('rb') as src,mmap.mmap(src.fileno(),0,access=mmap.ACCESS_READ) as buf:
        pos=0
        while todo:
            pos=buf.find(b'PK\x03\x04',pos)
            if pos<0 or pos+30>len(buf):break
            method=struct.unpack_from('<H',buf,pos+8)[0]
            n,extra=struct.unpack_from('<HH',buf,pos+26)
            pos+=30
            if n>1024 or not buf[pos:pos+n].startswith(prefix):continue
            try:key=buf[pos+len(prefix):pos+n].decode('utf8')
            except UnicodeError:continue
            if key not in todo:continue
            start=pos+n+extra
            size,digest=files[key]
            if size>64*1024**2:continue
            if method==0:data=buf[start:start+size]
            elif method==8:
                z=zlib.decompressobj(-15)
                try:data=z.decompress(buf[start:start+size+65536],size+1)
                except zlib.error:continue
                if not z.eof:continue
            else:continue
            if good(data,files[key]):
                write(parts/(digest+'.part'),data)
                todo.remove(key)
    print('已從中斷的壓縮檔驗證並保留 %d 個檔案。'%(len(missing)-len(todo)),flush=True)

def individual(sha,stage,files,missing,parts):
    # Identical blobs occur across several tree versions. Only one worker owns each part.
    groups={}
    for key in missing:groups.setdefault(files[key],[]).append(key)
    def obtain(meta,attempts=3):
        keys=groups[meta]
        part=parts/(meta[1]+'.part')
        url='https://raw.githubusercontent.com/'+REPO+'/'+sha+'/'+urllib.parse.quote(keys[0])
        data=fetch(url,meta[0],part=part,valid=lambda b:good(b,meta),attempts=attempts)
        for key in keys:write(stage/key,data)
        return len(keys)
    failures=0
    count=0
    with ThreadPoolExecutor(max_workers=4) as pool:
        jobs={pool.submit(obtain,meta):meta for meta in groups}
        for job in as_completed(jobs):
            try:count+=job.result()
            except (OSError,http.client.HTTPException):
                failures+=1
                # Avoid thousands of doomed requests on a disconnected network.
                if failures>=4:
                    for pending in jobs:pending.cancel()
                    break
            if count and count%100==0:print('已驗證 %d/%d 個檔案。'%(count,len(missing)),flush=True)
    if failures:
        print('降低並行數，逐一續傳未完成的檔案。',flush=True)
        for meta,keys in groups.items():
            if all((stage/k).is_file() for k in keys):continue
            obtain(meta,8)

def unpack(archive,stage,sha,files):
    with zipfile.ZipFile(archive) as z:
        prefix='PathOfBuilding-PoE2-'+sha+'/'
        if z.comment and z.comment!=sha.encode():raise ValueError('Commit mismatch')
        for key,meta in files.items():
            entry=z.getinfo(prefix+key)
            if entry.file_size!=meta[0]:raise ValueError('Size mismatch: '+key)
            data=z.read(entry)
            if not good(data,meta):raise ValueError('Git content mismatch: '+key)
            write(stage/key,data)
def materialize(root,sha,files,seed=None,archive=None):
    if not re.fullmatch('[0-9a-f]{40}',sha):raise ValueError('Invalid commit')
    root.mkdir(parents=True,exist_ok=True)
    dest=root/sha
    stage=root/('.build-'+uuid.uuid4().hex[:10])
    if dest.exists() and not (dest/'.complete').is_file():raise ValueError('Incomplete PoB2 source: '+str(dest))
    if (dest/'.complete').is_file():return dest
    stage.mkdir()
    missing=[]
    try:
        if seed and (seed/'src/Launch.lua').is_file():
            print('依據 GitHub 清單核對可重用的檔案…',flush=True)
            for key,meta in files.items():
                file=seed/key
                if file.is_file() and file.stat().st_size<=meta[0]*2+1:
                    data=file.read_bytes()
                    if not good(data,meta) and b'\0' not in data[:5000]:data=data.replace(b'\r\n',b'\n')
                    if good(data,meta):write(stage/key,data);continue
                missing.append(key)
        else:missing=list(files)
        parts=root/('.parts-'+sha)
        if parts.is_symlink() or parts.resolve()!=root.resolve()/parts.name:raise ValueError('Invalid cache directory')
        parts.mkdir(exist_ok=True)
        partial=parts/'source.zip.part'
        if archive and len(missing)>80:
            unpack(archive,stage,sha,files)
        else:
            print('重用 %d 個檔案，僅需下載 %d 個檔案。'%(len(files)-len(missing),len(missing)),flush=True)
            if len(missing)>80 and not any(f.stat().st_size and len(f.stem)==40 for f in parts.glob('*.part')):
                try:
                    download(sha,partial)
                    print('正在驗證官方 Git 清單中的 %d 個檔案…'%len(files),flush=True)
                    unpack(partial,stage,sha,files)
                    missing=[]
                except (OSError,http.client.HTTPException,zipfile.BadZipFile,KeyError,ValueError,zlib.error) as err:
                    print('整包下載未完成，改為多線程逐檔驗證。',type(err).__name__,flush=True)
                    salvage(partial,sha,missing,files,parts)
            if missing:individual(sha,stage,files,missing,parts)
        (stage/'.complete').write_text(sha,'ascii')
        stage.rename(dest)
        shutil.rmtree(parts,ignore_errors=True)
        return dest
    except Exception:
        if stage.parent==root and stage.name.startswith('.build-') and stage.exists() and not stage.is_symlink():
            shutil.rmtree(stage,ignore_errors=True)
        raise
def manage(home,branch,cfg,local,status,offline=False):
    if branch not in BRANCHES:raise ValueError('Unexpected branch')
    index=json.loads(Path(__file__).with_name('upstream-index.json').read_text('utf8'))
    root=home/'upstream'
    old=cfg.get('commit','') if cfg.get('track')==branch else ''
    cached=bool(re.fullmatch('[0-9a-f]{40}',old) and (root/old/'.complete').is_file())
    try:
        if offline:raise ConnectionError('離線模式')
        sha=latest(branch)
    except (OSError,http.client.HTTPException) as e:
        if offline and not cached:raise RuntimeError('未快取此分支，首次安裝需要網路。') from e
        print('暫時無法確認最新版本，沿用快取或安裝器內指定的官方版本。',flush=True)
        sha=old if cached else index[branch]
    print('PoB2 GitHub',branch,sha[:12],('與上次相同' if old==sha else '可安裝或更新'),flush=True)
    dest=root/sha
    if status and not (dest/'.complete').exists():
        return None,sha
    if not (dest/'.complete').is_file():
        files=bundled(index,sha)
        if not files:
            try:
                tree=json.loads(read(API+'git/trees/'+sha+'?recursive=1',12*1024**2))
                files=parse_tree(tree,sha)
            except urllib.error.HTTPError as err:
                if err.code not in (403,429):raise
                print('GitHub 暫時限制查詢，稍後再試。現階段僅使用已驗證版本。',flush=True)
                if cached:return (root/old).resolve(),old
                sha=index[branch];files=bundled(index,sha)
        seed=Path(cfg['source']) if cfg.get('source') and (Path(cfg['source'])/'src/Launch.lua').is_file() else local
        archive=home/'downloads'/(sha+'.zip')
        dest=materialize(root,sha,files,seed,archive if archive.is_file() else None)
    if dest.resolve()!=root.resolve()/sha or (dest/'.complete').read_text('ascii')!=sha:
        raise ValueError('Unexpected cached source')
    return dest.resolve(),sha

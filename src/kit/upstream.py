"""Manage separate read-only snapshots of the public PoB2 repository without installing Git."""
import hashlib,json,os,re,shutil,time,urllib.request,urllib.error,urllib.parse,zipfile,uuid
from pathlib import Path,PurePosixPath
REPO='PathOfBuildingCommunity/PathOfBuilding-PoE2'
API='https://api.github.com/repos/'+REPO+'/'
MAX_SIZE=1500*1024**2
BRANCHES=('master','dev')
def stream(url,timeout):
    req=urllib.request.Request(url,headers={'User-Agent':'PoB2-ClientTW/3','Accept':'application/vnd.github+json' if url.startswith(API) else '*/*'})
    r=urllib.request.urlopen(req,timeout=timeout)
    if not r.url.startswith('https://'):r.close();raise ValueError('Expected HTTPS')
    return r
def read(url,limit,timeout=25):
    with stream(url,timeout) as r:
        data=r.read(limit+1)
        if len(data)>limit:raise ValueError('Too large: '+url)
        return data
def latest(branch):
    if branch not in BRANCHES:raise ValueError('Unknown branch')
    try:
        refs=read('https://github.com/'+REPO+'.git/info/refs?service=git-upload-pack',8*1024**2)
        head=re.search(rb'([a-f0-9]{40}) refs/heads/'+branch.encode()+rb'(?:\x00|\n)',refs)
        if head:return head[1].decode()
    except OSError:pass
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
    url='https://codeload.github.com/'+REPO+'/zip/'+sha
    print('正在從官方 GitHub 下載 PoB2 原版，首次約 500 MB…',flush=True)
    with stream(url,150) as r,dest.open('wb') as f:
        size=0;at=0
        while block:=r.read(512*1024):
            size+=len(block)
            if size>MAX_SIZE:raise ValueError('Oversized Git archive')
            f.write(block)
            if time.monotonic()-at>=4:
                print('已下載 %.1f MB'%(size/1048576),flush=True);at=time.monotonic()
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
        if len(missing)<=80:
            print('重用 %d 個檔案，僅需下載 %d 個檔案。'%(len(files)-len(missing),len(missing)),flush=True)
            for key in missing:
                meta=files[key]
                url='https://raw.githubusercontent.com/'+REPO+'/'+sha+'/'+urllib.parse.quote(key)
                data=read(url,meta[0],100)
                if not good(data,meta):raise ValueError('Git content mismatch: '+key)
                write(stage/key,data)
        else:
            if not archive:
                archive=stage/'source.zip'
                download(sha,archive)
            print('正在驗證官方 Git 清單中的 %d 個檔案…'%len(files),flush=True)
            unpack(archive,stage,sha,files)
            if archive==stage/'source.zip':archive.unlink()
        (stage/'.complete').write_text(sha,'ascii')
        stage.rename(dest)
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
    except (OSError,TimeoutError,urllib.error.URLError) as e:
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

"""Build a new local overlay. No git writes, no process injection, no original files changed."""
import argparse,base64,hashlib,json,os,re,shutil,subprocess,sys,tarfile,uuid
from concurrent.futures import ThreadPoolExecutor
from transfer import fetch,DownloadPaused
import io,zipfile
from pathlib import Path
from datetime import datetime
from ggpk import game_source,game_hash as index_hash
HERE=Path(__file__).resolve().parent
HOME=HERE.parent
LOCK=json.loads((HERE/'runtime-lock.json').read_text('utf8'))
MODULES={
 'ooz-wasm-2.0.0':'Ewk+Vga2m9niFGV5qT+4EKfBnFEQSQfnTdOWSlnQcpDB2OAdk7TpRHfKqxLSLhDKRjKjw9R+sGlOreWW8ABR0A==',
 'pathofexile-dat-16.1.1':'dCzyPTKP4ysBqtDppSU/gT5/QIO/xWB1HqvaN+8ctuJu02Ksu3239F7JlsrVvcVLVJob76Hx2+gS0R6qk84K+w=='}
def saved(path):
    return json.loads(path.read_text('utf-8-sig')) if path.is_file() else {}
def write(path,body):
    dest=path.with_name(path.name+'.'+uuid.uuid4().hex[:10]+'.tmp')
    dest.write_text(body,encoding='utf8')
    os.replace(dest,path)
def put(path,data):
    write(path,json.dumps(data,ensure_ascii=False,indent=2))
def fingerprint(file):
    with file.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def digest(root,files):
    h=hashlib.sha256()
    for p in sorted(files):
        if p.is_file():
            h.update(p.relative_to(root).as_posix().encode())
            h.update(fingerprint(p).encode())
    return h.hexdigest()
def dependency(url,limit,valid,target):
    print('正在下載 '+target.name,flush=True)
    part=target.with_name(target.name+'.part')
    data=fetch(url,limit,part=part,valid=valid)
    os.replace(part,target)
    return data
def node_path(explicit):
    candidates=[explicit] if explicit else [shutil.which('node')]
    for f in candidates:
        if f and Path(f).is_file():
            version=subprocess.check_output([str(f),'--version'],text=True).strip()
            if int(version.lstrip('v').split('.')[0])>=22:return str(f)
    if explicit:raise ValueError('Use Node.js 22 or newer')
    exe=HERE/'deps/node/node.exe'
    if not exe.is_file():
        archive=exe.with_name('node.zip')
        raw=dependency('https://nodejs.org/dist/v22.22.0/node-v22.22.0-win-x64.zip',80<<20,
            lambda b:hashlib.sha256(b).hexdigest()=='c97fa376d2becdc8863fcd3ca2dd9a83a9f3468ee7ccf7a6d076ec66a645c77a',archive)
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            for name in ('LICENSE','node.exe'):
                tmp=exe.parent/(name+'.tmp')
                tmp.write_bytes(z.read('node-v22.22.0-win-x64/'+name))
                os.replace(tmp,exe.parent/name)
        archive.unlink()
    if fingerprint(exe)!='bae898add4643fcf890a83ad8ae56e20dce7e781cab161a53991ceba70c99ffb':raise ValueError('Node hash')
    return str(exe)
def renderer(repo):
    dst=HERE/'deps'/'i18n'
    def ensure(item):
        name,expected=item
        f=dst/name
        def matches(data):
            if not name.endswith(('.dll','.otf')):data=data.replace(b'\r\n',b'\n')
            return hashlib.sha256(data).hexdigest()==expected
        if f.is_file() and matches(f.read_bytes()):return
        if repo and (repo/name).is_file():
            raw=(repo/name).read_bytes()
            if matches(raw):
                f.parent.mkdir(exist_ok=True,parents=True)
                f.write_bytes(raw)
                return
        url='https://raw.githubusercontent.com/woolkingx/PathOfBuilding-PoE2-i18n/'+LOCK['commit']+'/'+name
        dependency(url,64<<20,matches,f)
    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(ensure,LOCK['files'].items()))
    return dst
def modules():
    for full,expected in MODULES.items():
        name=full.rsplit('-',1)[0]
        pkg=HERE/(full+'.tgz')
        def valid(data):return base64.b64encode(hashlib.sha512(data).digest()).decode()==expected
        if not pkg.is_file() or not valid(pkg.read_bytes()):
            dependency('https://registry.npmjs.org/'+name+'/-/'+pkg.name,32<<20,valid,pkg)
        dst=HERE/'node_modules'/name
        with tarfile.open(pkg,'r:gz') as tar:
            for member in tar:
                if not member.isfile():continue
                target=(dst/member.name.removeprefix('package/')).resolve()
                if not target.is_relative_to(dst.resolve()):raise ValueError(member.name)
                target.parent.mkdir(exist_ok=True,parents=True)
                target.write_bytes(tar.extractfile(member).read())
def tool(name,env,*args):
    subprocess.run([sys.executable,'-B',str(HERE/name),*args],cwd=HERE,env=env,check=True)
def choose(label,value,candidates,test):
    if value:candidates=[Path(value)]
    for p in candidates:
        if test(p):return p.resolve()
    if os.environ.get('TW_BATCH') or not sys.stdin.isatty():raise FileNotFoundError(label+': configure paths.json')
    p=Path(input(label+' path: ').strip().strip('"'))
    if not test(p):raise FileNotFoundError(p)
    return p.resolve()
def current(home):
    pointer=home/'current.txt'
    if not pointer.exists():return None
    return check_tag(home,pointer.read_text('ascii').strip())
def check_tag(home,tag):
    if not re.fullmatch(r'[0-9a-zA-Z_.-]{5,100}',tag) or not (home/'versions'/tag/'ready.json').is_file():
        raise ValueError('Invalid release '+tag)
    return tag
def activate(home,tag,prev):
    check_tag(home,tag)
    if prev:write(home/'previous.txt',prev+'\n')
    write(home/'current.txt',tag+'\n')
    print('Active:',home/'versions'/tag)
def main():
    p=argparse.ArgumentParser(description=__doc__)
    for k in ('source','game','i18n','home','node','charm'):p.add_argument('--'+k)
    p.add_argument('--font',type=int,choices=(100,105,110,115,120))
    p.add_argument('--track',choices=('local','master','dev'))
    p.add_argument('--offline',action='store_true')
    for k in ('status','force','rollback','reextract','check-only'):p.add_argument('--'+k,action='store_true')
    a=p.parse_args()
    home=Path(a.home or HOME).resolve()
    home.mkdir(parents=True,exist_ok=True)
    prev=current(home)
    if a.rollback:
        activate(home,check_tag(home,(home/'previous.txt').read_text('ascii').strip()),prev)
        return
    cfg=saved(home/'paths.json')
    font=int(a.font or os.environ.get('TW_INSTALL_FONT') or cfg.get('font') or 110)
    if font not in (100,105,110,115,120):raise ValueError('Invalid font size')
    a.source=a.source or os.environ.get('TW_INSTALL_SOURCE')
    a.game=a.game or os.environ.get('TW_INSTALL_GAME')
    root=home.parent
    mode=os.environ.get('TW_DATA_MODE') or ('local' if a.game else cfg.get('mode','local'))
    if mode not in ('database','local'):raise ValueError('Invalid translation source')
    db_hash=''
    if mode=='database':
        db_hash=os.environ.get('TW_DATA_SHA256') or cfg.get('data_hash','')
        if not re.fullmatch('[a-f0-9]{64}',db_hash):raise ValueError('Use the EXE to download the verified database')
        database=home/'updates'/(db_hash+'.json.gz')
        if not database.is_file() or fingerprint(database)!=db_hash:raise ValueError('Database verification failed. Run the installer again.')
        game=None
    else:
        game=choose('PoE2 game folder',a.game or cfg.get('game'),
            [Path(x+':/'+r+'/steamapps/common/Path of Exile 2') for x in 'CDEFGHI' for r in ('SteamLibrary','Program Files (x86)/Steam','Steam')],
            lambda d:any((d/n).is_file() for n in ('Bundles2/_.index.bin','_.index.bin','Content.ggpk')))
        bundle,spans=game_source(game)
    track=a.track or os.environ.get('TW_INSTALL_TRACK') or ('local' if a.source else cfg.get('track','master'))
    local=a.source or cfg.get('local_source') or (cfg.get('source') if not cfg.get('commit') else None)
    if track=='local':
        source=choose('PoB2 Git root or portable directory',local,
            [root/'Source/PathOfBuilding-PoE2',root/'PoeCharm2/PathOfBuildingCommunity-PoE2-Portable',root/'PathOfBuilding-PoE2',root],
            lambda d: (d/'manifest.xml').is_file() and ((d/'src/GameVersions.lua').is_file() or (d/'GameVersions.lua').is_file()))
        local=str(source);commit=None
    else:
        from upstream import manage
        source,commit=manage(home,track,cfg,Path(local) if local else None,a.status,a.offline or os.environ.get('TW_OFFLINE')=='1')
        if source is None:return
    src=source/'src' if (source/'src/GameVersions.lua').is_file() else source
    rt=source/'runtime' if src!=source else source
    if (game and (game.is_relative_to(home) or home.is_relative_to(game))) or (track=='local' and (source.is_relative_to(home) or home.is_relative_to(source))):raise ValueError('Use a separate output folder')
    version=re.search(r'<Version number="([\d.]+)"',(source/'manifest.xml').read_text('utf8'))[1]
    i18n=Path(a.i18n or cfg.get('i18n') or root/'Source/PathOfBuilding-PoE2-i18n').resolve()
    charm=Path(a.charm or cfg.get('charm') or root).resolve()
    old=saved(home/'versions'/prev/'ready.json') if prev else {}
    def scan():
        files=[source/'manifest.xml',src/'Launch.lua',src/'LaunchServer.lua',src/'GameVersions.lua',src/'Export/spec.lua',*rt.glob('*.dll'),*rt.glob('Path*.exe')]
        for folder in [rt/'lua',rt/'SimpleGraphic',src/'Assets',src/'Data',src/'TreeData']:
            files.extend(folder.rglob('*'))
        for d in ('Modules','Classes'):files.extend((src/d).rglob('*.lua'))
        return digest(source,files)
    game_hash='database:'+db_hash if not game else index_hash(bundle,spans)
    state={'game':game_hash,'pob':scan(),'font':font,'kit':digest(HERE,[*HERE.glob('*.py'),*HERE.glob('*.tsv'),HERE/'Atlas.cs',*HERE.glob('*.lua'),HERE/'extract.mjs',HERE/'runtime-lock.json',*(HERE/'support').glob('*.lua')]),
           'overrides':digest(home,[home/'overrides.tsv']),
           'legacy':digest(charm,[charm/'PoeCharm2/Data/Translate/zh-rTW'/n for n in ('GUI.csv','Z.csv')])}
    changes=[k for k,v in state.items() if old.get('state',{}).get(k)!=v]
    print('PoB',version,source,'\nGame',game,'\nCurrent',prev,'\nFont',str(font)+'%','\nChanged:',changes or 'none',flush=True)
    labels={'game':'遊戲資料','pob':'PoB2','kit':'繁中套件','font':'繁中字體','overrides':'個人詞庫','legacy':'介面備用詞庫'}
    print('需要更新的項目　'+'、'.join(labels[k] for k in changes) if changes else '本機來源與已安裝版本相同。',flush=True)
    settings=dict(source=str(source),game=str(game) if game else '',mode=mode,data_hash=db_hash,i18n=str(i18n),charm=str(charm),node=a.node or cfg.get('node'),font=font,local_source=local,track=track,commit=commit)
    if a.status:return
    if not changes and not a.force and not a.reextract and not a.check_only:
        if settings!=cfg:put(home/'paths.json',settings)
        print('No rebuild required.');return
    env=dict(os.environ,PYTHONUTF8='1',PYTHONDONTWRITEBYTECODE='1',TW_SOURCE=str(source),POB_ROOT=str(charm),
             TW_OVERRIDES=str(home/'overrides.tsv'),TW_FONT=str(font))
    tag=version+'-'+datetime.now().strftime('%Y%m%d-%H%M%S')+'-'+uuid.uuid4().hex[:5]
    dist=home/'versions'/tag
    work=home/'work'
    work.mkdir(exist_ok=True)
    for key in ('TW_EXPORT_DATABASE','TW_DATABASE','TW_DATA_SHA256','TW_INDEX_HASH'):
        env.pop(key,None)
    cache=work/'cache'
    if not game:
        env.update(TW_DATABASE=str(database),TW_DATA_SHA256=db_hash)
        print('使用已驗證的繁中資料庫，無需本機遊戲。',flush=True)
    # Only extract once for the same game, schema and parser. Never mix old and new DAT files.
    if game:
        schema=src/'Export/spec.lua' if (src/'Export/spec.lua').exists() else HERE/'support/spec.lua'
        stamp=game_hash+'-'+fingerprint(schema)+'-'+digest(HERE,[HERE/n for n in ('collect.py','tables.py','extract.mjs','ggpk.py')])
        if a.reextract or saved(cache/'done.json').get('stamp')!=stamp or not all((cache/x).exists() for x in ('stats.jsonl','pairs.jsonl')):
            print('正在讀取遊戲內的繁體中文與英文資料…',flush=True)
            new=work/('extract-'+tag)
            new.mkdir(); env['TW_CACHE']=str(new);env['TW_REPORT']=str(new/'summary')
            node=node_path(a.node or cfg.get('node'))
            modules()
            args=[node,str(HERE/'extract.mjs'),str(bundle)]
            if spans:
                put(new/'offsets.json',spans)
                args.append(str(new/'offsets.json'))
            subprocess.run(args,cwd=HERE,env=env,check=True)
            tool('collect.py',env)
            if len(saved(new/'summary/tables.json'))<120 or saved(new/'summary/csd.json')['aligned']<12000:raise ValueError('Game layout changed')
            put(new/'done.json',{'stamp':stamp})
            if cache.exists():cache.rename(work/('previous-cache-'+tag))
            new.rename(cache)
    print('正在準備繁中字型、渲染元件與詞庫…',flush=True)
    env.update(TW_CACHE=str(cache),TW_REPORT=str(dist/'report'),TW_DICT=str(dist/'ClientTW'),TW_DIST=str(dist),TW_I18N=str(renderer(i18n)))
    dist.mkdir(parents=True)
    if game:shutil.copytree(cache/'summary',dist/'report')
    else:(dist/'report').mkdir()
    tool('compile_tw.py',env)
    print('正在建立獨立的 PoB2 副本…',flush=True)
    tool('package_tw.py',env)
    print('正在背景驗證主要分頁、天賦、搜尋與傳奇物品說明…',flush=True)
    tool('verify.py',env)
    tips=saved(dist/'report/checks.json')['unique_tips']
    print('已檢查 {items} 筆傳奇物品、{tooltips} 個提示框，含待確認英文的物品共 {flagged_items} 筆。'.format(**tips),flush=True)
    if (game and index_hash(*game_source(game))!=game_hash) or state['pob']!=scan():raise RuntimeError('Source changed during build. Retry when update finishes.')
    if a.check_only:
        print('Passed, inactive candidate:',dist);return
    (home/'Builds').mkdir(exist_ok=True)
    if not (home/'overrides.tsv').exists():write(home/'overrides.tsv','# English<TAB>繁體中文\n')
    state['overrides']=digest(home,[home/'overrides.tsv'])
    put(home/'paths.json',settings)
    put(dist/'ready.json',dict(tag=tag,pob=version,state=state,track=track,commit=commit,summary=saved(dist/'report/checks.json')))
    activate(home,tag,prev)
if __name__=='__main__':
    try:main()
    except DownloadPaused as err:
        print(err,file=sys.stderr)
        sys.exit(75)
    except Exception:
        print('Update stopped. Previous active build was not replaced.',file=sys.stderr)
        raise

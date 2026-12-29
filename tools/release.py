"""Verify a local build, stage all release assets, and publish a verified draft."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import build
REPO='icesovereign/PoB2-ClientTW'
ASSETS=(build.EXE,build.LAUNCHER,build.SETUP,build.UPDATER,build.ZIP,build.DATABASE,build.MANIFEST)
TAG='v'+build.VERSION


def run(*args):
    return subprocess.check_output(args,cwd=ROOT,encoding='utf8').strip()


def require(condition,message):
    if not condition:raise SystemExit(message)


def gh(*args):
    return run('gh','release',*args,'--repo',REPO)


def verify(folder):
    for item in ASSETS:
        actual=folder/item.name
        require(actual.is_file() and actual.read_bytes()==item.read_bytes(),'Missing or changed asset: '+item.name)
    subprocess.run([build.EXE,'--headless','--verify-release',folder],
                   check=True,creationflags=subprocess.CREATE_NO_WINDOW,cwd=ROOT)
    meta=json.loads(json.loads((folder/build.MANIFEST.name).read_text('utf8'))['payload'])
    lock=json.loads((ROOT/'installer/bootstrap.lock.json').read_text('utf8'))
    require(meta.get('updater_api')==1 and meta.get('boot_sha256')==lock['sha256'] and
            hashlib.sha256(build.EXE.read_bytes()).hexdigest()==lock['sha256'],'Unexpected bootstrap or updater API')
    require(meta['version']==build.VERSION and meta.get('database_sha256')==hashlib.sha256(build.DATABASE.read_bytes()).hexdigest(),
            'Stale release metadata')


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    mode=ap.add_mutually_exclusive_group()
    mode.add_argument('--draft',type=Path,metavar='NOTES',help='Create a draft with a UTF-8 release notes file')
    mode.add_argument('--publish',action='store_true',help='Publish the verified GitHub draft as latest')
    args=ap.parse_args()
    with tempfile.TemporaryDirectory(dir=build.BUILD) as tmp:
        current=build.ZIP
        build.ZIP=Path(tmp)/current.name
        try:
            build.package()
            require(build.ZIP.read_bytes()==current.read_bytes(),'Rebuild after changes to the packaged sources')
        finally:
            build.ZIP=current
    verify(build.OUT)
    print('Verified',TAG,', '.join(a.name for a in ASSETS),flush=True)
    if not args.draft and not args.publish:return
    os.environ.update(GH_PROMPT_DISABLED='1',GH_NO_UPDATE_NOTIFIER='1')
    head=run('git','rev-parse','HEAD')
    require(not run('git','status','--porcelain'),'Commit source changes before releasing')
    require(run('gh','api','repos/'+REPO+'/commits/main','--jq','.sha')==head,'Unexpected remote HEAD')
    if args.draft:
        require(args.draft.is_file(),'Notes not found')
        gh('create',TAG,*ASSETS,'--target',head,'--draft','--title',TAG+' · PoB2 繁體中文',
           '--notes-file',args.draft.resolve())
    info=json.loads(gh('view',TAG,'--json','assets,isDraft,targetCommitish,tagName'))
    require(info['isDraft'] and info['targetCommitish']==head and info['tagName']==TAG,'Unexpected draft')
    require({a['name'] for a in info['assets']}=={path.name for path in ASSETS},'Unexpected release assets')
    with tempfile.TemporaryDirectory(dir=build.BUILD) as folder:
        gh('download',TAG,'--dir',folder)
        verify(Path(folder))
    print('Downloaded and verified all draft assets',flush=True)
    if args.publish:
        print(gh('edit',TAG,'--draft=false','--latest'))
        require(json.loads(gh('view','--json','tagName'))['tagName']==TAG,'Check latest release')


if __name__=='__main__':
    main()

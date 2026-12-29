"""Build the Windows installer and the portable update package from source."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
from zipfile import ZipFile, ZIP_DEFLATED, ZipInfo

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT / 'src'
OUT = ROOT / 'dist'
BUILD = ROOT / 'build'
VERSION = (ROOT / 'VERSION').read_text('ascii').strip()
ZIP = OUT / 'PoB2-ClientTW-Lite.zip'
EXE = OUT / 'PoB2-ClientTW.exe'
SETUP = OUT / 'PoB2-ClientTW-Setup.exe'
UPDATER = OUT / 'PoB2-ClientTW-Updater.exe'
LAUNCHER = OUT / 'PoB2-ClientTW-Launcher.exe'
GEAR = OUT / 'PoB2 裝備助手.exe'
MANIFEST = OUT / 'update.json'
DATABASE = OUT / 'PoB2-ClientTW-Data.json.gz'

# Do not archive the working directory: it can include local game data or settings.
LAUNCHERS = ['Start.cmd', 'Update.cmd', 'Check.cmd', 'Rollback.cmd', 'README.md']
FILES = LAUNCHERS + ['kit/' + name for name in """
    ClientTW.lua Transparent.lua GearItems.lua GearImport.lua GearPicker.lua Atlas.cs PythonHost.cs Transfer.cs ui.tsv interface.tsv items.tsv screens.tsv review.tsv variants.tsv dynamic.tsv calc.tsv
    runtime-lock.json upstream-index.json
    update.py upstream.py transfer.py tables.py compile_tw.py package_tw.py collect.py extract.mjs database.py ggpk.py
    baseline.py verify.py audit.py audit.lua audit_ui.py
    support/HeadlessWrapper.lua support/_SimpleGraphic.def.lua support/spec.lua support/LICENSE.md
""".split()]


def package():
    OUT.mkdir(exist_ok=True)
    with ZipFile(ZIP, 'w') as archive:
        for name in FILES:
            path = SOURCE / name
            if not path.resolve().is_relative_to(SOURCE):
                raise ValueError(f'Unexpected source link: {path}')
            data = path.read_bytes().replace(b'\r\n', b'\n')
            if name.endswith('.cmd'):
                data = data.replace(b'\n', b'\r\n')
            info = ZipInfo('PoB2-ClientTW/' + name)
            archive.writestr(info, data, compress_type=ZIP_DEFLATED, compresslevel=9)
    with ZipFile(ZIP) as archive:
        if archive.testzip() is not None or len(archive.namelist()) != len(FILES):
            raise ValueError('Invalid update archive')


def icon(role=''):
    size = 48
    colors = bytearray()
    for y in reversed(range(size)):
        for x in range(size):
            a, b = abs(x - 23.5), abs(y - 23.5)
            if max(0, a - 15)**2 + max(0, b - 15)**2 > 72:
                rgba = (0, 0, 0, 0)
            elif role:
                if role=='Play':
                    lit=15<=x<=36 and b<=(36-x)*0.61
                    bg=(8,108,98)
                elif role=='Config':
                    lit=any((a<=14 and abs(y-row)<=1) or (x-pos)**2+(y-row)**2<=12
                            for row,pos in [(14,18),(24,30),(34,21)])
                    bg=(47,80,136)
                else:
                    lit=(a<=2 and 10<=y<=28) or (19<=y<=30 and a<=30-y) or (a<=13 and 33<=y<=36)
                    bg=(149,83,14)
                rgba=(255,255,255,255) if lit else (*bg,255)
            elif 16 <= a + b <= 19:
                rgba = (130, 229, 206, 255)
            elif 2 <= a <= 5 and b <= 8:
                rgba = (255, 223, 155, 255)
            else:
                rgba = (24, 53, 60, 255)
            colors.extend((rgba[2], rgba[1], rgba[0], rgba[3]))
    pixels = struct.pack('<IIIHHIIIIII', 40, size, size*2, 1, 32, 0, len(colors), 0, 0, 0, 0)
    pixels += colors + bytes(size * ((size + 31)//32) * 4)
    return struct.pack('<HHHBBBBHHII', 0, 1, 1, size, size, 0, 0, 1, 32, len(pixels), 22) + pixels


def csc(*args):
    compiler = Path(os.environ['WINDIR']) / 'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
    subprocess.run([compiler, '/nologo', '/codepage:65001', '/platform:x64', '/optimize+',
                    '/r:System.Web.Extensions.dll', *args], cwd=ROOT, check=True)


def database(home):
    # Only export a fresh local extraction with the current parser. Never package the cache itself.
    sys.path.insert(0,str(SOURCE / 'kit'))
    from update import digest, fingerprint, saved
    from ggpk import game_source, game_hash
    from database import read_snapshot
    cfg=saved(home / 'paths.json')
    if not cfg.get('game') or cfg.get('mode')=='database':
        raise ValueError('Select a validated local-game installation for --data-home')
    index=game_hash(*game_source(cfg['game']))
    origin=Path(cfg['source'])
    src=origin / 'src' if (origin / 'src/GameVersions.lua').exists() else origin
    schema=src / 'Export/spec.lua'
    if not schema.exists():schema=SOURCE / 'kit/support/spec.lua'
    cache=home / 'work/cache'
    kit=SOURCE / 'kit'
    stamp=index+'-'+fingerprint(schema)+'-'+digest(kit,[kit/name for name in ('collect.py','tables.py','extract.mjs','ggpk.py')])
    if saved(cache/'done.json').get('stamp')!=stamp:
        raise ValueError('Refresh the local cache using the current source and game before publishing.')
    BUILD.mkdir(exist_ok=True)
    env=dict(os.environ,TW_SOURCE=str(origin),TW_CACHE=str(cache),TW_DICT=str(BUILD),
             TW_REPORT=str(BUILD/'data-report'),TW_EXPORT_DATABASE=str(DATABASE),TW_INDEX_HASH=index)
    env.pop('TW_DATABASE',None)
    subprocess.run([sys.executable,'-B','-X','utf8',kit/'compile_tw.py'],env=env,check=True)
    sha=fingerprint(DATABASE)
    if read_snapshot(DATABASE,sha)['index']!=index or game_hash(*game_source(cfg['game']))!=index:
        raise RuntimeError('The game changed during export')
    return sha


def bootstrap(common,src,signing):
    # Only an explicit bootstrap revision changes the public executable. Keep
    # testing local source builds independent of the production binary.
    lock=src/'bootstrap.lock.json'
    if not signing or not lock.exists():
        csc('/out:'+str(EXE),*common,src/'Bridge.cs',src/'Bootstrap.cs',src/'Router.cs')
        return
    pin=json.loads(lock.read_text('utf8'))
    digest=pin['sha256']
    if not re.fullmatch('[0-9a-f]{64}',digest) or not re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+',pin['version']):
        raise ValueError('Invalid bootstrap lock')
    cache=BUILD/('bootstrap-'+digest+'.exe')
    for path in (cache,EXE):
        if path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest()==digest:
            data=path.read_bytes()
            break
    else:
        import urllib.request
        url='https://github.com/icesovereign/PoB2-ClientTW/releases/download/v'+pin['version']+'/'+EXE.name
        with urllib.request.urlopen(url,timeout=60) as r:
            if not r.url.startswith('https://'):raise ValueError('Expected HTTPS')
            data=r.read(8<<20)
    if hashlib.sha256(data).hexdigest()!=digest:raise ValueError('Bootstrap hash mismatch')
    cache.write_bytes(data)
    EXE.write_bytes(data)


def gear_tool(output=GEAR, test=False):
    """Self-contained Windows companion, also embedded as a managed local entry."""
    BUILD.mkdir(exist_ok=True)
    output.parent.mkdir(exist_ok=True, parents=True)
    (BUILD/'gear.ico').write_bytes(icon())
    support=SOURCE/'kit/support'
    gear=SOURCE.parent/'gear'
    options=['/target:exe','/main:GearChecks'] if test else ['/target:winexe']
    sources=sorted(gear.glob('*.cs'))
    if test:
        sources.append(ROOT/'tests/GearChecks.cs')
    csc(*options,'/r:System.Drawing.dll','/r:System.Windows.Forms.dll',
        '/win32icon:'+str(BUILD/'gear.ico'),'/out:'+str(output),
        '/resource:'+str(support/'_SimpleGraphic.def.lua')+',stubs',
        '/resource:'+str(support/'HeadlessWrapper.lua')+',wrapper',
        '/resource:'+str(SOURCE/'kit/GearItems.lua')+',items',
        '/resource:'+str(gear/'Compare.lua')+',compare',*sources)


def installer(signing=False):
    BUILD.mkdir(exist_ok=True)
    (BUILD / 'setup.ico').write_bytes(icon())
    runtime=json.loads((SOURCE/'kit/runtime-lock.json').read_text('utf8'))
    import runpy
    game_hash=runpy.run_path(str(SOURCE/'kit/baseline.py'))['GAME_SHA256']
    font_hash=runtime['files']['runtime/SimpleGraphic/Fonts/NotoSansCJKtc-Regular.otf']
    (BUILD / 'BuildInfo.cs').write_text(
        'internal static class BuildInfo { public const string Version = "' + VERSION +
        '"; public const string AssemblyVersion = "' + VERSION + '.0' +
        '"; public const string GameFontHash = "' + game_hash +
        '"; public const string FontHash = "' + font_hash + '"; }\n',
        encoding='ascii')
    src=ROOT/'installer'
    common=['/target:winexe','/r:System.Drawing.dll','/r:System.Windows.Forms.dll',
            '/win32icon:'+str(BUILD/'setup.ico'),'/resource:'+str(src/'publisher.xml')+',Publisher',
            src/'Protocol.cs',SOURCE/'kit/Transfer.cs']
    # The entry point does not reference BuildInfo or any game-specific code.
    bootstrap(common,src,signing)
    common.append(src/'Policy.cs')
    resources=[]
    for role in ('Play','Config','Update'):
        stub=BUILD/(role+'.exe')
        ico=BUILD/(role+'.ico')
        ico.write_bytes(icon(role))
        options=[arg for arg in common if not str(arg).startswith('/win32icon:')]
        csc('/out:'+str(stub),'/define:'+role.upper(),'/win32icon:'+str(ico),*options,
            src/'Bridge.cs',src/'Router.cs',src/'Entry.cs')
        resources.append('/resource:'+str(stub)+','+role)
    companion=LAUNCHER.parent/GEAR.name
    gear_tool(companion)
    resources.append('/resource:'+str(companion)+',Gear')
    common.append(BUILD/'BuildInfo.cs')
    csc('/out:'+str(LAUNCHER),*common,*resources,src/'Launcher.cs',src/'Configurator.cs',src/'Entries.cs')
    csc('/out:'+str(SETUP),'/r:System.IO.Compression.dll',*common,
        src/'Setup.cs',src/'Window.cs',src/'GameFinder.cs')
    csc('/out:'+str(UPDATER),'/r:System.IO.Compression.dll',*common,src/'Bridge.cs',
        src/'Manager.cs',src/'Branch.cs',src/'Feed.cs',SOURCE/'kit/PythonHost.cs')


def sign():
    # A normal source build uses only the public key. Only maintainers sign manifests.
    csc('/out:' + str(BUILD / 'Publisher.exe'), ROOT / 'tools/Publisher.cs')
    subprocess.run([BUILD / 'Publisher.exe', VERSION, ZIP, SETUP, MANIFEST, DATABASE, EXE, LAUNCHER, UPDATER], cwd=ROOT, check=True)
    subprocess.run([EXE, '--headless', '--verify-release', OUT, '--log', BUILD / 'verify.log'],
                   cwd=ROOT, check=True, creationflags=subprocess.CREATE_NO_WINDOW)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--zip-only', action='store_true', help='Create only the cross-platform ZIP payload')
    group.add_argument('--gear-only', action='store_true', help='Build just the standalone equipment helper')
    group.add_argument('--sign', action='store_true', help='Sign and verify release assets on the publishing machine')
    parser.add_argument('--data-home', type=Path, help='Rebuild the optional database from a checked local game installation')
    args = parser.parse_args()
    if args.gear_only:
        gear_tool()
        print(GEAR)
        return
    if args.sign and not args.data_home:parser.error('--sign requires --data-home')
    if not re.fullmatch(r'(?:0|[1-9][0-9]{0,3})(?:\.(?:0|[1-9][0-9]{0,3})){2}', VERSION):
        raise ValueError('VERSION must be major.minor.patch')
    if MANIFEST.exists():
        # A new binary must never be distributed with a stale signature.
        MANIFEST.replace(OUT / 'previous-update.json')
    package()
    outputs = [ZIP]
    if args.data_home:
        database(args.data_home.resolve())
        outputs.append(DATABASE)
    if not args.zip_only:
        installer(args.sign)
        outputs.extend([EXE,LAUNCHER,SETUP,UPDATER])
    if args.sign:
        sign()
        outputs.append(MANIFEST)
    for path in outputs:
        data = path.read_bytes()
        print(path.name, len(data), hashlib.sha256(data).hexdigest())


if __name__ == '__main__':
    main()

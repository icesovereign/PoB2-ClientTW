"""Checks that are safe to run without a game, account or network connection."""
import hashlib
import os
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from zipfile import ZipFile
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'src/kit'))
import build
import upstream
import database
import ggpk


class DistributionTests(unittest.TestCase):
    def test_package(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / 'test.zip'
            with patch.object(build, 'ZIP', path), patch.object(build, 'OUT', Path(tmp)):
                build.package()
                first = path.read_bytes()
                build.package()
                self.assertEqual(hashlib.sha256(first).digest(), hashlib.sha256(path.read_bytes()).digest())
            with ZipFile(path) as archive:
                self.assertIsNone(archive.testzip())
                self.assertEqual(len(build.FILES), len(set(build.FILES)))
                for info in archive.infolist():
                    parts = info.filename.split('/')
                    self.assertEqual('PoB2-ClientTW', parts[0])
                    self.assertFalse(set(parts) & {'..','Settings.xml','Builds','paths.json','overrides.tsv',
                                                 'node_modules','work','deps','cache','report','publisher.xml'})
                    self.assertFalse(info.filename.endswith(('.exe','.dll','.otf','.pfx','.key','.datc64','.csd')))
                    if info.filename.endswith('.cmd'):
                        self.assertNotIn(b'\n', archive.read(info).replace(b'\r\n',b''))

    def test_publisher_public_key(self):
        key = ET.parse(ROOT / 'installer/publisher.xml').getroot()
        self.assertEqual([e.tag for e in key], ['Modulus', 'Exponent'])

    def test_git_catalog(self):
        index = json.loads((ROOT / 'src/kit/upstream-index.json').read_text('utf8'))
        for branch in ('master','dev'):
            files = upstream.bundled(index, index[branch])
            for key in ('src/LaunchServer.lua','src/Launch.lua','runtime/socket.dll','runtime/lua51.dll'):
                self.assertIn(key, files)
        self.assertIsNone(upstream.bundled(index,'0'*40))

    def test_catalog_without_deprecated_path_api(self):
        index=json.loads((ROOT/'src/kit/upstream-index.json').read_text('utf8'))
        with patch.object(Path,'is_reserved',create=True,side_effect=AssertionError('Removed in Python 3.15')):
            for branch in ('master','dev'):
                self.assertIn('src/Launch.lua',upstream.bundled(index,index[branch]))
        with patch.object(upstream.os.path,'isreserved',None,create=True):
            for name in ('COM³.txt','nul.log','aux','file.','CONIN$','a?b','file\x01','NUL .txt'):
                self.assertTrue(upstream.reserved_component(name),name)
            for name in ('COM10.dll','AUXiliary','天賦樹.lua','clock.js','normal file.png'):
                self.assertFalse(upstream.reserved_component(name),name)

    def test_git_blob_integrity(self):
        meta=(3,hashlib.sha1(b'blob 3\0abc').hexdigest())
        self.assertTrue(upstream.good(b'abc',meta))
        self.assertFalse(upstream.good(b'bad',meta))

    def test_refuse_unsafe_paths(self):
        index=json.loads((ROOT / 'src/kit/upstream-index.json').read_text('utf8'))
        for key in ['src/Data/../../other', 'runtime/fake:stream', 'src/Modules/a\\b',
                    'runtime/AUX.dll','src/Assets/PRN/icon.png','runtime/CONIN$','runtime/ConOut$.log',
                    'runtime/Lpt².txt','src/Modules/COM1 .lua','src/Data/NUL',
                    'runtime/folder./a','runtime/x /a','runtime/a?b','runtime/f\x01ile',
                    'runtime/a|b','runtime/f*','runtime/a<b','runtime/a>b','runtime/f"ile']:
            with self.subTest(key=key):
                index['files'][key]=[1,'0'*40]
                with self.assertRaisesRegex(ValueError,'Invalid Git path'):
                    upstream.bundled(index,index['master'])
                del index['files'][key]

    @unittest.skipUnless(os.name=='nt', 'Requires .NET Framework')
    def test_python_selection_and_invalid_cache(self):
        # This uses explicit candidates and offline mode. It cannot download or modify system Python.
        with TemporaryDirectory() as tmp:
            home=Path(tmp)/'模擬安裝'
            kit=home/'kit'
            (kit/'deps').mkdir(parents=True)
            for name in ('upstream.py','transfer.py','upstream-index.json'):
                (kit/name).write_bytes((ROOT/'src/kit'/name).read_bytes())
            exe=Path(tmp)/'Probe.exe'
            source=Path(tmp)/'Probe.cs'
            source.write_text("""
using System;
using System.IO;
class Probe {
    static int Main(string[] args) {
        try {
            var result=PythonHost.Resolve(Directory.GetCurrentDirectory(),true,s=>{},args);
            return Array.IndexOf(args,result)>=0?0:1;
        } catch(IOException){return 2;}
    }
}
""",'utf8')
            build.csc('/r:System.IO.Compression.dll','/out:'+str(exe),ROOT/'src/kit/PythonHost.cs',ROOT/'src/kit/Transfer.cs',source)
            def status(*args):
                return subprocess.run([exe,*args],cwd=home,timeout=35,
                                      creationflags=subprocess.CREATE_NO_WINDOW).returncode
            (kit/'deps/python.zip').write_bytes(b'invalid cache')
            self.assertEqual(status(home/'missing.exe'),2)
            self.assertFalse((kit/'deps/py/python.exe').exists())
            if (3,11)<=sys.version_info[:2]<=(3,15):
                self.assertEqual(status(home/'missing.exe',sys.executable),0)

    def test_release_urls(self):
        feed=(ROOT/'installer/Protocol.cs').read_text('utf8')
        self.assertIn('releases/',feed)
        self.assertIn('latest/download/update.json',feed)
        self.assertIn('download/v"+meta.version+"/',feed)
        self.assertNotIn('PoB2-ClientTW/main/',feed)
        for readme in (ROOT/'README.md', ROOT/'src/README.md'):
            self.assertIn('releases/latest/download/PoB2-ClientTW.exe',readme.read_text('utf8'))

    def test_reject_invalid_pack(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/'Content.ggpk').write_bytes(b'bad header'+bytes(128))
            with self.assertRaises(ValueError):ggpk.game_source(root)
            (root/'Bundles2').mkdir()
            (root/'Bundles2/_.index.bin').write_bytes(b'local')
            self.assertEqual(ggpk.game_hash(*ggpk.game_source(root)),hashlib.sha256(b'local').hexdigest())

    def test_database_integrity(self):
        with TemporaryDirectory() as tmp:
            file=Path(tmp)/database.NAME
            file.write_bytes(b'untrusted')
            with self.assertRaisesRegex(ValueError,'SHA-256'):database.read_snapshot(file,'0'*64)
            with self.assertRaises(ValueError):database.validate({'schema':1,'overrides':{}})

    @unittest.skipUnless(sys.platform=='win32' and build.MANIFEST.exists() and build.EXE.exists(),
                         'Run build.py --sign before testing the signed release')
    def test_signed_release(self):
        def verify(d):
            return subprocess.run([build.EXE,'--headless','--verify-release',d],
                                  creationflags=subprocess.CREATE_NO_WINDOW).returncode
        self.assertEqual(verify(build.OUT),0)
        envelope=json.loads(build.MANIFEST.read_text('utf8'))
        release=json.loads(envelope['payload'])
        self.assertEqual(release['version'],build.VERSION)
        for key,path in [('setup_sha256',build.SETUP),('boot_sha256',build.EXE),
                         ('launcher_sha256',build.LAUNCHER),('updater_sha256',build.UPDATER),('kit_sha256',build.ZIP),('database_sha256',build.DATABASE)]:
            self.assertEqual(release[key],hashlib.sha256(path.read_bytes()).hexdigest())
        contents=database.read_snapshot(build.DATABASE,release['database_sha256'])
        self.assertFalse(set(contents['domains']) & {'override','legacy','olditem','custom'})
        with TemporaryDirectory() as tmp:
            d=Path(tmp)
            for name in (build.EXE,build.SETUP,build.UPDATER,build.LAUNCHER):
                (d/name.name).write_bytes(name.read_bytes())
            (d/build.ZIP.name).write_bytes(build.ZIP.read_bytes())
            (d/build.DATABASE.name).write_bytes(build.DATABASE.read_bytes())
            envelope['payload']+=' '
            (d/build.MANIFEST.name).write_text(json.dumps(envelope),'utf8')
            self.assertNotEqual(verify(d),0)
            (d/build.MANIFEST.name).write_bytes(build.MANIFEST.read_bytes())
            (d/build.ZIP.name).write_bytes(b'not the signed package')
            self.assertNotEqual(verify(d),0)
            (d/build.ZIP.name).write_bytes(build.ZIP.read_bytes())
            (d/build.DATABASE.name).write_bytes(b'wrong database')
            self.assertNotEqual(verify(d),0)


if __name__ == '__main__':
    unittest.main()

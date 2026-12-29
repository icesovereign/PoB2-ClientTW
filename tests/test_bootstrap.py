"""Exercise the real signed boot chain locally without network, windows or game processes."""
from pathlib import Path
import os
import json
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import build


@unittest.skipUnless(os.name=='nt' and build.MANIFEST.is_file(), 'Requires a signed local build')
class BootstrapTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)
        self.base=self.path/'Entry with spaces'
        self.base.mkdir()
        self.app=self.base/build.EXE.name
        shutil.copyfile(build.EXE,self.app)
        self.home=self.base/'PoB2-ClientTW'
        self.link=self.base/'PoB2-ClientTW.path'

    def boot(self,*args,fail=False,offline=True):
        log=self.path/'boot.log'
        result=subprocess.run([self.app,'--headless',*(['--offline'] if offline else []),'--log',log,*args],cwd=self.path,
                              timeout=30,creationflags=subprocess.CREATE_NO_WINDOW)
        body=log.read_text('utf8')
        self.assertEqual(result.returncode!=0,fail,body)
        return body

    def ready(self,home):
        tag='0.28.1-test-12345'
        (home/'current.txt').write_text(tag,'ascii')
        version=home/'versions'/tag
        version.mkdir(parents=True)
        (version/'ready.json').write_text('{}','ascii')
        (version/build.EXE.name).write_bytes(b'never execute a test placeholder')

    def test_update_interval(self):
        # Use a signed local bundle to exercise online routing without any network calls.
        import time
        self.boot('--bundle',build.OUT)
        self.ready(self.home)
        self.boot()  # Deploy the three entry points to the simulated installation.
        tag=(self.home/'current.txt').read_text('ascii')
        (self.home/'versions'/tag/'clienttw.version').write_text(build.VERSION,'ascii')
        (self.home/'paths.json').write_text('{"track":"local"}','ascii')
        self.app=self.home/'PoB2 啟動器.exe'
        stamp=self.home/'updates/last-check.json'
        stamp.parent.mkdir(exist_ok=True)
        def check(expected,*args):
            body=self.boot('--bundle',build.OUT,*args,offline=False)
            self.assertIn('Online '+str(expected),body)
        check(True)
        stamp.write_text('{bad','ascii')
        check(True)
        for hours in (25,-1,0,23):
            stamp.write_text(json.dumps(dict(build=tag,version=build.VERSION,upstream='local/',
                utcTicks=str(int((time.time()+62135596800-hours*3600)*10000000)))),'ascii')
            check(hours>=24 or hours<0)
        check(True,'--probe')
        self.app=self.home/'PoB2 更新器.exe'
        check(True)
        self.app=self.home/'PoB2 啟動器.exe'
        (self.home/'versions'/tag/'clienttw.version').write_text('0.0.1','ascii')
        check(True)
        (stamp.parent/'manual-only').touch()
        check(False)

    def test_default_and_launch(self):
        self.assertIn('Worker '+build.SETUP.name,self.boot('--bundle',build.OUT))
        self.assertIn('Bootstrap staged updater only',(self.path/'boot.log').read_text('utf8'))
        self.assertFalse(self.link.exists())
        self.ready(self.home)
        self.assertIn('Manager '+build.VERSION,self.boot())
        self.app.rename(self.path/'outside.exe')
        self.app=self.home/'PoB2 配置器.exe'
        for policy in ('auto','ask','manual'):
            self.assertIn('Policy '+policy,self.boot('--policy',policy))
        self.boot('--policy','unknown',fail=True)
        self.boot('--font','111',fail=True)
        self.assertIn('Policy manual',self.boot())
        self.assertTrue((self.home/'updates/manual-only').exists())
        self.app=self.home/'PoB2 啟動器.exe'
        self.assertIn('Start 0.',self.boot())
        self.app=self.home/'PoB2 更新器.exe'
        self.assertIn('Manager '+build.VERSION,self.boot())
        self.assertTrue((self.home/'updates/manual-only').exists())

    def test_custom_and_switch(self):
        selected=self.path/'自訂 資料夾'
        self.boot('--bundle',build.OUT,'--select-home',selected)
        self.assertEqual(self.link.read_text('utf8'),str(selected))
        self.assertFalse(self.home.exists())
        self.ready(selected)
        self.assertIn('Manager '+build.VERSION,self.boot())
        self.assertTrue((selected/'PoB2 啟動器.exe').is_file())
        self.boot('--bundle',build.OUT,'--select-home',self.home)
        self.assertFalse(self.link.exists())
        self.assertTrue((selected/'current.txt').exists())

    @unittest.skipUnless(os.environ.get('TW_QA_FONT'), 'Optional local runtime font')
    def test_font_without_checkout_or_bootstrap(self):
        sys.path.insert(0,str(ROOT/'src/kit'))
        import baseline
        self.boot('--bundle',build.OUT)
        self.ready(self.home)
        self.boot()
        self.app.rename(self.path/'removed.exe')
        self.app=self.home/'PoB2 配置器.exe'
        source=Path(os.environ['TW_QA_FONT'])
        cache=self.home/'kit/deps/i18n/runtime/SimpleGraphic/Fonts'
        cache.mkdir(parents=True)
        shutil.copyfile(source,cache/'NotoSansCJKtc-Regular.otf')
        cfg=self.home/'paths.json'
        cfg.write_text('{"font":110,"track":"master"}','utf8')
        version=self.home/'versions'/(self.home/'current.txt').read_text('ascii')
        ready=version/'ready.json'
        ready.write_text('{"state":{"font":110},"summary":{}}','utf8')
        fonts=version/'SimpleGraphic/Fonts'
        fonts.mkdir(parents=True)
        otf=fonts/'ClientTW-Fallback.otf'
        tgf=fonts/'UnicodeFallback.tgf'
        otf.write_bytes(b'previous')
        tgf.write_bytes(b'{}')
        for size in (100,105,110,115,120):
            self.assertIn('Font '+str(size),self.boot('--font',str(size)))
            self.assertEqual(json.loads(cfg.read_text('utf8')),dict(font=size,track='master'))
            self.assertEqual(json.loads(ready.read_text('utf8'))['state']['font'],size)
            self.assertEqual(json.loads(tgf.read_text('utf8'))['fonts'][0]['scale'],size/100)
            baseline.fit(source,self.path/'reference.otf',size)
            self.assertEqual(otf.read_bytes(),(self.path/'reference.otf').read_bytes())

    def test_invalid_target(self):
        other=self.path/'other'
        other.mkdir()
        (other/'save.xml').write_text('keep me')
        self.boot('--bundle',build.OUT,'--select-home',other,fail=True)
        self.assertFalse(self.link.exists())
        self.assertEqual([f.name for f in other.iterdir()],['save.xml'])

    def test_invalid_component_never_activated(self):
        fake=self.path/'fake'
        fake.mkdir()
        for f in [build.SETUP,build.LAUNCHER,build.UPDATER,build.MANIFEST]:
            shutil.copyfile(f,fake/f.name)
        (fake/build.LAUNCHER.name).write_bytes(b'wrong file')
        self.boot('--bundle',fake,fail=True)
        self.assertFalse((self.home/'tools/active.txt').exists())
        self.assertIn('Worker '+build.SETUP.name,self.boot('--bundle',build.OUT))

    def test_corrupt_cache_repair(self):
        self.boot('--bundle',build.OUT)
        folder=self.home/'tools'
        active=folder/'active.txt'
        first=active.read_text('ascii')
        (folder/first/build.UPDATER.name).write_bytes(b'wrong file')
        self.boot(fail=True)
        self.assertIn('Worker '+build.SETUP.name,self.boot('--bundle',build.OUT))
        self.assertNotEqual(first,active.read_text('ascii'))

"""Two real Windows builds under a transient test key. Never access the release key."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import build

SIGNER=r'''
using System;
using System.IO;
using System.Text;
using System.Security.Cryptography;
using System.Web.Script.Serialization;
class TestSigner {
    static int Main(string[] dirs){
        try{
            var options=new CspParameters(24){Flags=CspProviderFlags.CreateEphemeralKey};
            using(var rsa=new RSACryptoServiceProvider(2048,options)){
                rsa.PersistKeyInCsp=false;
                File.WriteAllText("installer/publisher.xml",rsa.ToXmlString(false));
                Console.WriteLine("ready");
                if(Console.ReadLine()!="sign")return 1;
                foreach(string dir in dirs){
                    string payload=File.ReadAllText(Path.Combine(dir,"payload.json"));
                    string signature=Convert.ToBase64String(rsa.SignData(Encoding.UTF8.GetBytes(payload),"SHA256"));
                    File.WriteAllText(Path.Combine(dir,"update.json"),new JavaScriptSerializer().Serialize(new{payload,signature}));
                }
            }
            return 0;
        }catch(Exception e){Console.Error.WriteLine(e);return 1;}
    }
}
'''

@unittest.skipUnless(os.name=='nt','Windows .NET Framework')
class ManagerTests(unittest.TestCase):
    def versions(self,base):
        src=base/'installer'
        src.mkdir()
        for path in (ROOT/'installer').glob('*.cs'):
            shutil.copyfile(path,src/path.name)
        signer=base/'TestSigner.exe'
        source=signer.with_suffix('.cs')
        source.write_text(SIGNER,'utf8')
        build.csc('/out:'+str(signer),source)
        dirs=[base/'0.4.0',base/'0.4.1']
        with subprocess.Popen([signer,*dirs],cwd=base,stdout=subprocess.PIPE,stdin=subprocess.PIPE,
                              text=True,creationflags=subprocess.CREATE_NO_WINDOW) as proc:
            try:
                self.assertEqual(proc.stdout.readline().strip(),'ready')
                for i,out in enumerate(dirs):
                    out.mkdir()
                    names=('EXE','UPDATER','LAUNCHER','SETUP')
                    dest={n:out/getattr(build,n).name for n in names}
                    with patch.multiple(build,ROOT=base,BUILD=base/'build',VERSION=out.name,**dest):
                        build.installer(signing=True)
                    def sha(role):return hashlib.sha256(dest[role].read_bytes()).hexdigest()
                    if not i:
                        bootstrap=sha('EXE')
                        (src/'bootstrap.lock.json').write_text(json.dumps(dict(version=out.name,sha256=bootstrap)),'utf8')
                        shutil.copyfile(dest['EXE'],base/'build'/('bootstrap-'+bootstrap+'.exe'))
                    self.assertEqual(sha('EXE'),bootstrap)
                    obj=dict(product='PoB2-ClientTW',protocol=1,updater_api=1,version=out.name,
                        kit_sha256='0'*64,database_sha256='0'*64,boot_sha256=bootstrap,
                        setup_sha256=sha('SETUP'),launcher_sha256=sha('LAUNCHER'),updater_sha256=sha('UPDATER'))
                    (out/'payload.json').write_text(json.dumps(obj),'utf8')
                proc.communicate('sign\n',timeout=20)
                self.assertEqual(proc.returncode,0)
            finally:
                if proc.poll() is None:proc.kill()
        return dirs

    def test_handoff_failure_repair_and_no_downgrade(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        base=Path(temp.name)
        first,second=self.versions(base)
        home=base/'PoB2-ClientTW'
        boot=base/build.EXE.name
        shutil.copyfile(first/boot.name,boot)
        trace=base/'trace.log'
        def run(exe,*args,fail=False):
            p=subprocess.run([exe,'--headless','--offline','--log',trace,*args],cwd=base,
                             creationflags=subprocess.CREATE_NO_WINDOW,timeout=30)
            text=trace.read_text('utf8')
            self.assertEqual(p.returncode!=0,fail,text)
            return text
        initial=run(boot,'--bundle',first)
        self.assertIn('Bootstrap staged updater only',initial)
        self.assertIn('Updater preparing launcher and installer',initial)
        tools=home/'tools'
        ptr=tools/'active.txt'
        old=ptr.read_text('ascii')
        tag='0.28.1-test-12345'
        (home/'current.txt').write_text(tag,'ascii')
        v=home/'versions'/tag
        v.mkdir(parents=True)
        (v/'ready.json').write_text('{}','ascii')
        (v/build.EXE.name).write_bytes(b'test only')
        run(boot)
        helper=home/build.GEAR.name
        self.assertEqual(helper.read_bytes(),(first/build.GEAR.name).read_bytes())
        (home/'Gear').mkdir()
        (home/'Gear'/'sample.txt').write_text('preserve','ascii')
        boot.unlink()
        update=home/'PoB2 更新器.exe'
        play=home/'PoB2 啟動器.exe'
        # A bad updater must not run. A good updater with a bad companion must not commit.
        for f in (build.UPDATER,build.LAUNCHER):
            path=second/f.name
            original=path.read_bytes()
            path.write_bytes(b'corrupt')
            trace1=run(update,'--bundle',second,fail=True)
            self.assertEqual('Manager 0.4.1' in trace1,f==build.LAUNCHER)
            self.assertEqual(ptr.read_text('ascii'),old)
            self.assertIn('Launcher 0.4.0',run(play))
            path.write_bytes(original)
        trace2=run(update,'--bundle',second)
        self.assertIn('Self update 0.4.0 -> 0.4.1-',trace2)
        self.assertIn('Manager 0.4.1',trace2)
        self.assertLess(trace2.index('Worker checks passed'),trace2.index('Activated 0.4.1'))
        active=ptr.read_text('ascii')
        self.assertTrue(active.startswith('0.4.1-'))
        self.assertEqual((tools/'previous.txt').read_text('ascii'),old)
        self.assertEqual((tools/old/build.UPDATER.name).read_bytes(),(first/build.UPDATER.name).read_bytes())
        self.assertIn('Launcher 0.4.1',run(update,'--bundle',first))
        self.assertEqual(ptr.read_text('ascii'),active)
        self.assertIn('Start '+tag,run(play))
        self.assertEqual(helper.read_bytes(),(second/build.GEAR.name).read_bytes())
        self.assertEqual((home/'Gear'/'sample.txt').read_text('ascii'),'preserve')
        self.assertEqual((home/'current.txt').read_text('ascii'),tag)
        self.assertIn('Policy manual',run(home/'PoB2 配置器.exe','--policy','manual'))
        # A second player can still start from the original binary and install the new release.
        fresh=base/'fresh'
        trace3=run(first/boot.name,'--select-home',fresh,'--bundle',second)
        self.assertIn('Manager 0.4.1',trace3)
        self.assertTrue((fresh/'tools/active.txt').read_text('ascii').startswith('0.4.1-'))

"""Local-only interruption, restart, integrity, and Git fallback tests."""
import hashlib
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import io
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from unittest.mock import patch
import urllib.error
import zipfile

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/'src/kit')]
import build
import transfer
import upstream

BODY=b'01234567'*32768
URL='https://example.invalid/sample'

class Reply(io.BytesIO):
    def __init__(self,body,status=200,**headers):
        super().__init__(body)
        self.status=status
        self.headers=headers

class TransferTests(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.part=self.root/'blob.part'
        self.wait=self.enterContext(patch.object(transfer.time,'sleep'))

    def get(self,**args):
        return transfer.fetch(URL,len(BODY),part=self.part,valid=lambda b:b==BODY,**args)

    def test_partial_restart_and_retry_after(self):
        with patch.object(transfer,'request',side_effect=[
            Reply(BODY[:321],**{'Content-Length':str(len(BODY))}),TimeoutError()]):
            with self.assertRaises(transfer.DownloadPaused):self.get(attempts=1)
        self.assertEqual(self.part.read_bytes(),BODY[:321])
        with patch.object(transfer,'request',side_effect=[
            urllib.error.HTTPError(URL,429,'slow',{'Retry-After':'5'},None),
            Reply(BODY[321:],206,**{'Content-Range':f'bytes 321-{len(BODY)-1}/{len(BODY)}'})]) as req:
            self.assertEqual(self.get(),BODY)
            self.assertEqual([c.args[1] for c in req.call_args_list],[321,321])
            self.assertGreaterEqual(self.wait.call_args.args[0],5)
        with patch.object(transfer,'request',side_effect=AssertionError):
            self.assertEqual(self.get(),BODY)

    def test_ignored_range_replaces_instead_of_appending(self):
        self.part.write_bytes(BODY[:100])
        with patch.object(transfer,'request',return_value=Reply(BODY)):
            self.assertEqual(self.get(),BODY)

    def test_invalid_range_and_bad_digest_are_not_published(self):
        self.part.write_bytes(BODY[:15])
        with patch.object(transfer,'request',side_effect=[
            Reply(b'abc',206,**{'Content-Range':'bytes 2-4/5'}),
            Reply(b'x'*len(BODY)),Reply(BODY)]) as req:
            self.assertEqual(self.get(),BODY)
            self.assertEqual([c.args[1] for c in req.call_args_list],[15,0,0])
        self.part.unlink()
        with patch.object(transfer,'request',return_value=Reply(b'bad')):
            with self.assertRaises(transfer.InvalidResponse):self.get(attempts=1)

    def test_partial_zip_salvages_only_verified_files(self):
        sha='a'*40
        dataset={'src/Data/%s.lua'%i:('data'+str(i)).encode() for i in range(90)}
        files={k:(len(b),hashlib.sha1(b'blob %d\0'%len(b)+b).hexdigest()) for k,b in dataset.items()}
        buf=io.BytesIO()
        with zipfile.ZipFile(buf,'w',compression=zipfile.ZIP_DEFLATED) as z:
            for i,k in enumerate(dataset):
                z.writestr('PathOfBuilding-PoE2-'+sha+'/'+k,b'bad!' if i==0 else dataset[k])
                if i==79:boundary=buf.tell()
        data=buf.getvalue()
        requested=[]
        def serve(url,offset,timeout):
            if 'codeload' in url:
                return Reply(data if offset else data[:boundary],**{'Content-Length':str(len(data))})
            key=url.split(sha+'/')[1]
            requested.append(key)
            return Reply(dataset[key])
        with patch.object(transfer,'request',side_effect=serve):
            dest=upstream.materialize(self.root,sha,files)
        self.assertEqual(set(requested),set(list(dataset)[80:])|{'src/Data/0.lua'})
        for k,b in dataset.items():self.assertEqual((dest/k).read_bytes(),b)
        self.assertFalse((self.root/('.parts-'+sha)).exists())

    def test_no_range_keeps_large_archive(self):
        self.part.write_bytes(b'prefix')
        with patch.object(transfer,'request',return_value=Reply(BODY)):
            with self.assertRaises(transfer.NoRange):
                transfer.fetch(URL,len(BODY),part=self.part,archive=True,valid=lambda f:False)
        self.assertEqual(self.part.read_bytes(),b'prefix')

    @unittest.skipUnless(sys.platform=='win32','Windows .NET Framework host')
    def test_windows_transfer_loopback(self):
        seen=[]
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def do_GET(self):
                seen.append(self.headers.get('Range'))
                if len(seen)==1:
                    self.send_error(503)
                    return
                start=0 if len(seen)==2 else 65536
                self.send_response(206 if start else 200)
                self.send_header('Content-Length',str(len(BODY)-start))
                if start:self.send_header('Content-Range',f'bytes {start}-{len(BODY)-1}/{len(BODY)}')
                self.end_headers()
                self.wfile.write(BODY[start:] if start else BODY[:65536])
                self.close_connection=True
        cs=self.root/'Test.cs'
        exe=cs.with_suffix('.exe')
        cs.write_text('''
using System;
using System.IO;
using System.Linq;
class Test {
    static int Main(string[] args){
        try{
        var expected=File.ReadAllBytes(args[1]);
        var got=Transfer.Get(new[]{args[0]},u=>u.IsLoopback,expected.Length,4000,4,
            args[1]+".part",data=>data.SequenceEqual(expected));
        return expected.SequenceEqual(got)?0:1;
        }catch(Exception e){Console.Error.WriteLine(e);return 2;}
    }
}''','utf8')
        build.csc('/out:'+str(exe),ROOT/'src/kit/Transfer.cs',cs)
        target=self.root/'expected'
        target.write_bytes(BODY)
        with ThreadingHTTPServer(('127.0.0.1',0),Handler) as server:
            worker=Thread(target=server.serve_forever,daemon=True)
            worker.start()
            try:
                subprocess.run([exe,'http://127.0.0.1:%d/'%server.server_port,target],
                    timeout=22,creationflags=subprocess.CREATE_NO_WINDOW,check=True)
            finally:server.shutdown()
        self.assertEqual(seen,[None,None,'bytes=65536-'])

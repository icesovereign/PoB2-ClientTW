"""Retry public downloads. A persistent part always belongs to one immutable object."""
import http.client
import io
import os
import random
import re
import time
import urllib.error
import urllib.request

class NoRange(OSError):
    """The archive host cannot resume. Switch to validated individual files."""

class InvalidResponse(OSError):
    pass

class DownloadPaused(OSError):
    pass

class HTTPSRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        if not newurl.startswith('https://'):
            raise ValueError('Expected HTTPS')
        return super().redirect_request(req,fp,code,msg,headers,newurl)

def request(url,offset,timeout):
    if not url.startswith('https://'):
        raise ValueError('Expected HTTPS')
    headers={'User-Agent':'PoB2-ClientTW/4','Accept-Encoding':'identity'}
    if offset:headers['Range']='bytes=%d-'%offset
    req=urllib.request.Request(url,headers=headers)
    return urllib.request.build_opener(HTTPSRedirect).open(req,timeout=timeout)

def receive(response,out,limit,archive,offset):
    length=response.headers.get('Content-Length')
    if length is not None and not re.fullmatch(r'\d{1,15}',length):
        raise InvalidResponse('Invalid Content-Length')
    total=int(length) if length else None
    if response.status==206:
        match=re.fullmatch(r'bytes (\d{1,15})-(\d{1,15})/(\d{1,15})',response.headers.get('Content-Range',''))
        if not match or not offset:raise InvalidResponse('Invalid range')
        start,end,size=map(int,match.groups())
        if start!=offset or start>end or end>=size or (total is not None and total!=end-start+1):
            raise InvalidResponse('Unexpected range')
        total=size
    elif response.status==200:
        if offset and archive:
            raise NoRange('伺服器不支援整包續傳')
        out.seek(0)
        out.truncate()
    else:raise InvalidResponse('Unexpected HTTP status')
    if total is not None and total>limit:raise InvalidResponse('Response too large')
    at=time.monotonic()
    while True:
        try:
            block=response.read1(128*1024)
        except http.client.IncompleteRead as err:
            if err.partial and out.tell()+len(err.partial)<=limit:out.write(err.partial)
            raise
        if not block:break
        if out.tell()+len(block)>limit:raise InvalidResponse('Response too large')
        out.write(block)
        if archive and time.monotonic()-at>=4:
            print('已下載 %.1f MB'%(out.tell()/1048576),flush=True)
            at=time.monotonic()
    if total is not None and out.tell()!=total:raise ConnectionError('Incomplete response')

def fetch(url,limit,timeout=45,*,part=None,valid=None,archive=False,attempts=8):
    """Return verified bytes, or a path for archives. Callers discard parts only after commit."""
    if part is not None:
        if valid is None:raise ValueError('Missing integrity check')
        part.parent.mkdir(parents=True,exist_ok=True)
        if part.is_symlink():raise ValueError('Unexpected download link')
    def result():
        out.flush()
        return part if archive else out.getvalue() if part is None else part.read_bytes()
    with (part.open('a+b') if part else io.BytesIO()) as out:
        best=out.seek(0,os.SEEK_END)
        if best>limit:
            out.truncate(0)
            best=0
        if best:
            previous=result()
            if valid(previous):return previous
            del previous
        stalls=0
        while True:
            if part is None:out.seek(0);out.truncate()
            offset=out.seek(0,os.SEEK_END)
            retry_after=0
            try:
                with request(url,offset,timeout) as r:receive(r,out,limit,archive,offset)
                data=result()
                if valid is None or valid(data):return data
                del data
                raise InvalidResponse('下載校驗不符')
            except NoRange:raise
            except (OSError,http.client.HTTPException) as err:
                if getattr(err,'filename',None) and not isinstance(err,urllib.error.URLError):raise
                if isinstance(err,urllib.error.HTTPError):
                    err.close()
                    if err.code==416:
                        if archive:raise NoRange('整包無法續傳') from err
                        out.truncate(0)
                    elif err.code<500 and err.code not in (408,425,429):raise
                    delay=err.headers.get('Retry-After','')
                    if delay.isdecimal():retry_after=min(60,int(delay))
                if isinstance(err,InvalidResponse):
                    if archive and offset:raise NoRange('整包續傳回應無效') from err
                    out.truncate(0)
                size=out.seek(0,os.SEEK_END)
                if part and size>best:
                    best,stalls=size,0
                else:stalls+=1
                if stalls>=attempts:
                    if part and not isinstance(err,InvalidResponse):
                        raise DownloadPaused('多次嘗試仍無法下載，已保留進度。') from err
                    raise
                wait=max(retry_after,min(16,2**max(0,stalls-1)))+random.random()/2
                print('下載暫停，保留 %.1f MB，%.1f 秒後重試。'%(size/1048576,wait),flush=True)
                time.sleep(wait)

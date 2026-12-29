// Shared by the bootstrap, installed entry points, installer and private Python host.
using System;
using System.IO;
using System.Net;
using System.Text.RegularExpressions;
using System.Threading;

internal sealed class DownloadPaused : IOException {
    internal DownloadPaused(string message):base(message){}
}

internal static class Transfer {
    static HttpWebResponse Open(string url,Func<Uri,bool> allowed,int timeout,int offset){
        ServicePointManager.SecurityProtocol|=SecurityProtocolType.Tls12;
        Uri current=new Uri(url);
        for(int hop=0;hop<6;hop++){
            if(!allowed(current))throw new InvalidDataException("非預期的下載位置。");
            var req=(HttpWebRequest)WebRequest.Create(current);
            req.Timeout=req.ReadWriteTimeout=timeout;
            req.UserAgent="PoB2-ClientTW/4";
            req.AllowAutoRedirect=false;
            req.Headers[HttpRequestHeader.AcceptEncoding]="identity";
            if(offset>0)req.AddRange(offset);
            var res=(HttpWebResponse)req.GetResponse();
            int code=(int)res.StatusCode;
            if(code!=301 && code!=302 && code!=303 && code!=307 && code!=308)return res;
            using(res){
                string next=res.Headers[HttpResponseHeader.Location];
                if(String.IsNullOrEmpty(next))throw new IOException("缺少重新導向網址。");
                current=new Uri(current,next);
            }
        }
        throw new IOException("重新導向次數過多。");
    }

    // Only immutable, hash-pinned downloads use a partial file. Metadata always starts fresh.
    static byte[] Read(HttpWebResponse response,Stream file,int limit){
        long offset=file.Length, total=response.ContentLength;
        if(response.StatusCode==HttpStatusCode.PartialContent){
            var m=Regex.Match(response.Headers["Content-Range"]??"", @"^bytes (\d+)-(\d+)/(\d+)$");
            long start,end;
            if(offset==0 || !m.Success || !long.TryParse(m.Groups[1].Value,out start) ||
               !long.TryParse(m.Groups[2].Value,out end) || !long.TryParse(m.Groups[3].Value,out total) ||
               start!=offset || end<start || end>=total ||
               (response.ContentLength>=0 && end-start+1!=response.ContentLength))
                throw new InvalidDataException("續傳位置不符。");
        }else if(response.StatusCode==HttpStatusCode.OK){
            file.SetLength(0);
        }else throw new IOException("伺服器回應異常。");
        if(total>limit)throw new InvalidDataException("下載超出大小限制。");
        file.Position=file.Length;
        using(var input=response.GetResponseStream()){
            byte[] buffer=new byte[32768];
            int n;
            while((n=input.Read(buffer,0,buffer.Length))>0){
                if(file.Length+n>limit)throw new InvalidDataException("下載超出大小限制。");
                file.Write(buffer,0,n);
            }
        }
        if(total>=0 && file.Length!=total)throw new EndOfStreamException("下載中斷。");
        return Bytes(file);
    }
    static byte[] Bytes(Stream file){
        file.Position=0;
        using(var reader=new BinaryReader(file,System.Text.Encoding.UTF8,true))
            return reader.ReadBytes((int)file.Length);
    }
    internal static byte[] Get(string[] sources,Func<Uri,bool> allowed,int limit,int timeout,int attempts,
                              string part=null,Func<byte[],bool> valid=null,Action<string> log=null){
        if(part!=null){
            if(valid==null)throw new ArgumentException("Missing digest check");
            Directory.CreateDirectory(Path.GetDirectoryName(part));
            if(File.Exists(part) && (File.GetAttributes(part)&FileAttributes.ReparsePoint)!=0)
                throw new InvalidDataException("暫存檔不能是連結。");
        }
        using(Stream file=part==null?(Stream)new MemoryStream():File.Open(part,FileMode.OpenOrCreate,FileAccess.ReadWrite,FileShare.None)){
            if(file.Length>limit)file.SetLength(0);
            if(file.Length>0){
                byte[] cached=Bytes(file);
                if(valid(cached))return cached;
            }
            long best=file.Length;
            int turns=0,stalls=0;
            while(true){
                if(part==null)file.SetLength(0);
                string url=sources[turns++%sources.Length];
                if(log!=null)log((file.Length>0?"正在續傳 ":"正在下載 ")+new Uri(url).Host+
                    (file.Length>0?"  "+(file.Length/1024)+" KB":""));
                int wait=Math.Min(16000,1000<<Math.Min(4,stalls));
                try{
                    byte[] bytes;
                    using(var response=Open(url,allowed,timeout,(int)file.Length))bytes=Read(response,file,limit);
                    if(valid==null || valid(bytes))return bytes;
                    throw new InvalidDataException("下載校驗不符。");
                }catch(Exception e){
                    var web=e as WebException;
                    if(web!=null){
                        using(var response=web.Response as HttpWebResponse){
                            if(response!=null){
                                int code=(int)response.StatusCode,seconds;
                                if(code==416)file.SetLength(0);
                                if(int.TryParse(response.Headers["Retry-After"],out seconds) && seconds>0)
                                    wait=Math.Min(60,seconds)*1000;
                                if(code>=400 && code<500 && code!=408 && code!=416 && code!=425 && code!=429 &&
                                   sources.Length==1 && code!=404)throw;
                            }
                        }
                    }else if(e is InvalidDataException){
                        file.SetLength(0);
                        if(valid==null)throw;
                    }else if(!(e is IOException))throw;
                    file.Flush();
                    if(part!=null && file.Length>best){best=file.Length;stalls=0;}
                    else stalls++;
                    if(stalls>=attempts){
                        if(part!=null && !(e is InvalidDataException))
                            throw new DownloadPaused("多次嘗試仍無法下載，已保留進度。網路恢復後可繼續。");
                        throw;
                    }
                    if(log!=null)log("連線中斷或資料不完整，"+(wait/1000)+" 秒後重試。");
                    Thread.Sleep(wait);
                }
            }
        }
    }
}

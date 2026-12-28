from pathlib import Path
from collections import Counter, defaultdict
import struct,re,os,json,sys
HERE=Path(__file__).resolve().parent
ROOT=Path(os.environ.get('POB_ROOT',r'.'))
SOURCE=Path(os.environ.get('TW_SOURCE',ROOT/'Source'/'PathOfBuilding-PoE2'))
SRC=SOURCE/'src' if (SOURCE/'src/GameVersions.lua').is_file() else SOURCE
RUNTIME=SOURCE/'runtime' if SRC!=SOURCE else SOURCE
I18N=Path(os.environ.get('TW_I18N',ROOT/'Source/PathOfBuilding-PoE2-i18n'))
PORTABLE=ROOT/'PoeCharm2'/'PathOfBuildingCommunity-PoE2-Portable'
LATEST=re.findall(r'"(\d+_\d+)"',re.search(r'\btreeVersionList\s*=\s*\{([^}]+)\}',(SRC/'GameVersions.lua').read_text('utf8'))[1])[-1]
CACHE=Path(os.environ.get('TW_CACHE',HERE/'cache'))
BAL=CACHE/'data'/'balance'
TW=BAL/'traditional chinese'
REPORT=Path(os.environ.get('TW_REPORT',HERE/'report'))
REPORT.mkdir(exist_ok=True,parents=True)
SIZES=dict(Int=4,UInt16=2,UInt=4,Float=4,String=8,Key=16,ShortKey=8,Enum=4,Bool=1,Interval=8)
spec={}
specfile=SRC/'Export/spec.lua'
if not specfile.exists():specfile=HERE/'support/spec.lua'
for name,cols in re.findall(r'^\t(\w+)=\{(.*?)^\t\}', specfile.read_text('utf8'),re.M|re.S):
    off=0;fields={}
    for ls,nm,tp in re.findall(r'list=(\w+),\s+name="(.*?)",\s+refTo=".*?",\s+type="(.*?)"',cols):
        fields[off]=(nm,('list' if ls=='true' else tp))
        off+=16 if ls=='true' else SIZES.get(tp,0)
    spec[name]=(off,fields)
class Table:
    def __init__(self,path):
        b=self.b=path.read_bytes()
        self.n=int.from_bytes(b[:4],'little')
        pos=b.find(b'\xbb'*8)
        while pos>=0 and self.n and (pos-4)%self.n:pos=b.find(b'\xbb'*8,pos+1)
        assert pos>=4,path
        self.pos=pos
        self.width=(pos-4)//self.n if self.n else 0
    def get(self,row,off):
        ptr=struct.unpack_from('<Q',self.b,4+row*self.width+off)[0]+self.pos
        if ptr<self.pos+8 or ptr+4>len(self.b):return None
        end=self.b.find(b'\0\0\0\0',ptr)
        if end<0:return None
        end+=(end-ptr)%2
        if self.b[end:end+4]!=b'\0'*4:return None
        try:return self.b[ptr:end].decode('utf-16-le')
        except UnicodeError:return None
def infer(a,b):
    test=sorted(set([0,a.n-1,*[int((a.n-1)*i/10) for i in range(1,10)]]))
    for off in range(a.width-7):
        if all(t.get(i,off)!=None for t in (a,b) for i in test):
            yield off
def pair(path):
    a=Table(BAL/path.name); b=Table(path)
    assert (a.n,a.width)==(b.n,b.width),path
    w,fields=spec.get(path.stem,(0,{}))
    cols={off:nm for off,(nm,tp) in fields.items() if tp=='String'} if w==a.width else {}
    if a.n and w!=a.width:
        for off in infer(a,b):
            # A real string field addresses the start of a UTF-16 string in
            # both tables (not the middle of another column or a list).
            def valid(t,j):
                ptr=struct.unpack_from('<Q',t.b,4+j*t.width+off)[0]+t.pos
                if ptr<8+t.pos or ptr+4>len(t.b):return False
                s=t.get(j,off)
                return s!=None and not re.search('[\\x00-\\x08\\x0b\\x0c\\x0e-\\x1f]',s)
            if all(valid(t,j) for j in range(a.n) for t in (a,b)):
                cols[off]='@'+str(off)
    return a,b,cols
if __name__=='__main__':
    for p in sorted(TW.glob('*.datc64')):
        a,b,cols=pair(p)
        w,fields=spec.get(p.stem,(0,{}))
        if p.stem in 'activeskills passiveskills baseitemtypes words clientstrings gemeffects keywordpopups characters ascendancy gemtags itemclasses mods monstervarieties skillgeminfo flavourtext supportgemfamily'.split():
            print(p.stem,a.n,a.width,w,cols)
            if p.stem=='passiveskills':print(fields)
            print([(a.get(0,k) or '')[:33]+' => '+(b.get(0,k) or '')[:28] for k in cols][:8])
        if not cols and a.n: print('NO COL',p.stem,a.n,w,a.width)

"""Adjust only the local fallback's vertical metrics. Keep glyphs, widths and line height unchanged."""
import struct
from pathlib import Path

# Fitted to bitmap ink bounds in Liberation Sans, Fontin and Vera, weighted for UI heights 12-20.
ASCENDERS={100:1087,105:1069,110:1029,115:1015,120:975}
MAGIC=0xB1B0AFBA
GAME_FONT='art/2dart/fonts/notosanscjktc-regular.ttf'
GAME_SHA256='a14b9a4025816e7a305b2ad432092140c3a1f1f66a6b0f01711f2ec1e3cff85c'
def client_face(cache):
    from hashlib import sha256
    p=Path(cache)/GAME_FONT
    if p.is_file() and p.stat().st_size<32*1024**2 and sha256(p.read_bytes()).hexdigest()==GAME_SHA256:return p
def checksum(buf):
    if len(buf)%4:buf=bytes(buf)+b'\0'*(-len(buf)%4)
    return sum(int.from_bytes(buf[i:i+4],'big') for i in range(0,len(buf),4)) & 0xffffffff
def tables(b):
    return {b[pos:pos+4].decode('ascii'):(pos+4,*struct.unpack_from('>II',b,pos+8)) for pos in range(12,12+16*int.from_bytes(b[4:6],'big'),16)}
def fit(file,destination,percent):
    b=bytearray(Path(file).read_bytes())
    idx=tables(b)
    chk,off,length=idx['hhea']
    head=idx['head'][1]
    if struct.unpack_from('>hh',b,off+4)!=(1160,-288):raise ValueError('Unexpected CJK font metrics')
    asc=ASCENDERS[percent]
    struct.pack_into('>hh',b,off+4,asc,asc-1448)
    struct.pack_into('>I',b,chk,checksum(b[off:off+length]))
    struct.pack_into('>I',b,head+8,0)
    # One full-file checksum following the OpenType table directory convention.
    total=sum(x[0] for x in struct.iter_unpack('>I',b))
    struct.pack_into('>I',b,head+8,(MAGIC-total)&0xffffffff)
    Path(destination).write_bytes(b)
def check(file,percent):
    b=Path(file).read_bytes()
    _,off,_=tables(b)['hhea']
    asc,desc=struct.unpack_from('>hh',b,off+4)
    if asc!=ASCENDERS[percent] or asc-desc!=1448 or (sum(x[0] for x in struct.iter_unpack('>I',b))&0xffffffff)!=MAGIC:
        raise ValueError('Fallback font validation failed')
    return asc

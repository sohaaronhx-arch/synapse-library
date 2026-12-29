"""Fixed reversible record templates with canonical byte tests and literal fallback."""
import sqlite3,json,zlib,hashlib
from .pages7 import decode as old_decode,encode as old_encode
class Damage(ValueError):pass
def hex8(buf):
    if len(buf)!=32:raise Damage('digest length')
    return buf.hex()
sqlite3.register_converter('SYN_SHA8_BLOB',hex8)
canonical=json.JSONEncoder(ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False).encode
def unpack(buf):
    if buf[:2]==b'\x08R':
        key,label,aliases=json.loads(buf[2:])
        return dict(entity=key,label=label,aliases=aliases)
    if buf[:2]!=b'\x08F':raise Damage('template')
    h=hex8(buf[2:34])
    e,p,v,src,cap,uid,sig=json.loads(buf[34:])
    return dict(cond='',confidence=0.5,copies=[],dependencies=[],digest=h,e=e,equivalent=[],
        grade='review',hi=None,kind='fact',lo=0,origin='curator',p=p,previous=None,raw_name=e,
        reviewer='operator',signature=sig,src=src,v=v,trace=dict(capture=cap,collector=src,
            common=[],digest=h,mode='original',receipt=cap,requires=[],uid=uid,verifier='operator'))
def encode(op,d,s):
    if op=='register':
        buf=b'\x08R'+canonical([d['entity'],d['label'],d['aliases']]).encode()
    elif op=='put' and d['kind']=='fact' and (t:=d.get('trace')) and t.get('mode')=='original':
        buf=b'\x08F'+bytes.fromhex(d['digest'])+canonical([d['e'],d['p'],d['v'],d['src'],
                     t['capture'],t['uid'],d['signature']]).encode()
    else:buf=None
    if buf and len(buf)<len(s.encode()) and canonical(unpack(buf))==s:return buf
    return old_encode(s)
def decode(buf):
    try:
        return unpack(buf) if isinstance(buf,bytes) and buf[:1]==b'\x08' else old_decode(buf)
    except (TypeError,ValueError,IndexError,zlib.error,RecursionError) as e:raise Damage('damaged event') from e
def pack_body(raw):
    if len(raw)>=64:
        data=zlib.compress(raw,2)
        if len(data)<len(raw):return b'Z'+data
    return b'R'+raw
def body(buf,h,legacy):
    try:
        if legacy or buf[:1]==b'Z':
            obj=zlib.decompressobj()
            raw=obj.decompress(buf if legacy else buf[1:],8000001)
            if not obj.eof or obj.unused_data or obj.unconsumed_tail:raise Damage('frame')
        elif buf[:1]==b'R':raw=buf[1:]
        else:raise Damage('body tag')
        if hashlib.sha256(raw).hexdigest()!=h:raise Damage('digest')
        return raw
    except (TypeError,ValueError,zlib.error) as e:raise Damage('body') from e

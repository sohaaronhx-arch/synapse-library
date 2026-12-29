"""KCR/1. Inert bytes only, independently pinned manifest, range access and atomic decode."""
from pathlib import Path
import json,hashlib,os,re,struct,tempfile,zlib
from .codec8 import Damage,canonical
from .pages7 import staged
MAGIC=b'SYN-KCR\x01'
LIMIT=262144
MAX_INDEX=16*1024*1024
DIG=re.compile(rb'[0-9a-f]{64}')
NUM=re.compile(rb'"v":"(-?[0-9]{1,100})"')
def digest(b):return hashlib.sha256(b).hexdigest()
def sha_file(p):
    obj=hashlib.sha256()
    with open(p,'rb') as f:
        for b in iter(lambda:f.read(1048576),b''):obj.update(b)
    return obj.hexdigest()
def transform(raw):
    if b'\xff' in raw:return
    first=[]
    for m in NUM.finditer(raw):
        first.append(int(m[1]))
        if len(first)==2:break
    if first:
        a=first[0]
        step=first[-1]-a
        count=exceptions=0
        def emit(m):
            nonlocal count,exceptions
            expect=str(a+step*count).encode()
            count+=1
            if m[1]==expect:return b'\xffN'
            exceptions+=1
            return b'\xffE'+bytes([len(m[1])])+m[1]
        data=NUM.sub(emit,raw)
        params=canonical([a,step,count,exceptions]).encode()
        return b'A'+struct.pack('<H',len(params))+params+data
    if DIG.search(raw):
        return b'H'+DIG.sub(lambda m:b'\xffH'+bytes.fromhex(m[0].decode()),raw)
def inverse(data):
    kind=data[:1]
    if kind==b'A':
        n=struct.unpack_from('<H',data,1)[0]
        if n>512:raise Damage('parameter length')
        a,step,count,exceptions=json.loads(data[3:3+n])
        if not all(type(x)==int and abs(x)<10**102 for x in (a,step,count,exceptions)):raise Damage('parameters')
        pos=3+n
    elif kind==b'H':
        pos=1
        count=exceptions=0
    else:raise Damage('unknown transform')
    i=e=0
    out=bytearray()
    while pos<len(data):
        j=data.find(b'\xff',pos)
        if j<0:
            out.extend(data[pos:])
            break
        out.extend(data[pos:j])
        tag=data[j+1:j+2]
        if kind==b'H' and tag==b'H' and j+34<=len(data):
            out.extend(data[j+2:j+34].hex().encode())
            pos=j+34
        elif kind==b'A' and tag in (b'N',b'E'):
            if tag==b'E':
                n=data[j+2]
                if n>101 or j+3+n>len(data):raise Damage('residual length')
                value=data[j+3:j+3+n];pos=j+3+n;e+=1
            else:value=str(a+step*i).encode();pos=j+2
            out.extend(b'"v":"'+value+b'"');i+=1
        else:raise Damage('bad instruction')
        if len(out)>LIMIT:raise Damage('expansion limit')
    if (i,e)!=(count,exceptions) or len(out)>LIMIT:raise Damage('wrong count')
    return bytes(out)
def expand(mode,data):
    try:
        if mode=='raw':return data
        obj=zlib.decompressobj()
        raw=obj.decompress(data,2*LIMIT+1)
        if not obj.eof or obj.unused_data or obj.unconsumed_tail or len(raw)>2*LIMIT:raise Damage('bad compressed frame')
        if mode=='z':return raw
        if mode not in ('H','A') or raw[:1]!=mode.encode():raise Damage('type')
        return inverse(raw)
    except (ValueError,IndexError,struct.error,TypeError,zlib.error,OverflowError,RecursionError) as exc:
        raise Damage('block rejected') from exc
def choose(raw,plain=False):
    mode,stored='raw',raw
    basic=zlib.compress(raw,3)
    if len(basic)<len(raw):mode,stored='z',basic
    candidate=None if plain else transform(raw)
    if candidate:
        compressed=zlib.compress(candidate,3)
        if len(compressed)<len(stored):
            try:
                if expand(chr(candidate[0]),compressed)==raw:return chr(candidate[0]),compressed
            except Damage:pass
    if expand(mode,stored)!=raw:return 'raw',raw
    return mode,stored
def indexes(b):
    return dict(fts=b.fts,concepts=b.concepts)

def validate_indexes(value):
    if (type(value)!=dict or set(value)!={'fts','concepts'}
            or any(type(v)!=bool for v in value.values())):
        raise ValueError('缺少有效索引设置。请核对原件并明确选择索引模式。')
    return value

def pack(src,dest,plain=False,*,config=None):
    h=hashlib.sha256()
    rows=[];total=0
    with staged(Path(dest)) as tmp:
        with open(src,'rb') as f,open(tmp,'xb') as out:
            out.write(MAGIC)
            while raw:=f.read(LIMIT):
                h.update(raw);total+=len(raw)
                mode,data=choose(raw,plain)
                rows.append([out.tell(),len(data),len(raw),mode,digest(data),digest(raw)])
                out.write(data)
                if len(rows)>90000:raise ValueError('split archive')
            manifest=dict(format='KCR/1',block=LIMIT,size=total,sha256=h.hexdigest(),rows=rows)
            if config is not None:manifest['indexes']=validate_indexes(config)
            index=canonical(manifest).encode()
            if len(index)>MAX_INDEX:raise ValueError('index too large')
            out.write(index);out.write(struct.pack('<Q',len(index)))
        meta=dict(root=digest(index),sha256=sha_file(tmp),source_sha256=h.hexdigest(),source_bytes=total,
            bytes=tmp.stat().st_size,index_bytes=len(index)+16,blocks=len(rows),
            modes={m:sum(x[3]==m for x in rows) for m in ('A','H','raw','z')})
        # Verify the bytes actually written, including the footer, not just
        # the encoder's in-memory choice. No second uncompressed file needed.
        check=hashlib.sha256()
        with Archive(tmp,meta['root']) as arc:
            for n in range(len(arc.rows)):check.update(arc.block(n))
            if check.hexdigest()!=meta['source_sha256'] or arc.hash!=meta['source_sha256']:
                raise Damage('packed archive does not round-trip')
    if sha_file(dest)!=meta['sha256']:raise Damage('published archive changed')
    return meta
class Archive:
    def __init__(self,file,pin):
        self.bad=set()
        f=self.file=open(file,'rb')
        try:
            size=f.seek(0,2)
            f.seek(0)
            if f.read(8)!=MAGIC or size<16:raise Damage('signature')
            f.seek(-8,2)
            n=struct.unpack('<Q',f.read(8))[0]
            if not 1<=n<=min(MAX_INDEX,size-16):raise Damage('footer')
            start=size-8-n;f.seek(start)
            raw=f.read(n)
            if digest(raw)!=pin:raise Damage('manifest mismatch')
            meta=json.loads(raw)
            if meta['format']!='KCR/1' or meta['block']!=LIMIT:raise Damage('version')
            self.indexes=validate_indexes(meta['indexes']) if 'indexes' in meta else None
            self.rows=meta['rows']
            self.size=meta['size']
            self.hash=meta['sha256']
            pos=8;amount=0
            for i,(p,k,l,mode,ph,rh) in enumerate(self.rows):
                if (any(type(z)!=int for z in (p,k,l)) or p!=pos or not 0<k<=l<=LIMIT or
                    mode not in ('A','H','z','raw') or (i+1<len(self.rows) and l!=LIMIT)):
                    raise Damage('bad index')
                pos+=k;amount+=l
            if amount!=self.size or pos!=start:raise Damage('wrong size')
        except BaseException:
            f.close()
            raise
    def __enter__(self):return self
    def __exit__(self,*args):self.file.close()
    def block(self,i):
        if type(i)!=int or not 0<=i<len(self.rows):raise IndexError(i)
        if i in self.bad:raise Damage('quarantined')
        try:
            off,k,n,m,ph,rh=self.rows[i]
            self.file.seek(off);blob=self.file.read(k)
            if len(blob)!=k or digest(blob)!=ph:raise Damage('compressed digest')
            raw=expand(m,blob)
            if len(raw)!=n or digest(raw)!=rh:raise Damage('restored digest')
            return raw
        except (ValueError,OSError) as exc:
            self.bad.add(i)
            raise Damage('quarantined block '+str(i)) from exc
    def read(self,offset,length):
        if (type(offset)!=int or type(length)!=int or not 0<=length<=LIMIT or
            not 0<=offset<=self.size-length):raise ValueError('range')
        if length==0:return b''
        left,a=divmod(offset,LIMIT)
        out=self.block(left)[a:a+length]
        if len(out)<length:out+=self.block(left+1)[:length-len(out)]
        return out
def unpack(src,dest,pin,expected):
    with Archive(src,pin) as ar:
        if ar.hash!=expected:raise Damage('wrong original pin')
        h=hashlib.sha256()
        with staged(Path(dest)) as tmp:
            with open(tmp,'xb') as out:
                for i in range(len(ar.rows)):
                    data=ar.block(i);h.update(data);out.write(data)
            if h.hexdigest()!=expected:raise Damage('original digest')
        return ar.size
def _checked_backup(b,dest,after,packer):
    with tempfile.TemporaryDirectory(dir=Path(dest).parent) as folder,b.tx(False):
        src=Path(folder)/'events'
        h=b.export(src,after)
        with staged(dest) as stage:
            result=packer(src,stage)
            with Archive(stage,result['root']) as arc:
                if arc.indexes!=indexes(b):raise Damage('backup index configuration mismatch')
            if result['source_sha256']!=h or sha_file(stage)!=result['sha256']:
                raise Damage('snapshot or archive changed')
        if sha_file(dest)!=result['sha256']:raise Damage('published backup changed')
        return dict(result,indexes=indexes(b),base=b.head(after),end=b.head(),scope=b.scope)
def backup(b,dest,after=0,plain=False):
    return _checked_backup(b,dest,after,lambda src,tmp:pack(src,tmp,plain,config=indexes(b)))
def restore(dest,scope,parts,expected_head,config=None,confirm_change=False):
    from .prototype import recover
    if not expected_head or not parts:raise ValueError('pinned head and parts required')
    with tempfile.TemporaryDirectory(dir=Path(dest).parent) as folder:
        files=[]
        modes=[]
        for i,(path,pin,sha) in enumerate(parts):
            tmp=Path(folder)/str(i)
            with Archive(path,pin) as ar:modes.append(ar.indexes)
            unpack(path,tmp,pin,sha)
            files.append((tmp,sha))
        if not modes or any(x!=modes[0] for x in modes):raise ValueError('备份段索引配置不一致')
        initial=modes[0]
        if config is None:config=initial
        if initial and config!=initial and confirm_change is not True:raise ValueError('请确认索引配置变化')
        return recover(dest,scope,files,expected_head,config=validate_indexes(config))

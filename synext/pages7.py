"""Bounded non-authoritative display summaries and lossless local record compression."""
from collections import OrderedDict
from collections.abc import Mapping
from dataclasses import dataclass
from contextlib import contextmanager
from pathlib import Path
import time,zlib,json,os,tempfile
from .adaptive import ProjectionMemo,Summary

# Frozen decoder dictionary. Append a new tag and keep this dictionary if the encoder changes.
DICT=b'{"aliases":[""],"entity":"@e","label":"","kind":"fact","p":"color","trace":{"artifact":"","mode":"original","collector":"","receipt":"","uid":"obs-","capture":"","common":[],"digest":"","requires":[],"verifier":"operator"},"v":"blue","cond":"","confidence":0.5,"copies":[],"dependencies":[],"digest":"","e":"@e","equivalent":[],"grade":"review","hi":null,"kind":"fact","lo":0,"origin":"curator","p":"color","previous":null,"raw_name":"@e","reviewer":"operator","signature":[],"src":"","trace":{"capture":"","collector":"","common":[],"digest":"","mode":"original","receipt":"","requires":[],"uid":"obs-","verifier":"operator"},"v":""}'
TAG=b'\x07Z'
def encode(s):
    if len(s)<160:return s
    raw=s.encode('utf8')
    z=zlib.compressobj(2,wbits=zlib.MAX_WBITS,memLevel=3,zdict=DICT)
    out=TAG+z.compress(raw)+z.flush()
    return out if len(out)<len(raw) else s
def decode(s):
    if isinstance(s,bytes):
        if not s.startswith(TAG):raise ValueError('unknown journal codec')
        z=zlib.decompressobj(zdict=DICT)
        s=z.decompress(s[len(TAG):])+z.flush()
        if not z.eof or z.unused_data:raise ValueError('incomplete compressed entry')
    return json.loads(s)

DDL7="""
CREATE TABLE counts7(kind TEXT PRIMARY KEY,n INTEGER NOT NULL) WITHOUT ROWID;
CREATE TABLE multi7(e TEXT,p TEXT,c TEXT,k TEXT,PRIMARY KEY(e,p,c,k)) WITHOUT ROWID;
CREATE TRIGGER count_live AFTER INSERT ON item BEGIN
 INSERT INTO counts7 VALUES(new.kind,1) ON CONFLICT(kind) DO UPDATE SET n=n+1;
END;
CREATE TRIGGER retire_live AFTER UPDATE OF retired ON item WHEN old.retired IS NULL AND new.retired IS NOT NULL BEGIN
 UPDATE counts7 SET n=n-1 WHERE kind=old.kind;
 DELETE FROM multi7 WHERE e=old.e AND p=old.p AND c=old.cond AND k=old.kind AND NOT EXISTS
 (SELECT 1 FROM item WHERE e=old.e AND p=old.p AND cond=old.cond AND kind=old.kind AND retired IS NULL LIMIT 1 OFFSET 1);
END;
CREATE TRIGGER count_slots AFTER INSERT ON slots BEGIN
 INSERT INTO counts7 VALUES('#slots',1) ON CONFLICT(kind) DO UPDATE SET n=n+1;
END;
"""
@dataclass(frozen=True)
class Budget:
    sqlite_kib:int=2048
    hot_bytes:int=524288
    summaries:int=256
    page:int=50
    conflict_limit:int=64
    def __post_init__(self):
        for v,lo,hi in [(self.sqlite_kib,128,262144),(self.hot_bytes,0,134217728),
                         (self.summaries,0,16384),(self.page,1,100),(self.conflict_limit,1,1024)]:
            if type(v)!=int or not lo<=v<=hi:raise ValueError('resource budget outside supported range')
    @classmethod
    def compact(cls):return cls(1024,131072,64,25,32)

class PageView(Mapping):
    """Keep display entries only. Authorisation always goes back to the evidence graph."""
    def __init__(self,b,budget):
        self.b=b
        self.cache=OrderedDict()
        self.budget=budget
        self.head=None
        self.stamp=None
        self.hits=self.misses=self.evictions=0
        self.last={}
        self.view=self
        self.calculate(b)
    def __len__(self):
        row=self.b.db.execute("SELECT n FROM counts7 WHERE kind='#slots'").fetchone()
        return row[0] if row else 0
    def __iter__(self):
        for row in self.b.db.execute("SELECT e,p,c,k FROM slots"):yield tuple(row)
    def calculate(self,b):
        t=time.perf_counter_ns()
        h=b.head()
        gone=0
        if h!=self.head or self.stamp!=b._source_stamp9:
            self.stamp=b._source_stamp9
            gone=len(self.cache)
            self.cache.clear()
            self.head=h
        self.last=dict(plan='demand',refreshed=0,total=len(self),discarded=gone,revision=h,
                       ms=(time.perf_counter_ns()-t)/1e6,reason='safe_revision_change')
        return self,self.last
    def __getitem__(self,k):
        b=self.b
        with b.tx(False):
            if self.head!=b.head() or self.stamp!=b._source_stamp9:self.calculate(b)
            if k in self.cache:
                self.hits+=1
                self.cache.move_to_end(k)
                return self.cache[k]
            if not b.db.execute('SELECT 1 FROM slots WHERE e=? AND p=? AND c=? AND k=?',k).fetchone():
                raise KeyError(k)
            self.misses+=1
            s=Summary.project(b._resolve(k,b.now,None,ProjectionMemo(),()))
            # Bound pathological, heavily cited entries too.
            if self.budget.summaries and len(s.ids)<=128:
                self.cache[k]=s
                if len(self.cache)>self.budget.summaries:
                    self.cache.popitem(last=False)
                    self.evictions+=1
            return s
    def conflicts(self,all_rows=False):
        # A conflict requires more than one active row, even if their sources are later rejected.
        limit=self.budget.conflict_limit
        rows=self.b.db.execute("SELECT e,p,c,k FROM multi7 LIMIT ?",(-1 if all_rows else limit+1,))
        n=0
        for i,k in enumerate(rows):
            if not all_rows and i==limit:return n,False
            n+=self[tuple(k)].status=='conflict'
        return n,True
    def stats(self):
        return dict(entries=len(self.cache),evictions=self.evictions,hits=self.hits,misses=self.misses,
                    budget=self.budget.__dict__.copy())

def private_dir(d):
    """Restrict each newly created component, never chmod an existing parent."""
    d=Path(d)
    if d.is_dir():return
    if d.parent!=d:private_dir(d.parent)
    d.mkdir(mode=0o700,exist_ok=True)

def flush_directory(d):
    if os.name!='posix':return
    fd=os.open(d,os.O_RDONLY)
    try:os.fsync(fd)
    finally:os.close(fd)

def vacant(path):
    # A stale SQLite recovery file must not be attached to a different database.
    for suffix in ('','-wal','-shm','-journal'):
        p=Path(str(path)+suffix)
        if p.exists() or p.is_symlink():raise FileExistsError(p)

def publish(tmp,final):
    """Same-directory staging. Link fails closed on existing destinations."""
    with open(tmp,'rb+') as f:
        if os.name=='posix':os.fchmod(f.fileno(),0o600)
        os.fsync(f.fileno())
    vacant(final)
    if os.name=='nt':os.rename(tmp,final)
    else:os.link(tmp,final)
    flush_directory(Path(final).parent)

@contextmanager
def staged(final):
    final=Path(final)
    # Check twice: before doing any work and again at publication.
    vacant(final)
    with tempfile.TemporaryDirectory(prefix='.syn-new-',dir=final.parent) as folder:
        tmp=Path(folder)/'unpublished'
        yield tmp
        publish(tmp,final)


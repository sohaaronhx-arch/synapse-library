"""Derived sparse observation components, rebuilt from the pinned journal, never authoritative.
A reviewed exclusion applies only to one historical receipt edge, never a physical duplicate.
"""
from collections import defaultdict,deque
from .book import entry,fingerprint
from .observations import identifier
from .codec8 import decode

class Roots:
    def __init__(self,b,books):
        self.by_id={}
        self.by_name={}
        self.groups={}
        self.bad=set()
        self.labels={}
        self.related=set()
        if not books:return
        # Only touch observations reached from validated historical receipts.
        parent={}
        artifacts={}
        captures={}
        def find(i):
            while i!=parent[i]:
                parent[i]=parent[parent[i]]
                i=parent[i]
            return i
        def union(i,j):
            u,v=find(i),find(j)
            parent[max(u,v)]=min(u,v)
        q=deque()
        flags=set()
        if not b.legacy:
            # One row per distinct edge, even if it appears in many book generations.
            blocked={}
            for rev,action,obs,old in b.db.execute("SELECT id,action,obs,old FROM checks6 WHERE revoked IS NULL ORDER BY id"):
                if action=='split':blocked[obs,old]=rev
                if action=='flag':flags.add(obs)
            fingerprints={}
            # One join instead of fetching item and two log rows per receipt.
            for row in b.db.execute("""SELECT a.id,t.root,t.expected,t.last,x.digest,x.e,x.p,x.cond,x.v,x.kind,x.lo,x.hi,
                    l.op,l.utc,l.data,l.chain,p.chain,a.capture,a.digest FROM labels6 t JOIN acquisition a ON a.uid=t.uid
                    JOIN item x ON x.id=a.id AND x.src=t.src LEFT JOIN log l ON l.id=a.id LEFT JOIN log p ON p.id=l.id-1"""):
                i,root,expected,last=row[:4]
                if last<=blocked.get((i,root),0):continue
                if i not in fingerprints:
                    tr=b._checked9(i,row[12:17],scan=True)['data']['trace']
                    fingerprints[i]=fingerprint(dict(uid=tr['uid'],capture=tr['capture'],body_sha256=row[4],
                        entity=row[5],relation=row[6],condition=row[7],value=row[8],kind=row[9],lo=row[10],hi=row[11]))
                if fingerprints[i]==expected:q.append((i,root,row[17],row[18]))
            del fingerprints
        else:
            for row in b.db.execute("SELECT data FROM log WHERE op NOT IN ('put','register') AND op='book' ORDER BY id"):
                d=decode(row[0])
                for uid,root,expected in d['entries']:
                    r=b.db.execute('SELECT a.id FROM acquisition a JOIN item x ON x.id=a.id WHERE a.uid=? AND x.src=?',
                                   (uid,d['src'])).fetchone()
                    if not r or fingerprint(entry(b,r[0],root))!=expected:continue
                    q.append((r[0],identifier(root),None,None))
        # Keep only one owner per shared value. First appearance expands all registered peers.
        def attach(i,label):
            if label in captures:
                union(i,captures[label])
            else:
                captures[label]=i
                for r in b.db.execute('SELECT id,capture,digest FROM acquisition WHERE capture=?',(label,)):
                    if r[0] not in parent:q.append((r[0],None,r[1],r[2]))
        while q:
            i,root,cap,dig=q.popleft()
            if i not in parent:
                parent[i]=i
                if cap is None:
                    cap,dig=b.db.execute('SELECT capture,digest FROM acquisition WHERE id=?',(i,)).fetchone()
                if dig in artifacts:
                    union(i,artifacts[dig])
                else:
                    artifacts[dig]=i
                    for r in b.db.execute('SELECT id,capture,digest FROM acquisition WHERE digest=?',(b.key8(dig),)):
                        if r[0] not in parent:q.append((r[0],None,r[1],r[2]))
                attach(i,cap)
            if root and root!=cap:attach(i,root)
        del artifacts
        for i in parent:
            k=find(i)
            self.by_id[i]=k
            self.groups.setdefault(k,set()).add(i)
        self.related.update(parent)
        upstream=b.db.execute('SELECT 1 FROM upstream LIMIT 1').fetchone()
        for name,i in captures.items():
            k=self.by_id[i]
            self.labels.setdefault(k,set()).add(name)
            self.by_name[name]=k
            if upstream:self.related.update(r[0] for r in b.db.execute('SELECT child FROM upstream WHERE capture=?',(name,)))
        # Covers legacy invalidations, a later book entry, a late dependent and re-numbering.
        seeds={i for r in b.db.execute("SELECT data FROM log WHERE op NOT IN ('put','register') AND op='invalidate'") for i in decode(r[0])['ids']}
        seeds.update(flags)
        if seeds:
            self.bad=self.closure(b,seeds)
            self.related.update(self.bad)

    def closure(self,b,seeds):
        # Direction matters. A child loss must not invalidate its parent or its siblings.
        seen=set(seeds)
        queue=deque(seen)
        groups=set()
        labels=set()
        digests=set()
        def visit(items):
            for j in items:
                if j not in seen:
                    seen.add(j)
                    queue.append(j)
        while queue:
            i=queue.popleft()
            cap,dig=b.db.execute('SELECT capture,digest FROM acquisition WHERE id=?',(i,)).fetchone()
            k=self.by_id.get(i)
            if k is not None:
                if k in groups:continue
                groups.add(k)
                visit(self.groups[k])
            if dig not in digests:
                digests.add(dig)
                visit(r[0] for r in b.db.execute('SELECT id FROM acquisition WHERE digest=?',(b.key8(dig),)))
            for tag in self.labels.get(k,(cap,)):
                if tag in labels:continue
                labels.add(tag)
                visit(r[0] for r in b.db.execute('SELECT id FROM acquisition WHERE capture=?',(tag,)))
                visit(r[0] for r in b.db.execute('SELECT child FROM upstream WHERE capture=?',(tag,)))
        return seen

    def tag(self,capture):
        k=self.by_name.get(capture)
        return 'capture/'+(min(self.labels[k]) if k is not None else capture)

def roots(b):
    # One snapshot per transaction. Chain-bound caching also handles saves rolled back at a reused id.
    if getattr(b,'_roots_current',False) and b.db.in_transaction:return b._roots_cache
    has=b.db.execute('SELECT 1 FROM books LIMIT 1').fetchone()
    token=()
    if has:
        # A non-observation edit cannot change the equivalence components.
        rev=max(b.db.execute('SELECT max(id) FROM acquisition').fetchone()[0] or 0,
                *(b.db.execute("SELECT max(id) FROM log WHERE op NOT IN ('put','register') AND op=?",(op,)).fetchone()[0] or 0
                  for op in ('book','invalidate','review6')))
        token=tuple(b.head(rev))
    if getattr(b,'_roots_token',None)!=token:
        b._roots_cache=Roots(b,has)
        b._roots_token=token
    b._roots_current=b.db.in_transaction
    return b._roots_cache

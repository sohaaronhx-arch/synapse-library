"""Host-provided acquisition records. Never infer a new observation from publication metadata."""
import unicodedata
from .values import key
from .reliability import slot,text

EXTRA_OBS="""
CREATE TABLE acquisition(id INTEGER PRIMARY KEY, uid TEXT UNIQUE, capture TEXT, digest SYN_SHA8_BLOB, verifier TEXT, disabled INTEGER);
CREATE TABLE ancestry(child INTEGER, parent INTEGER, mode TEXT, PRIMARY KEY(child,parent)) WITHOUT ROWID;
CREATE INDEX ancestry_parent ON ancestry(parent);
CREATE INDEX acquisition_key ON acquisition(capture);
CREATE INDEX acquisition_digest ON acquisition(digest);
CREATE TABLE upstream(capture TEXT, child INTEGER, PRIMARY KEY(capture,child)) WITHOUT ROWID;
CREATE TABLE slots(e TEXT,p TEXT,c TEXT,k TEXT,PRIMARY KEY(e,p,c,k)) WITHOUT ROWID;
"""
KINDS={'analysis','quote','translation','paraphrase','version','citation'}

def count_origins(evidence):
    """Conservative connected components. A combined report does not create extra votes."""
    parent={}
    owner={}
    missing=0
    def find(x):
        while x!=parent[x]:
            parent[x]=parent[parent[x]]
            x=parent[x]
        return x
    for ev in evidence:
        a=ev.get('trace')
        if not a or not a['verified']:
            missing+=1
            continue
        for uid,basis in a['components'].items():
            if uid in parent:
                continue
            parent[uid]=uid
            for tag in basis:
                other=owner.setdefault(tag,uid)
                parent[find(other)]=find(uid)
    return len({find(x) for x in parent}),missing
def identifier(v):
    return text(unicodedata.normalize('NFKC',text(v)).strip())

class Observations:
    def observe(self,e,p,v,src,body,*,uid,capture,artifact,collector,verifier,
                common=(),requires=(),partition=None,receipt=None,version_of=None,kind='fact',cond='',lo=0,hi=None):
        """The trusted host supplies provenance only after checking the original record."""
        from .block import sha,valid_text
        uid,capture,collector,verifier=map(identifier,(uid,capture,collector,verifier))
        if collector.casefold()==verifier.casefold():
            raise ValueError('self-attestation')
        if not isinstance(common,(tuple,list)) or len(common)>64:
            raise ValueError('dependency list')
        fingerprint=sha(valid_text(artifact,2_000_000))
        record=dict(uid=text(uid),capture=text(capture),digest=fingerprint,collector=collector,
                    verifier=verifier,common=sorted(set(identifier(z) for z in common)))
        if not isinstance(requires,(list,tuple)) or len(requires)>32:
            raise ValueError('invalid acquisition references')
        if partition is not None:
            if kind!='experience' or partition not in ('train','verify'):raise ValueError('partition')
            record['partition']=partition
        if receipt is not None:
            if identifier(receipt)!=capture:raise ValueError('receipt mismatch')
            record['receipt']=receipt
        record['requires']=sorted(set(identifier(z) for z in requires))
        if uid in record['requires']:raise ValueError('self reference')
        if record['capture'] in record['common']:
            raise ValueError('self dependency')
        with self.tx():
            if self.db.execute('SELECT 1 FROM acquisition WHERE uid=?',(uid,)).fetchone():
                raise ValueError('duplicate observation identity')
            if self.db.execute('SELECT 1 FROM acquisition WHERE disabled IS NOT NULL AND '
                               '(capture=? OR digest=?)',(capture,self.key8(fingerprint))).fetchone():
                raise ValueError('previously invalidated evidence')
            if version_of is not None:
                from .terms import canonical
                old=self._get(version_of)
                if not old['retired'] or slot(old)!=(*canonical(e,p,cond,kind),kind):
                    raise ValueError('superseded version must be retired and match the same slot')
            # Expand dependencies of already registered upstream captures at ingestion.
            upstream=set(record['common'])
            for z in record['common']:
                for a in self.db.execute('SELECT id FROM acquisition WHERE capture=?',(z,)):
                    upstream.update(self.event(a[0])['data']['trace']['common'])
            if capture in upstream or len(upstream)>256:
                raise ValueError('dependency cycle or graph too wide')
            record['common']=sorted(upstream)
            if any(self.db.execute('SELECT 1 FROM acquisition WHERE disabled IS NOT NULL AND capture=?',
                                 (z,)).fetchone() for z in record['common']):
                raise ValueError('invalidated upstream')
            return self.put(e,p,v,src,body,kind=kind,cond=cond,lo=lo,hi=hi,grade='review',
                            origin='curator',reviewer=verifier,previous=version_of,_trace=dict(mode='original',**record))

    def report(self,parents,mode,src,body,reviewer,*,wording=None):
        """A report must preserve the full claim. All cited versions must remain active."""
        if mode not in KINDS or not isinstance(parents,(list,tuple)) or not 1<=len(parents)<=16:
            raise ValueError('bad report')
        if any(type(i) is not int for i in parents) or len(set(parents))!=len(parents):
            raise ValueError('bad evidence references')
        with self.tx():
            first=self._get(parents[0])
            e,p,c,k=slot(first)
            v=first['v'] if wording is None else text(wording)
            depths=[]
            for i in parents:
                r=self._get(i)
                if (slot(r)!=slot(first) or key(p,r['v'],k)!=key(p,v,k)
                        or (r['lo'],r['hi'])!=(first['lo'],first['hi']) or r['retired']
                        or r['grade'] not in ('exact','review','tested')):
                    raise ValueError('report changed the binding')
                info=self.event(i)['data'].get('trace') or {}
                depths.append(info.get('depth',0))
            if max(depths)>=24:
                raise ValueError('citation path too deep')
            return self.put(e,p,v,src,body,kind=k,cond=c,lo=first['lo'],hi=first['hi'],
                            grade='review',origin='curator',reviewer=text(reviewer),
                            _trace=dict(mode=mode,parents=list(parents),depth=1+max(depths)))

    def _obs_apply(self,i,d):
        e,p,c,k=slot(d)
        new=self.db.execute('INSERT OR IGNORE INTO slots VALUES(?,?,?,?)',(e,p,c,k)).rowcount
        if not new and self.db.execute('SELECT 1 FROM item WHERE e=? AND p=? AND cond=? AND kind=? AND retired IS NULL LIMIT 1 OFFSET 1',(e,p,c,k)).fetchone():
            self.db.execute('INSERT OR IGNORE INTO multi7 VALUES(?,?,?,?)',(e,p,c,k))
        tr=d.get('trace')
        if not tr:
            return
        if tr['mode']=='original':
            self.db.execute('INSERT INTO acquisition VALUES(?,?,?,?,?,NULL)',
                            (i,tr['uid'],tr['capture'],self.key8(tr['digest']),tr['verifier']))
            if tr['common']:self.db.executemany('INSERT INTO upstream VALUES(?,?)',((x,i) for x in tr['common']))
        else:
            self.db.executemany('INSERT INTO ancestry VALUES(?,?,?)',
                                ((i,j,tr['mode']) for j in tr['parents']))

    def invalidate_observation(self,uid,reason):
        """Invalidate all known copies of an acquisition, even under another organisation."""
        uid=identifier(uid)
        with self.tx():
            row=self.db.execute('SELECT id FROM acquisition WHERE uid=? AND disabled IS NULL',(uid,)).fetchone()
            if not row:
                raise ValueError('invalid or already disabled observation')
            from .roots import roots
            ids=sorted(roots(self).closure(self,{row[0]}))
            # Only hard duplicates are irreversibly retired. Book-only aliases are quarantined
            # by the derived graph and may separate after an authorised correction.
            from .roots import Roots
            hard=sorted(Roots(self,False).closure(self,{row[0]}))
            self._apply('invalidate',dict(ids=hard,impacted=ids,reason=text(reason)))
            for i in hard:
                r=self._get(i)
                if not r['retired']:
                    self.retire(i,r['src'],reason)
            return ids

    def _trace_info(self,d,verified,i,t):
        tr=d.get('trace')
        if tr and tr['mode']=='original':
            bases=self._ancestry(i,t)
            if not bases:return None
            return dict(mode='original',verified=True,basis=sorted(bases),observations=[tr['uid']],
                        components={tr['uid']:sorted(bases)},parents=[],collector=tr['collector'],verifier=tr['verifier'])
        parents=tr['parents'] if tr else d.get('copies',[])
        if not parents:
            return dict(mode='untraced',verified=False,basis=[],components={},observations=[],parents=[])
        if not all(i in verified for i in parents):
            return None
        prior=[verified[i]['trace'] for i in parents]
        return dict(mode=tr['mode'] if tr else 'citation',verified=all(v['verified'] for v in prior),
                    parents=parents,components={k:b for v in prior for k,b in v['components'].items()},basis=sorted({s for v in prior for s in v['basis']}),
                    observations=sorted({s for v in prior for s in v['observations']}))


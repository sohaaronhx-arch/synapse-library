"""CP002 identity, provenance and local dependency verification."""
import re
import json
from .terms import canonical,norm
from .values import key,SCHEMA
from .lineage import cluster,signature

EXTRA="""
CREATE TABLE entity(e TEXT PRIMARY KEY, label TEXT, revision INTEGER) WITHOUT ROWID;
CREATE TABLE names(alias TEXT,e TEXT,revision INTEGER,PRIMARY KEY(alias,e)) WITHOUT ROWID;
CREATE TABLE banned(family TEXT PRIMARY KEY, revision INTEGER);
CREATE TABLE origins(src TEXT PRIMARY KEY, family TEXT, reviewer TEXT, revision INTEGER);
CREATE TABLE edge(child INTEGER, parent INTEGER, mode TEXT, PRIMARY KEY(child,parent)) WITHOUT ROWID;
CREATE INDEX parent ON edge(parent,child);
CREATE INDEX retirement ON item(retired) WHERE retired IS NOT NULL;
CREATE INDEX name_rev ON names(e,alias);
"""
ID=re.compile(r'@[a-z0-9][a-z0-9_.-]{0,78}\Z')


def slot(row):
    return tuple(row[k] for k in ('e','p','cond','kind'))


def text(v):
    if not isinstance(v,str) or not v.strip() or len(v)>250 or '\x00' in v:
        raise ValueError('invalid identifier')
    return v


def empty(status,**extra):
    return dict(status=status,value=None,evidence=[],groups=0,independent=0,**extra)


class Reliability:
    def register(self,e,label,aliases=()):
        if not ID.fullmatch(e) or not isinstance(aliases,(list,tuple)):
            raise ValueError('stable lowercase @id required')
        labels=list(dict.fromkeys(norm(text(a)) for a in [label,*aliases]))
        if any(a.startswith('@') for a in labels) or len(labels)>128:
            raise ValueError('reserved name or too many aliases')
        with self.tx():
            if self.db.execute('SELECT 1 FROM entity WHERE e=?',(e,)).fetchone():
                raise ValueError('immutable identity')
            return self._apply('register',dict(entity=e,label=label,aliases=labels))

    def approve_legacy_names(self,old_key,names):
        """Host-approved read aliases for one pre-existing plain V1 key. No identity rewrite."""
        k=norm(text(old_key))
        if k.startswith('@') or not isinstance(names,(tuple,list)) or len(names)>128:
            raise ValueError('legacy key required')
        with self.tx():
            if self.identify(k)!=[k] or self.db.execute('SELECT 1 FROM entity WHERE e=?',(k,)).fetchone():
                raise ValueError('missing or ambiguous key')
            aliases=list(dict.fromkeys(norm(text(n)) for n in names if norm(text(n))!=k))
            if any(n.startswith('@') for n in aliases):
                raise ValueError('reserved alias')
            return self._apply('register',dict(entity=k,label=old_key,aliases=aliases,legacy=True))

    def rename_alias(self,e,name,add=True):
        """One alias delta. The entity ID and all existing evidence remain unchanged."""
        name=norm(text(name))
        if name.startswith('@') or type(add) is not bool:
            raise ValueError('reserved alias')
        with self.tx():
            if not self.db.execute('SELECT 1 FROM entity WHERE e=?',(e,)).fetchone():
                raise ValueError('not registered')
            exists=bool(self.db.execute('SELECT 1 FROM names WHERE alias=? AND e=?',(name,e)).fetchone())
            if add==exists:
                raise ValueError('stale alias change')
            return self._apply('alias',dict(entity=e,name=name,add=add))

    def register_source(self,src,family,reviewer):
        """A trusted host records a verified origin, never inferred from text."""
        with self.tx():
            self._source_ok(family=family)
            if self.db.execute('SELECT 1 FROM item WHERE src=?',(src,)).fetchone():
                raise ValueError('no retroactive attribution')
            return self._apply('origin',dict(src=text(src),family=text(family),reviewer=text(reviewer)))

    def _source_ok(self,src=None,family=None):
        if family is None:
            r=self.db.execute('SELECT family FROM origins WHERE src=?',(src,)).fetchone()
            family=r[0] if r else None
        if family and self.db.execute('SELECT 1 FROM banned WHERE family=?',(family,)).fetchone():
            raise ValueError('revoked origin family')

    def withdraw_family(self,family,reason):
        with self.tx():
            self._source_ok(family=family)
            if not self.db.execute('SELECT 1 FROM origins WHERE family=?',(family,)).fetchone():
                raise ValueError('unknown family')
            targets=list(self.db.execute(
                'SELECT id,item.src FROM item JOIN origins ON origins.src=item.src '
                'WHERE family=? AND retired IS NULL ORDER BY id',(family,)))
            self._apply('ban',dict(family=family,reason=text(reason)))
            return [self.retire(i,src,reason) for i,src in targets]

    def _meta(self,i,op,d):
        if op=='ban':
            self.db.execute('INSERT INTO banned VALUES(?,?)',(d['family'],i))
        if op=='register':
            self.db.execute('INSERT INTO entity VALUES(?,?,?)',(d['entity'],d['label'],i))
            self.db.executemany('INSERT INTO names VALUES(?,?,?)',((a,d['entity'],i) for a in d['aliases']))
        if op=='alias':
            if d['add']:
                self.db.execute('INSERT INTO names VALUES(?,?,?)',(d['name'],d['entity'],i))
            else:
                self.db.execute('DELETE FROM names WHERE alias=? AND e=?',(d['name'],d['entity']))
        if op=='origin':
            self.db.execute('INSERT INTO origins VALUES(?,?,?,?)',(d['src'],d['family'],d['reviewer'],i))

    def identify(self,name):
        from .codec8 import Damage
        name=text(name)
        if norm(name).startswith('@'):
            if not ID.fullmatch(name):
                return []
            return [name] if self.db.execute('SELECT 1 FROM entity WHERE e=?',(name,)).fetchone() else []
        k=norm(name)
        ids=[]
        for identity,rev in self.db.execute('SELECT e,revision FROM names WHERE alias=? ORDER BY e',(k,)):
            if self.binary:
                row=self._checked9(rev)['data']
                if row.get('entity')!=identity or not (k in row.get('aliases',[]) or row.get('name')==k):
                    raise Damage('alias')
            ids.append(identity)
        if self.db.execute('SELECT 1 FROM item WHERE e=?',(k,)).fetchone():
            ids.append(k)
        return ids

    def _ensure_key(self,e):
        if norm(e).startswith('@'):
            if self.identify(e)!=[e]:
                raise ValueError('unregistered stable id')
        elif self.db.execute('SELECT 1 FROM names WHERE alias=?',(norm(e),)).fetchone():
            raise ValueError('write to stable ID, never to a registered name')

    def _get(self,i):
        r=self.db.execute('SELECT * FROM item WHERE id=?',(i,)).fetchone()
        if not r:
            raise ValueError('unknown support')
        return r

    def _children(self,s):
        return list(self.db.execute(
            'SELECT DISTINCT c.e,c.p,c.cond,c.kind FROM item a JOIN edge x ON a.id=x.parent '
            'JOIN item c ON c.id=x.child WHERE a.e=? AND a.p=? AND a.cond=? AND a.kind=?',s))

    def affected(self,seeds):
        seen=set(seeds)
        q=list(seen)
        while q:
            for r in self._children(q.pop()):
                s=tuple(r)
                if s not in seen:
                    seen.add(s)
                    q.append(s)
        return sorted(seen)

    def _depth(self,s,forward,memo,level=0):
        # Conservative bound includes past versions. Copies are direct references within one slot.
        if level>=32:
            raise ValueError('dependency bound exceeded')
        if s in memo:
            return memo[s]
        src,dst=('parent','child') if forward else ('child','parent')
        sql=(f"SELECT DISTINCT c.e,c.p,c.cond,c.kind FROM item a JOIN edge x ON a.id=x.{src} "
             f"JOIN item c ON c.id=x.{dst} WHERE a.e=? AND a.p=? AND a.cond=? AND a.kind=? AND x.mode!='copies'")
        memo[s]=1+max((self._depth(tuple(row),forward,memo,level+1)
                       for row in self.db.execute(sql,s)),default=0)
        return memo[s]

    def _check_links(self,d):
        edges=[(v,k) for k in ('dependencies','equivalent','copies') for v in d.get(k,[])]
        if not edges:
            return
        if len(edges)>32 or any(type(i) is not int for i,k in edges) or len({i for i,k in edges})!=len(edges):
            raise ValueError('invalid dependency list')
        children=set(self.affected([slot(d)]))
        down=self._depth(slot(d),True,{})
        ancestors={}
        for i,k in edges:
            old=self._get(i)
            if not self._supported(i,self.now):
                raise ValueError('inactive dependency')
            if k=='copies':
                if (d['kind'],d['p'],d['cond'],d['e'],key(d['p'],d['v'],d['kind']))!=(
                    old['kind'],old['p'],old['cond'],old['e'],key(old['p'],old['v'],old['kind'])):
                    raise ValueError('citation must preserve the claim')
                if self.event(i)['data'].get('copies'):
                    raise ValueError('pin the original')
            elif slot(old) in children:
                raise ValueError('cyclic slot dependency')
            elif down+self._depth(slot(old),False,ancestors)>32:
                raise ValueError('dependency bound exceeded')
            if k=='equivalent' and old['kind']!='fact':
                raise ValueError('alternatives only for facts')

    def _links(self,i,d):
        self.db.executemany('INSERT INTO edge VALUES(?,?,?)',
            ((i,v,k) for k in ('dependencies','equivalent','copies') for v in d.get(k,[])))

    def rebuild_since(self,revision):
        """No mutable truth cache. Re-evaluate only the reverse closure of the changed slots."""
        with self.tx(False):
            if type(revision) is not int or not 0<=revision<=self.head()[0]:
                raise ValueError('invalid revision')
            from .adaptive import Planner
            if self.db.execute("SELECT 1 FROM log WHERE op NOT IN ('put','register') AND id>? AND op='clock' LIMIT 1",(revision,)).fetchone():
                slots=[tuple(x) for x in self.db.execute('SELECT e,p,c,k FROM slots')]
            else:
                planner=Planner()
                planner._grow(self,0)
                slots=sorted(planner._affected(self,revision))
            cache={}
            return [(s,self._resolve(s,self.now,None,cache,())) for s in slots]

    def _proof(self,d,t,memo,path):
        links=[]
        basis=set()
        for mode in ('dependencies','equivalent'):
            for i in d.get(mode,[]):
                anchors=getattr(memo,'anchors',None)
                if anchors is None:old=self._get(i)
                else:
                    if i not in anchors:anchors[i]=self._get(i)
                    old=anchors[i]
                a=self._resolve(slot(old),t,None,memo,path)
                ids=[s['id'] for s in a['evidence']]
                if a['status']!='ok' or (mode=='dependencies' and i not in ids):
                    return None
                if mode=='equivalent' and key(old['p'],old['v'])!=tuple(a['canonical']):
                    return None
                if d['grade']=='tested':
                    tr=next((v['trace'] for v in a['evidence'] if v['id']==i),None)
                    if tr and tr['verified']:
                        if basis.intersection(tr['basis']):return None
                        basis.update(tr['basis'])
                links.append(dict(mode=mode,anchor=i,active=ids if mode=='equivalent' else [i]))
        return links

    def _resolve(self,s,t,source,memo,path):
        from .codec8 import Damage
        from .block import TRUSTED
        if s in path or len(path)>=32:
            raise ValueError('unsafe dependency depth')
        code=(s,t,source)
        if code in memo:
            return memo[code]
        e,p,cond,kind=s
        rows=list(self.db.execute('SELECT a.*,b.family,b.reviewer as root_reviewer,b.revision as root_revision '
             'FROM item a LEFT JOIN origins b ON b.src=a.src LEFT JOIN stations st ON st.src=a.src WHERE coalesce(st.held,0)=0 AND e=? AND p=? AND cond=? AND kind=? '
             'AND retired IS NULL AND lo<=? AND (hi IS NULL OR hi>?) ORDER BY a.id',(*s,t,t)))
        verified={}
        signatures={}
        thin=getattr(memo,'summary',False)
        claims=set()
        for r in rows:
            if r['grade']=='user':
                claims.add(key(p,r['v'],kind))
            if r['grade'] not in TRUSTED:
                continue
            event=self._checked9(r['id']) if thin else self.event(r['id'])
            d=event['data']
            if self.binary:
                from .block import FIELDS
                if any(r[x]!=d[x] for x in FIELDS):raise Damage('materialized evidence')
                if not thin:self._read_verified(d['digest'])
            proof=self._proof(d,t,memo,path+(s,))
            if proof is None:
                continue
            if thin:
                info=self._trace_info(d,verified,r['id'],t)
                if info is not None:
                    verified[r['id']]=dict(id=r['id'],trace=info,raw=r['v'])
                    claims.add(key(p,r['v'],kind))
                continue
            signatures[r['id']]=d.get('signature',())
            ev=dict(id=r['id'],src=r['src'],digest=r['digest'],grade=r['grade'],raw=r['v'],
                    confidence=r['confidence'],reviewer=r['reviewer'],lo=r['lo'],hi=r['hi'],
                    utc=event['utc'],event_hash=event['chain'],dependencies=proof,
                    root=r['family'],root_review=r['root_reviewer'],root_revision=r['root_revision'],
                    primary=not d.get('copies'),copies=d.get('copies',[]))
            info=self._trace_info(d,verified,r['id'],t)
            if info is None:
                continue
            ev.update(trace=info,previous=d.get('previous'),primary=info['mode'] in ('original','untraced'))
            verified[r['id']]=ev
            claims.add(key(p,r['v'],kind))
        chosen=[v for v in verified.values() if source is None or v['src']==source]
        if len(claims)>1:
            out=empty('conflict',conflicting_versions=list(verified))
        elif not chosen:
            out=empty('unverified' if claims and source is None else 'unknown')
        elif thin:
            from .observations import count_origins
            out=dict(status='ok',value=chosen[0]['raw'],canonical=list(next(iter(claims))),
                     evidence=chosen,independent=count_origins(chosen)[0])
        else:
            attrs=[]
            for ev in chosen:
                # Hints are advisory. Only verified proof may be released.
                sig=frozenset(signatures[ev['id']])
                attrs.append(dict(ev,sig=sig,copies=ev['copies'] or [ev['id']]))
            from .observations import count_origins
            group=cluster(attrs)
            group['independent'],group['untraced']=count_origins(chosen)
            out=dict(status='ok',value=chosen[0]['raw'],canonical=list(next(iter(claims))),
                     norm_version=SCHEMA,evidence=chosen,entity=e,relation=p,**group)
        memo[code]=out
        return out

    def resolve(self,e,p,cond='',t=None,kind='fact',source=None):
        from .block import tick
        with self.tx(False):
            ids=self.identify(e)
            if len(ids)>1:
                return empty('clarify',candidates=ids)
            if not ids:
                return empty('unknown')
            e,p,cond=canonical(ids[0],p,cond,kind)
            return self._resolve((e,p,cond,kind),self.now if t is None else tick(t),source,{},())

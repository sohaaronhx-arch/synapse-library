"""Append-only decisions at the operator boundary, projected into SQLite for reads."""
from .reliability import text

DDL4="""
CREATE TABLE labels6(src TEXT,uid TEXT,root TEXT,expected TEXT,last INTEGER,PRIMARY KEY(src,uid,root,expected)) WITHOUT ROWID;
CREATE TABLE checks6(id INTEGER PRIMARY KEY,ticket TEXT UNIQUE,action TEXT,obs INTEGER,old TEXT,root TEXT,revoked INTEGER,channel TEXT,book INTEGER);
CREATE INDEX check_obs6 ON checks6(obs,action);
CREATE INDEX upstream_child ON upstream(child);

CREATE TABLE review(id INTEGER PRIMARY KEY,held INTEGER,last INTEGER,note TEXT);
CREATE TABLE parent_obs(child INTEGER,parent INTEGER,revision INTEGER,PRIMARY KEY(child,parent)) WITHOUT ROWID;
CREATE INDEX rev_new ON parent_obs(revision);
CREATE INDEX rev_obs ON parent_obs(parent,child);
CREATE TABLE books(src TEXT PRIMARY KEY,generation INTEGER,revision INTEGER,digest TEXT);
CREATE TABLE receipts(src TEXT,uid TEXT,root TEXT,expected TEXT,PRIMARY KEY(src,uid)) WITHOUT ROWID;
CREATE TABLE stations(src TEXT PRIMARY KEY,held INTEGER,revision INTEGER,note TEXT);
CREATE TABLE pending_link(parent TEXT,child INTEGER,PRIMARY KEY(parent,child)) WITHOUT ROWID;
CREATE INDEX pending_child ON pending_link(child);
CREATE TABLE dirty(rev INTEGER,item INTEGER,PRIMARY KEY(rev,item)) WITHOUT ROWID;
CREATE INDEX auditlog ON log(op,id) WHERE op NOT IN ('put','register');
CREATE INDEX by_kind ON item(kind,id);
"""

class Ledger:
    def _control_events(self):
        """Recover mutable link and hold decisions from the sparse audit log.
        Store only references, within the caller's current snapshot. A new
        head or a write (including a rolled back trial) invalidates the view.
        """
        stamp=(self.db.total_changes,tuple(self.head()))
        cached=getattr(self,'_controls',None)
        if cached and cached[0]==stamp:return cached[1]
        links,stations,reviews,books={},{},{},{}
        rows=self.db.execute("""SELECT l.id,l.op,l.utc,l.data,l.chain,p.chain
            FROM log l LEFT JOIN log p ON p.id=l.id-1
            WHERE l.op NOT IN ('put','register')
            AND l.op IN ('upstream','station','review','book') ORDER BY l.op,l.id""")
        # Re-read the original bytes and both chain links. Reuse only the
        # compact identity of an unchanged, previously verified large book.
        from .block import sha
        known=getattr(self,'_book_headers',{})
        current={}
        for row in rows:
            rev,op,utc,blob,chain,prev=row
            if op=='book':
                token=(rev,utc,type(blob),sha(blob),chain,prev)
                if token in known:
                    src,record=known[token]
                    books[src]=record
                    current[token]=known[token]
                    continue
            ev=self._checked9(rev,row[1:],scan=True)
            op=ev['op'];d=ev['data']
            if op=='upstream':
                links.setdefault(d['child'],{})[d['parent']]=rev
            elif op=='review':
                reviews[d['target']]=(rev,int(d['hold']))
            elif op=='station':
                stations[d['src']]=(rev,int(d['hold']))
            else:
                books[d['src']]=(rev,d['generation'],d['digest'])
                current[token]=(d['src'],books[d['src']])
        self._book_headers=current
        result=links,stations,reviews,books
        if self.db.in_transaction:self._controls=stamp,result
        return result

    def _check_observation(self,i,row,trace):
        from .codec8 import Damage
        links,stations,reviews,books=self._control_events()
        src=row['src']
        if (row['last'],row['held'])!=reviews.get(i,(i,0)):
            raise Damage('review disagrees with journal')
        if (row['station_rev'],row['station_hold'])!=stations.get(src,(None,None)):
            raise Damage('station disagrees with journal')
        if (row['book_rev'],row['generation'],row['book_digest'])!=books.get(src,(None,None,None)):
            raise Damage('book disagrees with journal')
        expected=links.get(i,{}).copy()
        required=set(trace.get('requires',()))
        if required!={r[0] for r in self.db.execute('SELECT parent FROM pending_link WHERE child=?',(i,))}:
            raise Damage('declared dependencies changed')
        for uid in required:
            ref=self.db.execute('SELECT id FROM acquisition WHERE uid=?',(uid,)).fetchone()
            if not ref:return False  # Legitimate late arrival.
            expected[ref[0]]=max(i,ref[0])
        found=dict(self.db.execute('SELECT parent,revision FROM parent_obs WHERE child=?',(i,)))
        if found!=expected:raise Damage('upstream links disagree with journal')
        common={r[0] for r in self.db.execute('SELECT capture FROM upstream WHERE child=?',(i,))}
        if common!=set(trace.get('common',())):raise Damage('shared basis disagrees with journal')
        return True

    def _change(self,i,ids):
        self.db.executemany('INSERT OR IGNORE INTO dirty VALUES(?,?)',((i,j) for j in ids))

    def _enrol(self,i,d):
        tr=d.get('trace')
        if not tr or tr['mode']!='original':
            return
        self.db.execute('INSERT INTO review VALUES(?,0,?,?)',(i,i,'original'))
        # Acquisition-level references, unlike common labels, must exist before use.
        for uid in tr.get('requires',[]):
            self.db.execute('INSERT INTO pending_link VALUES(?,?)',(uid,i))
        if tr.get('requires'):
            for p in self.db.execute('SELECT a.id FROM pending_link l JOIN acquisition a ON a.uid=l.parent WHERE l.child=?',(i,)):
                self.db.execute('INSERT OR IGNORE INTO parent_obs VALUES(?,?,?)',(i,p[0],i))
        children=[r[0] for r in self.db.execute('SELECT child FROM pending_link WHERE parent=?',(tr['uid'],))]
        for child in children:
            self.db.execute('INSERT OR IGNORE INTO parent_obs VALUES(?,?,?)',(child,i,i))
        if children:self._change(i,children)

    def _policy(self,i,op,d):
        if op=='review6':
            self.db.execute('INSERT INTO checks6 VALUES(?,?,?,?,?,?,NULL,?,?)',
                  (i,d['ticket'],d['action'],d['obs'],d['old'],d['root'],d['channel'],d['book']))
            if d['action']=='undo':
                self.db.execute('UPDATE checks6 SET revoked=? WHERE id=?',(i,d['reverses']))
            self._change(i,[d['obs']])
        elif op=='book':
            from .observations import identifier
            first=not self.db.execute('SELECT 1 FROM books WHERE src=?',(d['src'],)).fetchone()
            prev={u:(r,h) for u,r,h in self.db.execute('SELECT uid,root,expected FROM receipts WHERE src=?',(d['src'],))}
            cur={u:(r,h) for u,r,h in d['entries']}
            # Keep the same historical labels and last-seen event for every receipt.
            # <= 480 bound parameters per statement, including partially filled chunks.
            rows=d['entries']
            for offset in range(0,len(rows),96):
                chunk=rows[offset:offset+96]
                params=[]
                for u,r,h in chunk:params.extend((d['src'],u,identifier(r),h,i))
                self.db.execute('INSERT INTO labels6 VALUES '+','.join(['(?,?,?,?,?)']*len(chunk))
                    +' ON CONFLICT(src,uid,root,expected) DO UPDATE SET last=excluded.last',params)
            self.db.execute('INSERT OR REPLACE INTO books VALUES(?,?,?,?)',(d['src'],d['generation'],i,d['digest']))
            self.db.executemany('DELETE FROM receipts WHERE src=? AND uid=?',((d['src'],u) for u in prev.keys()-cur.keys()))
            self.db.executemany('INSERT OR REPLACE INTO receipts VALUES(?,?,?,?)',
                ((d['src'],u,r,h) for u,r,h in d['entries'] if prev.get(u)!=(r,h)))
            if first:
                self.db.execute('INSERT OR IGNORE INTO dirty SELECT ?,id FROM item WHERE src=?',(i,d['src']))
            else:
                delta=[u for u in prev.keys()|cur.keys() if prev.get(u)!=cur.get(u)]
                self._change(i,(r[0] for u in delta for r in self.db.execute('SELECT id FROM acquisition WHERE uid=?',(u,))))
        elif op=='station':
            self.db.execute('INSERT OR REPLACE INTO stations VALUES(?,?,?,?)',(d['src'],int(d['hold']),i,d['note']))
            self._change(i,(r[0] for r in self.db.execute('SELECT id FROM item WHERE src=?',(d['src'],))))
        elif op=='review':
            self.db.execute('UPDATE review SET held=?,last=?,note=? WHERE id=?',
                            (int(d['hold']),i,d['note'],d['target']))
            self._change(i,[d['target']])
        elif op=='upstream':
            self.db.execute('INSERT INTO parent_obs VALUES(?,?,?)',(d['child'],d['parent'],i))
            self._change(i,[d['child']])

    def _fresh(self,expected):
        if expected!=self.head():
            raise ValueError('台账已变更，请刷新后重新核实')

    def _original_id(self,uid):
        row=self.db.execute('SELECT id FROM acquisition WHERE uid=? AND disabled IS NULL',(text(uid),)).fetchone()
        if not row or self._get(row[0])['retired']:
            raise ValueError('该观测不存在或已撤回')
        return row[0]

    def review_observation(self,uid,hold,note,expected):
        with self.tx():
            self._fresh(expected)
            if type(hold)!=bool:raise ValueError('invalid decision')
            return self._apply('review',dict(target=self._original_id(uid),hold=hold,note=text(note)))

    def review_station(self,src,hold,note,expected):
        with self.tx():
            self._fresh(expected)
            if type(hold)!=bool or not self.db.execute('SELECT 1 FROM item WHERE src=?',(text(src),)).fetchone():
                raise ValueError('unknown station or invalid decision')
            return self._apply('station',dict(src=src,hold=hold,note=text(note)))

    def upstream(self,child,parent,note,expected):
        with self.tx():
            self._fresh(expected)
            a=self._original_id(child)
            b=self._original_id(parent)
            if self.db.execute("""WITH RECURSIVE seen(id) AS (
              SELECT ? UNION SELECT p.parent FROM parent_obs p JOIN seen s ON p.child=s.id)
              SELECT 1 FROM seen WHERE id=?""",(b,a)).fetchone():
                raise ValueError('cyclic dependency')
            if self.db.execute('SELECT 1 FROM parent_obs WHERE child=? AND parent=?',(a,b)).fetchone():
                raise ValueError('already linked')
            return self._apply('upstream',dict(child=a,parent=b,note=text(note)))

    def _ancestry(self,i,t,visiting=(),cache=None):
        # Fail closed on unknown links, cycles, expired and paused sources.
        if cache is None: cache={}
        if i in visiting or len(visiting)>=32:return None
        if i in cache:
            return cache[i]
        row=self.db.execute("""SELECT a.uid,a.digest,a.capture,a.verifier,x.src,v.last,v.held,
           s.revision AS station_rev,s.held AS station_hold,
           k.revision AS book_rev,k.generation,k.digest AS book_digest FROM acquisition a
           JOIN item x ON x.id=a.id JOIN review v ON v.id=a.id LEFT JOIN stations s ON s.src=x.src
           LEFT JOIN books k ON k.src=x.src
           WHERE a.id=? AND a.disabled IS NULL AND x.retired IS NULL AND v.held=0
           AND coalesce(s.held,0)=0 AND x.lo<=? AND (x.hi IS NULL OR x.hi>?)""",(i,t,t)).fetchone()
        if not row:return None
        if self.binary:
            from .block import FIELDS,Damage
            event=self._checked9(i)
            d=event['data']
            tr=d.get('trace') or {}
            if (event['op']!='put' or tr.get('mode')!='original' or
                    any(row[k]!=tr.get(k) for k in ('uid','capture','digest','verifier'))):
                raise Damage('acquisition disagrees with journal')
            # The resolver checks the requested item. Its parents can belong
            # to other slots and must be checked here before counting support.
            if visiting:
                item=self._get(i)
                if any(item[k]!=d[k] for k in FIELDS):raise Damage('parent projection')
                self._read_verified(d['digest'])
            if not self._check_observation(i,row,tr):return None
            # A shared label alone is not a named observation. Where it is
            # a registered capture, check the actual upstream evidence too.
            for tag in tr.get('common',()):
                for parent, in self.db.execute('SELECT id FROM acquisition WHERE capture=?',(tag,)):
                    if self._ancestry(parent,t,visiting+(i,),cache) is None:return None
        if self.db.execute("""SELECT 1 FROM pending_link l LEFT JOIN acquisition a ON a.uid=l.parent
                              WHERE l.child=? AND a.id IS NULL""",(i,)).fetchone():
            return None
        from .roots import roots
        graph=roots(self)
        if i in graph.bad:return None
        basis={'capture/'+row['capture'],'artifact/'+row['digest']}
        basis.add(graph.tag(row['capture']))
        if self.db.execute('SELECT 1 FROM books WHERE src=?',(row['src'],)).fetchone():
            item=self.db.execute('SELECT root,expected FROM receipts WHERE src=? AND uid=?',(row['src'],row['uid'])).fetchone()
            if not item:return None
            from .book import entry,fingerprint
            if fingerprint(entry(self,i,item[0]))!=item[1]:return None
            basis.add('capture/'+item[0])
        basis.update('capture/'+z[0] for z in self.db.execute('SELECT capture FROM upstream WHERE child=?',(i,)))
        if graph.by_name:basis.update(graph.tag(k[8:]) for k in tuple(basis) if k.startswith('capture/'))
        for p in self.db.execute('SELECT parent FROM parent_obs WHERE child=?',(i,)):
            more=self._ancestry(p[0],t,visiting+(i,),cache)
            if more is None:return None
            basis.update(more)
        cache[i]=basis
        return basis


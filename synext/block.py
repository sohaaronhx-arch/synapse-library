"""One SQLite file per host-controlled scope. No executable knowledge payloads."""
from collections import OrderedDict
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
import hashlib
import json
import os
import platform
import sqlite3
import zlib
from .terms import norm, tokens, vector, parse, canonical
from .reliability import Reliability, EXTRA
from .ledger import Ledger,DDL4
from .observations import Observations, EXTRA_OBS
from .values import compare
from .lineage import signature

from .pages7 import DDL7,staged,vacant
from .codec8 import canonical as stable,decode,encode,Damage,pack_body,body as verify_body
FORMAT = 'SYN-EXT-8'
ZERO = '0' * 64
KINDS = ('fact', 'rule', 'experience', 'document','skill','hypothesis','memory')
LABELS = ('candidate', 'user', 'review', 'exact', 'tested')
TRUSTED = ('review', 'exact', 'tested')


def sha(data):
    return hashlib.sha256(data.encode() if isinstance(data, str) else data).hexdigest()


def device():
    info = dict(system=platform.system(), machine=platform.machine(), python=platform.python_version(),
                logical_cpu=os.cpu_count(), sqlite=sqlite3.sqlite_version, engine='cpu', ram_bytes=None)
    if os.name == 'nt':
        import ctypes
        m = (ctypes.c_ulonglong * 8)()
        m[0] = ctypes.sizeof(m)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
            info['ram_bytes'] = int(m[1])
    else:
        try:
            info['ram_bytes'] = os.sysconf('SC_PAGE_SIZE') * os.sysconf('SC_PHYS_PAGES')
        except (ValueError, OSError, AttributeError):
            pass
    return info


DDL = """
CREATE TABLE meta(format TEXT,scope TEXT);
CREATE TABLE cold(digest SYN_SHA8_BLOB PRIMARY KEY,body BLOB NOT NULL) WITHOUT ROWID;
CREATE TABLE log(id INTEGER PRIMARY KEY, op TEXT, utc TEXT, data TEXT, chain SYN_SHA8_BLOB);
CREATE TRIGGER immutable BEFORE UPDATE ON log BEGIN SELECT RAISE(ABORT,'immutable event'); END;
CREATE TRIGGER no_delete BEFORE DELETE ON log BEGIN SELECT RAISE(ABORT,'immutable event'); END;
CREATE TABLE item(id INTEGER PRIMARY KEY,kind TEXT,e TEXT,p TEXT,v TEXT,cond TEXT,
 lo INTEGER,hi INTEGER,src TEXT,digest SYN_SHA8_BLOB,grade TEXT,confidence REAL,reviewer TEXT,
 retired INTEGER DEFAULT NULL,FOREIGN KEY(digest) REFERENCES cold);
CREATE INDEX lookup ON item(e,p,kind,cond,retired,lo);
CREATE INDEX source ON item(src);
CREATE INDEX copies ON item(digest);
CREATE TABLE concept(term TEXT,id INTEGER,w REAL,PRIMARY KEY(term,id)) WITHOUT ROWID;
CREATE INDEX by_concept_id ON concept(id,term);
CREATE TABLE freq(term TEXT PRIMARY KEY,n INTEGER) WITHOUT ROWID;
CREATE TABLE clock(t INTEGER);
INSERT INTO clock VALUES(0);
"""
FIELDS = 'kind e p v cond lo hi src digest grade confidence reviewer'.split()


def valid_text(s, bound=250):
    if not isinstance(s, str) or not s.strip() or len(s) > bound or '\x00' in s:
        raise ValueError('missing or invalid text')
    return s


def tick(n):
    if type(n) is not int or not 0 <= n < (1 << 62):
        raise ValueError('invalid logical time')
    return n


class Block(Ledger,Observations,Reliability):
    """An instance is held by the trusted host. Give clients only the read dispatcher."""
    def __init__(self, path, scope, *, create=False, cache_kib=2048, hot_bytes=524288,
                 readonly=False, fts=True, concepts=False):
        self.scope = valid_text(scope)
        self.hot = OrderedDict()
        self._projections9 = OrderedDict()
        self._projection_limit9 = min(1024,hot_bytes//512)
        self._source_stamp9=None
        self._batch_cursor=None
        self._snapshot_changes=None
        self._aborted=False
        self.hot_size = self.loads = self.hits = 0
        self.limit = max(0, hot_bytes)
        self.db = None
        if create and readonly:
            raise ValueError('read only')
        if path == ':memory:':
            if not create:
                raise ValueError('explicit create required')
            db = sqlite3.connect(':memory:', detect_types=sqlite3.PARSE_DECLTYPES,isolation_level=None)
        else:
            if create:vacant(path)
            file = Path(path).resolve()
            if create:
                file.touch(mode=0o600,exist_ok=False)
            db = sqlite3.connect(file.as_uri()+('?mode=ro' if readonly else '?mode=rw'),
                                 uri=True, detect_types=sqlite3.PARSE_DECLTYPES,isolation_level=None, timeout=15)
        self.db = db
        db.row_factory = sqlite3.Row
        db.execute('PRAGMA foreign_keys=ON')
        db.execute('PRAGMA cache_size=-%d' % max(128, int(cache_kib)))
        db.execute('PRAGMA temp_store=FILE')
        if not readonly:db.execute('PRAGMA synchronous=FULL')
        try:
            if create:
                db.executescript(DDL+EXTRA+EXTRA_OBS+DDL4+DDL7)
                db.execute('INSERT INTO meta VALUES(?,?)', (FORMAT, scope))
                if not concepts:
                    db.execute('DROP TABLE concept')
                    db.execute('DROP TABLE freq')
                if fts:
                    try:
                        db.execute("CREATE VIRTUAL TABLE lex USING fts5(terms,content='')")
                    except sqlite3.OperationalError as ex:
                        if 'no such module' not in str(ex):
                            raise
            self.legacy=readonly and [tuple(r) for r in db.execute('SELECT * FROM meta')]==[('SYN-EXT-4',scope)]
            formats=[tuple(r) for r in db.execute('SELECT * FROM meta')]
            self.format=formats[0][0] if len(formats)==1 else None
            self.prior=readonly and formats==[('SYN-EXT-6',scope)]
            self.binary=self.format==FORMAT
            if not (self.legacy or self.prior or (readonly and formats==[('SYN-EXT-7',scope)])) and formats!=[(FORMAT,scope)]:
                raise PermissionError('wrong scope or format')
            self.concepts = bool(db.execute("SELECT 1 FROM sqlite_master WHERE name='concept'").fetchone())
            self.fts = bool(db.execute("SELECT 1 FROM sqlite_master WHERE name='lex'").fetchone())
        except BaseException:
            db.close()
            raise

    def close(self):
        self.db.close()
        self.hot.clear()
        self._projections9.clear()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def _discard_views(self):
        self._roots_current=False
        self._roots_token=None
        self._controls=None
        self._projections9.clear()
        self.hot.clear()
        self.hot_size=0

    def _require_tx(self):
        # SQLITE_FULL and certain I/O errors roll back *all* savepoints.
        # A caught inner exception must not start an independent transaction.
        if self._aborted or not self.db.in_transaction:
            self._aborted=True
            raise RuntimeError('transaction aborted; exit the outer transaction before retrying')

    @contextmanager
    def tx(self, write=True):
        if self._snapshot_changes is not None:self._require_tx()
        if self.db.in_transaction:
            if not write:
                yield
                self._require_tx()
                return
            cursor=self._batch_cursor
            start=None if cursor is None else cursor.copy()
            self.db.execute('SAVEPOINT syn_write')
            try:
                yield
                self._require_tx()
                self.db.execute('RELEASE syn_write')
            except BaseException:
                self._discard_views()
                if cursor is not None:cursor[:]=start
                if not self.db.in_transaction:
                    self._aborted=True
                else:
                    try:
                        self.db.execute('ROLLBACK TO syn_write')
                        self.db.execute('RELEASE syn_write')
                    except BaseException:
                        self._aborted=True
                        self.db.rollback()
                        raise
                raise
            return
        self._roots_current=False
        self._controls=None
        if write:self.hot.clear();self.hot_size=0
        self.db.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
        self._snapshot_changes=self.db.total_changes
        self._aborted=False
        try:
            stamp=self.db.execute('PRAGMA data_version').fetchone()[0]
            if stamp!=self._source_stamp9:
                self._discard_views()
                self._source_stamp9=stamp
            yield
            self._require_tx()
            self.db.commit()
        except BaseException:
            self._discard_views()
            self.db.rollback()
            raise
        finally:
            self._snapshot_changes=None
            self._controls=None
            self._aborted=False

    def head(self, at=None):
        row = self.db.execute('SELECT id,chain FROM log ORDER BY id DESC LIMIT 1'
                              if at is None else 'SELECT id,chain FROM log WHERE id=?',
                              () if at is None else (at,)).fetchone()
        if at == 0 or (at is None and not row):
            return [0, ZERO]
        if not row:
            raise ValueError('unknown revision')
        return list(row)

    def _log(self, op, d, utc=None, replay=None):
        if replay is None:replay=self._batch_cursor
        i, last = self.head() if replay is None else replay
        utc = utc or datetime.now(timezone.utc).isoformat()
        s = stable(d)
        h = sha(stable([self.scope, last, i+1, op, utc, s]))
        self.db.execute('INSERT INTO log VALUES(?,?,?,?,?)', (i+1, op, utc, encode(op,d,s), bytes.fromhex(h)))
        if replay is not None:replay[:]=[i+1,h]
        return i+1

    @property
    def now(self):
        return self.db.execute('SELECT t FROM clock').fetchone()[0]

    def advance(self, t):
        with self.tx():
            if tick(t) < self.now:
                raise ValueError('clock reversal')
            return self._apply('clock', dict(t=t))

    def _apply(self, op, d, utc=None, replay=None):
        self._roots_current=False
        i = self._log(op, d, utc,replay)
        if op == 'put':
            self.db.execute('INSERT INTO item VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,NULL)',
                            [i] + [self.key8(d[k]) if k=='digest' else d[k] for k in FIELDS])
            if d.get('dependencies') or d.get('equivalent') or d.get('copies'):self._links(i,d)
            self._obs_apply(i,d)
            self._enrol(i,d)
            label = ' '.join([d['e'], d['p'], d['cond'], d['v']])
            # Alias terms are resolved live in the reader. Never persist a mutable alias as identity.
            if self.fts:
                if d['kind'] in ('document','experience','memory'):
                    label += ' ' + self._body(d['digest'], False)
                self.db.execute('INSERT INTO lex(rowid,terms) VALUES(?,?)',
                                (i, ' '.join(tokens(label,fts=True))))
            if self.concepts:
                feat = vector(d['e'], d['p'], d['cond'], d['v'])
                self.db.executemany('INSERT INTO concept VALUES(?,?,?)',
                                    ((k, i, v) for k, v in feat.items()))
                self.db.executemany('INSERT INTO freq VALUES(?,1) ON CONFLICT(term) DO UPDATE SET n=n+1',
                                    ((k,) for k in feat))
        elif op == 'agent':
            # A mutation and its retry receipt must either both commit or both roll back.
            self.db.execute('CREATE TABLE IF NOT EXISTS agent_receipts(principal TEXT, request TEXT, rev INTEGER UNIQUE, PRIMARY KEY(principal,request)) WITHOUT ROWID')
            self.db.execute('INSERT INTO agent_receipts VALUES(?,?,?)',(d['principal'],d['request_id'],i))
        elif op in ('review','station','upstream','book','review6'):
            self._policy(i,op,d)
        elif op == 'invalidate':
            self.db.executemany('UPDATE acquisition SET disabled=? WHERE id=?', ((i,j) for j in d['ids']))
        elif op == 'retire':
            cur = self.db.execute('UPDATE item SET retired=? WHERE id=? AND src=? AND retired IS NULL',
                                  (i, d['target'], d['src']))
            if cur.rowcount != 1:
                raise ValueError('stale or wrong source')
        elif op in ('register','origin','alias','ban'):
            self._meta(i,op,d)
        elif op == 'clock':
            if tick(d['t']) < self.now:
                raise ValueError('clock reversal')
            self.db.execute('UPDATE clock SET t=?', (d['t'],))
        else:
            raise ValueError('unknown operation')
        return i

    def put(self, e, p, v, src, body, *, kind='fact', cond='', lo=0, hi=None,
            grade='candidate', confidence=0.5, reviewer='', origin='observation',
            previous=None, dependencies=(), equivalent=(), copies=(),_trace=None,_submission=None):
        """Host path. Candidates and user data cannot self-certify."""
        raw_name = valid_text(e)
        e, p = (norm(valid_text(x)) for x in (e, p))
        valid_text(v, 4096)
        valid_text(body, 2_000_000)
        valid_text(src)
        if cond != '':
            valid_text(cond)
        e, p, cond = canonical(e, p, cond, kind)
        if kind=='hypothesis' and grade!='candidate':
            raise ValueError('hypothesis remains tentative')
        if kind not in KINDS or grade not in LABELS or not 0 <= confidence <= 1:
            raise ValueError('bad kind, grade or confidence')
        if hi is not None and tick(hi) <= tick(lo):
            raise ValueError('empty time interval')
        tick(lo)
        if grade in TRUSTED:
            valid_text(reviewer)
            if origin not in ('curator', 'verifier'):
                raise PermissionError('unreviewed origin')
        if grade == 'exact':
            a, b = map(int, e.split('*'))
            if (max(abs(a), abs(b)) > 10**6 or e != f'{a}*{b}' or p != 'result'
                    or v != str(a*b) or kind != 'fact'):
                raise ValueError('invalid integer product')
        if grade == 'tested' and (kind != 'rule' or not dependencies):
            raise ValueError('rule requires independent observations')
        h = sha(body)
        d = dict(kind=kind, e=e, p=p, v=v, cond=cond, lo=lo, hi=hi, src=src, digest=h,
                 grade=grade, confidence=float(confidence), reviewer=reviewer,
                 origin=valid_text(origin), previous=previous, dependencies=list(dependencies),
                 copies=list(copies),equivalent=list(equivalent),raw_name=raw_name,trace=_trace,
                 signature=sorted(signature(body))[:96] if grade in TRUSTED else [])
        if _submission is not None:d['submission']=_submission
        with self.tx():
            self._ensure_key(raw_name)
            self._source_ok(src=src)
            self._check_links(d)
            for row in self.db.execute('SELECT log.id,data FROM item JOIN log USING(id) '
                                       'WHERE e=? AND p=? AND kind=? AND cond=? AND retired IS NULL '
                                       'AND src=? AND digest=?', (e, p, kind, cond, src, self.key8(h))):
                if decode(row['data']) == d:
                    return row['id']
            raw=body.encode()
            if len(raw)<64:
                fresh=self.db.execute('INSERT INTO cold VALUES(?,?) ON CONFLICT(digest) DO NOTHING',(self.key8(h),pack_body(raw))).rowcount
            else:
                fresh=not self.db.execute('SELECT 1 FROM cold WHERE digest=?',(self.key8(h),)).fetchone()
                if fresh:self.db.execute('INSERT INTO cold VALUES(?,?)',(self.key8(h),pack_body(raw)))
            if not fresh and self._read_verified(h)!=raw:raise Damage('collision')
            return self._apply('put', d)

    def key8(self,h):return bytes.fromhex(h) if self.binary else h
    def _read_verified(self,h):
        r=self.db.execute('SELECT body FROM cold WHERE digest=?',(self.key8(h),)).fetchone()
        if not r:raise Damage('missing evidence')
        return verify_body(r[0],h,not self.binary)
    def _body(self, h, cache=True):
        if cache and h in self.hot:
            self.hits += 1
            self.hot.move_to_end(h)
            return self.hot[h].decode()
        raw=self._read_verified(h)
        self.loads += 1
        if cache and len(raw) <= self.limit:
            while self.hot_size + len(raw) > self.limit:
                self.hot_size -= len(self.hot.popitem(last=False)[1])
            self.hot[h] = raw
            self.hot_size += len(raw)
        return raw.decode()

    def _checked9(self,i,row=None,scan=False):
        # Host-internal immutable inputs for projection only. Never cache decisions.
        if not self.binary:return self.event(i)
        if row is None:
            row=self.db.execute("SELECT l.op,l.utc,l.data,l.chain,p.chain FROM log l LEFT JOIN log p ON p.id=l.id-1 WHERE l.id=?",(i,)).fetchone()
        if not row:raise Damage('missing event')
        op,utc,blob,chain,prev=row
        if i==1:prev=ZERO
        if not prev:raise Damage('missing predecessor')
        hit=self._projections9.get(i)
        if hit is not None and hit[0]==blob:
            _,d,s=hit
            self._projections9.move_to_end(i)
        else:
            d=decode(blob);s=stable(d)
        if sha(stable([self.scope,prev,i,op,utc,s]))!=chain:raise Damage('event hash')
        if self._projection_limit9 and (not scan or len(self._projections9)<min(256,self._projection_limit9)) and hit is None and len(s)<=2048 and len(blob)<=2048:
            self._projections9[i]=(blob,d,s)
            if len(self._projections9)>self._projection_limit9:self._projections9.popitem(last=False)
        return dict(id=i,op=op,data=d,utc=utc,chain=chain)

    def event(self, i, body=False):
        r = self.db.execute('SELECT * FROM log WHERE id=?', (i,)).fetchone()
        if not r:
            raise ValueError('missing version')
        r = dict(r)
        r['data'] = decode(r['data'])
        if self.binary and sha(stable([self.scope,self.head(i-1)[1],i,r['op'],r['utc'],stable(r['data'])]))!=r['chain']:
            raise Damage('event hash')
        if body and r['op'] == 'put':
            r['body'] = self._body(r['data']['digest'])
        return r

    def history(self, e, p, kind='fact'):
        ids=self.identify(e)
        if len(ids)!=1:
            raise ValueError('identity unresolved')
        e, p, _ = canonical(ids[0], p, '', kind)
        ids = list(self.db.execute('SELECT id,retired FROM item WHERE e=? AND p=? AND kind=?',
                                   (e, p, kind)))
        return [self.event(i) for i in sorted(i for pair in ids for i in pair if i)]

    def retire(self, i, src, reason, expected=None):
        with self.tx():
            if expected is not None and expected != self.head():
                raise ValueError('stale snapshot')
            return self._apply('retire', dict(target=i, src=src, reason=valid_text(reason, 4096)))

    def withdraw_source(self, src, reason):
        with self.tx():
            rows = list(self.db.execute('SELECT id FROM item WHERE src=? AND retired IS NULL', (src,)))
            if not rows:
                raise ValueError('no active source')
            return [self.retire(r[0], src, reason) for r in rows]

    def correct(self, i, src, value, body, reviewer, expected):
        with self.tx():
            old = self.event(i)['data']
            if old.get('trace'):
                raise ValueError('use retire and a reviewed observation version')
            self.retire(i, src, 'correction', expected)
            return self.put(old['e'], old['p'], value, src, body, kind=old['kind'], cond=old['cond'],
                            lo=old['lo'], hi=old['hi'], grade='review', reviewer=reviewer,
                            origin='curator', previous=i, dependencies=old['dependencies'],
                            equivalent=old.get('equivalent',[]),copies=old.get('copies',[]))

    def restore_candidate(self, i):
        r = self.event(i, True)
        d = r['data']
        return self.put(d['e'], d['p'], d['v'], d['src'], r['body'], kind=d['kind'],
                        cond=d['cond'], lo=d['lo'], hi=d['hi'], previous=i, origin='restore')

    def _supported(self, i, t):
        row = self.db.execute('SELECT * FROM item WHERE id=? AND retired IS NULL', (i,)).fetchone()
        if not row or row['grade'] not in TRUSTED:
            return False
        a = self.resolve(row['e'], row['p'], row['cond'], t, row['kind'])
        return any(s['id'] == i for s in a['evidence'])

    def _scan_match(self,row,terms,anchor=None,all_terms=False):
        # The compact profile has no postings. Stream one authenticated record at a time.
        if not terms:return False
        ev=self._checked9(row['id'],scan=True)
        d=ev['data']
        if ev['op']!='put' or any(d[k]!=row[k] for k in FIELDS):raise Damage('search projection')
        raw=self._body(d['digest'],False)
        fields=[d['e'],d['p'],d['cond'],d['v']]
        if d['kind'] in ('document','memory','experience'):fields.append(raw)
        wanted=set(terms)
        pending=anchor
        found=False
        for value in fields:
            for term in tokens(value,fts=True):
                if term==pending:pending=None
                if term in wanted:
                    found=True
                    wanted.discard(term)
                if not pending and found and (not all_terms or not wanted):return True
        return False

    def _full(self, text, k, t, kind, required=''):
        words = list(dict.fromkeys(tokens(text,fts=True)))[:40]
        if not words:
            return []
        expr = ' OR '.join('"'+w+'"' for w in words)
        # Mandatory entity anchor limits high-frequency queries on item IDs.
        must = sorted(set(tokens(required,fts=True)), key=lambda w: (-len(w), w))[:1]
        if not self.fts:
            result=[]
            rows=self.db.execute('SELECT * FROM item WHERE retired IS NULL AND lo<=? '
                'AND (hi IS NULL OR hi>?) AND kind=? ORDER BY id',(t,t,kind))
            for row in rows:
                if self._scan_match(row,words,must[0] if must else None):result.append(row['id'])
                if len(result)>=k:break
            return result
        if must:
            expr = '"'+must[0]+'" AND ('+expr+')'
        return [r[0] for r in self.db.execute(
            'SELECT rowid FROM lex WHERE lex MATCH ? AND rowid IN '
            '(SELECT id FROM item WHERE id=lex.rowid AND retired IS NULL AND lo<=? '
            'AND (hi IS NULL OR hi>?) AND kind=?) ORDER BY bm25(lex),rowid LIMIT ?',
            (expr, t, t, kind, k))]

    def _vector(self, e, p, cond, k, t, kind):
        if not self.concepts:
            raise RuntimeError('concept index disabled, use B')
        x = vector(e, p, cond)
        if not x:
            return []
        # Entity-posting shortlist. If no entity concept matches, fall back to residual words.
        anchor = next((w for w in x if w.startswith('e:')), '')
        if not self.db.execute('SELECT 1 FROM freq WHERE term=?', (anchor,)).fetchone():
            a = [w for w in x if w.startswith('w:') and w[2:] in set(tokens(e))]
            found = [r for w in a for r in self.db.execute('SELECT n,term FROM freq WHERE term=?', (w,))]
            if not found:
                return []
            anchor = min(map(tuple, found))[1]
        q = 'WITH q(term,weight) AS (VALUES '+','.join(['(?,?)']*len(x))+') '
        q += ('SELECT a.id,SUM(q.weight*b.w) as score FROM concept a CROSS JOIN item i '
              'CROSS JOIN concept b CROSS JOIN q WHERE a.term=? AND i.id=a.id AND i.kind=? '
              'AND i.retired IS NULL AND i.lo<=? AND (i.hi IS NULL OR i.hi>?) '
              'AND b.id=i.id AND q.term=b.term GROUP BY a.id ORDER BY score DESC,a.id LIMIT ?')
        return [r[0] for r in self.db.execute(q, [y for pair in x.items() for y in pair]+[anchor,kind,t,t,k])]

    def search(self, text, kind='document', k=8, t=None):
        """Discovery only. Matches can include candidates. No value or answer permission."""
        with self.tx(False):
            ids = self._full(text, max(1, min(k, 100)), self.now if t is None else tick(t), kind)
            return [dict(self.db.execute('SELECT id,e,p,kind,grade FROM item WHERE id=?', (i,)).fetchone())
                    for i in ids]

    def candidates(self, q, mode='B', k=8):
        if mode not in ('A','B','C','D') or not 1 <= k <= 100:
            raise ValueError('invalid search settings')
        e, p, cond = q['e'], q['p'], q.get('cond','')
        raw, rp = q.get('raw_e', e), q.get('raw_p', p)
        e,p,cond = canonical(e,p,cond,q.get('kind','fact'))
        t = self.now if q.get('t') is None else tick(q['t'])
        kind = q.get('kind', 'fact')
        pools = {}
        if mode in 'AD':
            pools['A'] = self._full(' '.join([raw, rp, cond]), k, t, kind, required=raw)
        if mode in 'BD':
            pools['B'] = [r[0] for r in self.db.execute(
                "SELECT id FROM item WHERE e=? AND p=? AND kind=? AND cond=? AND retired IS NULL "
                "AND lo<=? AND (hi IS NULL OR hi>?) AND grade IN ('exact','review','tested') "
                "AND (? IS NULL OR src=?) ORDER BY id DESC LIMIT ?",
                (e, p, kind, cond, t, t, q.get('source'), q.get('source'), k))]
        if mode in 'CD':
            pools['C'] = self._vector(e if e.startswith('@') else raw, rp, cond, k, t, kind)
        if mode != 'D':
            return pools[mode]
        scores = {}
        for name, pool in pools.items():
            for j, i in enumerate(pool):
                scores[i] = scores.get(i, 0) + (3 if name == 'B' else 1)/(10+j)
        return sorted(scores, key=lambda i: -scores[i])[:k]

    def ask(self, text, mode='B', focus=None, k=8, trace=False):
        q = parse(text, focus)
        empty = dict(status='clarify', value=None, evidence=[], groups=0, focus=None)
        if not q:
            return dict(empty, hits=[]) if trace else empty
        with self.tx(False):
            choices=self.identify(q['raw_e'])
            if len(choices)>1:
                return dict(empty,candidates=choices,hits=[]) if trace else dict(empty,candidates=choices)
            q['e']=choices[0] if choices else q['raw_e']
            ids = self.candidates(q, mode, k)
            r = self.resolve(q['e'], q['p'], q['cond'], q['t'], source=q['source'])
            if r['status'] == 'ok':
                if not set(ids).intersection(s['id'] for s in r['evidence']):
                    r = dict(empty, status='miss')
                elif q['target'] is not None:
                    r['value'] = compare(q['p'], r['value'], q['target'], q['neg'])
                    if r['value'] is None:
                        r = dict(empty)
            r['focus'] = q['e'] if r['status'] == 'ok' else None
            if trace:
                r.update(hits=ids, query=q)
            return r

    def dispatch(self, msg):
        """Read-only JSON API. Host binds scope and context before calling."""
        empty = dict(value=None, evidence=[], execution_permission=False, persistent_write=False)
        if not isinstance(msg, dict):
            return dict(empty, status='invalid')
        if msg.get('scope') != self.scope:
            return dict(empty, status='denied')
        if 'protocol' in msg:
            from .protocol import Reader
            return Reader(self).call(msg)
        if msg.get('op') == 'query':
            from .bridge import bound_query
            return bound_query(self, msg)
        if msg.get('op') == 'ask':
            if set(msg) - {'op','scope','text','focus','mode'}:
                return dict(empty, status='clarify')
            r = self.ask(msg['text'], msg.get('mode','B'), msg.get('focus'))
        elif msg.get('op') == 'lookup':
            if set(msg) - {'op','scope','e','p','cond','t','kind','source'}:
                return dict(empty, status='clarify')
            r = self.resolve(**{k:v for k,v in msg.items() if k not in ('op','scope')})
        elif msg.get('op') == 'Q':
            if set(msg) != {'op','scope','ast'}:
                return dict(empty, status='clarify')
            expr = msg['ast']
            if (not isinstance(expr,list) or len(expr)!=3 or expr[0]!='Q'
                or not all(isinstance(a,list) and len(a)==2 and a[0]==tag and isinstance(a[1],str)
                           for a, tag in zip(expr[1:], ('E','A')))):
                return dict(empty, status='clarify')
            r = self.resolve(expr[1][1], expr[2][1])
        else:
            return dict(empty, status='denied')
        return dict(r, execution_permission=False, persistent_write=False)

    def _stream(self,after=0,sink=None,prefix=None,*,baseline=None,wire_format=None):
        """Caller holds one transaction. Hash the canonical stream and optionally its exact earlier snapshot.
        Event bodies and first appearances are append-only, so both streams share all event bytes up to the cut.
        Only the independently hashed headers differ.
        """
        from json.encoder import encode_basestring as quote
        head=self.head()
        if type(after)!=int or not 0<=after<=head[0]:raise ValueError('invalid start')
        base=self.head(after)
        def header(end,start=base):
            fmt=wire_format or ("SYN-EXT-7" if self.binary else self.format)
            return (stable(dict(format=fmt,scope=self.scope,base=start,end=end))+'\n').encode()
        data=header(head)
        check=hashlib.sha256(data)
        if sink is not None:sink.write(data)
        if baseline is not None:
            # Rebuild the exact predecessor stream for a private test restore.
            # Only the requested suffix is published.
            prior,prior_hash,whole_hash=baseline
            old_header=header(base,self.head(0))
            prior.write(old_header)
            prior_hash.update(old_header)
            whole_hash.update(header(head,self.head(0)))
        if prefix is not None:
            cut,pin=prefix
            if after or not (0<=cut[0]<=head[0]) or self.head(cut[0])!=cut:raise Damage('base version')
            earlier=hashlib.sha256(header(cut))
        # A delta can reuse a body from before its cut. Validate that prefix
        # too, so a stale item projection cannot suppress or repeat a body.
        if self.db.execute('SELECT 1 FROM item WHERE id<=0 LIMIT 1').fetchone():
            raise Damage('orphan item outside journal')
        last=ZERO;index=0
        for i,op,utc,blob,chain,item_id,digest in self.db.execute(
                'SELECT l.id,l.op,l.utc,l.data,l.chain,x.id,x.digest FROM log l '
                'LEFT JOIN item x ON x.id=l.id ORDER BY l.id'):
            index+=1
            d=decode(blob);event=stable(d)
            if i!=index or sha(stable([self.scope,last,i,op,utc,event]))!=chain:raise Damage('event chain mismatch')
            last=chain
            if (op=='put' and d['digest']!=digest) or (op!='put' and item_id is not None):
                raise Damage('body index disagrees with journal')
            if i<=after and baseline is None:continue
            # Same sorted keys and UTF-8 as stable(). Reuse the already hashed canonical data field.
            body=''
            if op=='put':
                h=d['digest']
                if not self.db.execute('SELECT 1 FROM item WHERE digest=? AND id<? LIMIT 1',(self.key8(h),i)).fetchone():
                    body='"body":'+quote(self._body(h,False))+','
            line=('{'+body+'"chain":'+quote(chain)+',"data":'+event+',"id":'+str(i)+',"op":'+quote(op)+',"utc":'+quote(utc)+'}\n').encode()
            if baseline is not None:
                whole_hash.update(line)
                if i<=after:
                    prior_hash.update(line)
                    prior.write(line)
                    continue
            check.update(line)
            if prefix is not None and i<=cut[0]:earlier.update(line)
            if sink is not None:sink.write(line)
        if [index,last]!=head:raise Damage('end mismatch')
        if prefix is not None and earlier.hexdigest()!=pin:raise Damage('wrong base stream')
        return check.hexdigest()

    def export(self,filename,after=0):
        from .recovery9 import checked_export
        from .kcr8 import sha_file
        with self.tx(False):
            if getattr(self,'_snapshot_changes',None)!=self.db.total_changes:
                raise ValueError('backup requires a committed snapshot')
            with staged(filename) as tmp:
                pin=checked_export(self,tmp,after)
            if sha_file(filename)!=pin:raise Damage('published snapshot changed')
            return pin

    def import_trusted(self, filename, approved_sha256):
        """Only for own authenticated snapshots. The caller must supply an out-of-band digest."""
        if (type(approved_sha256) is not str or len(approved_sha256)!=64 or
                any(c not in '0123456789abcdef' for c in approved_sha256)):
            raise ValueError('independent digest required')
        with open(filename,'rb') as f:
            # Read twice on the same handle. Authenticate before the first
            # mutation and again over the bytes actually consumed by replay.
            before=hashlib.sha256()
            for chunk in iter(lambda:f.read(1048576),b''):before.update(chunk)
            if before.hexdigest()!=approved_sha256:raise ValueError('unapproved snapshot')
            f.seek(0)
            with self.tx():
                return self._import_checked(f,approved_sha256)

    def _import_checked(self,f,approved_sha256):
        checksum=hashlib.sha256()
        first = f.readline()
        checksum.update(first)
        h = json.loads(first)
        if h['format'] not in (FORMAT,'SYN-EXT-7','SYN-EXT-6','SYN-EXT-4','SYN-EXT-1','SYN-EXT-2','SYN-EXT-3') or h['scope'] != self.scope or h['base'] != self.head():
            raise ValueError('wrong delta base or scope')
        cursor=self.head()
        for line in f:
            checksum.update(line)
            ev = json.loads(line)
            if 'body' in ev:
                body = ev['body'].encode()
                digest=sha(body)
                if digest != ev['data']['digest']:
                    raise ValueError('body mismatch')
                self.db.execute('INSERT INTO cold VALUES(?,?)',
                                (self.key8(digest), pack_body(body)))
            self._apply(ev['op'], ev['data'], ev['utc'],cursor)
            if cursor != [ev['id'], ev['chain']]:
                raise ValueError('event mismatch')
        if self.head() != h['end'] or checksum.hexdigest() != approved_sha256:
            raise ValueError('unapproved or truncated snapshot')
        return self.head()

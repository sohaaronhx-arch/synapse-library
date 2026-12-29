"""IX047. Single-user experimental host, operator commands and a distinct read-only port."""
from pathlib import Path
import json,os,re,time,sqlite3,tempfile,uuid
from . import Block,sha,stable,device
from .block import tick,valid_text
from .terms import norm,canonical,tokens
from .reliability import text,slot
from .language import answer
from .gate import Reader,request,PROTOCOL
from .pages7 import Budget, PageView, publish, staged, private_dir
from .study import series,sample,synchronise,predict
from .codec8 import Damage

MUTATIONS={'challenge_batch','grid_sample','grid_batch','adjudicate','book','add','check','replace','retract','station','review','link','cite','sample','clock','alias','batch'}
CATEGORIES={'fact','document','experience','memory','rule','hypothesis','skill'}
def require_id(x):
    if type(x)!=int or x<=0:raise ValueError('记录编号无效')
    return x

def port(b,msg):
    """Capability for adapters. No call to operator actions or access to the DB file."""
    if not isinstance(msg,dict):return dict(status='invalid',release_authorized=False)
    if msg.get('protocol')=='SYN-KQ-CHECK/1':
        from .checkport import check
        return check(b,msg)
    if msg.get('protocol')==PROTOCOL:
        return Reader(b,'search').call(msg)
    if (set(msg)!={'format','consumer','scope','query'} or msg['format']!='SYN-EXT-PORT/1'
        or msg['scope']!=b.scope or not isinstance(msg['consumer'],str) or not isinstance(msg['query'],dict)):
        return dict(status='denied',release_authorized=False)
    return dict(format='SYN-EXT-PORT/1',consumer=msg['consumer'],scope=b.scope,
        result=Reader(b,'search').call(msg['query']),release_authorized=False,persistent_write=False,execution_permission=False)

def pack(b,path,after):
    if type(after)!=int or after<0 or after>b.head()[0]:raise ValueError('版本号无效')
    with b.tx(False):
        end=b.head()
        label=b.scope if re.fullmatch(r'[A-Za-z0-9_-]{1,64}',b.scope) else sha(b.scope)
        name=f'{label}-{after}-{end[0]}-{end[1][:10]}.jsonl'
        f=Path(path)/name
        if f.exists():
            # Never silently bless a changed backup.
            from .kcr8 import sha_file
            with tempfile.TemporaryDirectory(dir=path) as td:
                digest=b.export(Path(td)/'validated',after)
            if f.is_symlink() or digest!=sha_file(f):raise ValueError('备份同名但内容已变')
        else:digest=b.export(f,after)
        return dict(file=name,indexes=dict(fts=b.fts,concepts=b.concepts),sha256=digest,base=b.head(after),end=end,size=f.stat().st_size)
def recover(file,scope,sets,expected_head=None,*,config=None):
    """Restore into a new path only. Digest(s) must come from the host, never from the data stream."""
    if Path(file).exists() or not sets:raise ValueError('恢复需要新文件名及至少一份快照')
    with tempfile.TemporaryDirectory(dir=Path(file).parent) as tmp:
        f=Path(tmp)/'restore.db'
        from .kcr8 import validate_indexes,indexes
        with Block(f,scope,create=True,**validate_indexes(config)) as b:
            if indexes(b)!=config:raise ValueError('本机不支持要求的索引配置，已停止恢复')
            from .recovery9 import replay
            replay(b,sets)
            if b.db.execute('PRAGMA integrity_check').fetchone()[0]!='ok':raise ValueError('bad snapshot')
            result=b.head()
            if expected_head is not None and (type(expected_head)!=list or len(expected_head)!=2 or
                    type(expected_head[0])!=int or expected_head!=result):
                raise ValueError('恢复终点与独立保存的版本不符，未写入目标库')
        publish(f,file)
        return result

class Library:
    def __init__(self,path,scope='library',compact=False,budget=None,*,allow_create=True):
        if Path(path).is_symlink() and not Path(path).exists():raise FileExistsError(path)
        self.path=Path(path).resolve()
        private_dir(self.path.parent)
        self.budget=budget or (Budget.compact() if compact else Budget())
        if not self.path.exists():
            if not allow_create:raise FileNotFoundError(self.path)
            with staged(self.path) as new,Block(new,scope,create=True,fts=not compact,
                    cache_kib=self.budget.sqlite_kib,hot_bytes=self.budget.hot_bytes) as b:
                if b.db.execute('PRAGMA integrity_check').fetchone()[0]!='ok':raise ValueError('initial database')
        self.b=Block(self.path,scope,create=False,fts=not compact,
                     cache_kib=self.budget.sqlite_kib,hot_bytes=self.budget.hot_bytes)
        self.planner=PageView(self.b,self.budget)
    def close(self):self.b.close()
    def __enter__(self):return self
    def __exit__(self,*a):self.close()

    def _entity(self,label,aliases,new=False):
        b=self.b
        label=text(label).strip()
        if not isinstance(aliases,list) or len(aliases)>24:raise ValueError('别名应为列表')
        old=b.identify(label)
        if new and not label.startswith('@'):old=[]
        if len(old)>1:raise ValueError('存在同名对象，请使用稳定编号')
        if not old:
            eid='@e'+uuid.uuid4().hex[:16]
            b.register(eid,label,aliases)
            return eid
        eid=old[0]
        for alias in aliases:
            if eid not in b.identify(alias):b.rename_alias(eid,alias)
        return eid

    def _add(self,m,previous=None):
        b=self.b
        k=m.get('kind','fact')
        if k not in CATEGORIES:raise ValueError('分类无效')
        e=self._entity(m['entity'],m.get('aliases',[]),m.get('new') is True)
        p=m['relation']
        v=valid_text(m['value'],4096)
        body=valid_text(m.get('body') or v,2_000_000)
        src=text(m.get('src') or 'local')
        cond=m.get('condition','')
        lo=m.get('lo',0)
        hi=m.get('hi')
        shared=dict(kind=k,cond=cond,lo=lo,hi=hi)
        capture=(m.get('capture') or '').strip()
        station=(m.get('receipt') or '').strip()
        reason=''
        if k in ('rule','hypothesis','skill'):reason='仅可作为候选'
        elif m.get('checked') is not True:reason='待核实'
        elif not capture or not station or capture!=station:reason='采集编号与台账不一致'
        elif not m.get('body'):reason='缺少原始记录'
        elif m.get('receipt_digest') and sha(body)!=m['receipt_digest']:reason='原件摘要与台账不一致'
        if reason:
            if previous is not None:raise ValueError('修正未提交。'+reason)
            i=b.put(e,p,v,src,body,origin='proposal',**shared)
            return dict(id=i,entity=e,stage='candidate',reason=reason)
        uid=m.get('uid') or 'obs-'+uuid.uuid4().hex[:18]
        i=b.observe(e,p,v,src,body,uid=uid,capture=capture,artifact=body,
            collector=src,verifier='operator',common=m.get('common',[]),requires=m.get('requires',[]),
            version_of=previous,receipt=station,**shared)
        return dict(id=i,uid=uid,entity=e,stage='observed')

    def _write(self,m):
        op=m['op']
        b=self.b
        if op=='challenge_batch':
            from .exception7 import sample as challenge
            seq=m['items']
            if not isinstance(seq,list) or not 1<=len(seq)<=64:raise ValueError('invalid probe batch')
            return dict(observations=[challenge(b,q) for q in seq])
        if op in ('grid_sample','grid_batch'):
            from . import grid
            seq=m.get('items') if op=='grid_batch' else [m]
            if not isinstance(seq,list) or not 1<=len(seq)<=96 or any(not isinstance(x,dict) for x in seq):
                raise ValueError('组合实验每批提交 1 至 96 项')
            return dict(observations=[grid.sample(b,x) for x in seq])
        if op=='adjudicate':
            from .review6 import transact
            return transact(b,m['record'],m['digest'])
        if op=='book':
            from .book import book
            return dict(event=book(b,m['manifest'],m['digest'],m['revision']))
        if op=='add':return self._add(m)
        if op in ('check','replace','retract','cite','review'):
            i=require_id(m['id'])
            row=b._get(i)
            if row['retired']:raise ValueError('版本已撤回')
            d=b.event(i)['data']
            tr=d.get('trace') or {}
            if op=='review':
                return dict(revision=b.review_observation(tr['uid'],m['hold'],m['reason'],m['revision']))
            if op=='cite':
                return dict(id=b.report([i],m['mode'],m['src'],m['body'],'operator',wording=m.get('wording') or None))
            if op=='retract':
                if tr.get('mode')=='original':
                    return dict(withdrawn=b.invalidate_observation(tr['uid'],m['reason']))
                b.retire(i,row['src'],m['reason'])
                return dict(withdrawn=[i])
            if op=='check' and row['grade']!='candidate':raise ValueError('请选择待核实版本')
            if op=='replace' and tr.get('mode')!='original':raise ValueError('请选择原始观测')
            if row['kind']=='experience' and tr.get('partition'):
                raise ValueError('请撤回后重新提交台架样本')
            fresh=dict(m,entity=row['e'],kind=row['kind'],relation=row['p'],condition=row['cond'],
                lo=row['lo'],hi=row['hi'],value=row['v'] if op=='check' else m['value'],new=False,aliases=[])
            if op=='replace':
                b.invalidate_observation(tr['uid'],m.get('reason') or 'corrected')
            else:b.retire(i,row['src'],'reviewed')
            return self._add(fresh,previous=i)
        if op=='link':return dict(revision=b.upstream(m['child'],m['parent'],m['reason'],m['revision']))
        if op=='station':return dict(revision=b.review_station(m['src'],m['hold'],m['reason'],m['revision']))
        if op=='clock':return dict(event=b.advance(m['time']))
        if op=='alias':return dict(event=b.rename_alias(m['entity'],m['name'],m['add']))
        if op=='sample':return sample(b,m['line'],m['src'],m.get('capture',''),m['partition'],m.get('checked',False))
        raise ValueError('不支持该写操作')

    def _listing(self,m):
        b=self.b
        kind=m.get('kind','')
        q=norm(m.get('text',''))
        if len(q)>256:raise ValueError('关键词过长')
        params=[]
        where=[]
        if kind:
            if kind not in CATEGORIES:raise ValueError('无此分类')
            where.append('x.kind=?');params.append(kind)
        # Use identical title/body terms with and without FTS. Long CJK runs
        # also emit single characters and bigrams, so partial matches work.
        terms=list(dict.fromkeys(tokens(q,fts=True)))[:64] if q else []
        words=[w for w in terms if len(w)<3 or w.isascii()] or terms[:1]
        if q and b.fts:
            parts=["instr(x.e,?)>0","instr(x.p,?)>0","instr(lower(x.v),?)>0","instr(lower(x.src),?)>0",
                   "x.e IN (SELECT e FROM names WHERE instr(alias,?)>0)"]
            params.extend([q]*5)
            if words:
                parts.append('x.id IN (SELECT rowid FROM lex WHERE lex MATCH ?)')
                params.append(' AND '.join('"'+w+'"' for w in words))
            where.append('('+' OR '.join(parts)+')')
        if m.get('before_id') is not None:
            where.append('x.id<?')
            params.append(require_id(m['before_id']))
        limit=self.budget.page
        clause=(' WHERE '+' AND '.join(where)) if where else ''
        offset=tick(m.get('offset',0))
        sql='SELECT x.*,coalesce(n.label,x.e) AS label FROM item x LEFT JOIN entity n ON n.e=x.e'+clause+' ORDER BY x.id DESC LIMIT ? OFFSET ?'
        if q and not b.fts:
            from itertools import islice
            def matches():
                for row in b.db.execute(sql,params+[-1,0]):
                    if (any(q in norm(row[f]) for f in ('label','e','p','v','src')) or
                            b.db.execute('SELECT 1 FROM names WHERE e=? AND instr(alias,?)>0',(row['e'],q)).fetchone() or
                            b._scan_match(row,words,all_terms=True)):
                        yield row
            rows=list(islice(matches(),offset,offset+limit+1))
        else:rows=list(b.db.execute(sql,params+[limit+1,offset]))
        result=[]
        for row in rows[:limit]:
            s=self.planner.view.get(slot(row),{})
            ids=[a['id'] for a in s.get('evidence',[])]
            tr=b.event(row['id'])['data'].get('trace') or {}
            state='withdrawn' if row['retired'] else 'candidate' if row['grade']=='candidate' else (
              'expired' if row['hi'] is not None and row['hi']<=b.now else 'future' if row['lo']>b.now else
              'conflict' if s.get('status')=='conflict' else 'active' if row['id'] in ids else 'suspended')
            result.append(dict(dict(row),v=row['v'][:300],state=state,uid=tr.get('uid'),
                              mode=tr.get('mode'),roots=s.get('independent',0),partition=tr.get('partition')))
        return dict(rows=result,more=len(rows)>limit,offset=offset,page_size=limit,next_before=rows[limit-1]["id"] if len(rows)>limit else None)

    def _detail(self,i):
        b=self.b
        row=b._get(require_id(i))
        ev=b.event(i,True)
        trace=ev['data'].get('trace') or {}
        return dict(record=ev,retired=b.event(row['retired']) if row['retired'] else None,
            lineage=[r[0] for r in b.db.execute('SELECT parent FROM parent_obs WHERE child=?',(i,))],
            decisions=[b.event(x[0]) for x in b.db.execute('SELECT rev FROM dirty WHERE item=? ORDER BY rev',(i,))],
            support=b.resolve(row['e'],row['p'],row['cond'],kind=row['kind']),
            ledger=dict(b.db.execute('SELECT * FROM books WHERE src=?',(row['src'],)).fetchone() or {}),
            station=dict(b.db.execute('SELECT * FROM stations WHERE src=?',(row['src'],)).fetchone() or {}))

    def command(self,m):
        """Local operator only. Mutations require a current version and commit atomically."""
        if not isinstance(m,dict):raise ValueError('invalid command')
        b=self.b
        op=m['op']
        if op in MUTATIONS:
            with b.tx():
                b._fresh(m['revision'])
                if op=='batch':
                    seq=m['items']
                    if not isinstance(seq,list) or not 1<=len(seq)<=96 or not all(x.get('op') in ('add','sample') for x in seq):
                        raise ValueError('invalid batch')
                    b._batch_cursor=b.head()
                    try:
                        out=dict(items=[self._write(x) for x in seq])
                        if b.head()!=b._batch_cursor:raise ValueError('batch journal mismatch')
                    finally:b._batch_cursor=None
                else:out=self._write(m)
                changed=[m] if op!='batch' else m['items']
                names=series(b) if any(x['op'] not in ('add','alias','cite') or x.get('kind')=='experience'
                                      for x in changed) else []
                if names:out['learning']=[synchronise(b,n) for n in names]
                from . import grid
                models=grid.keys(b)
                if models:
                    from . import exception7
                    out['models']=[grid.refresh(b,*k) for k in models]
                    out['exceptions']=[z for r in out['models'] for m in (0,1)
                                       if (z:=exception7.refresh(b,r,m))['status']!='base']
                out['revision']=b.head()
            self.planner.calculate(b)
            return out
        with b.tx(False):
            if b.head()!=self.planner.head:self.planner.calculate(b)
            if op=='grid_explore':
                from .exception7 import explore
                return explore(b,m['series'],m['model'],m.get('budget',16))
            if op=='grid_predict':
                from .grid import predict as grid_predict
                try:return grid_predict(b,m['series'],m['mode'],m['x'])
                except Damage:
                    return dict(value=None,status='quarantined',revision=b.head(),
                                models=[],votes={},blocked=[],request=[])
            if op=='inspect_review':
                from .review6 import inspect
                return inspect(b,m['uid'])
            if op=='preview_review':
                from .review6 import transact
                return transact(b,m['record'],m['digest'],True)
            if op=='ask':
                minimum=m.get('minimum',1)
                if type(minimum)!=int or minimum not in (1,2):raise ValueError('minimum must be 1 or 2')
                if type(m.get('independent_check',False))!=bool:raise ValueError('复核开关无效')
                return answer(b,m['text'],m.get('focus'),minimum,m.get('proposal'),independent_check=m.get('independent_check',False))
            if op=='query':return port(b,m['request'])
            if op=='list':return self._listing(m)
            if op=='detail':return self._detail(m['id'])
            if op=='log':
                return dict(events=[dict(x) for x in b.db.execute('SELECT id,op,utc,chain FROM log ORDER BY id DESC LIMIT 80')])
            if op=='predict':
                name=norm(m['series'])
                try:
                    res=b.resolve(name,'signal',kind='rule')
                    return dict(value=predict(b,name,m['x']),rule=res,revision=b.head())
                except Damage:
                    return dict(value=None,status='quarantined',revision=b.head(),
                                rule=dict(status='quarantined',value=None,evidence=[]))
            if op=='backup':
                folder=self.path.parent/'backups'
                folder.mkdir(mode=0o700,exist_ok=True)
                if m.get('mode','jsonl')=='compact':
                    from .instant9 import auto_backup
                    from .kcr8 import sha_file
                    after=m.get('after',0)
                    if type(after)!=int or not 0<=after<=b.head()[0]:raise ValueError('版本号无效')
                    name=f'archive-{int(b.fts)}{int(b.concepts)}-{after}-{b.head()[0]}-{b.head()[1][:16]}.kcr'
                    dest=folder/name
                    with tempfile.TemporaryDirectory(dir=folder) as work:
                        tmp=Path(work)/'new'
                        r=auto_backup(b,tmp,after,storage_rate=0)
                        if not dest.exists():publish(tmp,dest)
                        if dest.is_symlink() or sha_file(dest)!=r['sha256']:
                            raise ValueError('备份内容不符，请隔离核对')
                    return dict(file=name,size=r['bytes'],**{a:r[a] for a in ['scope','root','source_sha256','sha256','base','end','indexes']})
                if m.get('mode','jsonl')!='jsonl':raise ValueError('备份模式无效')
                return pack(b,folder,m.get('after',0))
            if op=='conflict_count':
                n,complete=self.planner.conflicts(True)
                return dict(conflicts=n,conflicts_complete=complete,revision=b.head())
            if op=='status':
                n,complete=self.planner.conflicts()
                stats={r[0]:r[1] for r in b.db.execute("SELECT kind,n FROM counts7 WHERE n>0 AND kind!='#slots'")}
                return dict(scope=b.scope,revision=b.head(),categories=stats,clock=b.now,total=sum(stats.values()),
                    conflicts=n,conflicts_complete=complete,display_cache=self.planner.stats(),
                    plan=self.planner.last,hot_bytes=b.hot_size,hot_limit=b.limit,hits=b.hits,loads=b.loads,
                    fts=b.fts,bytes=self.path.stat().st_size,device=device(),series=series(b))
        raise ValueError('unknown operator command')


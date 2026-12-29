"""Operator-only adjudication. A digest pins an independently obtained record, not its truth."""
from . import sha,stable
from .book import entry,fingerprint
from .observations import identifier
from .roots import roots
from .terms import norm
from .reliability import text
COMMON={'scope','revision','ticket','uid','channel','reviewer','reason','action','fingerprint','root','artifact'}
def inspect(b,uid):
    r=b.db.execute("""SELECT a.id,a.capture,a.digest,a.disabled,x.src,x.retired,t.root,t.expected,
        k.revision FROM acquisition a JOIN item x ON x.id=a.id
        LEFT JOIN receipts t ON t.src=x.src AND t.uid=a.uid LEFT JOIN books k ON k.src=x.src
        WHERE a.uid=?""",(identifier(uid),)).fetchone()
    if r is None or b.legacy:raise ValueError('需要已迁移的观测')
    root=identifier(r['root']) if r['root'] else ''
    fp=fingerprint(entry(b,r['id'],root))
    records=[dict(x) for x in b.db.execute('SELECT id,ticket,action,old,root,revoked,channel,book FROM checks6 WHERE obs=? ORDER BY id',(r[0],))]
    return dict(id=r[0],uid=identifier(uid),source=r['src'],capture=r['capture'],root=root,artifact=r['digest'],
       fingerprint=fp,book=r['revision'],current=fp==r['expected'],retired=r['retired'],disabled=r['disabled'],
       quarantined=r[0] in roots(b).bad,revision=b.head(),scope=b.scope,reviews=records,
       history=[list(x) for x in b.db.execute('SELECT root,last FROM labels6 WHERE src=? AND uid=? AND expected=? ORDER BY last',(r['src'],identifier(uid),fp))])

def apply(b,packet,pin):
    if not isinstance(packet,dict) or sha(stable(packet))!=pin:raise ValueError('外部复核单摘要不符')
    op=packet.get('action')
    extra={'split':{'old_root','peer_uid'},'undo':{'reverses'},'attest':set(),'flag':set()}
    if op not in extra or set(packet)!=COMMON|extra[op]:raise ValueError('复核字段不符')
    b._fresh(packet['revision'])
    for k in COMMON-{'revision'}:text(packet[k])
    x=inspect(b,packet['uid'])
    if any(packet[k]!=x[k] for k in ['scope','uid','fingerprint','root','artifact']):raise ValueError('复核对象或内容不符')
    i=x['id']
    tr=b.event(i)['data']['trace']
    avoid={norm(v) for v in (x['source'],tr['collector'],tr['verifier'])}
    if op=='split':
        peer=inspect(b,packet['peer_uid'])
        pt=b.event(peer['id'])['data']['trace']
        avoid.update(norm(v) for v in (peer['source'],pt['collector'],pt['verifier']))
    if {norm(packet['channel']),norm(packet['reviewer'])}&avoid:raise ValueError('复核渠道或复核人不能来自原登记方')
    ticket=identifier(packet['ticket'])
    if b.db.execute('SELECT 1 FROM checks6 WHERE ticket=?',(ticket,)).fetchone():raise ValueError('重复复核单')
    if op!='undo' and (not x['current'] or x['disabled'] or x['retired']):raise ValueError('原件已撤回或当前台账不匹配')
    if op=='undo':
        target=packet['reverses']
        if type(target)!=int or not any(d['id']==target and not d['revoked'] and d['action']!='undo' for d in x['reviews']):
            raise ValueError('复核单已撤销或指向错误')
    old=''
    if op=='split':
        old=identifier(packet['old_root'])
        graph=roots(b)
        if (i==peer['id'] or old==x['root'] or not any(n==old for n,_ in x['history'])
          or graph.by_id.get(i)!=graph.by_id.get(peer['id']) or graph.by_name.get(old)!=graph.by_id.get(i)):
            raise ValueError('需先更正当前台账，选取同组中的另一项和历史误登记根')
        if peer['capture']==x['capture'] or peer['artifact']==x['artifact']:
            raise ValueError('同一采集号或同一原件不可拆分')
    if op=='attest' and (x['quarantined'] or not b._ancestry(i,b.now)):raise ValueError('请先核实被暂停的观测')
    event=b._apply('review6',dict(obs=i,old=old,book=x['book'],**packet,pin=pin))
    if op=='split':
        graph=roots(b)
        if graph.by_id.get(i)==graph.by_id.get(peer['id']) or graph.by_name.get(old)==graph.by_id.get(i):
            raise ValueError('仍存在另一条不可切断的同源路径')
    return event

def _stream_review(b,packet,pin,preview=False):
    from .adaptive import ProjectionMemo,Summary
    import json
    # A review changes support, never the set of slots. Bound the Python working set.
    def stream():
        memo=ProjectionMemo()
        for i,k in enumerate(b.db.execute('SELECT e,p,c,k FROM slots ORDER BY e,p,c,k')):
            if i%256==0:memo.clear()
            yield (*k,json.dumps(Summary.project(b._resolve(tuple(k),b.now,None,memo,()))))
    with b.tx():
        b.db.execute('SAVEPOINT check6')
        success=False
        try:
            if preview:
                rev=b.head()
                b.db.execute('CREATE TEMP TABLE snap7(e,p,c,k,d,PRIMARY KEY(e,p,c,k)) WITHOUT ROWID')
                b.db.executemany('INSERT INTO snap7 VALUES(?,?,?,?,?)',stream())
            event=apply(b,packet,pin)
            if not preview:
                success=True
                return dict(event=event,decision=packet['action'])
            rows=[]
            changed=0
            before=b.db.execute('SELECT e,p,c,k,d FROM snap7 ORDER BY e,p,c,k')
            for old,new in zip(before,stream(),strict=True):
                if old[:4]!=new[:4]:raise ValueError('slot set changed during preview')
                if old[-1]!=new[-1]:
                    changed+=1
                    if len(rows)<64:
                        rows.append(dict(slot=new[:4],before=json.loads(old[-1]),after=json.loads(new[-1])))
            return dict(changed=changed,rows=rows,truncated=changed>64,revision=rev,
                     note='仅模拟当前槽、证据与规则依赖。提交后学习器另行重新验证。')
        finally:
            if not success:b.db.execute('ROLLBACK TO check6')
            b.db.execute('RELEASE check6')
            b._roots_current=False

def external_support(b,evidence):
    """Strict mode: check every underlying original, including explicit upstream observations."""
    if b.legacy or not evidence:return []
    uids={u for ev in evidence for u in ev['trace']['observations']}
    pending=[b.db.execute('SELECT id FROM acquisition WHERE uid=?',(u,)).fetchone()[0] for u in uids]
    found={}
    parties=set()
    reviewers=set()
    while pending:
        i=pending.pop()
        if i in found:continue
        row=b.db.execute("""SELECT c.id,c.channel FROM checks6 c JOIN item x ON x.id=c.obs
            JOIN books k ON k.src=x.src AND k.revision=c.book
            WHERE c.obs=? AND c.action='attest' AND c.revoked IS NULL ORDER BY c.id DESC LIMIT 1""",(i,)).fetchone()
        if not row:return []
        # Independence is a property of the entire proof. Catch circular endorsements
        # even when each individual ticket passes its own local self-review check.
        trace=b.event(i)['data']['trace']
        parties.update(norm(v) for v in (b._get(i)['src'],trace['collector'],trace['verifier']))
        reviewers.update((norm(row[1]),norm(b.event(row[0])['data']['reviewer'])))
        if parties & reviewers:return []
        found[i]=dict(id=row[0],channel=row[1],observation=i)
        pending.extend(v[0] for v in b.db.execute('SELECT parent FROM parent_obs WHERE child=?',(i,)))
    return [found[k] for k in sorted(found)]

def _bounded_flag_preview(b,packet,pin):
    """Flagging can only change quarantine membership. Traverse reverse proof and observation edges.
    Revert the trial before reading 'before'. Large closures use the ordinary streaming comparison.
    """
    from .adaptive import ProjectionMemo,Summary
    from .reliability import slot
    import json
    limit=1024
    def view(slots):
        memo=ProjectionMemo()
        ans={}
        for s in sorted(slots):
            if len(memo)>=256:memo.clear()
            ans[s]=json.loads(json.dumps(Summary.project(b._resolve(s,b.now,None,memo,()))))
        return ans
    with b.tx():
        h=b.head()
        before=roots(b)
        b.db.execute('SAVEPOINT flag9')
        try:
            apply(b,packet,pin)
            after=roots(b)
            if before.by_name!=after.by_name or before.by_id!=after.by_id:return None
            if abs(len(before.bad)-len(after.bad))>limit:return None
            affected=set()
            for group,other in [(before.bad,after.bad),(after.bad,before.bad)]:
                for i in group:
                    if i not in other:affected.add(slot(b._get(i)))
                    if len(affected)>limit:return None
            todo=list(affected)
            while todo:
                s=todo.pop()
                for tab in ('edge','parent_obs','ancestry'):
                    sql=('SELECT c.e,c.p,c.cond,c.kind FROM item a JOIN '+tab+
                        ' r ON r.parent=a.id JOIN item c ON c.id=r.child WHERE a.e=? AND a.p=? AND a.cond=? AND a.kind=?')
                    for row in b.db.execute(sql,s):
                        child=tuple(row)
                        if child not in affected:affected.add(child);todo.append(child)
                        if len(affected)>limit:return None
            new=view(affected)
        finally:
            b.db.execute('ROLLBACK TO flag9')
            b.db.execute('RELEASE flag9')
            b._roots_current=False
        old=view(affected)
        rows=[dict(slot=s,before=old[s],after=new[s]) for s in sorted(affected) if old[s]!=new[s]]
        return dict(changed=len(rows),rows=rows[:64],truncated=len(rows)>64,revision=h,
              note='仅模拟当前槽、证据与规则依赖。提交后学习器另行重新验证。')

def transact(b,packet,pin,preview=False):
    if preview and isinstance(packet,dict) and packet.get('action')=='flag':
        ans=_bounded_flag_preview(b,packet,pin)
        if ans is not None:return ans
    return _stream_review(b,packet,pin,preview)


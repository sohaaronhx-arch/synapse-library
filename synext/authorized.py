"""Owner-managed, local, model-independent capabilities. No authority travels in a knowledge backup."""
import json
import re
import secrets
import sqlite3
import time
from . import Block, sha, stable
from .block import FIELDS, KINDS, valid_text
from .codec8 import Damage
from .lifecycle import SCOPE, endpoint, identity, live, require, unique
from .prototype import Library, require_id

PROTOCOL='SYN-AUTH/1'
READ={'read','search','history','evidence','dependencies'}
WRITE={'add','batch','revise','withdraw','verify'}
ACTIONS=READ|WRITE
FIELDS_BY_ACTION={
    'status':set(), 'read':{'id'}, 'evidence':{'id'}, 'dependencies':{'id'},
    'history':{'id','before'}, 'search':{'text','kind','before'},
    'add':{'record'}, 'batch':{'records'}, 'revise':{'id','value','body','source','reason'},
    'withdraw':{'id','reason'}, 'verify':{'id','reason'},
}
MESSAGES={
    'boundary':'Use the local machine endpoint with a single Bearer credential and no browser Origin.',
    'unauthorized':'Invalid, expired, disabled or unbound credential.',
    'forbidden':'Operation or category outside the grant.',
    'unavailable':'Record unavailable in this scope.',
    'protected':'Requires a live candidate from this identity or an individually delegated eligible record. Shared acquisitions need operator review.',
    'stale':'Revision changed. Check status and review the current record before resubmitting.',
    'duplicate':'Request ID already used with a different payload.',
    'invalid':'Unexpected, missing or invalid field. Use exact JSON types and string values for quantities.',
    'integrity':'Integrity check failed. No release. Ask the owner to inspect the library.',
    'storage':'Storage, routing or audit failure. Check state and retry with the same request ID.',
}
class Refusal(Exception):
    def __init__(self,code):self.code=code

def failure(code):
    return dict(protocol=PROTOCOL,ok=False,error=code,message=MESSAGES[code],release_authorized=False)

def needed(condition,code='invalid'):
    if not condition:raise Refusal(code)

def journal(c,state,who,op,result,**details):
    entry=dict(at=int(time.time()),instance=(state['active'] or {}).get('instance'),
               epoch=state['epoch'],principal=who,op=op,result=result,**details)
    c.execute('INSERT INTO access_log(entry) VALUES(?)',(stable(entry),))

def schema(c):
    c.execute('CREATE TABLE IF NOT EXISTS grants(id TEXT PRIMARY KEY, token_hash TEXT UNIQUE, policy TEXT NOT NULL)')
    c.execute('CREATE TABLE IF NOT EXISTS access_log(id INTEGER PRIMARY KEY,entry TEXT NOT NULL)')

def current(g,s):
    return (g['epoch']==s['epoch'] and g['instance']==s['active']['instance'] and
            not g['revoked'] and bool(g['actions']) and (g['expiry'] is None or g['expiry']>time.time()))

def historic_principals(b):
    if b.db.execute("SELECT 1 FROM sqlite_master WHERE name='agent_receipts'").fetchone():
        for principal,i in b.db.execute('SELECT principal,max(rev) FROM agent_receipts GROUP BY principal'):
            d=b._checked9(i)['data']
            if principal!=d['principal']:raise Damage('identity projection')
            yield principal,d['name']

def owner(catalog,m):
    """Only called from the authenticated desktop. Policy edits rotate the secret."""
    require(m.get('epoch') and m.get('workspace',SCOPE)==SCOPE,'请使用当前个人库')
    with catalog.access(m['epoch'],connection=True) as (s,c):
        schema(c)
        op=m['op']
        route=s['active']
        require(route,'请先启用图书馆')
        if op=='owner.list':
            before=m.get('before',2**63-1)
            require(type(before)==int and before>0,'页码无效')
            rows=[json.loads(x[0]) for x in c.execute('SELECT policy FROM grants ORDER BY rowid DESC')]
            log=[dict(json.loads(x),id=i) for i,x in c.execute(
                'SELECT id,entry FROM access_log WHERE id<? ORDER BY id DESC LIMIT 50',(before,))]
            queue=[]
            with Block(live(route),SCOPE,readonly=True) as b,b.tx(False):
                known={g['principal'] for g in rows}
                for key,label in historic_principals(b):
                    if key not in known:
                        rows.append(dict(principal=key,name=label,actions=[],kinds=[],instance=route['instance'],
                                         epoch=None,detached=True,expiry=None,revoked=False))
                for i, in b.db.execute("SELECT id FROM log WHERE op NOT IN ('put','register') AND op='agent' ORDER BY id DESC"):
                    d=b._checked9(i)['data']
                    if d['op']=='verify' and not b._get(d['result']['id'])['retired']:
                        queue.append(dict(id=d['result']['id'],by=d['name'],reason=d['reason'],event=i))
                        if len(queue)>=30:break
            return dict(grants=[dict(g,active=current(g,s)) for g in rows if g['instance']==route['instance']],
                        audit=log,requests=queue,revision=route['floor'],
                        instance=route['instance'],protocol=PROTOCOL)
        require(op in ('owner.grant','owner.revoke') and m.get('confirm') is True,'请确认权限操作')
        principal=m.get('principal')
        if principal is not None and m.get('rebind') is True:
            require(op=='owner.grant' and not c.execute('SELECT 1 FROM grants WHERE id=?',(principal,)).fetchone(),'请重新核对绑定')
            with Block(live(route),SCOPE,readonly=True) as b,b.tx(False):
                require(principal in dict(historic_principals(b)),'找不到该历史身份')
        elif principal is not None:
            row=c.execute('SELECT policy FROM grants WHERE id=?',(principal,)).fetchone()
            require(row,'身份不存在')
            prev=json.loads(row[0])
            require(prev['instance']==route['instance'] and prev['version']==m.get('version'),'授权已变化，请刷新后核对')
            if op=='owner.revoke':
                prev.update(revoked=True,version=secrets.token_hex(12))
                c.execute('UPDATE grants SET token_hash=NULL,policy=? WHERE id=?',(stable(prev),principal))
                journal(c,s,principal,op,'ok',actor='owner',policy=prev)
                return dict(revoked=True)
        else:
            require(op=='owner.grant','请选择授权')
            principal=secrets.token_hex(16)
        live(route)
        name=valid_text(m['name'],60).strip()
        require(not any(ord(ch)<32 for ch in name),'名称不能包含控制字符')
        for other,raw in c.execute('SELECT id,policy FROM grants WHERE id<>?',(principal,)):
            g=json.loads(raw)
            require(g['instance']!=route['instance'] or name.casefold()!=g['name'].casefold(),'名称已使用，请调整原身份')
        actions,kinds,ttl=m['actions'],m['kinds'],m['ttl']
        require(type(actions)==list and set(actions)<=ACTIONS and type(kinds)==list and kinds
                and set(kinds)<=set(KINDS),'操作或分类无效')
        require(type(ttl)==int and 0<=ttl<=315360000,'期限应为 0 至 315360000 秒')
        policy=dict(principal=principal,name=name,version=secrets.token_hex(12),instance=route['instance'],
                    epoch=s['epoch'],actions=sorted(set(actions)),kinds=sorted(set(kinds)),
                    expiry=int(time.time())+ttl if ttl else None,revoked=False)
        delegated=m.get('delegated',[])
        require(type(delegated)==list and len(delegated)<=32 and all(type(i)==int and i>0 for i in delegated),'请列出至多 32 条记录编号')
        if delegated:
            require(m.get('confirm_delegation') is True and {'revise','withdraw'} & set(actions),'请单独确认指定记录的管理授权')
            with Block(live(route),SCOPE,readonly=True) as b,b.tx(False):
                for i in delegated:
                    row=b._get(i)
                    d=b._checked9(i)['data']
                    require(not row['retired'] and row['kind'] in policy['kinds'] and
                            (row['grade']=='candidate' or eligible_original(d)),'指定记录已失效、超出分类或需人工处理')
        policy['delegated']=sorted(set(delegated))
        secret=secrets.token_urlsafe(32) if actions else None
        c.execute('INSERT INTO grants VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET token_hash=excluded.token_hash,policy=excluded.policy',
                  (principal,sha(secret) if secret else None,stable(policy)))
        journal(c,s,principal,op,'ok',actor='owner',policy=policy)
        return dict(policy=policy,credential=secret)

def item(b,g,i):
    row=b.db.execute('SELECT * FROM item WHERE id=?',(require_id(i),)).fetchone()
    needed(row and row['kind'] in g['kinds'],'unavailable')
    event=b._checked9(i)
    d=event['data']
    if event['op']!='put' or any(d[key]!=row[key] for key in FIELDS):raise Damage('projection')
    if row['retired']:
        change=b._checked9(row['retired'])
        if change['op']!='retire' or change['data']['target']!=i:raise Damage('retirement')
    return row,d

def view(b,g,i,with_body=False):
    row,d=item(b,g,i)
    body=b._body(d['digest'],False)
    if row['retired']:state='withdrawn'
    elif d['grade']=='candidate':state='candidate'
    else:
        answer=b.resolve(d['e'],d['p'],d['cond'],kind=d['kind'])
        state='supported' if any(x['id']==i for x in answer['evidence']) else (
            'conflict' if answer['status']=='conflict' else 'suspended')
    sub=d.get('submission',{})
    label=b.db.execute('SELECT label FROM entity WHERE e=?',(d['e'],)).fetchone()
    out=dict(id=i,kind=d['kind'],entity=label[0] if label else d['e'],relation=d['p'],
             value=d['v'],condition=d['cond'],lo=d['lo'],hi=d['hi'],state=state,source=d['src'],
             citation=sub.get('source'),digest=d['digest'],retired=row['retired'],grade=d['grade'])
    if with_body:out.update(body=body,submission=sub)
    return out

def read(b,g,m):
    op=m['op']
    if op=='status':
        return {k:g[k] for k in ('principal','name','instance','actions','kinds','expiry','delegated')}
    if op in ('read','evidence'):return view(b,g,m['id'],op=='evidence')
    if op=='dependencies':
        row,d=item(b,g,m['id'])
        ids=set(d['dependencies']+d.get('copies',[])+d.get('equivalent',[]))
        ids.update((d.get('trace') or {}).get('parents',[]))
        ids.update(x[0] for x in b.db.execute('SELECT parent FROM parent_obs WHERE child=?',(row['id'],)))
        visible=[]
        for i in sorted(ids):
            if b._get(i)['kind'] in g['kinds']:
                item(b,g,i)
                visible.append(i)
        return dict(parents=visible,filtered=len(ids)!=len(visible))
    before=require_id(m.get('before',2**63-1))
    if op=='history':
        row,d=item(b,g,m['id'])
        where='a.kind=? AND a.e=? AND a.p=? AND a.cond=?'
        args=[d[k] for k in ('kind','e','p','cond')]
    else:
        q=valid_text(m['text'])
        kinds=[m['kind']] if 'kind' in m else g['kinds']
        needed(all(x in g['kinds'] for x in kinds),'forbidden')
        where='a.kind IN ('+','.join('?'*len(kinds))+') AND (instr(lower(a.v),lower(?)) OR instr(lower(a.p),lower(?)) OR instr(lower(coalesce(e.label,a.e)),lower(?)))'
        args=[*kinds,q,q,q]
    ids=[x[0] for x in b.db.execute('SELECT a.id FROM item a LEFT JOIN entity e ON e.e=a.e WHERE a.id<? AND '+where+
                                  ' ORDER BY a.id DESC LIMIT 21',[before,*args])]
    rows=[view(b,g,i) for i in ids[:20]]
    if op=='history':
        for r in rows:
            previous=b._checked9(r['id'])['data'].get('previous')
            if previous and b._get(previous)['kind'] in g['kinds']:r['previous']=previous
            if r['retired']:r['reason']=b._checked9(r['retired'])['data']['reason']
    return dict(rows=rows,next_before=ids[19] if len(ids)>20 else None)

def submit(lib,g,r,rid,old=None):
    needed(type(r)==dict and set(r)<={'kind','entity','relation','value','body','source','condition','lo','hi'})
    kind=r.get('kind','fact')
    needed(kind in g['kinds'],'forbidden')
    source=valid_text(r['source'],2048)
    b=lib.b
    if old is None:
        name=valid_text(r['entity'])
        needed(not name.strip().startswith('@'))
        entity=lib._entity(name,[])
    else:entity=old['e']
    provenance=dict(principal=g['principal'],name=g['name'],request_id=rid,source=source,
                    entity=r['entity'],relation=r['relation'],condition=r.get('condition',''))
    return b.put(entity,r['relation'],r['value'],'ai/'+g['principal'],r['body'],kind=kind,
                 origin='proposal',grade='candidate',cond=r.get('condition',''),lo=r.get('lo',0),hi=r.get('hi'),
                 previous=old['id'] if old is not None else None,_submission=provenance)

def eligible_original(d):
    trace=d.get('trace') or {}
    return trace.get('mode')=='original' and not trace.get('partition') and d['grade']=='review'

def mutate(lib,g,m):
    b=lib.b
    op=m['op']
    rid=valid_text(m['request_id'],80)
    needed(re.fullmatch('[A-Za-z0-9._-]{1,80}',rid))
    pin=sha(stable(m))
    principal=g['principal']
    if b.db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='agent_receipts'").fetchone():
        hit=b.db.execute('SELECT rev FROM agent_receipts WHERE principal=? AND request=?',(principal,rid)).fetchone()
        if hit:
            ev=b._checked9(hit[0])
            d=ev['data']
            needed(ev['op']=='agent' and d['principal']==principal and d['request_id']==rid,'integrity')
            needed(d['payload']==pin,'duplicate')
            needed(set(d['kinds'])<=set(g['kinds']),'forbidden')
            return dict(d['result'],receipt=hit[0],replayed=True)
    needed(endpoint(m['revision'])==b.head(),'stale')
    if op in ('add','batch'):
        records=[m['record']] if op=='add' else m['records']
        needed(type(records)==list and 1<=len(records)<=64)
        ids=[submit(lib,g,r,rid) for r in records]
        kinds=sorted({r.get('kind','fact') for r in records})
        result=dict(ids=ids,state='candidate')
    else:
        i=m['id']
        row,d=item(b,g,i)
        kinds=[d['kind']]
        reason=valid_text(m['reason'],2048)
        needed(not row['retired'],'protected')
        if op=='verify':
            needed(d['grade']=='candidate','protected')
            result=dict(id=i,state='requested')
        else:
            own=d['src']=='ai/'+principal and (d.get('submission') or {}).get('principal')==principal
            delegated=i in g.get('delegated',[])
            if d['grade']=='candidate':
                needed(own or delegated,'protected')
                b.retire(i,d['src'],reason)
            else:
                needed(delegated and eligible_original(d),'protected')
                # Never grant transitive authority over copies or an entire acquisition group.
                impacted=b.invalidate_observation(d['trace']['uid'],reason)
                needed(impacted==[i],'protected')
            result=dict(id=i,state='withdrawn')
            if op=='revise':
                first=d.get('submission') or dict(entity=d['e'],relation=d['p'],condition=d['cond'])
                r=dict(kind=d['kind'],entity=first['entity'],relation=first['relation'],condition=first['condition'],
                       lo=d['lo'],hi=d['hi'],value=m['value'],body=m['body'],source=m['source'])
                result=dict(id=submit(lib,g,r,rid,row),previous=i,state='candidate')
    receipt=b._apply('agent',dict(principal=principal,name=g['name'],op=op,payload=pin,kinds=kinds,
                                 request_id=rid,result=result,reason=m.get('reason')))
    return dict(result,receipt=receipt,replayed=False)

def execute(route,g,m):
    needed(type(m)==dict and m.get('protocol')==PROTOCOL)
    op=m['op']
    needed(op=='status' or op in g['actions'],'forbidden')
    allowed={'protocol','op'}|FIELDS_BY_ACTION[op]
    write=op in WRITE
    if write:allowed.update(('revision','request_id'))
    needed(set(m)<=allowed)
    with Library(live(route),SCOPE,allow_create=False) as lib,lib.b.tx(write):
        b=lib.b
        needed(identity(b)==g['instance'] and route['floor']==b.head(route['floor'][0]),'integrity')
        result=mutate(lib,g,m) if write else read(b,g,m)
        head=b.head()
        if g['expiry'] is not None:needed(g['expiry']>time.time(),'unauthorized')
    if write:route['floor']=head
    return dict(protocol=PROTOCOL,ok=True,op=op,revision=head,result=result,release_authorized=False)

def handle(catalog,authorization,raw):
    """Selector lock serializes authorization, revocation and switch with the entire operation."""
    try:
        with catalog.access(connection=True) as (s,c):
            schema(c)
            principal=None
            op='unknown'
            details={}
            try:
                needed(re.fullmatch('Bearer [a-zA-Z0-9_-]{43}',authorization),'unauthorized')
                row=c.execute('SELECT policy FROM grants WHERE token_hash=?',(sha(authorization[7:]),)).fetchone()
                needed(row,'unauthorized')
                g=json.loads(row[0])
                principal=g['principal']
                needed(s['active'] and current(g,s),'unauthorized')
                m=json.loads(raw.decode('utf8'),object_pairs_hook=unique,parse_constant=reject_constant)
                needed(type(m)==dict)
                if m.get('op') in FIELDS_BY_ACTION:op=m['op']
                details['payload']=sha(stable(m))
                response=execute(s['active'],g,m)
                if op in WRITE:details.update(receipt=response['result']['receipt'],replayed=response['result']['replayed'])
                status,code=200,'ok'
            except Refusal as ex:
                code=ex.code
            except Damage:code='integrity'
            except (KeyError,IndexError,AttributeError,ValueError,TypeError,OverflowError,RecursionError):code='invalid'
            except (OSError,sqlite3.Error,RuntimeError):code='storage'
            journal(c,s,principal,op,code,**details)
            if code!='ok':
                status={'unauthorized':401,'forbidden':403,'protected':403,'unavailable':404,
                        'stale':409,'duplicate':409,'integrity':422,'storage':503}.get(code,400)
                response=failure(code)
            return status,response
    except (OSError,sqlite3.Error,RuntimeError,KeyError,ValueError):return 503,failure('storage')

def reject_constant(_):
    raise ValueError('non-finite JSON')


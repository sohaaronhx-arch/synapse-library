"""One finite learner. A changed training or challenge record drives a fresh check."""
import re,json
from . import stable,sha
from .learning import read,induce,certify,predict
from .terms import norm
from .reliability import text

def sample(b,line,source,capture,partition,checked):
    if partition not in ('train','verify'):raise ValueError('样本用途无效')
    pending=read(b,line,text(source))
    item=b.event(pending)['data']
    name=item['e'].split('-')[0]
    if checked is not True:
        return dict(id=pending,series=name,stage='candidate')
    capture=text(capture)
    # The operator attests to a local experimental reading. A submitter cannot attest via KQ.
    for old in b.db.execute("SELECT id FROM item WHERE e=? AND kind='rule' AND grade='tested' AND retired IS NULL",(name,)):
        if not any((b.event(a)['data'].get('trace') or {}).get('partition')
                   for a in b.event(old[0])['data'].get('dependencies',[])):
            raise ValueError('历史台架保留原始版本，请选用新编号')
    active=read(b,line,source,dict(uid='rig-'+str(pending)+'-'+str(b.head()[0]),capture=capture,
           artifact=capture+'\n'+line,collector=source,verifier='operator',partition=partition))
    return dict(id=active,series=name,stage='observed')

def synchronise(b,name):
    name=norm(name)
    if not re.fullmatch(r'[a-z]\d',name):raise ValueError('台架名使用一个字母和一位数字，如 A1')
    current=[r[0] for r in b.db.execute("SELECT id FROM item WHERE e=? AND kind='rule' AND p='signal' AND retired IS NULL AND grade='tested' AND src LIKE 'validator-%'",(name,))]
    train={}
    check={}
    blocked=False
    keys=set()
    for i,e in b.db.execute("SELECT id,e FROM item WHERE kind='experience' AND p='signal' AND retired IS NULL AND e GLOB ? ORDER BY id",(name+'-[0-9]*',)):
        d=b.event(i)['data']
        part=(d.get('trace') or {}).get('partition')
        if not part:continue
        resolved=b.resolve(e,'signal',kind='experience')
        if resolved['status']=='conflict':
            blocked=True
            continue
        if i not in [s['id'] for s in resolved['evidence']]:continue
        (train if part=='train' else check)[e]=i
        keys.add(e)
    if not train and not check and current:
        # Migrated experiments lack CP004 partition tags. Preserve their pinned evidence.
        primary=[i for i in current if not any((b.event(a)['data'].get('trace') or {}).get('partition')
                for a in b.event(i)['data'].get('dependencies',[]))]
        if len(primary)==len(current):
            return dict(series=name,status='legacy_read_only')
    def suspend():
        for version in current:
            b.retire(version,b._get(version)['src'],'updated experiment')
    info=dict(series=name,train=len(train),validation=len(check))
    if blocked or not train or not check or len(keys)>32:
        suspend()
        return dict(info,status='conflict' if blocked else 'capacity' if len(keys)>32 else 'collecting')
    a=list(train.values())
    v=list(check.values())
    if current and len(current)==1:
        old=b.event(current[0])['data']
        if old['dependencies']==a+v and b._supported(current[0],b.now):
            return dict(info,status='tested',version=current[0],threshold=json.loads(old['v'])['threshold'])
    suspend()
    # Choose a candidate using only training observations. Never let failed checks become facts.
    b.db.execute('SAVEPOINT inference')
    try:
        proposal=induce(b,name,a)
        threshold=json.loads(b._get(proposal)['v'])['threshold']
        result=certify(b,proposal,v)
        if result['status']!='tested':
            b.retire(proposal,'inducer',stable(result))
        b.db.execute('RELEASE inference')
        return dict(info,**result,proposal=proposal,threshold=threshold)
    except ValueError as exc:
        b.db.execute('ROLLBACK TO inference')
        b.db.execute('RELEASE inference')
        return dict(info,status='not_certified',reason=str(exc))

def series(b):
    return sorted({r[0].split('-')[0] for r in b.db.execute(
        "SELECT DISTINCT e FROM item WHERE kind='experience' AND p='signal' AND e GLOB '[a-z][0-9]-[0-9]*'")})


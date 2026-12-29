"""One fully measured, bounded inversion per context. No code execution, no guessed labels."""
from . import stable
from . import grid
from .terms import norm
from .reliability import text
import uuid

def subject(s,g,m):return f'patch7-{s}-{g}-{m}'

def sample(b,q):
    s,g=grid.name(q['series']),grid.name(q['model'])
    m,x=grid.point(q['mode'],q['x'])
    if (s,g) not in grid.keys(b):raise ValueError('unknown base series')
    y,part=q['y'],q['partition']
    cap,src=text(q['capture']),text(q['src'])
    if y not in ('high','low') or part not in ('train','verify'):raise ValueError('unknown challenge')
    if q.get('checked') is not True or q.get('receipt')!=cap:raise ValueError('unverified reading')
    body=stable([s,g,m,x,y,cap,part])
    i=b.observe(subject(s,g,m),'probe7',y,src,body,uid='q7-'+uuid.uuid4().hex,
           collector=src,verifier='operator',capture=cap,receipt=cap,artifact=q.get('artifact') or body,
           common=q.get('common',[]),requires=q.get('requires',[]),kind='experience',
           partition=part,cond=f'{part}-{x}')
    return dict(id=i,series=s,model=g,mode=m,x=x,partition=part)

def evaluate(b,r,m):
    s,g=r['series'],r['model']
    e=subject(s,g,m)
    # Include retired positions. Withdrawal must not erase a known exception or a failed check.
    keys=b.db.execute("SELECT DISTINCT cond FROM item WHERE e=? AND p='probe7' AND kind='experience' ORDER BY cond LIMIT 201",(e,)).fetchall()
    def result(status,need=(),**kw):
        return dict(series=s,model=g,mode=m,status=status,request=list(need),**kw)
    if not keys:return result('base')
    if r['status']!='tested' or not r.get('version'):return result('base_pending')
    if len(keys)>200:return result('capacity')
    used=set();stations={'base':set(),'train':set(),'verify':set()}
    old,issues=grid.collect(b,s,g)
    original={(mode,x) for mode,x,*_ in old}
    for a in old:
        used.update(a[6]);stations['base'].add(norm(a[4]))
    cut=r['candidate'][m]
    train={};verify={}
    for (key,) in keys:
        try:
            part,number=key.split('-')
            x=int(number)
            grid.point(m,x)
            if part not in ('train','verify') or key!=f'{part}-{x}':raise ValueError
        except ValueError:return result('invalid_record')
        q=b.resolve(e,'probe7',key,kind='experience')
        if q['status']!='ok' or len(q['evidence'])!=1:
            return result('unresolved',[[m,x,part]])
        v=q['evidence'][0]
        tr=b.event(v['id'])['data'].get('trace') or {}
        if not v['trace']['verified'] or tr.get('partition')!=part or v['raw'] not in ('low','high'):
            return result('invalid_record')
        basis=set(v['trace']['basis'])
        if not basis or used&basis:return result('shared_origin')
        used.update(basis)
        station=norm(v['src'])
        if any(station in group for p,group in stations.items() if p!=part):return result('shared_station')
        stations[part].add(station)
        differs=(v['raw']=='high')!=(x>=cut)
        if differs and (m,x) in original:return result('base_dispute',[[m,x,'recheck']])
        (train if part=='train' else verify)[x]=(differs,v['id'])
    # Only training observations determine the interval. Verification never supplies endpoints.
    flip=[x for x in train if train[x][0]]
    if not flip:
        unseen=[[m,x,'train'] for x in verify if verify[x][0]]
        if any(x in train for _,x,_ in unseen):return result('counterexample',unseen)
        return result('new_observation',unseen) if unseen else result('base')
    a,z=min(flip),max(flip)
    if a==0 or z==99 or z-a+1>13:return result('outside_family')
    area=range(a-1,z+2)
    if any(a<=x<=z and not train[x][0] for x in train):return result('outside_family')
    want=[[m,x,'train'] for x in area if x not in train]
    if want:return result('extend',want)
    if any(verify[x][0]!=(a<=x<=z) for x in verify):return result('counterexample')
    want=[[m,x,'verify'] for x in area if x not in verify]
    if want:return result('await_verification',want)
    if len({norm(b._get(verify[x][1])['src']) for x in area})<2:return result('need_second_station')
    ids=[r['version']]+[group[x][1] for group in [train,verify] for x in area]
    return result('tested',interval=[a,z],dependencies=ids,recipe=stable(dict(op='invert_interval',cut=cut,a=a,z=z)))

def matches(b,i,r):
    d=b.event(i)['data']
    return d['grade']=='tested' and d['v']==r['recipe'] and d['dependencies']==r['dependencies'] and b._supported(i,b.now)

def refresh(b,base,m):
    e=subject(base['series'],base['model'],m)
    r=evaluate(b,base,m)
    prev=list(b.db.execute("SELECT id,src FROM item WHERE e=? AND p='decision7' AND kind='rule' AND retired IS NULL",(e,)))
    ok=r['status']=='tested'
    if ok and len(prev)==1 and matches(b,prev[0][0],r):return dict(r,version=prev[0][0])
    for i,src in prev:b.retire(i,src,'interval or evidence changed')
    if ok:
        r['version']=b.put(e,'decision7',r['recipe'],'interval7',stable(r['dependencies']),kind='rule',
                    grade='tested',reviewer='held-interval',origin='verifier',dependencies=r['dependencies'],
                    previous=prev[-1][0] if prev else None)
    return r

def vote(b,base,m,x,value):
    r=evaluate(b,base,m)
    if r['status']=='base':return value
    base['exception']=r
    base['request'].extend(r['request'])
    if r['status']!='tested':return None
    rule=b.resolve(subject(base['series'],base['model'],m),'decision7',kind='rule')
    if rule['status']!='ok' or len(rule['evidence'])!=1:return None
    i=rule['evidence'][0]['id']
    if not matches(b,i,r):return None
    r['version']=i
    a,z=r['interval']
    return ('low' if value=='high' else 'high') if a<=x<=z else value


def spread(observed,budget):
    """Allocate a fixed budget across runs of unknown inputs to minimise the largest remaining gap."""
    ranges=[]
    for mode in range(2):
        stops=[-1]+[x for x in range(100) if (mode,x) in observed]+[100]
        for a,b in zip(stops,stops[1:]):
            if b-a>1:ranges.append([mode,a+1,b-a-1,0])
    if not ranges:return []
    for _ in range(budget):
        # After j sorted probes, n-j unobserved positions fall into j+1 intervals.
        r=max(ranges,key=lambda t:(t[2]//(t[3]+1), t[2],-t[0],-t[1]))
        if r[3]>=r[2]:break
        r[3]+=1
    return [(m,start+((n+1)*j)//(k+1)-1) for m,start,n,k in ranges for j in range(1,k+1)]


def explore(b,s,g,budget):
    s,g=grid.name(s),grid.name(g)
    if type(budget)!=int or not 1<=budget<=64:raise ValueError('budget 1..64')
    r=grid.evaluate(b,s,g)
    def report(state,need):
        return dict(status=state,request=need[:budget],revision=b.head(),persistent_write=False)
    if r['status']!='tested':return report('base_pending',r['request'])
    proof=b.resolve('grid-'+s,'decision6',g,kind='rule')
    if proof['status']!='ok' or len(proof['evidence'])!=1:return report('base_pending',[])
    r['version']=proof['evidence'][0]['id']
    seen={(a[0],a[1]) for a in grid.collect(b,s,g)[0]}
    for m in (0,1):
        ext=evaluate(b,r,m)
        if ext['status'] not in ('base','tested'):return report(ext['status'],ext['request'])
        for (key,) in b.db.execute("SELECT DISTINCT cond FROM item WHERE e=? AND p='probe7' AND kind='experience'",(subject(s,g,m),)):
            seen.add((m,int(key.split('-')[1])))
    return report('probe',[[m,x,'train'] for m,x in spread(seen,budget)])

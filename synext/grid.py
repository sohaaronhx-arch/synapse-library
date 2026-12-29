"""Finite active learner. Two contexts, one monotone cut in each. Never execute stored code."""
from . import stable
from .terms import norm
from .reliability import text
import re,uuid

def name(s):
    s=norm(text(s))
    if not re.fullmatch('[a-z][a-z0-9]{0,11}',s):raise ValueError('台架和模型编号使用字母开头的短编号')
    return s
def point(mode,x):
    if type(mode)!=int or not 0<=mode<=1 or type(x)!=int or not 0<=x<=99:
        raise ValueError('模式为 0 或 1，输入为 0 至 99 的整数')
    return mode,x
def sample(b,row):
    series,model=name(row['series']),name(row['model'])
    m,x=point(row['mode'],row['x'])
    y=row['y']
    part=row['partition']
    if y not in ('low','high') or part not in ('train','verify'):raise ValueError('读数或分区无效')
    cap=text(row['capture'])
    src=text(row['src'])
    subject=f'g6-{series}-{model}-{m}-{x}'
    body=stable([series,model,m,x,y,cap])
    if row.get('checked') is not True or row.get('receipt')!=cap:
        i=b.put(subject,'reading6',y,src,body,kind='hypothesis',origin='proposal')
        return dict(id=i,stage='candidate',series=series,model=model)
    i=b.observe(subject,'reading6',y,src,body,uid='g6-'+uuid.uuid4().hex,
          collector=src,verifier='operator',capture=cap,receipt=cap,artifact=row.get('artifact') or body,
          kind='experience',partition=part,common=row.get('common',[]),requires=row.get('requires',[]))
    return dict(id=i,stage='observed',series=series,model=model)
def keys(b):
    return sorted({tuple(r[0].split('-')[1:3]) for r in b.db.execute(
      "SELECT DISTINCT e FROM item WHERE kind='experience' AND p='reading6' AND e GLOB 'g6-*-*-[01]-[0-9]*'")
      if re.fullmatch('g6-[a-z][a-z0-9]{0,11}-[a-z][a-z0-9]{0,11}-[01]-[0-9]{1,2}',r[0])})
def collect(b,s,g):
    good=[]
    issues=[]
    for row in b.db.execute("""SELECT e FROM item WHERE kind='experience' AND p='reading6'
        AND e GLOB ? AND retired IS NULL GROUP BY e ORDER BY e""",(f'g6-{s}-{g}-[01]-[0-9]*',)):
        e=row[0]
        if not re.fullmatch(f'g6-{s}-{g}-[01]-[0-9]{{1,2}}',e):continue
        m,x=map(int,e.split('-')[-2:])
        r=b.resolve(e,'reading6',kind='experience')
        if r['status']=='conflict':issues.append([m,x]);continue
        groups=set()
        chosen=[]
        for v in r['evidence']:
            tr=b.event(v['id'])['data'].get('trace') or {}
            part=tr.get('partition')
            if part not in ('train','verify') or not v['trace']['verified'] or v['raw'] not in ('high','low'):continue
            groups.add(part)
            chosen.append((m,x,v['raw'],part,v['src'],v['id'],set(v['trace']['basis'])))
        if len(groups)>1:issues.append([m,x])
        elif chosen:good.append(chosen[-1])
    return good,issues

def induce(train):
    # Receives no challenge labels.
    bounds=[]
    need=[]
    for mode in (0,1):
        lows=[x for m,x,y,*_ in train if m==mode and y=='low']
        highs=[x for m,x,y,*_ in train if m==mode and y=='high']
        if not lows:need.append([mode,0,'train'])
        if not highs:need.append([mode,99,'train'])
        if not lows or not highs:continue
        a,c=max(lows),min(highs)
        if a>=c:return None,[[mode,a,'recheck'],[mode,c,'recheck']]
        bounds.append((a+c+1)//2)
    return (bounds if len(bounds)==2 else None),need

def verify(train,test,cuts):
    # Independent evaluator: enumerate all labels in the finite domain and check boundary coverage.
    if len(train)+len(test)>32:return 'capacity',[]
    used=set()
    for *_,basis in train+test:
        if not basis or basis & used:return 'shared_origin',[]
        used.update(basis)
    if {i[4] for i in train}&{i[4] for i in test}:return 'shared_station',[]
    labels={(m,x):('low' if x in range(cuts[m]) else 'high') for m in (0,1) for x in range(100)}
    bad=[[m,x,'recheck'] for m,x,y,*_ in test if labels[m,x]!=y]
    if bad:return 'counterexample',bad
    seen={(m,x) for m,x,*_ in test}
    need=[[m,x,'verify'] for m,t in enumerate(cuts) for x in (t-1,t) if (m,x) not in seen]
    if need:return 'missing_boundary',need
    if len({i[4] for i in test})<2:return 'need_second_station',[]
    return 'tested',[]

def evaluate(b,s,g):
    rows,issues=collect(b,s,g)
    train=[r for r in rows if r[3]=='train']
    test=[r for r in rows if r[3]=='verify']
    cuts,need=induce(train)
    state='collecting'
    if issues:
        state='conflict'
        need=[j+['recheck'] for j in issues]
    elif cuts:
        state,need=verify(train,test,cuts)
        if state=='counterexample':
            # Request unmeasured positions between known training brackets. Never relabel a challenge.
            for mode in sorted({r[0] for r in need}):
                lo=max(x for m,x,y,*_ in train if m==mode and y=='low')
                hi=min(x for m,x,y,*_ in train if m==mode and y=='high')
                free=[x for x in range(lo+1,hi) if (mode,x) not in {(m,n) for m,n,*_ in rows}]
                if free:
                    failure=next(i[1] for i in need if i[0]==mode)
                    for region in ([x for x in free if x<failure],[x for x in free if x>failure]):
                        if region:need.append([mode,min(region,key=lambda x:abs(failure-x)),'train'])
    elif any(i[2]=='recheck' for i in need):state='non_monotone'
    return dict(series=s,model=g,status=state,train=len(train),verify=len(test),candidate=cuts,
                request=need,dependencies=[r[5] for r in train+test])

def refresh(b,s,g):
    result=evaluate(b,s,g)
    ids=result['dependencies']
    prev=list(b.db.execute("""SELECT id,src FROM item WHERE kind='rule' AND p='decision6'
             AND e=? AND cond=? AND retired IS NULL AND grade='tested'""",('grid-'+s,g)))
    ok=result['status']=='tested'
    recipe=stable(dict(op='by_mode_ge',cuts=result['candidate']))
    if ok and len(prev)==1:
        old=b.event(prev[0][0])['data']
        if old['dependencies']==ids and old['v']==recipe and b._supported(prev[0][0],b.now):
            return dict(result,version=prev[0][0])
    for i,src in prev:b.retire(i,src,'evidence or rule changed')
    if not ok:return result
    version=b.put('grid-'+s,'decision6',recipe,'lab6-'+g,stable(ids),kind='rule',cond=g,
                grade='tested',reviewer='held-boundary',origin='verifier',dependencies=ids,
                previous=prev[-1][0] if prev else None)
    return dict(result,version=version)

def predict(b,series,mode,x):
    s=name(series)
    point(mode,x)
    votes={}
    details=[]
    blockers=[]
    for label,g in keys(b):
        if label!=s:continue
        r=evaluate(b,s,g)
        details.append(r)
        if r['status']!='tested':
            blockers.append(g);continue
        proof=b.resolve('grid-'+s,'decision6',g,kind='rule')
        if proof['status']!='ok' or len(proof['evidence'])!=1: blockers.append(g);continue
        v=proof['evidence'][0]
        d=b.event(v['id'])['data']
        if (v['grade']!='tested' or d['dependencies']!=r['dependencies'] or
            d['v']!=stable(dict(op='by_mode_ge',cuts=r['candidate']))):
            blockers.append(g);continue
        r['version']=v['id']
        from .exception7 import vote
        value=vote(b,r,mode,x,'high' if x>=r['candidate'][mode] else 'low')
        if value is None:blockers.append(g)
        else:votes[g]=value
    disagreement=len(set(votes.values()))>1
    state='conflict' if disagreement else 'pending' if blockers or not votes else 'ok'
    return dict(value=next(iter(votes.values())) if state=='ok' else None,status=state,models=details,
                votes=votes,blocked=blockers,revision=b.head(),request=[[mode,x,'recheck']] if disagreement else
                [u for v in details for u in v['request']])


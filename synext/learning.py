"""A deliberately bounded reading and induction fixture, not a general-purpose learner."""
import json
import re
from .block import stable, sha


def read(block, line, source, review=None):
    """Called by the lab's trusted sensor host only. Parse one bilingual observation."""
    m = re.fullmatch(r'(?:台架|Rig) ([A-Z]\d) (?:读数|input)=(\d{1,2}) (?:信号|signal)=(低|高|low|high)', line)
    if not m:
        raise ValueError('unsupported observation')
    name, x, y = m.groups()
    key = name.lower() + '-' + str(int(x))
    value={'低':'low','高':'high'}.get(y,y)
    if review is None:
        return block.put(key,'signal',value,source,line,kind='hypothesis',origin='reading')
    return block.observe(key,'signal',value,source,line,kind='experience',**review)


def samples(b, name, ids):
    out = []
    for i in ids:
        r = b.event(i)
        d = r['data']
        if (d.get('kind')!='experience' or d['p']!='signal' or d['v'] not in ('low','high')
                or not d['e'].startswith(name+'-') or not b._supported(i,b.now)):
            raise ValueError('unusable sample')
        x = int(d['e'].split('-')[-1])
        if not 0 <= x <= 99:
            raise ValueError('outside domain')
        out.append((x,d['v'],d['src'],d['digest']))
    if len({a[0] for a in out}) != len(out):
        raise ValueError('repeated inputs')
    return out


def induce(block, name, train):
    """Candidate generator sees training records only."""
    with block.tx():
        rows = samples(block,name,train)
        lo = max(x for x,y,*_ in rows if y=='low')
        hi = min(x for x,y,*_ in rows if y=='high')
        if lo >= hi:
            raise ValueError('not monotone')
        value = stable(dict(op='ge',threshold=(lo+hi+1)//2,domain=[0,99]))
        return block.put(name,'signal',value,'inducer',stable(list(train)),kind='rule',
                         dependencies=train,origin='induction')


def certify(block, candidate, validation):
    """Fresh sources + boundary checks. No self-certified or executable expressions."""
    with block.tx():
        d = block.event(candidate)['data']
        if (d.get('origin')!='induction' or d['kind']!='rule' or d['grade']!='candidate'
                or not block.db.execute('SELECT id FROM item WHERE id=? AND retired IS NULL',
                                        (candidate,)).fetchone()):
            raise ValueError('not a live hypothesis')
        name, ids = d['e'], d['dependencies']
        a = samples(block,name,ids)
        b = samples(block,name,validation)
        if any({x[j] for x in a} & {x[j] for x in b} for j in (0,2,3)):
            raise ValueError('training and validation overlap')
        if len({x[2] for x in b})<2 or len(b)<4:
            raise ValueError('not enough independent sensors')
        seen=set()
        for i in list(ids)+list(validation):
            row=block._get(i)
            proof=block.resolve(row['e'],row['p'],kind='experience')['evidence']
            trace=next(v['trace'] for v in proof if v['id']==i)
            if not trace['verified'] or seen.intersection(trace['basis']):
                raise ValueError('unknown or repeated acquisition')
            seen.update(trace['basis'])
        rule = json.loads(d['v'])
        z = rule['threshold']
        if (type(z) is not int or not 0 < z < 100 or
                rule != {'threshold':z,'domain':[0,99],'op':'ge'}):
            raise ValueError('unsupported rule')
        # Verifier checks the partition from labels, independent of the predictor.
        bad = [x for x,y,*_ in a+b if (y=='high' and x<z) or (y=='low' and x>=z)]
        if bad:
            return dict(status='counterexample',inputs=bad)
        if not {z-1,z}.issubset({x[0] for x in b}):
            return dict(status='missing boundary')
        proof = stable(dict(proposal=candidate, validation=validation, train=ids))
        i = block.put(name,'signal',d['v'],'validator-'+sha(proof)[:12],proof,kind='rule',
                      grade='tested',reviewer='finite-check',origin='verifier',
                      dependencies=ids+list(validation),previous=candidate)
        return dict(status='tested',version=i)


def predict(block,name,x):
    if type(x) is not int or not 0 <= x <= 99:
        return None
    with block.tx(False):
        out = block.resolve(name,'signal',kind='rule')
        if out['status']!='ok' or not all(r['grade']=='tested' for r in out['evidence']):
            return None
        r = json.loads(out['value'])
        return 'high' if x>=r['threshold'] else 'low'

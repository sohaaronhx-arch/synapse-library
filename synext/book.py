"""Operator-pinned source ledger. Each revision is a full replacement for exactly one station."""
from . import stable,sha
from .reliability import text
from .block import tick
from .terms import canonical
from operator import itemgetter
_FIELDS=frozenset(('uid','capture','root','body_sha256','entity','relation','condition','value','kind','lo','hi'))
_KEY=itemgetter('uid','capture','body_sha256','entity','relation','condition','value','kind','lo','hi')

def book(b,raw,digest,expected):
    if not isinstance(raw,dict) or set(raw)!={'scope','source','generation','records'}:
        raise ValueError('台账字段无效')
    if raw['scope']!=b.scope or sha(stable(raw))!=digest:
        raise ValueError('台账作用域或外部摘要不符')
    src=text(raw['source'])
    version=tick(raw['generation'])
    if not isinstance(raw['records'],list) or len(raw['records'])>5000:raise ValueError('台账过大')
    entries=[]
    seen=set()
    for x in raw['records']:
        if set(x)!=_FIELDS:
            raise ValueError('缺少或多出台账字段')
        uid=text(x['uid'])
        if uid in seen:raise ValueError('duplicate uid')
        seen.add(uid)
        text(x['capture']);text(x['root'])
        entries.append([uid,x['root'],fingerprint(x)])
    with b.tx():
        b._fresh(expected)
        now=b.db.execute('SELECT generation FROM books WHERE src=?',(src,)).fetchone()
        if version==0 or (now and version<=now[0]):raise ValueError('拒绝旧台账或重复版本')
        return b._apply('book',dict(src=src,generation=version,digest=digest,entries=entries))

def fingerprint(x):
    return sha(stable(_KEY(x)))

def entry(b,i,root):
    """Format aid, not an independent attestation. The operator must obtain trusted records separately."""
    r=b._get(i)
    t=b._checked9(i)['data']['trace']
    return dict(uid=t['uid'],capture=t['capture'],root=root,body_sha256=r['digest'],entity=r['e'],relation=r['p'],
                condition=r['cond'],value=r['v'],kind=r['kind'],lo=r['lo'],hi=r['hi'])


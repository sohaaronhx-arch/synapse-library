"""Update a materialised slot view from a verified history head. No persistent truth cache."""
from collections import deque

def rebuild(b,base=None,mode='auto',fraction=.80):
    if mode not in ('auto','local','full') or not 0<fraction<=1:
        raise ValueError('policy')
    with b.tx(False):
        before=0
        if base is not None:
            head,old=base
            before=head[0]
            if b.head(before)!=head:
                raise ValueError('wrong branch')
        reason='requested'
        full=base is None or mode=='full'
        if not full and b.db.execute("SELECT 1 FROM log WHERE op NOT IN ('put','register') AND id>? AND op='clock' LIMIT 1",(before,)).fetchone():
            full=True
            reason='clock'
        if not full:
            limit=max(1,int(len(old)*fraction)) if mode=='auto' else float('inf')
            from .adaptive import Planner
            p=Planner()
            p._grow(b,0)
            changed=p._affected(b,before)
            full=len(changed)>=limit
            reason='cutoff' if full else 'closure'
        if full:
            selected=(tuple(r) for r in b.db.execute('SELECT e,p,c,k FROM slots'))
            view={}
        else:
            selected=sorted(changed)
            view=old.copy()
        memo={}
        t=b.now
        for s in selected:
            view[s]=b._resolve(s,t,None,memo,())
        return (b.head(),view),dict(plan='full' if full else 'local',reason=reason,
                                     refreshed=len(view) if full else len(changed))


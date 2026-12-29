"""Per-process materialised diagnostics, never an authority for issuing answers."""
import platform,sqlite3,time
from collections import defaultdict,deque
from .reliability import slot

from typing import NamedTuple

class Summary(NamedTuple):
    status:str
    independent:int
    ids:tuple
    def get(self,k,default=None):
        if k=='evidence':return [{'id':i} for i in self.ids]
        if k=='status':return self.status
        if k=='independent':return self.independent
        return default
    @classmethod
    def project(cls,r):
        return cls(r['status'],r.get('independent',0),tuple(x['id'] for x in r['evidence']))

class ProjectionMemo(dict):
    # One read snapshot, no persistence. Contains only fields used by the resolver and Summary.
    summary=True
    def __init__(self):
        super().__init__()
        self.anchors={}
    def clear(self):
        super().clear()
        self.anchors.clear()

class Planner:
    def __init__(self,summary=False,private=False):
        self.private=private
        self.summary=summary
        self.root_snapshot=None
        self.edges=defaultdict(set)
        self.head=None
        self.view={}
        self.unit={}
        self.samples=defaultdict(int)
        self.environment=[platform.system(),platform.machine(),platform.python_version(),sqlite3.sqlite_version]
        self.last={}
    def _grow(self,b,rev):
        # Dependency graph is append-only. Extra obsolete edges overestimate work safely.
        for table,where in [('edge','x.child>?'),('parent_obs','x.revision>?')]:
            rows=b.db.execute('SELECT p.e,p.p,p.cond,p.kind,c.e,c.p,c.cond,c.kind FROM '+table+
              ' x JOIN item c ON c.id=x.child JOIN item p ON p.id=x.parent WHERE '+where,(rev,))
            for r in rows:
                self.edges[tuple(r[:4])].add(tuple(r[4:]))
    def _affected(self,b,rev):
        found={tuple(r) for r in b.db.execute(
          'SELECT e,p,cond,kind FROM item WHERE id>? UNION ALL SELECT e,p,cond,kind FROM item WHERE retired>? '
          'UNION ALL SELECT x.e,x.p,x.cond,x.kind FROM dirty d JOIN item x ON x.id=d.item WHERE d.rev>?',(rev,rev,rev))}
        # A remote book or a late bridge can change another station's count or invalidate it.
        from .roots import roots
        graph=roots(b)
        previous=self.root_snapshot
        if graph is not previous and b.head()[0]>rev:
            if previous is None:
                # Stateless callers cannot compare two projections. Be conservative.
                impact=graph.related
            else:
                impact=previous.bad ^ graph.bad
                # _ancestry exposes the canonical token of every capture and common label.
                # Unchanged tokens require no work unless the observation itself was dirtied.
                def canonical(g):
                    return {tag:min_key for names in g.labels.values()
                            for min_key in (min(names),) for tag in names}
                old,new=canonical(previous),canonical(graph)
                for tag in old.keys() | new.keys():
                    if old.get(tag,tag)==new.get(tag,tag):continue
                    for state in (previous,graph):
                        if tag in state.by_name:
                            impact.update(state.groups[state.by_name[tag]])
                    impact.update(r[0] for r in b.db.execute(
                        'SELECT child FROM upstream WHERE capture=?',(tag,)))
            found.update(slot(b._get(i)) for i in impact)
        todo=deque(found)
        while todo:
            current=todo.popleft()
            for s in self.edges.get(current,()):
                if s not in found:
                    todo.append(s)
                    found.add(s)
        return found
    def calculate(self,b,mode='auto',commit=True,learn=True):
        if mode not in ('auto','local','full'):raise ValueError('bad policy')
        t0=time.perf_counter_ns()
        with b.tx(False):
            head=b.head()
            start=0 if self.head is None else self.head[0]
            if self.head is not None and b.head(start)!=self.head:
                raise ValueError('stale graph')
            if mode=='auto' and head==self.head:
                info=dict(self.last,changed=0,plan='reuse',refreshed=0,planning_ms=0,
                          ms=(time.perf_counter_ns()-t0)/1e6,reason='same_revision')
                if commit:self.last=info
                return self.view,info
            self._grow(b,start)
            forced=self.head is None or bool(b.db.execute("SELECT 1 FROM log WHERE op NOT IN ('put','register') AND op='clock' AND id>? LIMIT 1",(start,)).fetchone())
            affected=None if forced or mode=='full' else self._affected(b,start)
            total=(len(self.view)+sum(s not in self.view for s in affected) if affected is not None else
                   b.db.execute('SELECT count(*) FROM slots').fetchone()[0])
            n=len(affected) if affected is not None else total
            ref=self.unit.get('full',1)
            local=self.unit.get('local',ref)
            # No hardware cutoff. Bound noisy estimates and decide by measured cost per slot.
            # Shrink sparse/noisy startup estimates toward this process's observed full cost.
            count=self.samples.get('local',0)
            blended=(min(count,6)*local+2*ref)/(min(count,6)+2)
            lc=max(.5*ref,min(1.75*ref,blended))*n+self.unit.get('copy',0)*len(self.view)
            fc=ref*total
            if forced or mode=='full':
                method='full'
            elif mode=='local' or not n:
                method='local'
            else:
                method='local' if n<total and lc<fc else 'full'
            t1=time.perf_counter_ns()
            if method=='local':
                view={} if self.private and commit else self.view.copy()
                # Match the lexicographic order of the WITHOUT ROWID slots table.
                # Siblings tend to reuse the same ancestry within the bounded memo.
                rows=sorted(affected)
            else:
                view={}
                rows=b.db.execute('SELECT e,p,c,k FROM slots')
            t2=time.perf_counter_ns()
            memo=ProjectionMemo() if self.summary else {}
            now=b.now
            for r in rows:
                s=tuple(r)
                answer=b._resolve(s,now,None,memo,())
                view[s]=Summary.project(answer) if self.summary else answer
                if self.summary and len(memo)>=256:
                    memo.clear()  # bound transient proofs; next batch reads the same snapshot
            if method=='local' and commit and self.private:
                # Internal owner only. Stage all changes before mutating the non-authoritative view.
                self.view.update(view)
                view=self.view
            end=time.perf_counter_ns()
            work=n if method=='local' else total
            if learn and work:
                def update(k,v):
                    alpha=1/min(6,self.samples[k]+1)
                    self.unit[k]=alpha*v+(1-alpha)*self.unit.get(k,0)
                    self.samples[k]+=1
                update(method,(end-t2)/work)
                if method=='local' and self.view:
                    update('copy',(t2-t1)/len(self.view))
            info=dict(plan=method,changed=n if affected is not None else None,total=total,refreshed=work,
                estimated_local_ns=lc,estimated_full_ns=fc,planning_ms=(t1-t0)/1e6,ms=(end-t0)/1e6,units_ns=dict(self.unit),samples=dict(self.samples),
                revision=head,reason='new_view_or_clock' if forced else 'measured_cost' if mode=='auto' else 'requested')
            if commit:
                from .roots import roots
                self.root_snapshot=roots(b)
                self.view,self.head,self.last=view,head,info
            return view,info


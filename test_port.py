"""Managed stdin grants, old folder discovery, bounded storage tiers. Generated examples only."""
import json,subprocess,sys,tempfile
from pathlib import Path
from unittest.mock import patch
from synext.desk import ManagedHost
from synext.lifecycle import Manager,Block,PROTOCOL,inspect
from synext.prototype import Library
from synext.pages7 import Budget

def run():
    with tempfile.TemporaryDirectory() as td:
        d=Path(td).resolve()
        with patch.object(Path,'home',return_value=d):
            return cases(d)

def cases(d):
    db=d/'SynapseLibrary-CP011/library/block.db'
    db.parent.mkdir(parents=True)
    with Block(db,'library',create=True) as b:
        b.put('cup','color','blue','ref','unchanged')
    home=d/'app'
    m=Manager(home);s=m.status()
    assert not s['active'] and len(s['known'])==1 and s['known'][0]['path']==str(db)
    def make(kind):
        e=m.status()['epoch']
        a=m.command(dict(op='life.preview',epoch=e,spec=dict(kind=kind,source=str(db),authorize=True,target=str(d/kind))))
        b=m.command(dict(op='life.prepare',epoch=e,ticket=a['ticket']))
        return m.command(dict(op='life.activate',epoch=e,ticket=b['ticket'],confirm=True))
    r=make('upgrade')
    base=[sys.executable,'-B','-X','utf8','-m','synext.desk','--home',str(home),'--rpc','--consumer','test']
    assert subprocess.run(base,capture_output=True,input=b'').returncode!=0
    start=lambda route:[*base,'--epoch',route['epoch'],'--instance',route['instance']]
    req=dict(op='capabilities',protocol=PROTOCOL,scope='library',consumer='test')
    with subprocess.Popen(start(r),stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True,encoding='utf8') as io:
        def ask(q):
            io.stdin.write(json.dumps(q)+'\n');io.stdin.flush()
            return json.loads(io.stdout.readline())
        cap=ask(req)
        assert cap['instance']==r['instance'] and cap['policy']=='binding'
        assert ask(dict(req,op='life.activate'))['status']=='denied'
        new=make('move')
        assert ask(req)['status']=='denied'
        io.stdin.close()
        assert io.wait(timeout=5)==0
    reply=json.loads(subprocess.check_output(start(new),input=(json.dumps(req)+'\n').encode()))
    assert reply['instance']==r['instance'] and reply['epoch']!=r['epoch'] and not reply['persistent_write']
    with Library(d/'data','library',budget=Budget(256,128,2,3,2)) as lib:
        b=lib.b
        for i in range(8):b.put('item'+str(i),'count',str(i),'station','x'*94+str(i))
        lib.planner.calculate(b)
        keys=list(lib.planner)
        for key in keys:lib.planner[key]
        lib.planner[keys[-1]]
        assert len(lib.planner.cache)==2 and lib.planner.evictions>=6 and lib.planner.hits>=1
        with b.tx(False):
            for i in range(1,9):
                digest=b.event(i)['data']['digest']
                assert b._body(digest)=='x'*94+str(i-1)
            hits=b.hits
            assert b._body(digest)=='x'*94+'7' and b.hits>hits
            assert b.hot_size<=128 and b.db.execute('SELECT COUNT(*) FROM cold').fetchone()[0]==8
        before=lib.planner.stats();hot=b.hot_size
        b.advance(3);lib.planner.calculate(b)
        assert not lib.planner.cache
    m=Manager(d/'compact',compact=True);new=make('new')
    assert not inspect(new['path'])['fts']
    return dict(known_folder=True,rpc_process_revoked=True,rebound=True,default_policy=cap['policy'],warm=before,
        cold=8,hot_bytes=hot,hot_bound=128,display_invalidated=True,compact=True)
if __name__=='__main__':
    if not __debug__:raise RuntimeError('assertions required')
    print(json.dumps(run()))

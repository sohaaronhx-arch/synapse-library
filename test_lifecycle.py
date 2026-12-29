"""Offline lifecycle tests. Every failure is injected into a throwaway collection."""
import os,json,shutil,sqlite3,sys,subprocess,tempfile,hashlib
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
from synext.desk import ManagedHost
from synext.lifecycle import ManagedSession,Manager,PROTOCOL,k,Block,inspect

def crash(home,where,when):
    m=Manager(home)
    e=m.status()['epoch']
    a=m.command(dict(op='life.preview',spec=dict(kind='move',target=where,authorize=True),epoch=e))
    if when=='import':
        with patch.object(k,'restore',side_effect=lambda *a:os._exit(73)):
            m.command(dict(op='life.prepare',ticket=a['ticket'],epoch=e))
    b=m.command(dict(op='life.prepare',ticket=a['ticket'],epoch=e))
    with m.catalog.connection() as db:
        db.execute('BEGIN IMMEDIATE')
        raw=db.execute('SELECT data FROM routing').fetchone()[0]
        s=json.loads(raw)
        m.activate(s,dict(ticket=b['ticket'],confirm=True))
        db.execute('UPDATE routing SET data=?',(json.dumps(s),))
        os._exit(74)

def run():
    checks=[]
    def ok(name,truth):
        if not truth:raise AssertionError(name)
        checks.append(name)
    def reject(name,f,contains=''):
        try:f()
        except (OSError,ValueError,sqlite3.Error) as ex:
            ok(name,contains in str(ex));return
        raise AssertionError(name+' accepted')
    with tempfile.TemporaryDirectory() as tmp,tempfile.TemporaryDirectory(dir=Path.cwd()) as other,patch.dict(os.environ,HOME=tmp,USERPROFILE=tmp):
        d=Path(tmp).resolve();remote=Path(other).resolve()
        home=d/'home';h=ManagedHost(home)
        status=lambda:h.call(dict(op='life.status'))
        def do(op,**kw):
            return h.call(dict(epoch=status()['epoch'],op=op,**kw))
        def write(op,**kw):return do(op,revision=do('status')['revision'],**kw)
        def prev(kind,dest='tmp',**kw):
            return do('life.preview',spec=dict(kind=kind,target=str(d/dest),authorize=True,**kw))
        def stage(a):return do('life.prepare',ticket=a['ticket'])
        def switch(b):return do('life.activate',ticket=b['ticket'],confirm=True)
        def cycle(*a,**kw):
            b=stage(prev(*a,**kw)); switch(b);return b
        def origin(n):return dict(body='原件 e\u0301\r\n'+n,src='lab'+n,capture='cap'+n,receipt='cap'+n,checked=True)
        def add(colour,n):
            return write('add',entity='银杯',relation='颜色',value=colour,aliases=['silver cup'],**origin(n))
        def ask(q='银杯是什么颜色？'):return do('ask',text=q)
        ok('explicit first launch',not status()['active'] and not list(home.rglob('block.db')))
        reject('closed until selected',lambda:do('status'))
        reject('consent required',lambda:do('life.preview',spec=dict(kind='new')))
        reject('traversal',lambda:prev('new','x/../z'))
        reject('existing destination',lambda:prev('new','home'))
        reject('no unknown operation',lambda:prev('merge'))
        if os.name=='posix':
            (d/'link').symlink_to(home)
            reject('symlink',lambda:prev('new','link/b'))
            lock=d/'locked';lock.mkdir(mode=0o500)
            try:reject('unwritable parent',lambda:prev('new','locked/k'))
            finally:lock.chmod(0o700)
        a=prev('new','no-space')
        with patch('shutil.disk_usage',return_value=SimpleNamespace(free=0)):
            reject('space preflight',lambda:prev('new','full'),'空间')
        a=prev('new','no-space')
        with patch('shutil.disk_usage',return_value=SimpleNamespace(free=0)):
            reject('space changed',lambda:stage(a),'空间')
        ok('failed preflight no files',not (d/'no-space').exists())
        a=prev('new','first')
        b=stage(a)
        ok('staged not active',not status()['active'])
        reject('confirmation required',lambda:do('life.activate',ticket=b['ticket']))
        p=d/'first/block.db'
        route=switch(stage(prev('open',source=str(p))))
        uid,e=route['instance'],route['epoch']
        cap=dict(protocol=PROTOCOL,scope='library',consumer='test',op='capabilities')
        def session(epoch=e,instance=uid,policy='facts'):return ManagedSession(home,instance,epoch,'test',policy)
        reject('AI blank',session)
        x=add('蓝色','1')
        ok('bilingual answer',ask()['value']=='蓝色' and ask('What colour is silver cup?')['value']=='蓝色')
        ai=session()
        reject('AI wrong instance',lambda:session(instance='0'*32))
        def request(epoch,revision):
            return dict(protocol=PROTOCOL,consumer='test',scope='library',epoch=epoch,instance=uid,
                request=dict(op='query',consumer='test',protocol='SYN-PORT/2',scope='library',revision=revision,
                query=dict(protocol='SYN-KQ/1',op='fact',scope='library',entity='银杯',relation='color',revision=revision)))
        a=ai.call(cap);q=request(e,a['revision'])
        ok('AI identify',a['instance']==uid and a['scope']=='library' and a['versions']['database']=='SYN-EXT-8')
        ok('AI read',ai.call(q)['result']['value']=='蓝色' and not ai.call(q)['release_authorized'])
        ok('AI default restricted',session(policy='binding').call(q)['status']=='denied')
        for bad in ('life.prepare','life.activate','backup','add','retract','migrate','export'):
            result=ai.call(dict(q,request=dict(q['request'],op=bad)))
            ok('AI rejects '+bad,result['status']=='denied' and not result['persistent_write'])
        ok('wrong consumer and scope',all(ai.call(dict(q,**r))['status']=='denied' for r in (dict(scope='other'),dict(consumer='other'))))
        full=do('backup',after=0)
        u=add('红色','2')
        ok('quarantine contradictory evidence',ask()['value'] is None)
        ok('stale revision',ai.call(q)['status']=='stale')
        ok('conflict preview',prev('move')['counts']['conflict_candidates']>=1)
        write('retract',id=u['id'],reason='bad')
        ok('retraction repairs conflict',ask()['value']=='蓝色')
        w=write('replace',id=x['id'],value='白色',reason='correction',**origin('3'))
        ok('revision',ask()['value']=='白色')
        write('retract',id=w['id'],reason='hold')
        ok('suspend',ask()['value'] is None)
        z=add('蓝色','4')
        ok('new observation',ask()['value']=='蓝色')
        doc=write('add',kind='document',entity='手册',relation='title',value='Atlas',**dict(origin('5'),body='Atlas 绘图测量 海洋 3.14159265358979323846264\r\n'))
        write('add',kind='document',entity='笔记',relation='title',value='Copy',**dict(origin('6'),body='Atlas 绘图测量 海洋 3.14159265358979323846264\r\n'))
        write('add',kind='fact',entity='依赖物',relation='color',value='蓝色',requires=[z['uid']],**origin('7'))
        info=inspect(p)
        ok('dependencies and exact duplicate bodies',info['dependency_rows']>0 and info['duplicates']>0)
        ok('document search',all(do('list',text=t)['rows'] for t in ('Atlas','绘图测量')))
        pre=do('status')['revision']
        reject('atomic rollback',lambda:write('batch',items=[dict(op='add',entity='bad',relation='p',value='a'),dict(op='add',entity='',relation='',value='')]))
        ok('rollback head',do('status')['revision']==pre)
        inc=do('backup',after=full['end'][0])
        reject('repeated delta',lambda:do('backup',after=full['end'][0]))
        write('clock',time=42)
        tail=do('backup',after=inc['end'][0])
        src=Path(tail['manifest']);manifest=json.loads(src.read_text('utf8'))
        pin=tail['manifest_sha256']
        def restore(name='replica',source=src,sha=pin):return prev('restore',name,source=str(source),pin=sha)
        reject('wrong digest',lambda:restore(sha='f'*64))
        for name,change in [('missing prefix',lambda m:m['parts'].pop(0)),('missing middle',lambda m:m['parts'].pop(1)),
                ('missing tail',lambda m:m['parts'].pop()),('duplicate delta',lambda m:m['parts'].append(m['parts'][-1])),
                ('wrong instance',lambda m:m['parts'][-1].update(instance='d'*32)),('wrong format',lambda m:m.update(format='next')),
                ('wrong root',lambda m:m['parts'][0].update(root='d'*64)),('wrong scope',lambda m:m.update(scope='private'))]:
            m=json.loads(src.read_bytes());change(m)
            fake=src.with_name('fault.json');fake.write_text(json.dumps(m))
            reject(name,lambda:restore(source=fake,sha=k.sha_file(fake)))
        bit=src.parent/inc['file'];raw=bit.read_bytes()
        bit.write_bytes(raw[:-1])
        reject('damaged payload',restore)
        bit.write_bytes(raw)
        ok('no replica on failure',not (d/'replica').exists() and ai.call(cap)['status']=='ok')
        a=restore('cancel')
        b=stage(a);do('life.cancel')
        reject('cancelled ticket',lambda:switch(b))
        ok('cancel retained source',status()['active']['path']==str(p))
        a=restore('concurrent')
        b=stage(a);write('clock',time=43)
        reject('changed current during wait',lambda:switch(b))
        b=stage(prev('move','tamper'))
        with open(b['verified']['path'],'ab') as out:out.write(b'damage')
        reject('changed target',lambda:switch(b))
        h.close();h=ManagedHost(home)
        old_sha=k.sha_file(p)
        for when,code in [('import',73),('commit',74)]:
            target=d/('crash-'+when)
            run=subprocess.run([sys.executable,'-B',str(Path(__file__).resolve()),'crash',str(home),str(target),when])
            ok('crash '+when,run.returncode==code and status()['epoch']==e and k.sha_file(p)==old_sha
               and ai.call(cap)['status']=='ok' and (target/'restore-point/full.kcr').is_file())
        with patch('synext.lifecycle.k.restore',side_effect=OSError(28,'ENOSPC')):
            reject('write space exhaustion',lambda:stage(prev('move','diskfail')),'ENOSPC')
        ok('failure keeps AI',ai.call(cap)['status']=='ok' and k.sha_file(p)==old_sha)
        before=do('status')['revision']
        with Block(p,'library',readonly=True) as b:canon=b.export(d/'before')
        a=prev('move',str(remote/'迁移 copy'));b=stage(a)
        ok('pending AI no migration',ai.call(dict(q,request=dict(op='life.activate')))['status']=='denied')
        new=switch(b)
        ok('cross-directory move',new['instance']==uid and status()['active']['head']==before and k.sha_file(p)==old_sha)
        ok('old grant invalid',ai.call(cap)['status']=='denied')
        reject('stale human request',lambda:h.call(dict(op='clock',epoch=e,revision=before,time=51)))
        reject('old grant reopen',session)
        now=session(new['epoch']);nq=request(new['epoch'],before)
        ok('fresh AI only',now.call(nq)['result']['value']=='蓝色' and now.call(q)['status']=='denied')
        ok('new grant lower permissions',session(new['epoch'],policy='binding').call(nq)['status']=='denied')
        with Block(Path(new['path']),'library',readonly=True) as b:
            ok('exact entire journal',b.export(d/'after')==canon and (d/'after').read_bytes()==(d/'before').read_bytes())
            ok('stable knowledge ids',b.event(doc['id'],True)['body'].endswith('3.14159265358979323846264\r\n'))
        cycle('rollback')
        ok('return previous identity no grant revival',status()['active']['path']==str(p) and ai.call(cap)['status']=='denied')
        b=stage(restore());switch(b)
        ok('delta chain recovered',status()['active']['head']==tail['end'] and ask()['value']=='蓝色')
        reject('repeat import same destination',restore)
        isolated=stage(restore('other-replica'))
        ok('repeat import isolated',isolated['verified']['events']==tail['end'][0] and status()['active']['path']==str(d/'replica/block.db'))
        do('life.cancel')
        cycle('restore','full-only',source=full['manifest'],pin=full['manifest_sha256'])
        ok('full only',status()['active']['head']==full['end'])
        legacy=[{x:v for x,v in part.items() if x!='instance'} for part in manifest['parts']]
        cycle('legacy','legacy',source=str(src.parent),receipts=json.dumps(legacy),end=json.dumps(tail['end']))
        ok('old KCR receipts',status()['active']['head']==tail['end'] and status()['active']['instance']!=uid)
        h.close();h=ManagedHost(home)
        ok('restart',ask()['value']=='蓝色')
        h.close()
        gone=d/'legacy/block.db';gone.rename(d/'parked')
        ok('missing library safe',not status()['active'] and not gone.exists())
        shutil.copyfile(p,gone)
        ok('wrong library refused',not status()['active'])
        cycle('rollback')
        ok('rollback after wrong file',status()['active']['head']==full['end'])
        h.close()
        with sqlite3.connect(d/'replica/block.db') as db:
            db.execute('DROP TABLE lex')
        db.close()
        reject('lost index vs compact',lambda:inspect(d/'replica/block.db'),'缺表')
        return dict(pass_count=len(checks),passed=checks,distinct_filesystems=d.stat().st_dev!=remote.stat().st_dev,
                    nodes=info['nodes'],dependency_rows=info['dependency_rows'],events=before[0],canonical=canon)
if __name__=='__main__':
    if not __debug__:raise SystemExit('assertions required')
    if len(sys.argv)>1 and sys.argv[1]=='crash':crash(*sys.argv[2:])
    else:print(json.dumps(run()))

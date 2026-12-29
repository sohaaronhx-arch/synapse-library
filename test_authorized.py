"""Black-box stdlib acceptance. Grant/revoke via the desktop, model calls via loopback only."""
import json,os,sys,tempfile,time,subprocess
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection
from pathlib import Path
from urllib.parse import urlsplit

def run(app=None):
    checks=[]
    def ok(label,condition):
        if not condition:raise AssertionError(label)
        checks.append(label)
    with tempfile.TemporaryDirectory() as td:
        base=Path(td).resolve()
        home=base/'desk'
        def boot():
            nonlocal proc,server,owner
            proc=subprocess.Popen([sys.executable,'-B','-X','utf8',*([str(app)] if app else ['-m','synext.desk']),
                '--home',str(home),'--no-open','--compact'],stdout=subprocess.PIPE,
                env=dict(os.environ,HOME=td,USERPROFILE=td))
            url=urlsplit(proc.stdout.readline().decode())
            assert url.hostname=='127.0.0.1'
            server,owner=url.netloc,url.fragment
        proc=server=owner=None
        def post(path,m,headers):
            c=HTTPConnection(server,timeout=8)
            try:
                raw=m if isinstance(m,bytes) else json.dumps(m,ensure_ascii=False).encode()
                c.request('POST',path,raw,{'Content-Type':'application/json',**headers})
                r=c.getresponse()
                return r.status,json.loads(r.read())
            finally:c.close()
        epoch=None
        def admin(op,fail=False,**args):
            status,r=post('/api',dict(op=op,epoch=epoch,**args),{'X-Session':owner,'Origin':'http://'+server})
            if fail:assert status>=400
            elif status!=200:raise AssertionError((op,status,r.get('error')))
            return r
        def cycle(kind,name,**args):
            nonlocal epoch
            epoch=admin('life.status')['epoch']
            a=admin('life.preview',spec=dict(kind=kind,target=str(base/name),authorize=True,**args))
            b=admin('life.prepare',ticket=a['ticket'])
            assert not b['verified']['fts']
            epoch=admin('life.activate',ticket=b['ticket'],confirm=True)['epoch']
        def grant(name,actions,ttl=0,**kw):
            return admin('owner.grant',confirm=True,name=name,actions=actions,kinds=['fact'],ttl=ttl,**kw)
        def credentials(g):
            return {k:g['policy'][k] for k in ('principal','version')}
        def ai(key,op,expected=200,**args):
            code,out=post('/agent',dict(protocol='SYN-AUTH/1',op=op,**args),{'Authorization':'Bearer '+key})
            if code!=expected or out['ok']!=(expected==200) or out['release_authorized']:
                raise AssertionError((op,code,out.get('error'),expected))
            return out
        def revision():return admin('status')['revision']
        def write(op,**args):return admin(op,revision=revision(),**args)
        def stop():
            admin('quit')
            assert proc.wait(timeout=5)==0
        boot()
        try:
            cycle('new','initial')
            ops=['add','batch','read','search','history','verify','evidence','dependencies','revise','withdraw']
            admin('owner.grant',confirm=False,fail=True,name='bot',actions=ops,kinds=['fact'],ttl=0)
            admin('owner.grant',confirm=True,fail=True,name='bot',actions=['owner.grant'],kinds=['fact'],ttl=0)
            a=grant('field',ops)
            b=grant('second',['search','read','revise','withdraw'])
            x,y=a['credential'],b['credential']
            ok('independent credentials, P0 has no key',x!=y and grant('off',[])['credential'] is None)
            ok('not exposed to operator lists',x not in json.dumps(admin('owner.list')))
            ai(x,'owner.grant',403)
            ai(owner,'status',401)
            ai(y,'add',403)
            ai(x,'status',400,principal=b['policy']['principal'])
            ok('no owner crossover',post('/api',dict(op='status'),{'Authorization':'Bearer '+x})[0]==403)
            ok('no browser request',post('/agent',{},dict(Origin='http://'+server,Authorization='Bearer '+x))[0]==403)
            ok('duplicate keys',post('/agent',b'{"op":"read","op":"add"}',dict(Authorization='Bearer '+x))[0]==400)
            rec=dict(entity='银杯',relation='颜色',kind='fact',value='-00001.230000000000000000001',body='证据 e\u0301\r\n例外 Δ',source='样本 007',condition='室温')
            h=revision()
            first=dict(request_id='msg-a',revision=h,record=rec)
            ai(x,'add',400,**dict(first,record=dict(rec,checked=True)))
            ai(x,'add',403,**dict(first,record=dict(rec,kind='memory')))
            ai(x,'batch',403,revision=h,request_id='bad-batch',records=[rec,dict(rec,kind='rule')])
            ai(x,'batch',400,revision=h,request_id='bad-two',records=[rec,dict(rec,value=1.25)])
            ok('failed batches untouched',revision()==h and admin('status')['total']==0)
            r=ai(x,'add',**first)
            i=r['result']['ids'][0]
            ev=ai(x,'evidence',id=i)['result']
            ok('exact candidate, provenance',ev['body']==rec['body'] and ev['value']==rec['value'] and ev['state']=='candidate'
               and ev['submission']['principal']==a['policy']['principal'] and ev['citation']==rec['source'])
            ok('no fact release',admin('detail',id=i)['support']['value'] is None)
            ai(y,'evidence',403,id=i)
            ai(y,'withdraw',403,id=i,reason='bad',revision=revision(),request_id='impersonation')
            ai(x,'add',409,**dict(first,record=dict(rec,body='other')))
            stop()
            boot()
            retry=ai(x,'add',**first)
            ok('restart, exact retry committed once',retry['result']['replayed'] and retry['revision']==r['revision'])
            short=grant('short',['read'],ttl=1)
            time.sleep(1.02)
            ai(short['credential'],'read',401,id=i)
            ok('expiry',not next(z for z in admin('owner.list')['grants'] if z['name']=='short')['active'])
            revision1=revision()
            ai(x,'revise',400,id=i,request_id='broken',revision=revision1,value='',source='station',body='sample',reason='erratum')
            ok('failed revise rollback',revision1==revision() and ai(x,'read',id=i)['result']['state']=='candidate')
            j=ai(x,'revise',id=i,request_id='fix',revision=revision1,value='红色',body='second',source='sheet',reason='correction')['result']['id']
            ai(x,'verify',id=j,request_id='please',revision=revision(),reason='owner check')
            ok('verification request only',admin('owner.list')['requests'][0]['id']==j and ai(x,'read',id=j)['result']['state']=='candidate')
            ai(x,'withdraw',id=j,request_id='withdraw',revision=revision(),reason='wrong')
            hist=ai(x,'history',id=j)['result']['rows']
            ok('logical withdrawal and previous link',hist[0]['previous']==i and len(hist)==2 and all(z['state']=='withdrawn' for z in hist))
            ok('retains withdrawn original',ai(x,'evidence',id=i)['result']['body']==rec['body'])
            old=write('add',entity='档案',relation='标签',value='secret2',body='hidden',kind='memory',src='human')['id']
            ai(x,'read',404,id=old)
            ok('search scope',not ai(y,'search',text='secret2')['result']['rows'])
            for n,color in enumerate(['蓝色','红色']):
                tag='lab'+str(n)
                checked=write('add',entity='银杯',relation='颜色',value=color,body='raw '+tag,
                              src=tag,capture=tag,receipt=tag,checked=True)['id']
            ok('conflict',ai(x,'read',id=checked)['result']['state']=='conflict')
            ai(x,'withdraw',403,id=checked,reason='no',request_id='human',revision=revision())
            ok('dependencies',ai(x,'dependencies',id=checked)['result']['parents']==[])
            admin('owner.grant',name='extra',confirm=True,fail=True,ttl=0,actions=ops,kinds=['fact'],delegated=[checked])
            admin('owner.grant',name='extra',confirm=True,fail=True,ttl=0,actions=ops,kinds=['fact'],delegated=[old],confirm_delegation=True)
            delegate=grant('delegate',['revise'],delegated=[checked],confirm_delegation=True)['credential']
            changed=ai(delegate,'revise',revision=revision(),request_id='amend',id=checked,value='紫色',body='新观测',source='replacement',reason='incorrect')
            ok('individual delegation creates candidate',ai(x,'read',id=changed['result']['id'])['result']['state']=='candidate'
               and ai(x,'read',id=checked)['result']['state']=='withdrawn')
            ok('no automatic trust after revision',admin('ask',text='银杯是什么颜色？')['value']=='蓝色')
            ai(delegate,'withdraw',403,id=changed['result']['id'],revision=revision(),reason='no',request_id='blocked')
            h=revision()
            def race(n):
                return post('/agent',dict(protocol='SYN-AUTH/1',op='batch',revision=h,request_id='race'+str(n),
                    records=[rec,dict(rec,value='0003')]),dict(Authorization='Bearer '+x))
            with ThreadPoolExecutor(2) as pool:
                outcomes=list(pool.map(race,[1,2]))
            ok('two simultaneous writers, one stale refusal',sorted(z[0] for z in outcomes)==[200,409] and revision()[0]==h[0]+3)
            h=revision()
            with ThreadPoolExecutor(2) as pool:
                outcomes=list(pool.map(race,[3,3]))
            ok('concurrent retry, one receipt',sorted(z[1]['result']['replayed'] for z in outcomes)==[False,True] and revision()[0]==h[0]+3)
            bb=grant('second',['read'],**credentials(b))
            ai(y,'read',401,id=i)
            ai(bb['credential'],'search',403,text='red')
            admin('owner.revoke',confirm=True,**credentials(bb))
            ai(bb['credential'],'read',401,id=i)
            ok('rotated and revoked',admin('owner.list')['audit'][0]['result']=='unauthorized')
            admin('backup',fail=True)
            full=admin('backup',confirm=True)
            more=ai(x,'add',record=rec,request_id='last',revision=revision())['result']['ids'][0]
            delta=admin('backup',confirm=True,after=full['end'][0])
            head=revision()
            cycle('move','mirror')
            ai(x,'read',401,id=i)
            aa=grant('field',ops,**credentials(a))
            ok('rebound only after owner action',ai(aa['credential'],'read',id=more)['result']['state']=='candidate')
            cycle('restore','restored',source=delta['manifest'],pin=delta['manifest_sha256'])
            ai(aa['credential'],'status',401)
            ai(x,'status',401)
            ok('restore preserves audit, no automatic grants',head==revision() and not any(g['active'] for g in admin('owner.list')['grants']))
            last=grant('field',ops,**credentials(aa))['credential']
            ok('receipt replay after restore',ai(last,'add',**first)['result']['replayed'] and revision()==head)
            ok('exact evidence after restore',ai(last,'evidence',id=i)['result']==ev|dict(retired=hist[1]['retired'],state='withdrawn'))
            stop()
            home=base/'fresh-install'
            boot()
            cycle('restore','new-device',source=delta['manifest'],pin=delta['manifest_sha256'])
            ai(last,'status',401)
            prior=admin('owner.list')['grants']
            assert len(prior)==2 and all(g['detached'] and not g['actions'] for g in prior)
            prior.sort(key=lambda g:g['name']!='field')
            recovered=grant('field',ops,principal=prior[0]['principal'],rebind=True)['credential']
            ai(recovered,'withdraw',id=more,reason='after owner rebind',request_id='moved',revision=revision())
            ok('new home denies old credential and requires owner rebind',ai(recovered,'read',id=more)['result']['state']=='withdrawn')
            stop()
            print(json.dumps(dict(status='PASS',checks=checks),ensure_ascii=False))
        finally:
            if proc.poll() is None:proc.terminate();proc.wait(timeout=6)
if __name__=='__main__':run(Path(sys.argv[1]).resolve() if len(sys.argv)>1 else None)

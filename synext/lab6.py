"""Interactive research example, ephemeral and isolated from real operator data."""
import tempfile
from pathlib import Path
from .prototype import Library
from .book import entry
from .review6 import inspect,COMMON
from . import stable,sha

def demonstration():
    with tempfile.TemporaryDirectory() as directory,Library(Path(directory)/'mock.db','private-lab') as lib:
        b=lib.b
        def write(op,**d):return lib.command(dict(op=op,revision=b.head(),**d))
        def manifest(uid,i,g,root):
            d=dict(scope=b.scope,source=uid,generation=g,records=[entry(b,i,root)])
            write('book',manifest=d,digest=sha(stable(d)))
        def record(uid):
            return write('add',entity='组装灯',aliases=['test lamp'],relation='颜色',value='蓝色',body='模拟读数 '+uid,
                         checked=True,uid=uid,src=uid,capture=uid,receipt=uid)['id']
        log=[]
        def status(title):
            a=lib.command(dict(op='ask',text='What colour is test lamp?'))
            log.append(dict(title=title,value=a['value'],evidence=a['evidence_ids'],groups=a['independent'],revision=b.head()[0]))
        a=record('A')
        d=record('B')
        manifest('A',a,1,'shared')
        manifest('B',d,1,'shared')
        status('两个编号被登记在同一观测下')
        write('retract',id=a,reason='模拟错误')
        status('撤回 A，B 因同源暂停')
        manifest('B',d,2,'separate')
        status('B 的台账改号，等待独立复核')
        info=inspect(b,'B')
        form={k:info[k] for k in COMMON if k in info}|dict(channel='third',reviewer='lab6',ticket='demo6',
            action='split',peer_uid='A',old_root='shared',reason='模拟纸本复核')
        digest=sha(stable(form))
        change=lib.command(dict(op='preview_review',record=form,digest=digest))
        write('adjudicate',record=form,digest=digest)
        status('复核确认误合并，只有 B 恢复')
        def measure(m,x,part):
            uid=f'lab-{m}-{x}'
            return dict(series='g2',model='sensor',mode=m,x=x,y='high' if x>=[50,70][m] else 'low',
                       partition=part,src=uid,capture=uid,receipt=uid,checked=True)
        items=[measure(m,x,part) for part,sets in [('train',[[47,60],[60,79]]),('verify',[[49,50],[69,70]])]
               for m,values in enumerate(sets) for x in values]
        v=write('grid_batch',items=items)['models'][0]
        fix=write('grid_batch',items=[measure(m,x,t) for m,x,t in v['request'] if t=='train'])['models'][0]
        answers=[lib.command(dict(op='grid_predict',series='g2',mode=m,x=60))['value'] for m in (0,1)]
        return dict(steps=log,preview=change,initial=v,rechecked=fix,answers=answers,simulated=True)


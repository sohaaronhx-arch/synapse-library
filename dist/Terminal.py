"""Optional interactive CLI, same database, no network listener."""
import json,sys,os,argparse
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().with_name('Synapse.pyz')))
from synext.desk import Host
from synext.walk import STEPS
from synext.prototype import MUTATIONS
def show(r):
    if 'value' in r:
        print('回答',r['value'] if r['value'] is not None else '暂停或未核实',
              ' 状态',r.get('status','规则'), ' 证据', r.get('evidence_ids',[]))
        if r.get('learning'):print(r['learning'])
    elif 'rows' in r:
        for x in r['rows']:print('#'+str(x['id']),x['state'],x['label'],x['p'],x['v'],x['src'])
    else:print(json.dumps(r,ensure_ascii=False,indent=2))
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--home',type=Path,default=Path.home()/'SynapseLibrary')
    ap.add_argument('--demo',action='store_true')
    a=ap.parse_args()
    from synext.desk import ManagedHost
    import tempfile
    temp=tempfile.TemporaryDirectory() if a.demo else None
    h=Host(temp.name) if temp else ManagedHost(a.home)
    if not temp:
        info=h.call(dict(op='life.status'))
        if not info['active']:raise SystemExit('请先在图形工作台的知识迁移中心选择图书馆。')
        epoch=info['epoch']
        print('当前库',info['active']['path'],info['active']['instance'])
    ws='library'
    focus=None
    def do(op,**kw):
        if temp:return h.call(dict(op=op,workspace=ws,revision=h.select(ws).b.head(),**kw))
        rev=h.call(dict(op='status',epoch=epoch))['revision']
        return h.call(dict(op=op,workspace=ws,revision=rev,epoch=epoch,**kw))
    try:
        if a.demo:
            ws=do('new_tour')['workspace']
            for i,(title,_) in enumerate(STEPS):
                print(i+1,title)
                show(do('next')['result'])
            print('临时演示工作区，退出后清除',ws)
            return
        print('本机外置图书馆 · 输入问题后回车。/help 查看命令，/exit 退出。')
        print('目录',h.folder)
        while True:
            try:
                s=input('> ').strip()
                if not s:continue
                if s=='/exit':break
                if s=='/help':
                    print('/add 添加记录   /list 关键词   /read 编号   /retract 编号   /replace 编号')
                    print('/sample 录入台架样本   /predict A1 73   /backup 0   /status   /two 问题')
                    print('/use 工作区名   /clear 清除指代。演示库只读。')
                    continue
                cmd,_,arg=s.partition(' ')
                if cmd=='/use':
                    h.select(arg);ws=arg;focus=None;print('工作区',ws);continue
                if cmd=='/clear':focus=None;continue
                if cmd in ('/add','/replace'):
                    d={}
                    if cmd=='/add':
                        d.update(entity=input('对象名 > '),aliases=[v.strip() for v in input('别名，英文逗号分隔 > ').split(',') if v.strip()],
                            kind=input('分类 fact / document / memory / experience，默认 fact > ') or 'fact',relation=input('属性 > '))
                    else:d.update(id=int(arg),reason=input('纠正原因 > '))
                    d.update(value=input('取值 > '),src=input('来源 > '),body=input('原始记录 > '),
                        capture=input('采集编号 > '),receipt=input('独立核对的台账编号 > '),
                        checked=input('确认核实过原始材料？输入 y 确认 > ').lower()=='y')
                    response=do(cmd[1:],**d)
                elif cmd=='/list':response=do('list',text=arg)
                elif cmd=='/status':response=do('status')
                elif cmd=='/read':response=do('detail',id=int(arg))
                elif cmd=='/retract':response=do('retract',id=int(arg),reason=input('确认撤回请填写原因，回车取消 > '))
                elif cmd=='/backup':response=do('backup',mode='compact',after=int(arg or 0))
                elif cmd=='/sample':
                    response=do('sample',line=input('读数原文 > '),src=input('来源 > '),capture=input('采集编号 > '),
                        partition=input('用途 train / verify > '),checked=input('已人工核对？y > ').lower()=='y')
                elif cmd=='/predict':
                    name,x=arg.split()
                    response=do('predict',series=name,x=int(x))
                else:
                    response=do('ask',text=arg if cmd=='/two' else s,focus=focus,minimum=2 if cmd=='/two' else 1)
                    focus=response['focus']
                show(response)
            except (KeyError,TypeError,ValueError,PermissionError) as exc:print('未完成',exc)
            except (EOFError,KeyboardInterrupt):break
    finally:h.close()
if __name__=='__main__':main()

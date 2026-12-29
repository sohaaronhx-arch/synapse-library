"""Guided tour uses the same operator and rule path. It is only enabled in a fresh demo file."""
from .prototype import *
from .study import predict

STEPS=[
('记录新说法','录入「青瓷碗是蓝色的」。未核实的候选不能支持回答。'),
('核对原始记录','模拟查阅台账 A01，用英文查询刚才的中文记录。'),
('识别同源译文','为 A01 添加英文译文，再要求两组证据。'),
('独立复测','加入另一份蓝色观测 B01。检查两组证据能否放行。'),
('出现矛盾','引入一份写成红色的观测。三份材料中有冲突，不能靠多数表决。'),
('纠正录入错误','撤销错误样本并记录复核版本，保留原始履历。'),
('暂停相关证据','暂停提供蓝色证据的三个来源，观察同源译文是否随之停用。'),
('重新核实','复核来源 A 后再问同一个问题，检查能否恢复回答。'),
('发现规则反例','从台架训练样本归纳阈值，用另一组样本检查边界。'),
('修正规则','补充边界附近的数据，重新归纳并预测未见的输入 73。'),
('撤回关键样本','撤回验证读数 49，检查依赖这份证据的预测。'),
('补证与持久化','用另一台仪器补足读数。生成备份，重启后可回到演示库继续检查。')]
def tourstep(lab,n):
    b=lab.b
    def send(op,**kw):
        return lab.command(dict(op=op,revision=b.head(),**kw))
    def datum(src,value):
        return dict(entity='青瓷碗',aliases=['celadon bowl'],relation='颜色',value=value,src=src,
                capture=src+'01',receipt=src+'01',checked=True,body='台架 '+src+'，原始色卡读数 '+value)
    def row(src):
        return b.db.execute("SELECT id FROM item WHERE src=? AND retired IS NULL AND grade!='candidate'",(src,)).fetchone()[0]
    def samples(xs,ys,tag=''):
        items=[]
        for k,nums in [('train',xs),('verify',ys)]:
            for x in nums:
                src=k+tag+str(x)
                items.append(dict(op='sample',line='Rig A1 input=%d signal=%s'%(x,'low' if x<50 else 'high'),
                         src=src,capture='rig-'+src,checked=True,partition=k))
        return send('batch',items=items)
    if n==0:
        send('add',**(datum('A','蓝色')|dict(checked=False)))
    elif n==1:
        id=b.db.execute("SELECT id FROM item WHERE src='A' AND grade='candidate'").fetchone()[0]
        send('check',id=id,**datum('A','蓝色'))
    elif n==2:send('cite',id=row('A'),mode='translation',src='press',wording='blue',body='The bowl is blue.')
    elif n==3:send('add',**datum('B','blue'))
    elif n==4:send('add',**datum('C','红色'))
    elif n==5:send('replace',id=row('C'),reason='录入错误',**datum('D','蓝色'))
    elif n==6:
        for src in ('A','B','D'):send('station',src=src,hold=True,reason='现场复核')
    elif n==7:send('station',src='A',hold=False,reason='已查阅 A01')
    elif n==8:r=samples([2,47,60,74],[1,49,50,99])
    elif n==9:r=samples([48,51],[])
    elif n==10:r=send('retract',id=row('verify49'),reason='校准问题')
    elif n==11:r=samples([],[49],'new')
    else:raise ValueError('演示已完成')
    if n<8:
        question=('What tint is the celadon bowl?' if n in (1,3,5) else '青瓷碗是什么颜色？')
        out=send('ask',text=question,minimum=2 if n in (2,3) else 1)
        out['question']=question
    else:
        out=send('predict',series='A1',x=73)
        out['learning']=r['learning']
        out['question']='A1 · 输入 73'
        if n==11:out['backup']=send('backup')
    return out

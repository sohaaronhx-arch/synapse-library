"""Source grouping. Similarity is a review hint, never an attestation."""
import re
from .terms import norm,tokens

# Restricted experiment, not a general translation model.
SUBS={'台灯':'lamp','檯燈':'lamp','灯罩':'shade','燈罩':'shade','灯笼':'lantern','燈籠':'lantern',
      '蓝色':'blue','藍色':'blue','青色':'cyan','玻璃':'glass','仓库':'warehouse','倉庫':'warehouse',
      '北区':'north','北區':'north','藏青':'navy','深蓝色':'navy','调查':'survey',
      '靛蓝':'indigo','检验':'inspection','检查':'inspection','颜色':'color','顏色':'color',
      'colour':'color','hue':'color','checked':'inspection','inspected':'inspection',
      'reports':'report','记录':'report','紀錄':'report','报告':'report','報告':'report',
      '样本':'sample','樣本':'sample','批次':'batch','批号':'batch','号':'','显示':'',
      '的是':'','为':'','為':'','是':'','的':'','了':''}
STOP={'is','was','a','an','in','at','on','the','it','of','has','as','from','to','be','and'}

_CJK=tuple(k for k in sorted(SUBS,key=len,reverse=True) if ord(k[0])>127)

def signature(s):
    s=norm(s[:2048])
    if not s.isascii():
        for k in _CJK:
            if k in s:s=s.replace(k,' '+SUBS[k]+' ')
    return frozenset(SUBS.get(w,w) for w in tokens(s) if w not in STOP)


def cluster(records):
    """Conservative count for one slot. No independence credit for unattributed support."""
    n=len(records)
    parent=list(range(n))
    reasons=[]
    def find(i):
        while i!=parent[i]:
            parent[i]=parent[parent[i]]
            i=parent[i]
        return i
    def link(a,b,label):
        x,y=find(a),find(b)
        if x!=y:
            parent[max(x,y)]=min(x,y)
            reasons.append([records[a]['id'],records[b]['id'],label])
    table={}
    for i,r in enumerate(records):
        for k in ('src','digest','root'):
            if r.get(k):
                first=table.setdefault((k,r[k]),i)
                if first!=i:
                    link(first,i,k)
        for prev in r.get('copies',[]):
            first=table.setdefault(('ancestor',prev),i)
            if first!=i:
                link(first,i,'citation')
    if n<=64:
        for i,r in enumerate(records):
            for j in range(i):
                if find(i)==find(j):
                    continue
                a,b=r['sig'],records[j]['sig']
                if len(a & b)>=4 and len(a & b)/len(a | b)>=.74:
                    link(i,j,'review:similar')
    confirmed={find(i) for i,r in enumerate(records) if r['root'] and r['primary']}
    return dict(groups=len({find(i) for i in range(n)}),independent=len(confirmed) if n<=64 else 0,
                group_links=reasons,review_limit=n>64,
                untraced=sum(not r['root'] for r in records))

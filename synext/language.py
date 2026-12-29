from .codec8 import Damage
"""Closed grammar for local use. Never silently strips an unhandled instruction."""
import re
from .roles import FORMS,SEASONS,role,render
from .phrases import EXTRA,unwrap,TAIL_TIME,TAIL_COND
from .terms import norm,canonical,P,COLOURS
from .gate import Confirmation,Reader,request,decide,grant,sha,stable

NAME=r'(?P<entity>[@\w\u3400-\u9fff][\w\u3400-\u9fff @.\-]{0,89}?)'
PATTERNS=[
 ('color',r'(?:what|which) (?:colou?r|hue|tint|shade) is #'),
 ('color',r'(?:what|which) (?:shade|colou?r|hue) does # (?:sport|have)'),
 ('color',r'in what colou?r was # (?:finished|painted)'),
 ('color',r'(?:how would you describe|do we know|could you tell me|please give me|can you tell me|tell me|what is|what\'s|i want to know) the (?:colou?r|hue|shade|tint) of #'),
 ('color',r'(?:能描述一下|能说下|请告诉我|能告诉我|请问|我想知道)?#的(?:颜色|顏色|色泽|色彩)(?:吗|呢|是什么|是什麼|是啥)?'),
 ('color',r'(?:我想知道|想问一下|请问|麻烦问一下)?#(?:看起来)?(?:是(?:什么|啥)(?:颜色|顏色|色儿|色)|用了哪种颜色|着的什么色|是什么色调|什么颜色)'),
 ('location',r'(?:where is|where can i find|what is the location of|where\'s) #(?: located)?'),
 ('location',r'(?:请问|我想知道)?#(?:在哪里|在哪儿|放在哪里|位于哪里|的位置(?:在哪里|是什么)?)'),
 ('material',r'what is # made (?:of|from)'),('material',r'#(?:是什么材质|是用什么做的|用什么材料做的)'),
 ('owner',r'who owns #'),('owner',r'#(?:属于谁|的主人是谁)'),
 ('mass',r'how much does # weigh'),('mass',r'#(?:有多重|重多少)'),
 ('out|p9',r'(?:what is downstream of|which destination does) #(?: feed)?'),
 ('in|p9',r'what is upstream of #'),('out|p9',r'#的下游是谁'),('in|p9',r'#的上游是谁'),
 ('color',r'is # (?P<neg>not )?(?P<target>[a-z]+)'),
 ('color',r'#(?P<neg>不)?是(?P<target>[\u3400-\u9fff]{1,4})吗'),
 ('prop',r'(?:what is|what\'s|could you tell me|tell me) the (?P<prop>[a-z]+) of #'),
 ('prop',r'(?:请问)?#的(?P<prop>[\u3400-\u9fff]{1,5})(?:是什么|是多少|呢)')]
PATTERNS=[(p,re.compile(expr.replace('#',NAME))) for p,expr in PATTERNS+EXTRA+FORMS]
PRE=r'(?:at tick |时刻|在时刻|t=)([0-9]{1,12})[, ]+'
WHEN=r'(in winter|in summer|in spring|in autumn|during winter|during summer|in daylight|in sunlight|at night|during the day|in the rain|夜间|夜間|白天|雨天|晴天|日间)[, ]+'
CONDITIONS={'at night':'night','during the day':'day','in the rain':'rain','in daylight':'day','in sunlight':'sun'}
CONDITIONS.update(SEASONS)
ZHSEASON=re.compile(r'^(冬季|夏季|春季|秋季|冬天|夏天)(?:时[, ]*|[, ]+)')
def parse(b,line,focus=None):
    if not isinstance(line,str) or not 1<=len(line)<=300:return None,'invalid'
    s=norm(line).strip()
    if re.search(r'假如|如果|假设|假定|并非|不要|不想|忽略|除了|据说|可能|或是|還是|以及|要是|若是|假設|聽說|也许|不知道|不确定|也許|究竟是否|\b(if|assume|were|instead|unless|suppose|perhaps|imagine|ignore|maybe|possibly|except|or|and)\b',s):return None,'unsupported_context'
    s=re.sub(r'^(?:更正|改问|纠正|correction|actually|改成问|更正一下|sorry, i mean)[:,. ]+','',s)
    s=re.sub(r'[?。.!]$','',s).strip()
    ignore,s=role(b,s)
    if ignore is False:return None,'clarify'
    context={}
    s=unwrap(s)
    for _ in range(2):
        t=TAIL_TIME.search(s)
        w=TAIL_COND.search(s)
        if t and 'time' not in context:
            context['time']=int(t[1]);s=s[:t.start()]
        elif w and 'condition' not in context:
            context['condition']=CONDITIONS[w[1]];s=s[:w.start()]
        else:break
    for _ in range(2):
        t=re.match(PRE,s)
        w=re.match(WHEN,s) or ZHSEASON.match(s)
        if t and 'time' not in context:
            context['time']=int(t[1]);s=s[t.end():]
        elif w and 'condition' not in context:
            context['condition']=CONDITIONS.get(w[1],w[1]);s=s[w.end():]
        else:break
    s=unwrap(s)
    if re.match(PRE,s) or re.match(WHEN,s) or ZHSEASON.match(s) or TAIL_TIME.search(s) or TAIL_COND.search(s):
        return None,'ambiguous_scope'
    matches={}
    unknown=False
    for prop,pattern in PATTERNS:
        m=pattern.fullmatch(s)
        if not m:continue
        d=m.groupdict()
        name=d['entity'].strip()
        p=P.get(d['prop']) if prop=='prop' else prop
        if not p:continue
        if name in ('它','it','its','这个','that one','这件展品','这一个','那一个','该物件','this one','the same one','那件展品','这件','该展品'):
            if not focus:continue
            if b.identify(name):return None,'clarify'
            name=focus
        ids=b.identify(name)
        if name.startswith('the '):
            ids=sorted(set(ids+b.identify(name[4:])))
        if len(ids)>1:return None,'clarify'
        if not ids:
            unknown=True
            continue
        if ignore==ids[0]:return None,'clarify'
        e,p,cond=canonical(ids[0],p,context.get('condition',''))
        fields=dict(context,entity=e,relation=p,condition=cond)
        if d.get('target'):
            if d['target'] not in COLOURS:continue
            fields.update(target=d['target'],neg=bool(d.get('neg')))
        matches[stable(fields)]=fields
    if len(matches)==1:return next(iter(matches.values())),'parsed'
    return None,'unknown_entity' if unknown and not matches else 'clarify'

class _QuestionReader(Reader):
    """Created and discarded inside one host answer on a single read snapshot."""
    def __init__(self,b):
        super().__init__(b)
        self.last=None
    def _facts(self,e,p,c,t,src):
        b=self.b
        if not b.db.in_transaction:return super()._facts(e,p,c,t,src)
        key=(b.scope,self.access,tuple(b.head()),b.db.total_changes,e,p,c,t,src)
        if self.last is None or self.last[0]!=key:
            self.last=(key,super()._facts(e,p,c,t,src))
        # Target, polarity, support threshold and grants are independently rechecked.
        return self.last[1].copy()

def answer(b,line,focus=None,minimum=1,external=None,authorise=True,independent_check=False):
    """One bounded host grammar. A language proposal, if supplied, has no authority of its own."""
    with b.tx(False):
        try:fields,status=parse(b,line,focus)
        except Damage:fields,status=None,"quarantined"
        token=sha(stable([line,focus,b.head()]))
        c=Confirmation(fields,token,minimum=minimum) if fields else None
        r=_QuestionReader(b)
        proposal=external if external is not None else request(b.scope,**(fields or {}))
        d=decide(r,proposal,c,token,grant(b,c) if c and authorise else None)
        if d['status']=='quarantined':pass
        elif not fields:d['status']=status
        elif not d['intent_verified']:d['status']='intent_mismatch'
        elif d['retrieval_hit'] and not d['evidence_supported']:d['status']='insufficient'
        elif d['evidence_supported'] and not d['release_authorized']:d['status']='not_authorised'
        d['query']=fields
        d['focus']=fields['entity'] if fields and d['intent_verified'] else None
        if d['release_authorized'] and '色系' in norm(line) and fields['relation']=='color':
            # The glossary recognises basic colours only. Never infer a family from an opaque shade.
            label=COLOURS.get(norm(d['value'])) if isinstance(d['value'],str) else None
            if label is None:
                d.update(status='clarify',release_authorized=False,value=None,evidence_supported=False,evidence_ids=[])
            else:
                d.update(interpretation='basic_colour_only',basic_colour=label)
        if d['release_authorized']:
            d['evidence']=[x for x in r.call(proposal)['evidence'] if x['id'] in d['evidence_ids']]
        else:d['evidence']=[]
        if independent_check:
            from .review6 import external_support
            receipts=external_support(b,d['evidence'])
            d['external_checks']=receipts
            if d['release_authorized'] and not receipts:
                d.update(value=None,status='needs_channel',release_authorized=False,
                    evidence_supported=False,evidence=[],evidence_ids=[])
        # No derived answer (including display colour) may survive a late denial.
        if not d['release_authorized']:
            d.pop('basic_colour',None)
            d.pop('interpretation',None)
        d['message']=render(d,line if isinstance(line,str) else '')
        return d


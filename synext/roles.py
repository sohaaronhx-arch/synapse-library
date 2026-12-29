"""Bounded role grammar for a named catalogue. Keep the excluded entity separate."""
import re
from .terms import norm
SEASONS={'in winter':'winter','in summer':'summer','during winter':'winter','during summer':'summer',
         'in spring':'spring','in autumn':'autumn','冬季':'winter','冬天':'winter','夏季':'summer',
         '夏天':'summer','春季':'spring','秋季':'autumn'}
FORMS=[
 ('out|p37',r'(?:which|what) (?:official )?language (?:is (?:spoken|used|official) in|is official for) #'),
 ('out|p37',r'(?:the )?official language of #'),
 ('out|p37',r'(?:which|what) (?:official )?language (?:does # (?:use|speak|recognise))'),
 ('out|p38',r'(?:which|what) (?:official )?currency does # (?:use|accept)'),
 ('out|p38',r'(?:which|what) currency is (?:used|accepted) in #'),
 ('out|p38',r'(?:the )?(?:official )?currency of #'),
 ('out|p37',r'#(?:使用|用|说|採用|采用)(?:什么|哪种|哪一种|哪门)(?:官方)?(?:语言|語言)'),
 ('out|p38',r'#(?:使用|用|採用|采用|流通)(?:什么|哪种|哪一种)(?:货币|貨幣|币种)'),
 ('out|p37',r'#的(?:官方语言|官方語言)(?:是什么|是什麼|是哪种|呢|吗)?'),
 ('out|p38',r'#的(?:货币|货幣|貨幣|币种)(?:是什么|是哪种|呢|吗)?'),
 ('location',r'#(?:搁|擱|摆|放)(?:在)?(?:哪儿|哪里|哪裡|哪|何处)(?:了|呢|呀)?'),
 ('color',r'#(?:涂|漆|刷)(?:了|上了)(?:哪种|什么)(?:颜色|色)'),
 ('color',r'how # is colou?red'),
 ('color',r'what colou?r was applied to #')]
CONTRAST=re.compile(r'^(?:unlike |as opposed to |not asking about |不是问|不问|与)([^,?]+?)(?:不同)?,\s*(?:我要问|我问的是|改问|请问)?(.+)$')
def role(b,s):
    m=CONTRAST.fullmatch(s)
    if not m:return None,s
    # Accept one identifiable foil only. Neither role is inferred by order of mention.
    if s.startswith('与') and '不同,' not in s:return False,s
    others=b.identify(m[1].strip())
    if len(others)!=1:return False,s
    return others[0],m[2]
def render(d,line):
    en=not re.search(r'[\u3400-\u9fff]',line)
    if d['release_authorized']:
        q=d['query']
        v=d['value']
        if type(v)==bool:return ('Yes.' if v else 'No.') if en else ('是。' if v else '否。')
        label={'out|p37':('Language','语言'),'out|p38':('Currency','货币'),'color':('Colour','颜色'),
           'owner':('Owner','所有者'),'material':('Material','材质'),'location':('Location','位置'),
           'out|p9':('Downstream','下游'),'in|p9':('Upstream','上游')}.get(q['relation'],(q['relation'],)*2)[not en]
        qual=' · '.join(str(w) for w in (q.get('condition'),('t='+str(q['time'])) if 'time' in q else None) if w)
        return label+(' ('+qual+')' if qual else '')+' · '+str(v)
    reason=d['status']
    if reason in ('insufficient','needs_channel'):
        return 'Please supply an independent observation.' if en else '独立证据不足，请补充另一份核实记录。'
    if reason in ('conflict','not_authorised'):
        return 'Please review the evidence before release.' if en else '当前无法放行，请先复核证据和权限。'
    if reason=='unknown' and d['query']:
        return 'Please check the condition, time and supporting record.' if en else '该条件或时间下尚无依据，请核对记录。'
    return 'Please specify the target, property and condition.' if en else '请明确要问的对象、属性和适用条件。'


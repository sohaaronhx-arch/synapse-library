"""Narrow, fail-closed handoff from a semantic parser. No writes and no code evaluation."""
from .terms import canonical
from .values import compare
from .block import valid_text,tick

KEYS={'scope','op','e','p','cond','t','source','target','neg','lang'}


def bound_query(b,msg):
    empty=dict(value=None,evidence=[],execution_permission=False,persistent_write=False)
    if msg.get('scope')!=b.scope:
        return dict(empty,status='denied')
    lang=msg.get('lang','zh')
    invalid=dict(empty,status='clarify',answer='Please clarify.' if lang=='en' else '请补充查询条件。')
    if (set(msg)-KEYS or msg.get('op')!='query' or lang not in ('en','zh') or
        type(msg.get('neg',False)) is not bool or ('neg' in msg and 'target' not in msg)):
        return invalid
    try:
        for key in ('source','target'):
            if key in msg:
                valid_text(msg[key])
        if 'cond' in msg and msg['cond']!='':
            valid_text(msg['cond'])
        e,p,c=canonical(valid_text(msg['e']),valid_text(msg['p']),msg.get('cond',''))
        with b.tx(False):
            t=tick(msg['t']) if 't' in msg else b.now
            r=b.resolve(e,p,c,t,source=msg.get('source'))
            if r['status']=='ok' and 'target' in msg:
                r['value']=compare(p,r['value'],msg['target'],msg.get('neg',False))
                if r['value'] is None:
                    return invalid
            if r['status']=='ok':
                v=r['value']
                if type(v) is bool:
                    answer=(('No.','Yes.') if lang=='en' else ('否。','是。'))[int(v)]
                else:
                    answer=(f'The recorded value for {e} ({p}) is {v}.' if lang=='en' else
                            f'记录中，{msg["e"]}的{msg["p"]}为{v}。')
            elif r['status']=='conflict':
                answer='The sources disagree.' if lang=='en' else '来源存在矛盾，暂时无法确定。'
            else:
                answer='Insufficient evidence.' if lang=='en' else '证据不足，暂时无法确定。'
            r.update(answer=answer,scope=b.scope,revision=b.head(),condition=c,t=t,
                     execution_permission=False,persistent_write=False)
            return r
    except (ValueError,KeyError,TypeError):
        return invalid

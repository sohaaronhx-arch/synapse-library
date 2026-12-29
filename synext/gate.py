"""Private host policy. Only Reader.call is exposed to the language process."""
from dataclasses import dataclass
import re
from .protocol import Reader,PROTOCOL,FIELDS
from .terms import canonical
from .values import key
from .block import stable,sha

def request(scope,**fields):
    return dict(protocol=PROTOCOL,op='fact',scope=scope,**fields)

@dataclass(frozen=True)
class Confirmation:
    # An independently confirmed form or a separate bounded interpreter.
    fields:dict
    dialogue:str
    mode:str='fact'
    minimum:int=1

@dataclass(frozen=True)
class Grant:
    scope:str
    dialogue:str
    head:tuple
    binding:str

def bound_fields(c):
    return sha(stable([c.fields,c.minimum,c.mode]))

def grant(block,confirmed):
    """Host-side decision only. Digest binds fields and is NOT a signature."""
    return Grant(block.scope,confirmed.dialogue,tuple(block.head()),bound_fields(confirmed))

def binding(b,q):
    ids=b.identify(q['entity'])
    if len(ids)!=1:
        return None
    e,p,c=canonical(ids[0],q['relation'],q.get('condition',''))
    target=key(p,q['target']) if 'target' in q else None
    return (e,p,c,q.get('time',b.now),q.get('source'),target,q.get('neg',False))

def decide(reader,proposal,confirmation,current_dialogue,permission=None):
    b=reader.b
    with b.tx(False):
        candidate=reader.call(proposal)
        has=candidate['answerable']
        out=dict(retrieval_hit=has,status=candidate['status'],knowledge_answerable=None,
                 intent_verified=False,evidence_supported=False,release_authorized=False,
                 value=None,revision=b.head(),evidence_ids=[],independent=candidate.get('independent',0))
        c=confirmation
        if (not isinstance(c,Confirmation) or c.mode!='fact' or not c.dialogue or
            c.dialogue!=current_dialogue or type(c.minimum)!=int or not 1<=c.minimum<=64 or
            not isinstance(c.fields,dict) or not set(c.fields)<=FIELDS['fact']-{'min_roots'}):
            return out
        exact=reader.call(request(b.scope,**c.fields,min_roots=c.minimum))
        out['knowledge_answerable']=exact['answerable']
        if exact['status'] in ('quarantined','invalid','unavailable','denied') or candidate['status'] in (
            'invalid','unavailable','stale','denied','unsupported','quarantined') or proposal.get('op')!='fact':
            return out
        try:
            q=binding(b,c.fields)
            match=q is not None and q==binding(b,proposal)
        except (ValueError,KeyError,TypeError,AttributeError):
            return out
        out['intent_verified']=match
        if match and has and exact['answerable']:
            proof=[a for a in candidate['evidence'] if a['trace']['verified']]
            ids=[a['id'] for a in proof]
            support=(bool(proof) and ids==[a['id'] for a in exact['evidence'] if a['trace']['verified']]
                     and exact['value']==candidate['value'] and candidate['independent']>=c.minimum
                     and all(a['lo']<=exact['time'] and (a['hi'] is None or exact['time']<a['hi']) for a in proof))
            out.update(evidence_supported=support,evidence_ids=ids if support else [])
            if support and permission==Grant(b.scope,current_dialogue,tuple(out['revision']),bound_fields(c)):
                out.update(release_authorized=True,value=exact['value'])
        return out

def controlled(line,dialogue,focus=None):
    """Two narrow bilingual grammars, no guessing with substring matches."""
    label=r'(@[a-z0-9.-]+|[a-zA-Z0-9]+|展品[0-9]+|它)'
    patterns=[
        (r'what (?:colou?r|hue) is '+label+r'\?', 'color'),
        (r'(?:could you tell me|please give me) the (?:colou?r|hue) of '+label+r'\?', 'color'),
        (r'(?:我想知道|请问)'+label+r'(?:看起来)?是什么颜色[。?？]', 'color'),
        (r'where is '+label+r'\?', 'location'),
        (label+r'是什么颜色[?？]','color'),(label+r'在哪里[?？]','location'),
        (label+r'的颜色是什[么麼][?？]','color')]
    for pat,p in patterns:
        m=re.fullmatch(pat,line.strip(),re.I)
        if m:
            name=m[1]
            if name.casefold() in ('it','它'):
                if not focus:
                    return None
                name=focus
            return Confirmation(dict(entity=name,relation=p),dialogue)
    return None


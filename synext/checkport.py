"""External check only. No capability to grant, write or repair an external candidate."""
from .language import answer
from .protocol import reply,PROTOCOL

def check(b,msg):
    def deny(s):
        r=reply(s,revision=b.head())
        r.update(protocol='SYN-KQ-CHECK/1',binding_matches=False,evidence_matches=False,retrieval_hit=False)
        return r
    with b.tx(False):
        if msg.get('scope')!=b.scope:return deny('denied')
        if msg.get('revision')!=b.head():return deny('stale')
        if set(msg)-{'protocol','scope','revision','text','focus','proposal','minimum'}:return deny('invalid')
        m=msg.get('minimum',1)
        if type(m)!=int or m not in (1,2):return deny('invalid')
        if not isinstance(msg.get('text'),str) or not 1<=len(msg['text'])<=300:return deny('invalid')
        if 'focus' in msg and msg['focus'] is not None and (not isinstance(msg['focus'],str) or len(msg['focus'])>250):
            return deny('invalid')
        q=msg.get('proposal')
        if (not isinstance(q,dict) or q.get('protocol')!=PROTOCOL or q.get('op')!='fact'
           or q.get('scope')!=b.scope or q.get('revision')!=b.head()):return deny('invalid')
        d=answer(b,msg['text'],msg.get('focus'),m,q,authorise=False)
        return dict(protocol='SYN-KQ-CHECK/1',status='aligned' if d['evidence_supported'] else d['status'],
               scope=b.scope,revision=b.head(),binding_matches=d['intent_verified'],
               retrieval_hit=d['retrieval_hit'],evidence_matches=d['evidence_supported'],
               evidence_ids=d['evidence_ids'],intent_verified=False,release_authorized=False,value=None,
               persistent_write=False,execution_permission=False)


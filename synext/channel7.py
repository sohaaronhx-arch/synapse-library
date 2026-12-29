"""A host-created, file-bound, read-only session. Keep the Python object and raw file in the host."""
import re
from . import Block
from .protocol import Reader
from .checkport import check
VERSION='SYN-PORT/2'
class Session:
    def __init__(self,path,scope,consumer,policy='binding'):
        if not isinstance(consumer,str) or not re.fullmatch(r'[\w.-]{1,48}',consumer):
            raise ValueError('invalid client')
        if policy not in ('binding','facts','search'):raise ValueError('invalid host policy')
        self.consumer,self.scope,self.policy=consumer,scope,policy
        self.b=Block(path,scope,readonly=True,cache_kib=512,hot_bytes=0)
        self.b.db.execute('PRAGMA query_only=ON')
    def __enter__(self):return self
    def __exit__(self,*a):self.b.close()
    def call(self,msg):
        b=self.b
        with b.tx(False):
            head=b.head()
            def reply(status,**kw):
                return dict(protocol=VERSION,status=status,consumer=self.consumer,scope=self.scope,
                    revision=head,persistent_write=False,execution_permission=False,release_authorized=False,**kw)
            if (not isinstance(msg,dict) or msg.get('scope')!=self.scope or msg.get('consumer')!=self.consumer):
                return reply('denied')
            if msg.get('protocol')!=VERSION:return reply('unsupported')
            if set(msg)=={'protocol','consumer','scope','op'} and msg['op']=='capabilities':
                return reply('ok',policy=self.policy,accepts=['SYN-KQ-CHECK/1']+([] if self.policy=='binding' else ['SYN-KQ/1']))
            if set(msg)-{'time_kind'}!={'protocol','consumer','scope','op','revision','query'} or msg.get('op')!='query':
                return reply('invalid')
            if msg.get('revision')!=head or type(msg['revision'][0])!=int:return reply('stale')
            q=msg['query']
            if not isinstance(q,dict) or q.get('scope')!=self.scope:return reply('denied')
            if q.get('revision')!=head or type(q['revision'][0])!=int:return reply('stale')
            proposal=q.get('proposal')
            timed='time' in q or (isinstance(proposal,dict) and 'time' in proposal)
            if timed and msg.get('time_kind')!='logical_tick':return reply('time_unverified')
            if not timed and 'time_kind' in msg:return reply('invalid')
            if q.get('protocol')=='SYN-KQ-CHECK/1':
                result=check(b,q)
            elif q.get('protocol')=='SYN-KQ/1' and self.policy!='binding':
                result=Reader(b,self.policy).call(q)
            else:return reply('denied')
            return reply(result['status'],result=result)


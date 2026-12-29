from .codec8 import Damage
"""SYN-KQ/1, one local JSON request per line. Only trusted hosts construct readers."""
import json
import sqlite3
from .terms import canonical, norm, tokens
from .values import compare,SCHEMA
from .block import valid_text,tick
from .reliability import slot

PROTOCOL='SYN-KQ/1'
FIELDS={
    'identify': {'entity'},
    'fact': {'entity','relation','condition','source','time','target','neg','min_roots'},
    'facts.search': {'text','limit','condition','source','time'},
    'documents.search': {'text','limit','condition','source','time'},
    'evidence.get': {'id','offset','limit','time'},
}
REQUIRED={'identify':('entity',),'fact':('entity','relation'),'facts.search':('text',),
          'documents.search':('text',),'evidence.get':('id','revision')}
COMMON={'protocol','scope','op','request_id','revision'}


def number(x,lo,hi):
    if type(x) is not int or not lo<=x<=hi:
        raise ValueError('out of range')
    return x


def strict_json(s):
    def pairs(row):
        d=dict(row)
        if len(d)!=len(row):
            raise ValueError('duplicate field')
        return d
    if len(s)>16384:
        raise ValueError('too long')
    return json.loads(s,object_pairs_hook=pairs)


def reply(status,**fields):
    data=dict(protocol=PROTOCOL,status=status,value=None,evidence=[],persistent_write=False,
              execution_permission=False,answerable=False,intent_verified=False,release_authorized=False)
    data.update(fields)
    return data


class Reader:
    def __init__(self,block,access='facts'):
        if access not in ('facts','search','full'):
            raise ValueError('invalid host policy')
        self.b=block
        self.access=access

    def call(self,m):
        if not isinstance(m,dict):
            return reply('invalid')
        req=m.get('request_id','')
        if not isinstance(req,str) or len(req)>80 or not req.isprintable() and req:
            return reply('invalid')
        def result(status,**args):
            return reply(status,request_id=req,**args)
        if m.get('scope')!=self.b.scope:
            return result('denied')
        if m.get('protocol')!=PROTOCOL:
            return result('unsupported')
        op=m.get('op')
        if not isinstance(op,str) or op not in FIELDS:
            return result('denied')
        if (op=='evidence.get' and self.access!='full') or (op=='documents.search' and self.access=='facts'):
            return result('denied')
        if set(m)-COMMON-FIELDS[op] or any(x not in m for x in REQUIRED[op]):
            return result('invalid')
        try:
            for k in ('entity','relation','condition','source','text','target'):
                if k in m and not (k=='condition' and m[k]==''):
                    valid_text(m[k])
            if 'revision' in m:
                v=m['revision']
                if not isinstance(v,list) or len(v)!=2 or type(v[0]) is not int or not isinstance(v[1],str):
                    return result('invalid')
            with self.b.tx(False):
                h=self.b.head()
                if m.get('revision',h)!=h:
                    return result('stale',revision=h)
                t=tick(m.get('time',self.b.now))
                out=self._execute(m,op,t)
                out.update(request_id=req,revision=h,time=t,scope=self.b.scope)
                return out
        except Damage:return result("quarantined")
        except (ValueError,TypeError,IndexError,OverflowError,KeyError,AttributeError,RecursionError):
            return result('invalid')
        except (sqlite3.DatabaseError,RuntimeError):
            return result('unavailable')

    def _facts(self,e,p,c,t,src):
        return self.b.resolve(e,p,c,t,source=src)

    def _execute(self,m,op,t):
        if op=='evidence.get':
            return self._read(m,t)
        if op in ('facts.search','documents.search'):
            return self._search(m,t,'document' if op=='documents.search' else 'fact')
        if ('neg' in m and ('target' not in m or type(m['neg']) is not bool)):
            return reply('invalid')
        minimum=number(m.get('min_roots',0),0,64)
        ids=self.b.identify(m['entity'])
        if not ids:
            return reply('unknown')
        if len(ids)>1 or op=='identify':
            choices=[]
            for i in ids[:20]:
                r=self.b.db.execute('SELECT label,revision FROM entity WHERE e=?',(i,)).fetchone()
                choices.append(dict(entity=i,label=r[0] if r else i,registered=r[1] if r else None))
            return reply('clarify' if len(ids)>1 else 'identified',candidates=choices,truncated=len(ids)>20)
        e,p,c=canonical(ids[0],m['relation'],m.get('condition',''))
        r=self._facts(e,p,c,t,m.get('source'))
        status=r.pop('status')
        if status!='ok':
            return reply(status,**r)
        if r['independent']<minimum:
            return reply('insufficient',independent=r['independent'],required=minimum)
        if 'target' in m:
            v=compare(p,r['value'],m['target'],m.get('neg',False))
            if v is None:
                return reply('clarify')
            r['value']=v
        return reply('ok',answerable=True,condition=c,**r)

    def _read(self,m,t):
        i=number(m['id'],1,2**62-1)
        offset=number(m.get('offset',0),0,2_000_000)
        limit=number(m.get('limit',2048),1,8192)
        row=self.b.db.execute('SELECT * FROM item WHERE id=?',(i,)).fetchone()
        if not row:
            return reply('unavailable')
        e,p,c,k=slot(row)
        active=self.b._resolve((e,p,c,k),t,None,{},())
        ev=next((v for v in active['evidence'] if v['id']==i),None)
        if not ev:
            return reply('unavailable')
        payload=self.b.event(i,True)
        s=payload['body']
        if offset>len(s):
            return reply('invalid')
        return reply('evidence',entity=e,relation=p,kind=k,condition=c,evidence=[ev],
                     record=payload['data'],body=s[offset:offset+limit],offset=offset,
                     next_offset=offset+limit if offset+limit<len(s) else None,characters=len(s))

    def _search(self,m,t,kind):
        n=number(m.get('limit',8),1,20)
        terms=list(dict.fromkeys(tokens(m['text'],fts=True)))
        if not terms or len(terms)>128:
            return reply('invalid')
        expr=' OR '.join('"'+w+'"' for w in terms)
        cond=canonical('x','x',m.get('condition',''),kind)[2]
        src=m.get('source')
        sql=("SELECT a.* FROM lex JOIN item a ON a.id=lex.rowid WHERE lex MATCH ? "
             "AND a.retired IS NULL AND a.kind=? AND a.cond=? AND a.lo<=? AND (a.hi IS NULL OR a.hi>?) "
             "AND a.grade IN ('review','tested','exact') AND (? IS NULL OR a.src=?) "
             "ORDER BY bm25(lex),a.id LIMIT 201")
        if self.b.fts:
            rows=list(self.b.db.execute(sql,(expr,kind,cond,t,t,src,src)))
        else:
            rows=[]
            for row in self.b.db.execute(
                    "SELECT * FROM item WHERE retired IS NULL AND kind=? AND cond=? "
                    "AND lo<=? AND (hi IS NULL OR hi>?) AND grade IN ('review','tested','exact') "
                    "AND (? IS NULL OR src=?) ORDER BY id",(kind,cond,t,t,src,src)):
                if self.b._scan_match(row,terms):rows.append(row)
                if len(rows)>=201:break
        if kind=='fact':
            # Resolve a whole alias at query time so removing a name cannot leave stale index bindings.
            by_name=[]
            for e in self.b.identify(m['text'])[:20]:
                by_name.extend(self.b.db.execute(
                    "SELECT * FROM item WHERE e=? AND kind='fact' AND cond=? AND retired IS NULL "
                    "AND lo<=? AND (hi IS NULL OR hi>?) AND grade IN ('review','tested','exact') "
                    "AND (? IS NULL OR src=?) ORDER BY id LIMIT 201",(e,cond,t,t,src,src)))
            rows=by_name+rows
        hits=[]
        memo={}
        seen=set()
        for row in rows[:200]:
            s=slot(row)
            if s in seen:
                continue
            r=self.b._resolve(s,t,src,memo,())
            if r['status']!='ok' or not any(x['id']==row['id'] for x in r['evidence']):
                continue
            seen.add(s)
            hits.append(dict(entity=row['e'],relation=row['p'],kind=kind,condition=cond,
                             match_id=row['id'],evidence=r['evidence'],independent=r['independent']))
            if len(hits)>n:
                break
        return reply('matches' if hits else 'unknown',hits=hits[:n],
                     truncated=len(hits)>n or len(rows)>200)

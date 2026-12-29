"""Synthetic FTS integrity regression. No personal files."""
import tempfile,json,sqlite3
from pathlib import Path
from synext import Block,kcr8 as k
from synext.terms import tokens
from synext.recovery9 import audit,_same_fts
from synext.codec8 import Damage

def run():
    cases={}
    with tempfile.TemporaryDirectory() as t:
        d=Path(t)
        for name in ('clean','changed','omitted','extra','positions','doc','column','compact'):
            db=d/name
            with Block(db,'ix',create=True,fts=name!='compact') as a:
                terms=[]
                for i,body in enumerate(['alpha beta alpha','blue bird 上海测量 \U0002ebf0']):
                    j=a.put('test'+str(i),'title','value','source',body,kind='document')
                    terms.append(' '.join(tokens('test%d title  value '%i+body,fts=True)))
                pin=a.head()
                if name not in ('clean','compact'):
                    if name=='column':
                        a.db.execute('DROP TABLE lex')
                        a.db.execute("CREATE VIRTUAL TABLE lex USING fts5(alternate,content='')")
                        for i,text in enumerate(terms,1):a.db.execute('INSERT INTO lex(rowid,alternate) VALUES(?,?)',(i,text))
                    else:
                        for i,old in enumerate(terms):
                            if i and name!='doc':continue
                            alt={'changed':old.replace('alpha','gamma'),'omitted':old.rsplit(' ',1)[0],
                                 'extra':old+' unrelated','positions':old.replace('alpha beta alpha','beta alpha alpha'),
                                 'doc':terms[1-i]}[name]
                            a.db.execute("INSERT INTO lex(lex,rowid,terms) VALUES('delete',?,?)",(i+1,old))
                            a.db.execute('INSERT INTO lex(rowid,terms) VALUES(?,?)',(i+1,alt))
                    audit(a)
                    assert [r[0] for r in a.db.execute('SELECT rowid FROM lex')]==[1,2]
                a.advance(12)
            raw=k.sha_file(db)
            with Block(db,'ix',readonly=True) as b:
                for after in (0,pin[0]):
                    target=d/(name+str(after)+'.kcr')
                    try:r=k.backup(b,target,after)
                    except Damage as e:
                        assert '全文索引' in str(e) and not target.exists() and name not in ('compact','clean')
                        assert not b.db.execute("select 1 from sqlite_temp_master where name='syn_postings'").fetchone()
                        cases[name+str(after)]='blocked'
                    else:
                        assert name in ('compact','clean')
                        if not after:
                            out=d/(name+'-restored')
                            k.restore(out,'ix',[(target,r['root'],r['source_sha256'])],r['end'])
                            with Block(out,'ix',readonly=True) as c:
                                assert c.search('上海') and c.search('alpha') and c.search('\U0002ebf0')
                                assert c._stream()==b._stream()
                        cases[name+str(after)]='pass'
            assert k.sha_file(db)==raw
    return cases
if __name__=='__main__':
    if not __debug__:raise RuntimeError('assertions required')
    print(json.dumps(run()))

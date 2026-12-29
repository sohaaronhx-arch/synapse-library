"""Index staging applies only inside an unpublished, empty restore database."""
from pathlib import Path
DEFER=('copies','source','acquisition_digest','acquisition_key','name_rev','by_kind')
def audit(b):
    if b.db.execute('PRAGMA integrity_check').fetchone()[0]!='ok':raise ValueError('bad SQLite integrity')
    if b.db.execute('PRAGMA foreign_key_check').fetchone():raise ValueError('dangling reference')
    if b.fts:b.db.execute("INSERT INTO lex(lex) VALUES('integrity-check')")
def replay(b,sets):
    parts=list(sets)
    if not parts:raise ValueError('empty chain')
    # Only defer rebuildable indexes. Keep PK, unique constraints, foreign keys and triggers live.
    deferred={}
    if Path(parts[0][0]).stat().st_size>=4*1024**2 and b.head()[0]==0:
        with b.tx():
            for name in DEFER:
                sql=b.db.execute("SELECT sql FROM sqlite_master WHERE type='index' AND name=?",(name,)).fetchone()[0]
                deferred[name]=sql
                b.db.execute('DROP INDEX '+name)
    for source,digest in parts:b.import_trusted(source,digest)
    with b.tx():
        for name,sql in deferred.items():
            b.db.execute(sql)
            if b.db.execute("SELECT sql FROM sqlite_master WHERE name=?",(name,)).fetchone()[0]!=sql:raise ValueError('index mismatch')
        if b.db.execute('PRAGMA foreign_key_check').fetchone():raise ValueError('dangling reference')
        if b.fts:b.db.execute("INSERT INTO lex(lex) VALUES('integrity-check')")


# Tables which hold evidence, policy and their indexes. Keep ordering on the
# primary keys and compare one row at a time. Compressed journal bytes need
# not match between hosts, their decoded canonical stream must.
_PROJECTIONS={
    'item':'id','entity':'e','names':'alias,e','origins':'src','banned':'family',
    'edge':'child,parent','acquisition':'id','ancestry':'child,parent',
    'parent_obs':'child,parent','upstream':'capture,child','pending_link':'parent,child',
    'stations':'src','review':'id','books':'src','receipts':'src,uid',
    'labels6':'src,uid,root,expected','checks6':'id','dirty':'rev,item',
    'slots':'e,p,c,k','multi7':'e,p,c,k','counts7':'kind','clock':'t',
}

def _same_fts(src,copy):
    """CP012. Compare real postings. No CREATE or modification in main."""
    from .codec8 import Damage
    from contextlib import ExitStack, closing
    from itertools import zip_longest
    if not src.fts:return  # compact source has no postings to attest
    if not copy.fts:raise Damage('replay missing FTS5')
    with ExitStack() as stack:
        for db in (src.db,copy.db):
            db.execute('CREATE VIRTUAL TABLE temp.syn_postings USING fts5vocab(main,lex,instance)')
            stack.callback(db.execute,'DROP TABLE temp.syn_postings')
        for sql in ('SELECT rowid FROM main.lex ORDER BY rowid',
                    'SELECT term,doc,col,offset FROM temp.syn_postings ORDER BY term COLLATE BINARY,doc,col,offset'):
            with closing(src.db.execute(sql)) as a, closing(copy.db.execute(sql)) as b:
                for x,y in zip_longest(a,b):
                    if x!=y:raise Damage('全文索引与历史回放不一致。已阻止导出，请保留原库并用已验证备份恢复。')

def _same_projections(src,copy):
    from itertools import zip_longest
    from .codec8 import Damage
    def compare(sql,table):
        for l,r in zip_longest(src.db.execute(sql),copy.db.execute(sql)):
            if l!=r:raise Damage('replay projection mismatch: '+table)
    for table,order in _PROJECTIONS.items():
        compare(f'SELECT * FROM {table} ORDER BY {order}',table)
    has=[bool(x.db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='agent_receipts'").fetchone()) for x in (src,copy)]
    if has[0]!=has[1]:raise Damage('receipt projection missing')
    if has[0]:compare('SELECT * FROM agent_receipts ORDER BY principal,request','agent_receipts')
    if src.concepts:
        compare('SELECT * FROM concept ORDER BY term,id','concept')
        compare('SELECT * FROM freq ORDER BY term','freq')
    compare('SELECT digest FROM cold ORDER BY digest','cold')
    _same_fts(src,copy)

def checked_export(src,out,after):
    """One caller-held snapshot. Exercise the real importer before publication."""
    import hashlib
    from .block import Block
    from .codec8 import Damage
    if src.db.execute('PRAGMA integrity_check').fetchone()[0]!='ok':raise Damage('source integrity')
    if src.db.execute('PRAGMA foreign_key_check').fetchone():raise Damage('source foreign keys')
    parts=[]
    prior=out.with_name('baseline')
    with out.open('xb') as f:
        if after:
            before=hashlib.sha256()
            full=hashlib.sha256()
            with prior.open('xb') as old:
                sig=src._stream(after,f,baseline=(old,before,full))
            parts.append((prior,before.hexdigest()))
            expected=full.hexdigest()
        else:
            expected=sig=src._stream(after,f)
    parts.append((out,sig))
    with Block(out.with_name('trial.db'),src.scope,create=True,fts=src.fts,concepts=src.concepts) as rebuilt:
        if (rebuilt.fts,rebuilt.concepts)!=(src.fts,src.concepts):raise Damage('trial index configuration mismatch')
        replay(rebuilt,parts)
        if rebuilt.head()!=src.head():raise Damage('test restore endpoint')
        if rebuilt.db.execute('PRAGMA integrity_check').fetchone()[0]!='ok':raise Damage('test restore integrity')
        with rebuilt.tx(False):
            fmt='SYN-EXT-7' if src.binary else src.format
            if rebuilt._stream(wire_format=fmt)!=expected:raise Damage('test restore stream')
            if src.binary:_same_projections(src,rebuilt)
            elif src.fts:_same_fts(src,rebuilt)
    return sig

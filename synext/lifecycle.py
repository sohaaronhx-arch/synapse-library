"""Single-operator desktop routing. The only switch is a FULL-sync catalog transaction.
Local trusted paths only. No migration command is exposed on the model interface.
"""
from contextlib import contextmanager
from pathlib import Path
import hashlib,json,os,re,secrets,shutil,sqlite3,stat,tempfile,uuid
from . import Block,stable,kcr8 as k,__version__
from .block import FORMAT,ZERO
from .pages7 import private_dir,staged,flush_directory,vacant,Budget,PageView
from .codec8 import Damage
from .channel7 import Session

SCOPE='library'
PROFILE='SYN-LIBRARY/1'
PROTOCOL='SYN-MANAGED/1'
CHAIN='SYN-CHAIN/1'
HISTORIC={'SYN-EXT-4','SYN-EXT-6','SYN-EXT-7',FORMAT}
VERSIONS=dict(software=__version__,database=FORMAT,events='SYN-EXT-7',backup='KCR/1',
              chain=CHAIN,identity=PROFILE,agent=PROTOCOL,port='SYN-PORT/2',query='SYN-KQ/1',authorized='SYN-AUTH/1')
START=[0,ZERO]

def require(ok,msg):
    if not ok:raise ValueError(msg)

def safe(value):
    """Do not resolve links into other directories. No UNC, devices, relative or parent paths."""
    s=str(value)
    p=Path(s)
    require(p.is_absolute() and not s.startswith(('//','\\\\')) and '..' not in p.parts and '\0' not in s,'只接受本机绝对路径，不能含 ..')
    for q in [*reversed(p.parents),p]:
        if os.name=='nt':
            require(not (os.path.isreserved(q) if hasattr(os.path,'isreserved') else q.is_reserved()) and ':' not in q.name and q.name==q.name.rstrip('. '),'不安全的 Windows 路径')
        try:info=q.lstat()
        except FileNotFoundError:continue
        require(not stat.S_ISLNK(info.st_mode) and not getattr(info,'st_file_attributes',0)&1024,'拒绝符号链接或重解析点')
    return p

def regular(f):
    p=safe(f)
    require(p.is_file(),'找不到指定文件')
    return p

def dbpath(f):
    p=regular(f)
    for suffix in ('-journal','-shm','-wal'):
        s=Path(str(p)+suffix)
        require(not s.exists() and not s.is_symlink(),'检测到数据库日志。请先正常关闭源库并用原版本完成恢复。')
    return p

def stamp(p):
    s=p.stat()
    return [s.st_dev,s.st_ino]

def checkhex(s,n=64):
    require(isinstance(s,str) and re.fullmatch('[a-f0-9]{'+str(n)+'}',s),'标识或 SHA-256 格式错误')
    return s

def endpoint(h):
    require(type(h)==list and len(h)==2 and type(h[0])==int and h[0]>=0,'版本终点错误')
    checkhex(h[1])
    return h

def unique(rows):
    r=dict(rows)
    require(len(r)==len(rows),'重复字段')
    return r

def identity(b):
    if not b.db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='syn_instance'").fetchone():return None
    row=b.db.execute('SELECT * FROM syn_instance').fetchall()
    require(len(row)==1 and row[0][0]==PROFILE,'知识库身份格式不兼容')
    require(len(row[0])==3 and row[0][2]==int(b.fts),'全文索引配置异常，请检查是否缺表')
    return checkhex(row[0][1],32)

def tag(db,uid):
    checkhex(uid,32)
    with Block(db,SCOPE) as b,b.tx():
        b.db.execute('CREATE TABLE syn_instance(protocol TEXT PRIMARY KEY, uid TEXT NOT NULL, has_fts INTEGER NOT NULL) WITHOUT ROWID')
        b.db.execute('INSERT INTO syn_instance VALUES (?,?,?)',(PROFILE,uid,int(b.fts)))

def inspect(f,details=True):
    p=dbpath(f)
    with Block(p,SCOPE,readonly=True) as b,b.tx(False):
        h=b.head()
        data=dict(path=str(p),scope=b.scope,format=b.format,instance=identity(b),head=h,
                  bytes=p.stat().st_size,free=shutil.disk_usage(p.parent).free,indexes=k.indexes(b),fts=b.fts)
        data['compatibility']='直接打开' if data['instance'] and b.binary else '需复制迁移'
        if not details:return data
        def count(sql):return b.db.execute(sql).fetchone()[0]
        tables={x[0] for x in b.db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        nodes=count('SELECT count(*) FROM item')
        deps={t:count('SELECT count(*) FROM '+t) for t in ('edge','ancestry','parent_obs','upstream','pending_link') if t in tables}
        data.update(nodes=nodes,events=count('SELECT count(*) FROM log'),evidence=count('SELECT count(*) FROM acquisition') if 'acquisition' in tables else None,
                    duplicates=nodes-count('SELECT count(DISTINCT digest) FROM item'),dependency_rows=sum(deps.values()) if deps else None,
                    by_table=deps,conflict_candidates=count('SELECT count(*) FROM multi7') if 'multi7' in tables else None)
        return data

def highwater(p,need):
    require(p.is_dir() and os.access(p,os.W_OK|os.X_OK),'目标父目录不存在或不可写')
    if os.name=='posix':require(p.stat().st_mode&0o222,'目标目录无写权限')
    free=shutil.disk_usage(p).free
    require(free>=need,'可用空间不足，请更换目标。原库保持不变。')
    return free

def check_manifest(file,pin):
    f=regular(file)
    require(f.stat().st_size<=4*1024**2,'清单过大，请使用更新的全量备份')
    raw=f.read_bytes()
    require(hashlib.sha256(raw).hexdigest()==checkhex(pin),'清单与独立摘要不符')
    m=json.loads(raw,object_pairs_hook=unique)
    require(isinstance(m,dict) and m.get('protocol')==CHAIN and m.get('format')==FORMAT
        and m.get('scope')==SCOPE and m.get('backup')=='KCR/1' and m.get('events') in HISTORIC,'清单版本或作用域不符')
    checkhex(m['instance'],32)
    if 'indexes' in m:k.validate_indexes(m['indexes'])
    endpoint(m['end'])
    return m

def check_parts(folder,m,legacy=False):
    """Verify every archive, including decoded bytes and actual headers, before importing anything."""
    rows=m['parts']
    require(isinstance(rows,list) and 0<len(rows)<=2048,'备份链为空或过长')
    cursor=START
    total=0
    files=[]
    for j,r in enumerate(rows):
        require(isinstance(r,dict) and r['scope']==SCOPE and endpoint(r['base'])==cursor,'备份链中断或作用域不符')
        require(endpoint(r['end'])[0]>cursor[0] or (not j and r['end']==START),'禁止重复或逆序增量')
        require(legacy or r['instance']==m['instance'],'混入了其他实例')
        name=r['file']
        require(isinstance(name,str) and re.fullmatch(r'[\w .-]{1,180}\.kcr',name),'请保留原始 .kcr 文件名')
        f=regular(folder/name)
        require(k.sha_file(f)==checkhex(r['sha256']),'备份文件摘要错误')
        with k.Archive(f,checkhex(r['root'])) as ar:
            if legacy and not j:m['indexes']=ar.indexes
            require(ar.indexes==m.get('indexes'),'备份段索引与清单不符')
            if 'indexes' in r:require(k.validate_indexes(r['indexes'])==ar.indexes,'回执索引配置不符')
            require(ar.hash==checkhex(r['source_sha256']) and ar.rows,'原文摘要不符')
            h=hashlib.sha256()
            for i in range(len(ar.rows)):
                raw=ar.block(i)
                if i==0:
                    header=json.loads(raw.split(b'\n',1)[0],object_pairs_hook=unique)
                    require((legacy or header['format']==m['events']) and header['scope']==SCOPE and header['base']==cursor and header['end']==r['end']
                        and header['format'] in HISTORIC,'备份内部版本、前驱或终点不符')
                h.update(raw)
            require(h.hexdigest()==ar.hash,'原文校验失败')
            total+=ar.size
        files.append((f,r['root'],r['source_sha256']))
        cursor=r['end']
    require(cursor==endpoint(m['end']),'备份链缺少结束段')
    return files,total

def bundle(folder,uid,parts,meta):
    f=folder/('chain-'+str(parts[-1]['end'][0])+'-'+secrets.token_hex(6)+'.json')
    m=dict(protocol=CHAIN,events=('SYN-EXT-7' if meta['format']==FORMAT else meta['format']),backup='KCR/1',format=FORMAT,scope=SCOPE,instance=uid,
           end=parts[-1]['end'],parts=parts,counts=summary(meta),indexes=meta['indexes'])
    raw=(stable(m)+'\n').encode()
    with staged(f) as tmp:tmp.write_bytes(raw)
    pin=hashlib.sha256(raw).hexdigest()
    check_parts(folder,check_manifest(f,pin))
    return dict(file=str(f),pin=pin,end=m['end'])

def summary(meta):
    return {k:meta.get(k) for k in ('nodes','evidence','events','dependency_rows','duplicates','conflict_candidates')}

def compare_stream(path,parts):
    """Streaming byte comparison, including each original wire header and delta body."""
    with path.open('rb') as canonical:
        whole=json.loads(canonical.readline())
        count=0
        for file,root,pin in parts:
            with k.Archive(file,root) as ar:
                require(ar.hash==pin,'归档摘要变化')
                h=hashlib.sha256()
                for j in range(len(ar.rows)):
                    buf=ar.block(j)
                    h.update(buf)
                    if not j:
                        first,sep,buf=buf.partition(b'\n')
                        header=json.loads(first,object_pairs_hook=unique)
                        expected=dict(format=header['format'],base=header['base'],end=header['end'],scope=whole['scope'])
                        require(sep and header['base'][0]==count and first==stable(expected).encode(),'备份头格式或前驱变化')
                    require(canonical.read(len(buf))==buf,'历史事件逐字节对照失败')
                    count+=buf.count(b'\n')
                require(count==header['end'][0] and h.hexdigest()==pin,'分段终点或摘要错误')
        require(count==whole['end'][0] and not canonical.read(1),'历史记录长度不符')

def check_destination(db,m,parts):
    """Independently re-export with the actual importer and compare every segment."""
    with Block(regular(db),SCOPE,readonly=True) as b, tempfile.TemporaryDirectory(dir=db.parent) as td:
        require(identity(b)==m['instance'] and b.head()==m['end'],'新副本身份或版本不符')
        sig=b.export(Path(td)/'checked')
        if parts:compare_stream(Path(td)/'checked',parts)
        with b.tx(False):
            for r in m['parts']:
                require(b.head(r['end'][0])==r['end'] and b.head(r['base'][0])==r['base'],'历史编号错位')
    return sig

class Catalog:
    """The local authority is separate from knowledge. A restored library never brings authorizations."""
    def __init__(self,home,create=True):
        self.home=safe(Path(home).absolute())
        self.db=self.home/'selector.sqlite'
        if create:
            private_dir(self.home)
            if not self.db.exists() and not self.db.is_symlink():
                with staged(self.db) as t:
                    with self.connection(t) as c:
                        c.execute('CREATE TABLE routing (id INTEGER PRIMARY KEY CHECK(id=1), data TEXT NOT NULL)')
                        c.execute('INSERT INTO routing VALUES(1,?)',(stable(dict(epoch=secrets.token_hex(16),active=None,previous=None,backup=None)),))
        regular(self.db)
        if create:
            with self.connection() as c:c.execute('SELECT data FROM routing WHERE id=1').fetchone()
    @contextmanager
    def connection(self,path=None,ro=False):
        p=path or regular(self.db)
        c=sqlite3.connect(p.as_uri()+('?mode=ro' if ro else '?mode=rw' if path is None else '?mode=rwc'),uri=True,timeout=2,isolation_level=None)
        try:
            if not ro:c.execute('PRAGMA synchronous=FULL')
            yield c
        finally:c.close()
    @contextmanager
    def access(self,epoch=None,ro=False,*,connection=False):
        with self.connection(ro=ro) as c:
            c.execute('BEGIN' if ro else 'BEGIN IMMEDIATE')
            try:
                raw=c.execute('SELECT data FROM routing WHERE id=1').fetchone()[0]
                data=json.loads(raw)
                if epoch is not None:require(epoch==data['epoch'],'授权已过期，请重新打开工作台')
                yield (data,c) if connection else data
                if stable(data)!=raw:
                    require(not ro,'只读会话不能更新目录')
                    c.execute('UPDATE routing SET data=? WHERE id=1',(stable(data),))
                c.commit()
            except BaseException:
                c.rollback()
                raise

def live(route):
    require(route,'请选择图书馆。不会自动新建空库。')
    p=dbpath(route['path'])
    require(stamp(p)==route['stamp'],'知识库文件已更换，请重新核验')
    with Block(p,SCOPE,readonly=True) as b,b.tx(False):
        require(identity(b)==route['instance'] and b.head(route['floor'][0])==route['floor'],'实例或历史起点不符')
    return p

def discover(home):
    hits=[]
    paths=[root/'library'/'block.db' for root in [home,*[Path.home()/('SynapseLibrary-CP%03d'%i) for i in range(5,12)]]]
    # Only the application's own exact auto-generated naming pattern, no recursive scan.
    with os.scandir(home) as entries:
        for entry in entries:
            if re.fullmatch('Collection-[0-9a-f]{6}',entry.name) and entry.is_dir(follow_symlinks=False):
                paths.append(home/entry.name/'block.db')
    for f in paths:
        try:
            if safe(f).is_file():hits.append(inspect(f,False))
        except (OSError,ValueError,sqlite3.Error) as ex:hits.append(dict(path=str(f),compatibility='无法直接打开',reason=str(ex)))
    return hits

def read_chain(spec):
    if spec['kind']=='legacy':
        root=safe(spec['source'])
        require(root.is_dir(),'请指定旧版备份所在目录')
        rows=json.loads(spec['receipts'],object_pairs_hook=unique)
        if isinstance(rows,dict):rows=[rows]
        end=json.loads(spec['end'])
        m=dict(parts=rows,end=endpoint(end),instance=None)
        parts,total=check_parts(root,m,True)
    else:
        f=regular(spec['source'])
        m=check_manifest(f,spec['pin'])
        parts,total=check_parts(f.parent,m)
    return m,parts,total

def target_folder(s):
    t=safe(s)
    require(not t.exists() and t!=t.parent,'目标目录已占用，请指定不存在的新目录。')
    highwater(t.parent,0)
    return t

def backup_chain(lib,route,state,after):
    """Receipts are chained only to an independently pinned, verified preceding manifest."""
    b=lib.b
    require(identity(b)==route['instance'],'实例已变化')
    rows=[]
    if after:
        prior=state['backup']
        require(prior and prior['end']==b.head(after) and after<b.head()[0],'缺少同一实例的前序清单或没有新事件，请重新做全量备份。')
        m=check_manifest(prior['file'],prior['pin'])
        require(m['instance']==route['instance'] and m['end']==prior['end'],'前序实例或终点错误')
        check_parts(Path(prior['file']).parent,m)
        require(m.get('indexes')==k.indexes(b),'旧清单索引未知或已变，请重新做全量备份')
        rows=m['parts']
    folder=safe(lib.path.parent/'backups')
    r=lib.command(dict(op='backup',mode='compact',after=after))
    require(r['end']==b.head() and r['base']==b.head(after),'备份期间库发生变化')
    record=dict(r,instance=route['instance'])
    info=bundle(folder,route['instance'],rows+[record],inspect(lib.path))
    state['backup']=info
    return dict(r,instance=route['instance'],manifest=info['file'],manifest_sha256=info['pin'])

class Manager:
    def __init__(self,home,compact=False):
        self.catalog=Catalog(home)
        self.compact=compact
        self.plan=None
    def status(self):
        with self.catalog.access(ro=True) as s:
            out=dict(versions=VERSIONS,epoch=s['epoch'],previous=s['previous'],last=s['backup'],
                active=None,known=discover(self.catalog.home),suggested=str(self.catalog.home/('Collection-'+secrets.token_hex(3))))
            if s['active']:
                try:out['active']=inspect(live(s['active']),False)
                except (OSError,ValueError,sqlite3.Error) as ex:
                    out.update(error='当前库不可用。'+str(ex),unavailable=s['active']['path'])
            return out
    def preview(self,s,spec):
        self.plan=None
        kind=spec['kind']
        require(kind in ('new','open','move','upgrade','restore','legacy','rollback'),'操作不支持')
        require(spec.get('authorize') is True,'请确认所选路径与来源')
        risk=['不删除任何原件。切换会撤销旧会话，未同步的后续修改不会自动合并。']
        uid=None
        source=None
        size=0
        meta={}
        source_sha=None
        head=START
        if kind in ('restore','legacy'):
            m,_,size=read_chain(spec)
            head=m['end'];uid=m['instance']
            meta=dict(m.get('counts',{}),format=m.get('format'),indexes=m.get('indexes'))
            if kind=='legacy':risk.append('旧归档没有实例号。只接受从独立渠道保存的完整回执及终点，复原后分配新身份。')
        elif kind!='new':
            if kind=='rollback':source=live(s['previous'])
            elif kind=='move':source=live(s['active'])
            else:source=dbpath(spec['source'])
            meta=inspect(source)
            size=meta['bytes'];head=meta['head'];uid=meta['instance']
            require(not s['active'] or kind=='move' or str(source)!=s['active']['path'] or kind=='upgrade','该库已是当前库')
            if kind in ('open','rollback'):
                require(uid and meta['format']==FORMAT,'请使用历史版本迁移，保留原件并为新副本登记身份。')
            if not uid:risk.append('原库没有实例身份，仅对新副本编号。')
            source_sha=k.sha_file(source)
        else:
            meta=dict.fromkeys(summary({}),0)
            risk.append('将建立全新空库，原有知识不会导入。')
        original=meta.get('indexes')
        mode=spec.get('index','preserve')
        require(mode in ('preserve','light','full'),'未知索引选项')
        if kind=='new':original=dict(fts=not self.compact,concepts=False)
        require(original is not None or mode!='preserve','旧备份未记录索引设置。请核对原件，明确选择轻量或全文模式。')
        selected=dict(original or dict(concepts=False))
        if mode!='preserve':selected['fts']=mode=='full'
        changed=selected!=original
        if changed:
            require(kind not in ('open','rollback'),'禁止原位更改索引。请先复制到新位置。')
            risk.append('索引模式将发生变化或旧配置未知，执行前须单独确认。')
        if head[0]==0 and kind!='new':risk.append('此库没有事件，请核对是否选错了库。AI 连接保持关闭。')
        if s['active'] and kind in ('restore','legacy','open','rollback'):
            risk.append('这是独立切换，不做合并。即使两个版本来自同一实例，较早版本也可能缺少新记录。')
        need=8*1024**2+size*6
        if kind in ('open','rollback'):
            require(os.access(source,os.W_OK),'所选图书馆不能写入，请复制至可写位置')
            target=source
            free=highwater(target.parent,need)
        else:
            target=target_folder(spec['target'])/'block.db'
            free=highwater(target.parent.parent,need)
        if uid is None:uid=uuid.uuid4().hex
        ticket=secrets.token_hex(18)
        self.plan=dict(kind=kind,indexes=selected,changed=changed,epoch=s['epoch'],ticket=ticket,source=source,source_sha=source_sha,
            instance=uid,head=head,target=target,need=need,spec=dict(spec),active=stable(s['active']),status='preview')
        return dict(kind=kind,ticket=ticket,source=str(source or spec.get('source','')),target=str(target),
            source_format=meta.get('format'),instance=uid,end=head,counts=summary(meta),available=free,estimate=need,
            risks=risk,irreversible=False,original=original,indexes=selected,confirm_index=changed)
    def _take(self,s,msg,phase):
        p=self.plan
        require(p and msg.get('ticket')==p['ticket'] and p['status']==phase and s['epoch']==p['epoch'],'预览已过期，请重新核对')
        self.plan=None
        require(stable(s['active'])==p['active'],'工作期间原库已更新，请重新预览')
        return p
    def prepare(self,s,msg):
        p=self._take(s,msg,'preview')
        require(not p['changed'] or msg.get('confirm_index') is True,'请先核对并确认新索引配置')
        src=p['source'];dst=p['target'];uid=p['instance'];kind=p['kind']
        if src:
            require(k.sha_file(dbpath(src))==p['source_sha'],'预览后来源已变化')
        previous=None
        if kind in ('open','rollback'):
            with Block(src,SCOPE,readonly=True) as b,tempfile.TemporaryDirectory(dir=src.parent) as td:
                raw=b.export(Path(td)/'trial')
        else:
            folder=target_folder(dst.parent)
            highwater(folder.parent,p['need'])
            folder.mkdir(mode=0o700,exist_ok=False)
            flush_directory(folder.parent)
            raw=None
            parts=[]
            m=dict(instance=uid,end=p['head'],parts=[])
            with staged(dst) as tmp:
                if kind=='new':
                    with Block(tmp,SCOPE,create=True,**p['indexes']) as b:
                        require(k.indexes(b)==p['indexes'],'本机不支持所需索引，请核对设置')
                else:
                    if src:
                        # Prepare the actual recovery point before conversion. The original is never opened writable.
                        root=folder/'restore-point'
                        private_dir(root)
                        arc=root/'full.kcr'
                        with Block(src,SCOPE,readonly=True) as b:
                            require(b.head()==p['head'],'源版本已变化')
                            rec=k.backup(b,arc)
                            fmt='SYN-EXT-7' if b.binary else b.format
                        require(k.sha_file(arc)==rec['sha256'],'恢复点损坏')
                        m['parts']=[dict(rec,file=arc.name,instance=uid)]
                        previous=bundle(root,uid,m['parts'],inspect(src))
                        parts=[(arc,rec['root'],rec['source_sha256'])]
                    else:
                        m,parts,_=read_chain(p['spec'])
                        m['instance']=uid
                        require(m['end']==p['head'],'终点发生变化')
                    k.restore(tmp,SCOPE,parts,p['head'],p['indexes'],p['changed'])
                    if src:
                        with Block(tmp,SCOPE,readonly=True) as copy,copy.tx(False):
                            require(copy._stream(wire_format=fmt)==rec['source_sha256'],'旧版规范流与恢复结果不符')
                tag(tmp,uid)
                raw=check_destination(tmp,m,parts)
                digest=k.sha_file(tmp)
            require(k.sha_file(dst)==digest,'发布后的副本不符')
        if src:require(k.sha_file(dbpath(src))==p['source_sha'],'源库发生变化，禁止切换')
        meta=inspect(dst)
        require(meta['indexes']==p['indexes'],'实际索引与预览不符')
        require(meta['instance']==uid and meta['head']==p['head'],'副本与预览不符')
        p.update(status='verified',ticket=secrets.token_hex(18),digest=k.sha_file(dst),stamp=stamp(dst),point=previous)
        self.plan=p
        return dict(ticket=p['ticket'],verified=meta,canonical_sha256=raw,database_sha256=p['digest'],restore_point=previous)
    def activate(self,s,msg):
        p=self._take(s,msg,'verified')
        require(msg.get('confirm') is True,'请确认切换')
        dst=dbpath(p['target'])
        if p['source']:require(k.sha_file(dbpath(p['source']))==p['source_sha'],'原库在等待确认时已变化')
        if p['point']:
            pt=p['point']
            check_parts(Path(pt['file']).parent,check_manifest(pt['file'],pt['pin']))
        require(stamp(dst)==p['stamp'] and k.sha_file(dst)==p['digest'],'待启用文件被更换或修改')
        route=dict(path=str(dst),instance=p['instance'],stamp=p['stamp'],floor=p['head'])
        live(route)
        s.update(active=route,previous=s['active'],epoch=secrets.token_hex(16),backup=None)
        return dict(epoch=s['epoch'],instance=p['instance'],path=str(dst))
    def command(self,msg):
        op=msg.get('op')
        if op=='life.status':return self.status()
        require(msg.get('workspace','library')==SCOPE,'请先退出演示库')
        require(msg.get('epoch'),'缺少工作台版本')
        with self.catalog.access(msg['epoch']) as s:
            if op=='life.preview':return self.preview(s,msg['spec'])
            if op=='life.prepare':return self.prepare(s,msg)
            if op=='life.activate':return self.activate(s,msg)
            if op=='life.cancel':
                self.plan=None
                return dict(cancelled=True)
            raise ValueError('未知迁移操作')

class ManagedSession:
    """Host pins instance, grant epoch, consumer and policy. No capability negotiation can enlarge them."""
    def __init__(self,home,instance,epoch,consumer,policy='binding'):
        self.catalog=Catalog(home,create=False)
        self.instance=checkhex(instance,32);self.epoch=checkhex(epoch,32)
        self.consumer=consumer;self.policy=policy
        with self.catalog.access(epoch,ro=True) as s:
            require(s['active'] and s['active']['instance']==instance,'目标实例不符')
            self.path=live(s['active'])
            with Block(self.path,SCOPE,readonly=True) as b:require(b.head()[0]>0,'空库禁止自动接入')
    def call(self,msg):
        deny=dict(status='denied',release_authorized=False,persistent_write=False,execution_permission=False)
        try:
            with self.catalog.access(self.epoch,ro=True) as s:
                require(s['active']['instance']==self.instance and live(s['active'])==self.path,'stale')
                with Session(self.path,SCOPE,self.consumer,self.policy) as session:
                    require(session.b.head()[0]>0 and identity(session.b)==self.instance,'empty or wrong instance')
                    require(isinstance(msg,dict) and msg.get('protocol')==PROTOCOL and msg.get('consumer')==self.consumer
                            and msg.get('scope')==SCOPE,'client')
                    if msg.get('op')=='capabilities' and set(msg)=={'consumer','protocol','scope','op'}:
                        inner=dict(msg,protocol='SYN-PORT/2')
                    else:
                        require(set(msg)=={'consumer','protocol','scope','epoch','instance','request'} and
                            msg['epoch']==self.epoch and msg['instance']==self.instance,'old grant')
                        inner=msg['request']
                        require(isinstance(inner,dict) and inner.get('op')=='query','query only')
                    return dict(session.call(inner),protocol=PROTOCOL,instance=self.instance,epoch=self.epoch,versions=VERSIONS)
        except (ValueError,TypeError,KeyError,OSError,sqlite3.Error,IndexError,RuntimeError):return deny

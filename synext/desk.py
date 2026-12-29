"""Local, single-operator offline workbench. No listener outside loopback."""
from http.server import HTTPServer,BaseHTTPRequestHandler
import argparse,secrets,webbrowser,sys,os,re,json,sqlite3
from pathlib import Path
from importlib import resources
from . import stable,sha
from .walk import tourstep,STEPS
from .prototype import Library,recover,MUTATIONS
from .protocol import strict_json
from .pages7 import private_dir

def save_json(f,data):
    import tempfile
    with tempfile.TemporaryDirectory(dir=f.parent) as td:
        t=Path(td)/'tour.json'
        t.touch(mode=0o600,exist_ok=False)
        t.write_text(stable(data),encoding='utf8')
        os.replace(t,f)

class Host:
    def __init__(self,folder,compact=False,budget=None):
        self.budget=budget
        self.folder=Path(folder).resolve()
        private_dir(self.folder)
        self.compact=compact
        self.files={}
    def close(self):
        for lib in self.files.values():lib.close()
    def select(self,key):
        if not isinstance(key,str) or not re.fullmatch(r'library|tour-[0-9a-f]{12}',key):
            raise ValueError('未知工作区')
        root=self.folder/key
        if key!='library' and not (root/'tour.json').exists():raise ValueError('没有该演示')
        if key not in self.files:
            if len(self.files)>=3:
                self.files.pop(next(iter(self.files))).close()
            self.files[key]=Library(root/'block.db',key,self.compact,self.budget)
        return self.files[key]
    def call(self,msg):
        key=msg.pop('workspace','library')
        op=msg.get('op')
        lib=self.select(key)
        root=lib.path.parent
        state=root/'tour.json'
        log=json.loads(state.read_text(encoding='utf8')) if key!='library' and state.exists() else []
        if op=='lab6':
            from .lab6 import demonstration
            return demonstration()
        if op=='new_tour':
            new='tour-'+secrets.token_hex(6)
            newpath=self.folder/new
            newpath.mkdir(mode=0o700)
            save_json(newpath/'tour.json',[])
            return dict(workspace=new)
        if op=='next':
            if key=='library':raise ValueError('只在演示库中提供分步操作')
            lib.b._fresh(msg['revision'])
            result=tourstep(lib,len(log))
            log.append(result)
            save_json(state,log)
            return dict(step=len(log),result=result)
        if op=='status':
            return dict(lib.command(msg),workspace=key,steps=STEPS,tour=log,
                     demos=[p.name for p in sorted(self.folder.glob('tour-*'),key=lambda p:p.stat().st_mtime,reverse=True)
                            if (p/'tour.json').exists()][:8],directory=str(root))
        if op in MUTATIONS and key!='library':raise ValueError('此处为分步演示，请在个人库写入')
        return lib.command(msg)

class ManagedHost(Host):
    """The desktop uses the catalog. Host remains the explicit, low-level demo host."""
    def __init__(self,folder,compact=False,budget=None):
        from .lifecycle import Manager
        self.manager=Manager(folder,compact)
        super().__init__(folder,compact,budget)
        self.bound=None
    def select(self,key):
        if key!='library':return super().select(key)
        from .lifecycle import live,require,identity
        path=live(self.bound)
        if key not in self.files:
            self.files[key]=Library(path,key,self.compact,self.budget,allow_create=False)
        lib=self.files[key]
        require(path==lib.path and identity(lib.b)==self.bound['instance'],'请重新打开当前图书馆')
        return lib
    def call(self,msg):
        from .lifecycle import require,backup_chain
        op=msg.get('op')
        if isinstance(op,str) and op.startswith('owner.'):
            from .authorized import owner
            return owner(self.manager.catalog,msg)
        if isinstance(op,str) and op.startswith('life.'):
            if op=='life.activate':
                self.close()
                self.files.clear()
            return self.manager.command(msg)
        epoch=msg.pop('epoch',None)
        require(epoch,'请先选择图书馆')
        with self.manager.catalog.access(epoch) as state:
            if self.bound!=state['active']:
                self.close()
                self.files.clear()
            self.bound=state['active']
            if msg.get('workspace','library')=='library':
                lib=self.select('library')
                if op=='backup':
                    return backup_chain(lib,self.bound,state,msg.get('after',0))
                result=super().call(msg)
                if op in MUTATIONS:self.bound['floor']=lib.b.head()
                if op=='status':result.update(instance=self.bound['instance'],epoch=epoch)
                return result
            return super().call(msg)

class Server(HTTPServer):
    def get_request(self):
        sock,peer=super().get_request()
        sock.settimeout(2)
        return sock,peer
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def send_data(self,data,mime='application/json',code=200):
        raw=data if isinstance(data,bytes) else stable(data).encode()
        self.send_response(code)
        self.send_header('Content-Type',mime+'; charset=utf-8')
        self.send_header('Content-Length',str(len(raw)))
        self.send_header('Cache-Control','no-store')
        self.send_header('X-Content-Type-Options','nosniff')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('Content-Security-Policy',"default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
        self.end_headers()
        self.wfile.write(raw)
    def allowed(self):
        return self.headers.get_all('Host')==[self.server.authority]
    def do_GET(self):
        static={'/mark.svg':('mark.svg','image/svg+xml'),'/':('desk.html','text/html'),'/desk.js':('desk.js','text/javascript'),'/desk.css':('desk.css','text/css')}
        if not self.allowed() or self.path not in static:return self.send_data({},code=404)
        path,mime=static[self.path]
        self.send_data(resources.files('synext').joinpath(path).read_bytes(),mime)
    def agent(self):
        from .authorized import handle, failure
        if (not self.allowed() or 'Origin' in self.headers or 'X-Session' in self.headers
            or 'Transfer-Encoding' in self.headers or len(self.headers.get_all('Authorization',[]))!=1
            or len(self.headers.get_all('Content-Length',[]))!=1 or self.headers.get_content_type()!='application/json'):
            return self.send_data(failure('boundary'),code=403)
        try:
            n=int(self.headers['Content-Length'])
            if not 0<n<=2_100_000:raise ValueError()
            raw=self.rfile.read(n)
            if len(raw)!=n:raise ValueError()
            status,out=handle(self.server.host.manager.catalog,self.headers['Authorization'],raw)
        except (ValueError,OSError,OverflowError):
            status,out=400,failure('invalid')
        self.send_data(out,code=status)
    def do_POST(self):
        if self.path=='/agent':return self.agent()
        if (not self.allowed() or self.headers.get('Origin')!='http://'+self.server.authority or self.path!='/api'
            or self.headers.get_all('Origin')!=['http://'+self.server.authority]
            or len(self.headers.get_all('X-Session',[]))!=1 or 'Authorization' in self.headers
            or 'Transfer-Encoding' in self.headers or len(self.headers.get_all('Content-Length',[]))!=1
            or not secrets.compare_digest(self.headers.get('X-Session','').encode(),self.server.token.encode())
            or self.headers.get_content_type()!='application/json'):
            return self.send_data(dict(error='请使用启动程序给出的完整地址'),code=403)
        try:
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<=2_100_000:raise ValueError('请求长度无效')
            from .lifecycle import unique
            msg=json.loads(self.rfile.read(n).decode(),object_pairs_hook=unique)
            if not isinstance(msg,dict):raise ValueError('格式无效')
            if msg.get('op')=='backup' and msg.get('confirm') is not True:raise ValueError('请确认本机备份')
            if msg.get('op')=='quit':
                self.server.done=True
                return self.send_data(dict(closed=True))
            r=self.server.host.call(msg)
            self.send_data(r)
        except (RuntimeError,TypeError,ValueError,PermissionError,KeyError,AttributeError,IndexError,OverflowError,sqlite3.Error,RecursionError,OSError) as exc:
            self.send_data(dict(error=str(exc)[:260]),code=400)

def main():
    for f in [sys.stdin,sys.stdout,sys.stderr]:
        if hasattr(f,'reconfigure'):f.reconfigure(encoding='utf8')
    cli=argparse.ArgumentParser(prog='Synapse')
    cli.add_argument('--home',type=Path,default=Path.home()/'SynapseLibrary')
    cli.add_argument('--compact',action='store_true')
    cli.add_argument('--no-open',action='store_true')
    cli.add_argument('--recover',type=Path,metavar='NEW_DB')
    cli.add_argument('--expect-head',nargs=2,metavar=('REV','CHAIN'))
    cli.add_argument('--scope',default='library')
    cli.add_argument('--index',choices=['light','full'],help='required for bare JSONL restore')
    cli.add_argument('--concepts',action='store_true',help='rebuild optional concept index for bare JSONL')
    cli.add_argument('--part',nargs=2,action='append',metavar=('JSONL','SHA256'))
    cli.add_argument('--rpc',action='store_true')
    cli.add_argument('--migrate',nargs=2,type=Path,metavar=('OLD_DB','NEW_DB'))
    cli.add_argument('--instance')
    cli.add_argument('--epoch')
    cli.add_argument('--consumer',help='bind a SYN-PORT/2 read-only process to this client')
    cli.add_argument('--policy',choices=['binding','facts','search'],default='binding')
    for key in ['hot-kib','sqlite-kib','summaries','page']:
        cli.add_argument('--'+key,type=int)
    args=cli.parse_args()
    if args.consumer is not None and not args.rpc:cli.error('--consumer requires --rpc')
    if sum([bool(args.recover),bool(args.migrate),args.rpc])>1:cli.error('choose one entry point')
    if args.migrate:
        from .migrate7 import migrate
        if not args.expect_head:cli.error('--migrate requires --expect-head')
        print(stable(migrate(*args.migrate,args.scope,[int(args.expect_head[0]),args.expect_head[1]])))
        return
    from .pages7 import Budget
    params=vars(Budget.compact() if args.compact else Budget()).copy()
    for key in ['sqlite_kib','summaries','page']:
        if getattr(args,key) is not None:params[key]=getattr(args,key)
    if args.hot_kib is not None:params['hot_bytes']=args.hot_kib*1024
    budget=Budget(**params)
    if args.expect_head and not args.recover:cli.error('--expect-head requires --recover')
    if args.recover:
        pin=[int(args.expect_head[0]),args.expect_head[1]] if args.expect_head else None
        if not args.index:cli.error('raw JSONL lacks index settings, specify --index light or --index full')
        print(stable(recover(args.recover,args.scope,args.part,pin,config=dict(fts=args.index=='full',concepts=args.concepts))))
        return
    if args.rpc:
        from .lifecycle import ManagedSession
        if not (args.instance and args.epoch and args.consumer and args.scope=='library'):
            cli.error('managed RPC requires pinned --instance, --epoch and --consumer')
        session=ManagedSession(args.home,args.instance,args.epoch,args.consumer,args.policy)
        for line in sys.stdin:
            try:out=session.call(strict_json(line))
            except (ValueError,TypeError,OverflowError,RecursionError):out=dict(status='invalid',release_authorized=False)
            print(stable(out),flush=True)
        return
    with Server(('127.0.0.1',0),Handler) as server:
        server.host=ManagedHost(args.home,args.compact,budget)
        server.authority='127.0.0.1:'+str(server.server_port)
        server.token=secrets.token_urlsafe(32)
        server.done=False
        url='http://'+server.authority+'/#'+server.token
        print(url,flush=True)
        print('本地文件',server.host.folder,' · 退出请按 Ctrl+C 或点击页面的关闭服务按钮。',flush=True)
        try:
            if not args.no_open:webbrowser.open(url)
            while not server.done:server.handle_request()
        except KeyboardInterrupt:pass
        finally:server.host.close()
if __name__=='__main__':main()

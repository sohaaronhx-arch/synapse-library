"""Offline verification. Run in a newly extracted directory. Never use a personal DB."""
from pathlib import Path
import json,subprocess,hashlib,sys,platform,sqlite3
ROOT=Path(__file__).resolve().parent

def verify():
    listed=(ROOT/'PUBLIC-FILES.txt').read_text('utf8').splitlines()
    allowed=set(listed)
    assert listed==sorted(allowed) and {'SHA256SUMS','PUBLIC-FILES.txt','LICENSE'}<=allowed
    rows=(ROOT/'SHA256SUMS').read_text('utf8').splitlines()
    names=set()
    for line in rows:
        pin,name=line.split('  ',1)
        path=ROOT/name
        assert name not in names and name in allowed and path.resolve().is_relative_to(ROOT) and not path.is_symlink()
        assert hashlib.sha256(path.read_bytes()).hexdigest()==pin,name
        names.add(name)
    assert names==allowed-{'SHA256SUMS'}
    assert hashlib.sha256((ROOT/'LICENSE').read_bytes()).hexdigest()=='2090f6c6012b88de074e5c60de0a0fcd54bccae4b6250be747ebe0e90c9dfb71'
    if '--clean' in sys.argv:
        assert {p.relative_to(ROOT).as_posix() for p in ROOT.rglob('*') if p.is_file() or p.is_symlink()}==allowed
    return len(names)
if __name__=='__main__':
    if not __debug__:raise SystemExit('Do not use -O')
    n=verify()
    out=dict(hashes=n,python=platform.python_version(),system=platform.system(),arch=platform.machine(),sqlite=sqlite3.sqlite_version)
    if '--hashes' not in sys.argv:
        for script in ['test_index','test_lifecycle','test_port']:
            out[script]=json.loads(subprocess.check_output([sys.executable,'-B','-X','utf8',script+'.py'],cwd=ROOT))
    if '--http' in sys.argv:
        out['test_authorized']=json.loads(subprocess.check_output([sys.executable,'-B','-X','utf8','test_authorized.py'],cwd=ROOT))
    print(json.dumps(out,ensure_ascii=True,indent=2))

"""Private RC packages are built only from the reviewed source inventory."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

RUNTIME = frozenset("""
__init__.py __main__.py adaptive.py authorized.py block.py book.py bridge.py channel7.py checkport.py
codec8.py lifecycle.py desk.css desk.html desk.js desk.py mark.svg exception7.py gate.py grid.py instant9.py
intake.py kcr8.py lab6.py language.py learning.py ledger.py lineage.py migrate7.py
observations.py pages7.py phrases.py protocol.py prototype.py recovery9.py reliability.py
review6.py roles.py roots.py scheduler.py study.py terms.py values.py walk.py
""".split())

def approved():
    folder=Path('synext')
    files=[p for p in folder.iterdir() if p.name!='__pycache__']
    if (folder.is_symlink() or {p.name for p in files}!=RUNTIME
            or any(p.is_symlink() or not p.is_file() for p in files)):
        raise ValueError('unexpected private or missing package input; use a clean copy')
    return sorted(files)

def archive(desk):
    files=approved()
    d=Path('dist')
    d.mkdir(exist_ok=True)
    app='Synapse.pyz' if desk else 'synext.pyz'
    module='desk' if desk else '__main__'
    with ZipFile(d/app,'w',compression=ZIP_DEFLATED) as z:
        z.writestr('__main__.py',f'from synext.{module} import main\nmain()\n')
        for notice in ['LICENSE','THIRD_PARTY.md']:
            if Path(notice).is_symlink():raise ValueError('unexpected link')
            z.write(notice)
        for f in files:
            if desk or f.suffix=='.py':z.write(f)

def build():
    archive(True)
    archive(False)
if __name__=='__main__':build()

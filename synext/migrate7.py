"""Pinned, non-destructive migration. No silent in-place upgrades."""
from pathlib import Path
import tempfile
from . import Block
from .prototype import recover
from .pages7 import vacant,private_dir
def migrate(old,new,scope,head):
    src=Path(old).resolve()
    vacant(new)
    dest=Path(new).resolve()
    if dest.exists() or src==dest:raise FileExistsError(dest)
    if not head:raise ValueError('external expected head required')
    private_dir(dest.parent)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        archive=Path(tmp)/'source.jsonl'
        with Block(src,scope,readonly=True) as b,b.tx(False):
            if b.head()!=head:raise ValueError('unrecognised source revision')
            if b.db.execute('PRAGMA integrity_check').fetchone()[0]!='ok':raise ValueError('source integrity')
            digest=b.export(archive)
            source=b.format
            config=dict(fts=b.fts,concepts=b.concepts)
        newhead=recover(dest,scope,[(archive,digest)],head,config=config)
        return dict(old_format=source,new_format='SYN-EXT-8',scope=scope,head=newhead,export_sha256=digest)


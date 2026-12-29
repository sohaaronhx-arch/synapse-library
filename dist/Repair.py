"""Repair payload blocks into a new KCR/1 archive. Needs a trusted root and SHA-256 pins; never trusts donor metadata."""
import sys,hashlib,argparse,json,shutil
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().with_name('Synapse.pyz')))
from synext import kcr8 as k
from synext.pages7 import staged
def repair(damaged,dest,root,archive_sha,original_sha,read_range):
    fixed=[];fetched=0
    with staged(Path(dest)) as tmp:
        with k.Archive(damaged,root) as arc,open(tmp,'xb') as out:
            if arc.hash!=original_sha:raise ValueError('wrong original')
            out.write(k.MAGIC)
            arc.file.seek(len(k.MAGIC))
            for i,(offset,size,_,mode,digest,raw) in enumerate(arc.rows):
                blob=arc.file.read(size)
                if len(blob)!=size or k.digest(blob)!=digest:
                    blob=read_range(offset,size)
                    if len(blob)!=size or k.digest(blob)!=digest:raise ValueError('replacement block not verified')
                    fixed.append(i);fetched+=size
                out.write(blob)
            shutil.copyfileobj(arc.file,out,262144)
        if k.sha_file(tmp)!=archive_sha:raise ValueError('reassembled archive mismatch')
        h=hashlib.sha256()
        with k.Archive(tmp,root) as repaired:
            for j in range(len(repaired.rows)):h.update(repaired.block(j))
            if h.hexdigest()!=original_sha:raise ValueError('restored payload mismatch')
        return dict(replaced=fixed,donor_bytes=fetched,blocks=len(repaired.rows),verified_bytes=repaired.size,sha256=h.hexdigest())
def run(damaged,dest,donor,root,archive_sha,original_sha):
    with open(donor,'rb') as f:
        def get(start,size):
            f.seek(start);return f.read(size)
        return repair(damaged,dest,root,archive_sha,original_sha,get)
if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__)
    for name in ['damaged','new_archive','donor','root','archive_sha','original_sha']:a.add_argument(name)
    v=a.parse_args()
    print(json.dumps(run(v.damaged,v.new_archive,v.donor,v.root,v.archive_sha,v.original_sha)))

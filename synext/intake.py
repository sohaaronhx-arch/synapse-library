"""Optional host import lane. Two keyed approvals over precisely the same observation."""
import hashlib,hmac
from .block import stable
from .observations import identifier
def tag(key,role,scope,record):
    if type(key)!=bytes or len(key)<32:
        raise ValueError('fixture key length')
    body=stable(['SYN-OBS/1',role,scope,record]).encode()
    return hmac.new(key,body,hashlib.sha256).hexdigest()

def admit(b,record,attestations,collectors,reviewers):
    """Key registries belong to the host. The wire reader does not expose this function."""
    import json
    d=json.loads(stable(record))
    keys=[]
    for role,store in [('collector',collectors),('verifier',reviewers)]:
        name=identifier(d[role])
        if name!=d[role] or name not in store:
            raise ValueError('unregistered signer')
        key=store[name]
        if not hmac.compare_digest(tag(key,role,b.scope,d),attestations[role]):
            raise ValueError('approval mismatch')
        keys.append(key)
    if keys[0]==keys[1]:
        raise ValueError('reused approval secret')
    return b.observe(**d)


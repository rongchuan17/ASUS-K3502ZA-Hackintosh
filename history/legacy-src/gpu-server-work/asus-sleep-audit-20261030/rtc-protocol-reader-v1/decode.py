"""Offline-only parser; never opens live RTC/NVRAM or modifies the input."""
import json,struct,sys,hashlib
from pathlib import Path
def decode(b):
    if len(b)!=104 or b[:16]!=b'ASUSRTCPROTOv1\0\0':
        raise ValueError('not a complete v1 record of 104 bytes')
    status,version,flags,reserved,capacity,s0,s1,iface,sizefn,readfn=struct.unpack_from('<QQIIQQQQQQ',b,16)
    if version!=1 or reserved or flags&~15:raise ValueError('invalid version/reserved/flags')
    a,c=b[88:96],b[96:104]
    complete=bool(flags&1)
    if complete and (capacity!=256 or s0 or s1):raise ValueError('inconsistent completion')
    if complete and bool(flags&2)!=(a==c):raise ValueError('inconsistent stability')
    if complete and (bool(flags&4)!=(a==bytes(8)) or bool(flags&8)!=(a==b'\xff'*8)):
        raise ValueError('inconsistent zero/FF flags')
    if status==0 and not(complete and flags&2):raise ValueError('inconsistent overall success')
    return {'sha256':hashlib.sha256(b).hexdigest(),'status':hex(status),'capacity_reported':capacity,
            'read_status':[hex(s0),hex(s1)],'complete':complete,'stable':bool(flags&2),
            'raw_hex':[a.hex(),c.hex()],'interface':hex(iface),'size_method':hex(sizefn),'read_method':hex(readfn),
            'phase_hint':hex(a[7]) if complete and flags&2 else None,
            'all_zero':bool(flags&4),'all_ff':bool(flags&8),
            'warning':'Protocol output only; provider, bank decode and reset retention unverified. Not a stack or proof of successful sleep.'}
if __name__=='__main__':
    print(json.dumps(decode(Path(sys.argv[1]).read_bytes()),indent=2))

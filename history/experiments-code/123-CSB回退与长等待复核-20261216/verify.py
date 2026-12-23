from pathlib import Path
import hashlib,subprocess as sp,json,collections,re
src=next(Path('..').glob('107-*/候选/q3'))
s=next(Path('..').glob('79-*/verify.py')).read_text()
exec(s[s.index('def inspect'):s.index('a,key,w,sym')])
a,k,w,u=inspect(src)
b,l,v,z=inspect(Path('候选/q4'))
assert {x for x in set(a)|set(b) if a.get(x)!=b.get(x)}=={'kern_gen11.cpp','AsusQ4.hpp','ASUSCsbSemWaitFix.hpp'}
assert k==l and len(l)<320 and len(set(l[-9:]))==9 and all(v.startswith('xe-slot2-') for v in l[-9:])
print('warning changes',v-w,w-v,'symbol changes',z-u,u-z)
assert w==v and z==u
old=(src/'source/kern_gen11.cpp').read_text()
new=Path('候选/q4/source/kern_gen11.cpp').read_text()
def init(s):return s[s.index('struct AsusCtxPhase'):s.index('void *Gen11::IGHardwareContextwithOptions(')]
assert init(old)==init(new)
import difflib
Path('changes.diff').write_text(''.join(difflib.unified_diff(old.splitlines(True),new.splitlines(True))))

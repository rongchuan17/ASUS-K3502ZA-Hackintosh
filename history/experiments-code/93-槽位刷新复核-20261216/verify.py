from pathlib import Path
import hashlib,subprocess as sp,json,collections,re
src=next(Path('..').glob('87-*/候选/q1'))
s=next(Path('..').glob('79-*/verify.py')).read_text()
exec(s[s.index('def inspect'):s.index('a,key,w,sym')])
a,k,w,u=inspect(src)
b,l,v,z=inspect(Path('候选/slot1'))
assert {x for x in set(a)|set(b) if a.get(x)!=b.get(x)}=={'kern_gen11.cpp','AsusSlot1.hpp'}
assert k==l[:-8] and len(l)<320 and len(set(l[-8:]))==8 and all(v.startswith('xe-slot1-') for v in l[-8:])
print('warning changes',v-w,w-v,'symbol changes',z-u,u-z)
assert w==v and z==u
assert Path('AsusSlot1.hpp').read_bytes()==Path('候选/slot1/source/AsusSlot1.hpp').read_bytes()
old=(src/'source/kern_gen11.cpp').read_text()
new=Path('候选/slot1/source/kern_gen11.cpp').read_text()
def init(s):return s[s.index('struct AsusCtxPhase'):s.index('void *Gen11::IGHardwareContextwithOptions(')]
assert init(old)==init(new)
import difflib
Path('changes.diff').write_text(''.join(difflib.unified_diff(old.splitlines(True),new.splitlines(True))))

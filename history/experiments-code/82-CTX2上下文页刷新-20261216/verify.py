from pathlib import Path
import hashlib,subprocess as sp,json,collections,re
src=next(Path('..').glob('79-*/候选/ctx'))
s=next(Path('..').glob('79-*/verify.py')).read_text()
exec(s[s.index('def inspect'):s.index('a,key,w,sym')])
a,k,w,u=inspect(src)
b,l,v,z=inspect(Path('候选/ctx2'))
assert {x for x in set(a)|set(b) if a.get(x)!=b.get(x)}=={'kern_gen11.cpp','AsusCtx2.hpp'}
assert k==l[:-6] and len(l)<320 and w==v and z==u
old=(src/'source/kern_gen11.cpp').read_text()
new=Path('候选/ctx2/source/kern_gen11.cpp').read_text()
def slot(s):return s[s.index('void *Gen11::IGHardwareContextwithOptions('):s.index('uint64_t Gen11::IGHardwareExtendedContextinitWithOptions(')]
assert slot(old)==slot(new) and old.count('asm volatile("wbinvd"')+1==new.count('asm volatile("wbinvd"')
assert Path('page.hpp').read_bytes()==Path('候选/ctx2/source/AsusCtx2.hpp').read_bytes()
print('slots preserved, diagnostics appended, slot repair identical, imports and warning sets unchanged')

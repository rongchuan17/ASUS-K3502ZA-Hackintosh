from pathlib import Path
import hashlib,subprocess as sp,json,collections,re
src=next(Path('..').glob('82-*/候选/ctx2'))
s=next(Path('..').glob('79-*/verify.py')).read_text()
exec(s[s.index('def inspect'):s.index('a,key,w,sym')])
a,k,w,u=inspect(src)
b,l,v,z=inspect(Path('候选/q1'))
assert {x for x in set(a)|set(b) if a.get(x)!=b.get(x)}=={'kern_gen11.cpp','ASUSRcsPriSched.hpp','AsusQ1.hpp'}
assert k==l[:-31] and len(l)<320 and len(set(l[-31:]))==31 and all(v.startswith('xe-q1-') for v in l[-31:])
print('warning changes',v-w,w-v,'symbol changes',z-u,u-z)
assert w==v and z==u
assert Path('AsusQ1.hpp').read_bytes()==Path('候选/q1/source/AsusQ1.hpp').read_bytes()
for file in ('ASUSRcsPriSched.hpp','kern_gen11.cpp'):
 old=(src/'source'/file).read_text()
 new=(Path('候选/q1/source')/file).read_text()
 import difflib
 diff=list(difflib.unified_diff(old.splitlines(),new.splitlines()))
 Path(file+'.diff').write_text('\n'.join(diff)+'\n')
 assert all('v9bf2-bcs5-ctx2"' in t for t in diff[2:] if t.startswith('-'))
print('Q1 manifest, ABI imports and existing publication slots PASS')

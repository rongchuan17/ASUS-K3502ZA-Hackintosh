import re,collections
from pathlib import Path
c=collections.Counter()
stack=[]
for l in Path('sample.txt').read_text().splitlines():
 if l.startswith("Total number"):break
 m=re.match(r'([ +!:|]+)(\d+) (.+?)  \(in ',l)
 if not m:continue
 depth=len(m[1])
 while stack and stack[-1][0]>=depth:stack.pop()
 stack.append((depth,m[3]))
 for k in ('hook_compEnc','hook_renderEncDesc'):
  if k in [v for _,v in stack]:
   for a in [k,'IOAccelResourceCreate','_platform_bzero','InitDevHeap(','initContextStateDescriptorForEngine','unfair_lock','pthread_mutex']:
    if a==m[3] or (a!=k and a in m[3]):c[k,a]+=int(m[2])
print(c)

import subprocess as sp,shutil,tempfile,re
from pathlib import Path
r=Path(__file__).resolve().parents[1]
k=r/'候选/kernel-v9be2-ccs'
orig=next(r.parent.glob('26-v9be系统级*'))/'候选/kernel-v9be2/source'
manifest=lambda p:{x.relative_to(p):x.read_bytes() for x in p.rglob('*') if x.is_file()}
with tempfile.TemporaryDirectory(dir=r) as t:
 q=Path(t)/'source';shutil.copytree(orig,q)
 sp.run(['/usr/bin/patch','-p1','-i',k/'v9be2-to-lab1.diff'],cwd=q,check=True)
 assert manifest(q)==manifest(k/'source')
 s=(q/'kern_gen11.cpp').read_text()
 before=(orig/'kern_gen11.cpp').read_text()
 for marker in ['static bool xeRecResubmitPendingIfDropped(void *acc, uint32_t engine) {','static void xeDequeueExecList(void *that, uint32_t flags) {','static uint64_t xeCs5Submit(void *that, uint32_t x) {']:
  def body(a):
   i=a.index(marker);return a[i:a.index('\n}',i)]
  assert body(s)==body(before)
 def replay(x):return x.split('// replay the sibling:')[1].split('sfw(acc, false, 7);')[0]
 assert replay(s)==replay(before)
 assert s.count('gRecSibReplays++')==before.count('gRecSibReplays++')==1
 assert s.count('return orig(ring, ctx);')==before.count('return orig(ring, ctx);')
 assert (r/'证据/halt.log').read_text().count('cases=816')==3
 print('PASS source tree restored from patch, submission functions and sibling replay call sequence unchanged')

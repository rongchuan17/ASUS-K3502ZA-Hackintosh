from pathlib import Path
import difflib,re
w=Path(__file__).resolve().parents[1]
def src(n):return next(w.parent.glob(str(n)+'-*/候选/kernel*/source'))
old,fix,base,dst=map(src,[44,46,52,54])
for name in ['ASUSResetPendingReplay.hpp','ASUSStrandedChannelDiag.hpp','ASUSUiTimeoutDiag.hpp','kern_gen11.cpp']:
 s=(base/name).read_text()
 a=(old/name).read_text().splitlines(True);b=(fix/name).read_text().splitlines(True)
 if name in ['ASUSResetPendingReplay.hpp','ASUSStrandedChannelDiag.hpp']:
  assert ''.join(a)==s;s=''.join(b)
 else:
  lines=s.splitlines(True)
  for group in difflib.SequenceMatcher(None,a,b,autojunk=False).get_grouped_opcodes(3):
   start=group[0][1]+1
   if name=='kern_gen11.cpp' and not (start in (2407,2487,6135,15829,15839) or start>=18044):continue
   print(name,start)
   if name=='kern_gen11.cpp':
    before=''.join(a[group[0][1]:group[-1][2]])
    after=''.join(b[group[0][3]:group[-1][4]])
    assert s.count(before)==1,start
    s=s.replace(before,after)
    continue
   for tag,i,j,k,l in group:
    if tag=='equal':continue
    prev=''.join(a[i-2:i]);tail=''.join(a[j:j+2])
    before=prev+''.join(a[i:j])+tail
    after=prev+''.join(b[k:l])+tail
    if s.count(before)!=1:
     before=''.join(a[i:j]);after=''.join(b[k:l])
    assert s.count(before)==1,(i,j,before)
    s=s.replace(before,after)
 (dst/name).write_text(s)

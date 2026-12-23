from prepare import *
import subprocess as sp,tempfile
for tag,d in [('old',be),('new',lab)]:
 s=(d/'source/kern_gen11.cpp').read_text()
 start=s.index('static bool xeRecResubmitPendingIfDropped(void *acc, uint32_t engine) {')
 end=s.index('static bool xeRecResetGraphicsEngine(',start)
 (a/(tag+'.inc')).write_text(s[start:end])
for h in ['ASUSResetPendingReplay.hpp','ASUSCsbSemWaitFix.hpp']:
 must(sha(be/'source'/h)==sha(lab/'source'/h),h)
with tempfile.TemporaryDirectory(dir=r) as d:
 for mode,args in [('fast',['-O2']),('checked',['-O1','-fsanitize=address,undefined','-fno-sanitize-recover=all'])]:
  bin=Path(d)/mode
  sp.run(['/usr/bin/clang++','-std=c++17','-Wall','-Wextra','-Werror','-I',a,'-I',lab/'source',*args,r/'工具/model.cpp','-o',bin],check=True)
  s=sp.check_output([bin],text=True)
  (a/(mode+'.log')).write_text(s)
  print(mode,s.splitlines()[0])
must((a/'fast.log').read_bytes()==(a/'checked.log').read_bytes(),'mismatch')

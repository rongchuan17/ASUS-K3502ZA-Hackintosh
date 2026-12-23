from prepare import *
import tempfile,re
def extract(p):
 s=(p/'source/kern_gen11.cpp').read_text()
 def part(x,y):return s[s.index(x):s.index(y,s.index(x))]
 return part('int gXeCsbHeadFix =','static void xeCsbPreempt(')+part('uint32_t gRecRcsPostCbOk =','uint64_t gXeFwHoldNs')+part('static ASUSRcsResetWa::Diag801Record gDiag801','static uint32_t gDiag801Published')+part('static inline void xeRecNoteRcsCsbComplete(void *that) {' if p==ref else '// Diagnostic state only. Native submission','// Called under gFwGraceLock.')
if __name__=='__main__':
 with tempfile.TemporaryDirectory(dir=root) as tmp:
  d=Path(tmp)
  for name,source in [('old',ref),('new',lab)]:
   code=extract(source)
   (a/(name+'.inc')).write_text(code);(d/'selected.inc').write_text(code)
   for opt,opts in [('fast',['-O2']),('checked',['-O1','-fsanitize=address,undefined','-fno-sanitize-recover=all'])]:
    exe=d/'test'
    sp.run(['/usr/bin/clang++','-std=c++17','-Wno-multichar','-I',source/'source','-I',d,*opts,*(['-DNEW'] if name=='new' else []),t/'fixture.cpp','-o',exe],check=True)
    text=sp.check_output([exe],text=True,timeout=30);print(name,opt,text,flush=True)
    (a/(name+'-'+opt+'.log')).write_text(text)

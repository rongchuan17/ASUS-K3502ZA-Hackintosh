"""Stage a diagnostic-only delta in a temporary tree. No linking or installation."""
from pathlib import Path
import subprocess as sp,hashlib,difflib,json,tempfile
root=Path(__file__).resolve().parents[1]
orig=next(root.parent.glob('26-v9be系统级*'))/'候选/kernel-v9be2'
dest=root/'候选/ccs-observer'
h='ASUSCcsTimeoutObservation.hpp'
hdr='ASUSUiTimeoutDiag.hpp'
cpp='kern_gen11.cpp'
diff=[]
def patch(f,edits):
 src=orig/'source'/f
 if hashlib.sha256(src.read_bytes()).hexdigest()!=manifest[f]:raise ValueError(f)
 initial=src.read_text()
 text=initial
 for a,b in edits:
  if text.count(a)!=1:raise ValueError(a)
  text=text.replace(a,b)
 diff.extend(difflib.unified_diff(initial.splitlines(True),text.splitlines(True),'a/'+f,'b/'+f))
 (stage/f).write_text(text)
manifest=json.loads((orig/'candidate-build/source-manifest-before.json').read_text())
with tempfile.TemporaryDirectory(dir=dest) as tmp:
 stage=Path(tmp)
 (stage/h).write_bytes((dest/h).read_bytes())
 diff.extend(difflib.unified_diff([], (dest/h).read_text().splitlines(True),'/dev/null','b/'+h))
 patch(hdr,[('#include "ASUSWakeEpochTrace.hpp"','#include "ASUSWakeEpochTrace.hpp"\n#include "'+h+'"'),('static OrphanState orphanState;', 'static OrphanState orphanState;\nstatic ASUSCcsTimeoutObservation::State ccsObservation{};'),('    observeEngineTimeout(*rec);','    ASUSCcsTimeoutObservation::observe(ccsObservation,*rec);\n    observeEngineTimeout(*rec);')])
 lines=''.join('\t\t\tpub32("xe-ccs-timeout-'+key+'-mask", __atomic_load_n(&ASUSUiTimeoutDiag::ccsObservation.'+key+',__ATOMIC_RELAXED));\n' for key in ('seen','repeated','empty','invalid'))
 marker='\t\t\tif (allPublished) diagPublishedOnce = true;'
 patch(cpp,[('v9be2-rcs-bounded-restore','v9be2-ccs-observer-local'),(marker,lines+marker)])
 (dest/'observer.diff').write_text(''.join(diff))
 sp.run(['/usr/bin/clang++','-std=c++17','-Wall','-Wextra','-Werror',dest/'test.cpp','-o',stage/'test'],check=True)
 sp.run([stage/'test'],check=True)
 log=json.loads((orig/'candidate-build/log.json').read_text())
 args,=[x['argv'][:-4] for x in log if x['argv'][-3:-2]==[str(orig/'source'/cpp)]]
 if args[0]!='/usr/bin/clang++' or '-mkernel' not in args:raise ValueError('compiler')
 sp.run(args+['-I'+str(orig/'source'),'-c',stage/cpp,'-o',stage/'check.o'],check=True)
 print('PASS kernel translation unit only, no kext built or loaded')

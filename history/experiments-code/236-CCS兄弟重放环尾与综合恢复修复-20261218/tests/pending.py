"""Exercise the actual outer reset, pre/post snapshots and manual submit decision."""
from pathlib import Path
import subprocess as sp
import sys
old=next(Path('..').glob('231-*/source'))
# Reuse exact CCS2 reset fixture and extraction. Only the MMIO/native calls are simulated.
exec(Path('tests/order.py').read_text().split("for label,opts in")[0])
for root in ([old] if '--before' in sys.argv else [old,Path('source')]):
    baseline=root==old
    src=(root/'kern_gen11.cpp').read_text()
    prefix=Path('tests/order.py').read_text()
    exec(prefix[prefix.index('parts=['):prefix.index("s=Path('tests/order.cpp')")])
    parts.append(get('static bool xeRecResubmitPendingIfDropped(void *acc, uint32_t engine, const ASUSResetPendingReplay::PreResetState &pre) {','static bool xeRecResetGraphicsEngine(void *ring, void *ctx) {'))
    stub=Path('tests/order.cpp').read_text()
    start=stub.index('static bool xeRecResubmitPendingIfDropped(')
    stub=stub[:start]+'''static uint64_t gOrgCs5Submit;
namespace ASUSCsbSemWaitFix { constexpr uint32_t kRingOffsetMask=0x001ffffc; }
static bool xeRecResubmitPendingIfDropped(void*,uint32_t,const ASUSResetPendingReplay::PreResetState&);
'''+stub[stub.index('static bool asusBcsOriginalReset',start):]
    stub=stub[:stub.index('static void native(')]+stub[stub.index('static void init('):stub.index('int main()')]
    stub=stub.replace('#include "wrapper.inc"\n','').replace('static void (*change)(unsigned);\n','')
    stub=stub.replace('static void init(', 'static void native(void*,uint32_t,void*);\nstatic void init(')
    stub=stub.replace('/*DRIVER*/','\n'.join(parts))
    stub=stub.replace('if (!p)return false;', 'if (!p || (++reads==failAt))return false;')
    stub=stub.replace('namespace ASUSUiTimeoutDiag {','static int failAt=-1, reads; static unsigned elMask,elIndex,slotReads;\nnamespace ASUSUiTimeoutDiag {')
    stub=stub.replace('static uint32_t reg[','static bool badHws;\nstatic uint32_t reg[').replace('reg[a/4]=v;', 'reg[a/4]=(badHws && a==0x1a080)?0x40009000u:v;')
    stub=stub.replace('memcpy(&v,(void*)(p+off),sizeof(v));return true;', '''memcpy(&v,(void*)(p+off),sizeof(v));
 if(elMask && off==0x30 && sizeof(v)==32 && (elMask & (1u<<slotReads++))){
  uint64_t el=0x1234;
  memcpy((uint8_t*)&v+elIndex*8,&el,8);
 }
 return true;''')
    code=stub+Path('tests/pending.cpp').read_text()
    label='ccs2' if baseline else 'ccs3'
    cpp='tmp/'+label+'-pending.cpp'
    Path(cpp).write_text(code)
    for mode,flags in [('O2',['-O2']),('ASAN_UBSAN',['-O1','-fsanitize=address,undefined','-fno-sanitize-recover=all'])]:
        exe='tmp/'+label+'-pending-'+mode
        print(label,mode,flush=True)
        sp.run(['clang++','-std=c++17','-Wall','-Wextra','-Werror','-Wno-unused-variable','-Wno-unused-function','-I'+str(root),'-DOLD='+str(int(baseline)),*flags,cpp,'-o',exe],check=True)
        sp.run([exe],check=True)

from pathlib import Path
import shutil
base=next(Path('..').glob('142-*/候选/q6'))
out=Path('候选/q7')
src=out/'source'
shutil.copytree(base/'source',src)
shutil.copyfile('AsusQ7.hpp',src/'AsusQ7.hpp')
(out/'build.py').write_text((base/'build.py').read_text().replace('Q5Slot3GT1Q6','Q5Slot3GT1Q6Q7'))
p=src/'kern_gen11.cpp'
s=p.read_text()
def edit(a,b):
 global s
 assert s.count(a)==1,a
 s=s.replace(a,b)
edit('q5-slot3-gt1-q6','q5-slot3-gt1-q6-q7')
anchor='static uint64_t xeDpSubmit(void *that, void *t) {'
edit(anchor,'''#include "AsusQ7.hpp"
static AsusQ7::Trace<4096> q7Push={};
static AsusQ7::Trace<2048> q7Display={};
'''+anchor)
for hook,kind in [('DpSubmit','Submit'),('DpIsComplete','r?AsusQ7::TestTrue:AsusQ7::TestFalse'),('DpSignal','Signal'),('DispStamp','Stamp')]:
 line,=[l for l in s.splitlines() if 'FunctionCast(xe'+hook+',' in l]
 record=kind if kind.startswith('r?') else 'AsusQ7::'+kind
 edit(line,'    const uint64_t q7Start=mach_absolute_time();\n'+line.replace('return FunctionCast','uint64_t result=FunctionCast')+'\n    q7Display.record('+record+',q7Start,mach_absolute_time());'+('\n    return result;' if hook=='DpSubmit' else ''))
edit('const bool traceBcs=__atomic_load_n(&gAsusBcsReady,__ATOMIC_ACQUIRE) && traceCtx && traceCtx[0x6c]==2;', '''const unsigned q7Engine=__atomic_load_n(&gAsusBcsReady,__ATOMIC_ACQUIRE) && traceCtx ? traceCtx[0x6c] : 0xffu;
    const bool traceBcs=q7Engine==2;''')
line,=[l for l in s.splitlines() if 'FunctionCast(xeS5Push,' in l]
edit(line,'    const uint64_t q7Start=q7Engine==0?mach_absolute_time():0;\n'+line+'\n    if(q7Start)q7Push.record(AsusQ7::Push,q7Start,mach_absolute_time());')
line='svc->setProperty("xe-q6-trace",detail,sizeof(detail));'
edit(line,line+'''
                static uint64_t pushes[4099]={},display[2051]={};
                q7Push.snapshot(pushes);
                pushes[4098]=mach_absolute_time();
                q7Display.snapshot(display);
                display[2050]=mach_absolute_time();
                svc->setProperty("xe-q7-push",pushes,sizeof(pushes));
                svc->setProperty("xe-q7-display",display,sizeof(display));''')
p.write_text(s)
s=(base.parents[1]/'verify.py').read_text().replace('134-*/候选/gt1','142-*/候选/q6').replace("Path('候选/q6","Path('候选/q7").replace("'AsusQ5.hpp','ASUSRcsPriSched.hpp'","'AsusQ7.hpp'")
Path('verify.py').write_text(s)

from pathlib import Path
import difflib
base=next(Path('..').glob('107-*/候选/q3/source'))
out=Path('候选/q4/source')
def save(name,s):
 old=(base/name).read_text()
 (out/name).write_text(s)
 Path(name+'.diff').write_text(''.join(difflib.unified_diff(old.splitlines(True),s.splitlines(True))))
name='ASUSCsbSemWaitFix.hpp'
s=(base/name).read_text().replace('DelayUsFn &&delayUs) {','DelayUsFn &&delayUs, void (*reject)(unsigned,unsigned)=nullptr) {')
a='__atomic_fetch_add(&state.stats.invalidWaitSlotCount, 1u, __ATOMIC_RELAXED);'
items=s.split(a);assert len(items)==6
s=items[0]
for reason,rest in zip(['1u','chIdx>=kMaxChannels ? 2u : 3u','4u','5u','!waitStamp ? 6u : (waitIdx>=kMaxChannels ? 7u : 8u)'],items[1:]):
 s+=a+'\n        if (reject) reject(eng,'+reason+');'+rest
save(name,s)
name='kern_gen11.cpp'
s=(base/name).read_text().replace('q3-slot3','q4-slot3')
def one(a,b):
 global s
 assert s.count(a)==1,a
 s=s.replace(a,b)
a='static AsusQ3::Trace q3{};'
one(a,a+'''
#include "AsusQ4.hpp"
static AsusQ4::Trace q4{};
static void q4Fault(unsigned engine,unsigned reason) {
    q4.fault(engine,reason,mach_absolute_time(),ASUSWakeEpochTrace::currentEpochValue());
}''')
a='[](uint32_t us) { IODelay(us); });\n\t\tif (act == ASUSCsbSemWaitFix'
one(a,a.replace('});','},q4Fault);'))
a='q3.finish(phase,mach_absolute_time());'
assert s.count(a)==2
s=s.replace(a,a+'\n    q4.extend(phase.engine,phase.last,phase.enter,phase.complete);')
for eng in ['Rcs','Ccs','Bcs']:
 for reason in ['Switch','Idle']:
  if eng=='Ccs' and reason=='Idle':continue
  a='__atomic_fetch_add(&gAsus'+eng+reason+'WaitTimeouts,1u,__ATOMIC_RELAXED);'
  one(a,a+'\n            q4Fault(eng,AsusQ4::'+reason+'Timeout);')
a='svc->setProperty("xe-q3-trace",phases,sizeof(phases));'
one(a,a+'''
                static uint64_t rare[642]={};
                q4.snapshot(rare);
                svc->setProperty("xe-q4-trace",rare,sizeof(rare));''')
save(name,s)

from pathlib import Path
src=next(Path('..').glob('129-*/候选/q5/source/kern_gen11.cpp'))
s=src.read_text()
def one(a,b):
 global s
 assert s.count(a)==1,a
 s=s.replace(a,b)
one('q5-slot3','q5-slot3-gt1')
one('static AsusQ5::Trace q5{};', '''static AsusQ5::Trace q5{};
#include "AsusGT1.hpp"
static AsusGT1::Trace gt1{};''')
one('uint64_t maxLiveNs = 0ULL;','uint64_t maxLiveNs = 0ULL;\n        unsigned longest = 6u;')
one('maxLiveNs = age;', 'maxLiveNs = age;\n                    longest = unsigned(e);')
one('floorMhz = ASUSGtFreqPolicy::selectAdaptiveFloorMhz(', 'const auto prior = gXeGtPolicyState.curFloorMhz;\n            floorMhz = ASUSGtFreqPolicy::selectAdaptiveFloorMhz(')
a='__atomic_store_n(&gXeGtPolicyBusy, 0u, __ATOMIC_RELEASE);'
one(a,'''floorMhz = gt1.adjust(cfg,prior,floorMhz,val,nowNs,maxLiveNs,longest,[](unsigned e){
                return __atomic_load_n(&gXeEngBusyStartNs[e],__ATOMIC_RELAXED);
            });
            '''+a)
a='svc->setProperty("xe-q5-trace",choices,sizeof(choices));'
one(a,a+'''
                static uint64_t gtSample[261]={};
                gt1.snapshot(gtSample);
                svc->setProperty("xe-gt1-trace",gtSample,sizeof(gtSample));''')
Path('候选/gt1/source/kern_gen11.cpp').write_text(s)
p=next(Path('..').glob('129-*/verify.py')).read_text().replace('候选/q5','候选/gt1').replace('123-*/候选/q4','129-*/候选/q5').replace("'AsusQ5.hpp','ASUSRcsPriSched.hpp'","'AsusGT1.hpp'")
Path('verify.py').write_text(p)

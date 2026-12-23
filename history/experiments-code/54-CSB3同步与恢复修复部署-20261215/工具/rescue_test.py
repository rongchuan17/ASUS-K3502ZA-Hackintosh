"""Compile the actual timeout helper with simulated stamp reads and a native notification stub."""
from pathlib import Path
import tempfile,subprocess as sp
d=Path('候选/kernel-v9bf2-csb3/source')
s=(d/'ASUSUiTimeoutDiag.hpp').read_text()
t=Path('工具/test_v9bf.cpp').read_text()
source='''#include <cassert>
#include <cstdio>
#include <cstring>
#include "ASUSStrandedChannelDiag.hpp"
'''+t[t.index('struct FakeStamp'):t.index('void testStrandedChannelDiag()')]+'''
using Stamp=FakeStamp;
static Stamp simulated{};
static uint64_t schedulerVtable;
static unsigned called;
static bool finishNow;
template<class T> static bool read(uint64_t addr,uint64_t off,T &out){
    if(!addr)return false;
    std::memcpy(&out,(const void*)(addr+off),sizeof(out));
    return true;
}
static void stamp(Stamp &out,void *,uint32_t){out=simulated;}
static bool native(uint64_t scheduler,uint32_t engine){
    assert(scheduler==simulated.scheduler && engine==1); ++called;
    if(finishNow)simulated.returned=simulated.submitted;
    return true;
}
'''+s[s.index('static ASUSStrandedChannelDiag::State'):s.index('static mach_vm_address_t originalTimeout')]+s[s.index('static void rescueAfterNative'):s.index('static void *timeout(')]+'''
int main(){
'''+t[t.index('    FakeKernelMem mem{};'):t.index('    auto reader = []')]+'''
    schedulerVtable=vt;
    mem.cs[0x1c3c]=1;
    uint64_t &item=*reinterpret_cast<uint64_t*>(mem.cs+0x1400+28*32);
    item=0x1234;
    simulated=st;
    auto run=[&](){rescueAfterNative(mem.machine,28,st,st,nullptr);};
    run();assert(rescueNoNotify==1&&!strandedDiag.satisfiedWaitWakeCount);
    notifyEngineFn=native;
    simulated.submitted++;
    run();assert(rescueChanged==1 && !called);
    simulated=st;
    run();assert(called==1 && !rescueAdvanced && strandedDiag.satisfiedWaitWakeCount==1);
    run();assert(called==1);
    st.time+=6000000000ULL;simulated=st;
    finishNow=true;
    run();assert(called==2 && rescueAdvanced==1);
    st.time+=6000000000ULL;simulated=st;
    mem.peerChannelStamp[0]=498;
    *reinterpret_cast<uint64_t*>(mem.cs+0x240)=1ULL<<28;
    *reinterpret_cast<uint64_t*>(mem.chanRing+0x4048)=5;
    run();assert(called==2);
    *reinterpret_cast<uint64_t*>(mem.cs+0x240)=0;
    *reinterpret_cast<uint64_t*>(mem.cs+0x3c0)=0;
    run();assert(rescueNoMask==1 && called==2);
    printf("PASS notified=%u immediate_done=%u no_mask=%u changed=%u no_notify=%u\\n",called,rescueAdvanced,rescueNoMask,rescueChanged,rescueNoNotify);
}
'''
with tempfile.TemporaryDirectory() as td:
    p=Path(td)/'rescue.cpp'
    p.write_text(source)
    for opts in [['-O2'],['-O1','-fsanitize=address,undefined','-fno-sanitize-recover=all']]:
        sp.run(['clang++','-std=c++17',*opts,'-I',d,p,'-o',p.with_suffix('')],check=True)
        sp.run([p.with_suffix('')],check=True)

"""Pure user-space test. All registers and timers are simulated. No kext, MMIO, or GPU invocation."""
from pathlib import Path
import tempfile,hashlib,subprocess,re
d=Path(__file__).resolve().parent
k,=d.parent.glob('246-*/kernel/source')
for f in ('kern_gen11.cpp','kern_gen11.hpp','ASUSFwGracePolicy.hpp','ASUSBootFwGuard.hpp','kern_green.hpp','kern_xepm.cpp'):
    print(f,hashlib.sha256((k/f).read_bytes()).hexdigest(),flush=True)
def lines(f,a,b):
    return ''.join((k/f).read_text().splitlines(True)[a-1:b])
def source(a,b):
    return lines('kern_gen11.cpp',a,b)
def header(a,b):
    return lines('kern_gen11.hpp',a,b)
# Preserve the operational body after the disabled boot-only diagnostic block.
fw=source(16408,16408)+source(16767,17006)
prep=source(3878,4047)
idle=source(17952,17974)
code=r"""
#include "ASUSFwGracePolicy.hpp"
#include "ASUSBootFwGuard.hpp"
#include <cstdio>
#include <cassert>
#include <cstring>
#include <cstddef>
#include <initializer_list>
#define xeEv(...) ((void)0)
#define asusWakeSourceEvent(...) ((void)0)
#define SYSLOG(...) ((void)0)
#define FunctionCast(fn,org) (org)
#define RING_INSTDONE(x) 0x206c
namespace K3502ZADefaults {constexpr bool XeFix=true;}
using IOSimpleLock=int;using IOInterruptState=int;
static int lk=1;static int *gFwGraceLock=&lk,*gFwLock=&lk,*gFwGraceTc=&lk;
static void *gFwGraceAcc;
static uint32_t gFwRef[8][4]={},gFwGraceTimerGen=0;
static uint64_t tick=1000000000ULL,scheduled=0;
static void thread_call_enter_delayed(int*,uint64_t dl){scheduled=dl;}
#define IOSimpleLockLockDisableInterrupt(l) 0
#define IOSimpleLockUnlockEnableInterrupt(l,i) ((void)0)
#define IOSimpleLockAlloc() (&lk)
#define IOSimpleLockFree(l) ((void)0)
#define checkKernelArgument(s) false
#define PE_parse_boot_argn(...) false
#define kMillisecondScale 1000000ull
static void clock_get_uptime(uint64_t *v){tick+=1000;*v=tick;}
static void clock_interval_to_deadline(uint32_t t,uint64_t scale,uint64_t *v){*v=tick+t*scale;}
static uint64_t mach_absolute_time(){return tick;}
static void absolutetime_to_nanoseconds(uint64_t t,uint64_t *v){*v=t;}
static void IOPause(unsigned ns){tick+=ns;}
static void IODelay(unsigned us){tick+=us*1000ull;}
static ASUSFwGracePolicy::State gFwGraceState{};
static void xeFwGraceEnsureLock(){}
static void xeFwGraceSyncAtomicStats(){gFwGraceTimerGen=gFwGraceState.timerGen;}
static void xeFwGracePublishBegin(bool){}
using thread_call_param_t=void*;
static int gXeAsyncIdle=1,gXeAsyncCcs=1,gXeAsyncMedia=1,gXeBcsIdle=1,gXeFwGraceMs=10;
static unsigned ackReads,submitted,loReads;
static uint32_t ack,lo,hi,doneReg;
static bool boundary;
struct Device{
    void *framecont=nullptr;
    bool (*oIGScheduler5IsGpuIdle)(const void*)=[](const void*){return false;};
    bool (*oIGScheduler4IsGpuIdle)(const void*)=[](const void*){return false;};
    uint32_t mmioLength(){return 0x200000;}
    void writeReg32(unsigned,unsigned){}
    uint32_t readReg32(unsigned r){
        if(r==0x206c)return doneReg;
        if((r&4095)==0x234){loReads++;return boundary && loReads>400?1:lo;}
        if((r&4095)==0x238)return hi;
        ackReads++;
        return ack;
    }
} device;
namespace NGreen {Device *callback=&device;}
static Device *callback=&device;
static uint32_t wrapReadRegister32(void*,uint32_t r){return device.readReg32(r);}
static void wrapWriteRegister32(void*,uint32_t,uint32_t){}
static uint64_t gOrgPrepSubmit(void*,uint32_t,uint32_t,const uint32_t*){submitted++;return 1;}
namespace Gen11 {
    bool pollRegisterDeadline(uint32_t,uint32_t,uint32_t,uint64_t);
    bool pollRegister(uint32_t,uint32_t,uint32_t,uint32_t);
    bool forceWakeWaitAckFallbackDeadline(uint32_t,uint32_t,uint32_t,uint32_t,uint64_t);
    bool wrapIGScheduler5IsGpuIdle(const void*);
    bool wrapIGScheduler4IsGpuIdle(const void*);
    void forceWake(void*,bool,uint32_t,uint8_t);
    void xeForceWakePub(void *a,bool set,uint32_t dom,uint8_t ctx){forceWake(a,set,dom,ctx);}
}
"""
globals_used=set(re.findall(r'\bg[A-Z]\w+',prep))
decl=[g for g in sorted(globals_used) if g not in code]
code+='static uint32_t '+','.join(decl)+';\n'
code+=header(541,560)+header(669,675)+header(1087,1095)+source(2398,2401)+source(15793,15815)+source(2734,2745)
code+=fw+source(3821,3857)+prep+idle
code+=r"""
struct Stream{uint64_t unused[2];void *dev;uint64_t spare[2];uint8_t *eng;};
static_assert(offsetof(Stream,dev)==16 && offsetof(Stream,eng)==40);
void run(const char *label,uint8_t engine,uint32_t sample,uint32_t low,uint32_t high,int n,bool edge=false){
    assert(!gFwGraceState.heldDom);
    gFwGraceState={};gFwGraceTimerGen=0;
    submitted=ackReads=loReads=0;scheduled=0;boundary=edge;
    ack=sample;lo=low;hi=high;
    auto timeouts=gFwAckReqTimeouts,invalid=gFwAckInvalidReads,sw=gAsusRcsSwitchWaitTimeouts,idl=gAsusRcsIdleWaitTimeouts;
    auto cc=gXeCcsIdlwN,all=gIdlwTimeout,csw=gAsusCcsSwitchWaitTimeouts;
    Stream cs{};cs.eng=&engine;cs.dev=&device;
    unsigned first=0;uint64_t start=tick;
    for(int i=0;i<n;i++){
        if(i)tick+=4000000;
        if(scheduled && tick>=scheduled){scheduled=0;xeFwGraceWorker(nullptr,nullptr);}
        xePrepSubmit(&cs,0,0,nullptr);
        if(!i)first=ackReads;
    }
    printf("%s engine=%u ack=%08x reqTO=%u invalid=%u reads_first=%u reads_later=%u held=%u hits=%u prep_calls=%u sim_us=%llu switchTO=%u rcsIdleTO=%u ccsIdleLoops=%u globalIdleTO=%u ccsSwitchTO=%u\n",label,engine,ack,gFwAckReqTimeouts-timeouts,gFwAckInvalidReads-invalid,first,ackReads-first,gFwGraceState.heldDom,gFwGraceState.hits,submitted,(tick-start)/1000,gAsusRcsSwitchWaitTimeouts-sw,gAsusRcsIdleWaitTimeouts-idl,gXeCcsIdlwN-cc,gIdlwTimeout-all,gAsusCcsSwitchWaitTimeouts-csw);
    assert(submitted==n && first>0);
    if(!gXeFwGraceMs){assert(first && ackReads>first && gFwGraceState.hits==0 && !gFwGraceState.heldDom);}
    else if(n>1)assert(ackReads==first && gFwGraceState.hits==n-1 && gFwGraceState.heldDom==1);
    if(ack!=8)assert(gFwAckReqTimeouts-timeouts==(gXeFwGraceMs?1:n));
    if(edge) assert(gAsusRcsIdleWaitTimeouts==idl && gIdlwTimeout==all+1);
    tick+=12000000;xeFwGraceWorker(nullptr,nullptr);
    assert(gFwGraceState.heldDom==0 && !gFwRef[0][3]);
}
int main(){
    run("control",0,8,1,0,101);
    run("missing",0,0,1,0,101);
    run("invalid",0,UINT32_MAX,1,0,101);
    run("ccs_missing",1,0,1,0,101);
    gXeFwGraceMs=0;
    run("grace_zero_control",0,0,1,0,3);
    gXeFwGraceMs=10;
    run("busy",0,8,0x40018098,1,1);
    run("ccs_busy",1,8,0x40018098,1,1);
    run("all_invalid",0,UINT32_MAX,UINT32_MAX,UINT32_MAX,1);
    run("last_poll_success",0,8,0x18098,1,1,true);
    for(uint32_t rd:{0u,0xfffffffcu,0xfffffffeu,0xffffffffu}){
        doneReg=rd;
        bool a=Gen11::wrapIGScheduler4IsGpuIdle(nullptr),b=Gen11::wrapIGScheduler5IsGpuIdle(nullptr);
        printf("idle native=0 instdone=%08x scheduler4=%d scheduler5=%d\n",rd,a,b);
        assert(a==b && a==(rd>=0xfffffffeu));
    }
}
"""
with tempfile.TemporaryDirectory() as tmp:
    f=Path(tmp)/'probe.cpp'
    f.write_text(code)
    for flags in (['-O2'],['-O1','-fsanitize=address,undefined','-fno-sanitize-recover=all']):
        print(*flags,flush=True)
        subprocess.run(['clang++','-std=c++17',*flags,'-I',k,f,'-o',f.with_suffix('')],check=True)
        subprocess.run([f.with_suffix('')],timeout=10,check=True)

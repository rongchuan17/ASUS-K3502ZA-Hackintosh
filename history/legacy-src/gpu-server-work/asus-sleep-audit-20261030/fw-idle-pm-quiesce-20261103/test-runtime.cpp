#include "HardwareAdmission.hpp"
#include "PeriodicThreadCall.hpp"
#include "FwIdleRelease.hpp"
#include "project/src/NootedGreen/ASUSDirectLrca.hpp"
#include <atomic>
#include <cassert>
#include <chrono>
#include <condition_variable>
#include <cstdio>
#include <cstring>
#include <functional>
#include <future>
#include <mutex>
#include <string>
#include <thread>
#include <vector>

static std::atomic<unsigned> contextRetains{0},contextReleases{0};
#include "MockTimerRuntime.inc"
static thread_local unsigned nativeDepth=0;
using IOLock=std::mutex;
using IOSimpleLock=std::mutex;
using IOInterruptState=unsigned;
using mach_vm_address_t=uintptr_t;
static std::atomic<unsigned> nativeSleepCalls{0},nativeStopCalls{0};
static std::atomic<bool> pauseClock{false},clockEntered{false},releaseClock{false};
static std::condition_variable admissionChanged;
static IOLock *IOLockAlloc(){return new IOLock;}
static void IOLockLock(IOLock *p){assert(!nativeDepth);p->lock();}
static void IOLockUnlock(IOLock *p){assert(!nativeDepth);p->unlock();}
static void IOSimpleLockLock(IOSimpleLock *p){p->lock();++nativeDepth;}
static void IOSimpleLockUnlock(IOSimpleLock *p){assert(nativeDepth);--nativeDepth;p->unlock();}
static unsigned IOSimpleLockLockDisableInterrupt(IOSimpleLock *p){IOSimpleLockLock(p);return 0;}
static void IOSimpleLockUnlockEnableInterrupt(IOSimpleLock *p,unsigned){IOSimpleLockUnlock(p);}
struct KernelHardwareAdmissionRuntime {
    using Lock=IOLock *;
    Lock allocateLock(){return IOLockAlloc();}
    void acquire(Lock l){IOLockLock(l);}
    void unlock(Lock l){IOLockUnlock(l);}
    void wait(Lock l,void *){std::unique_lock<std::mutex> hold(*l,std::adopt_lock);admissionChanged.wait(hold);hold.release();}
    void notify(Lock,void *){admissionChanged.notify_all();}
    uintptr_t currentThread(){static thread_local unsigned id;return reinterpret_cast<uintptr_t>(&id);}
    bool waitAllowed(){return nativeDepth==0;}
};
static void clock_interval_to_deadline(uint32_t ms,unsigned,uint64_t *p){*p=uint64_t(std::chrono::steady_clock::now().time_since_epoch().count())+uint64_t(ms)*1000000;}
static void clock_get_uptime(uint64_t *p){
    if(pauseClock.load()){
        clockEntered=true;while(!releaseClock.load())std::this_thread::yield();
    }
    *p=uint64_t(std::chrono::steady_clock::now().time_since_epoch().count());
}
constexpr unsigned kMillisecondScale=1,FORCEWAKE_ACK_TIMEOUT_MS=50;
constexpr unsigned DOM_RENDER=1,DOM_MEDIA=2,DOM_BLITTER=4;
struct Engine {uint32_t req,ack;};
static Engine fwMediaEngines[]={{0xa540,0xd50},{0xa560,0xd70}};
static uint32_t fwReqReg(unsigned d){return d==1?0xa278:0xa188;}
static uint32_t fwAckReg(unsigned d){return d==1?0xd84:0x130044;}
static IOSimpleLock nativeFwLock,customFwLock;
static IOSimpleLock *gFwLock=&customFwLock;
static IOSimpleLock *xeAppleFwLock(uint8_t *){return &nativeFwLock;}
static void *gFwAccel=nullptr;
static uint32_t gFwActSeq=1,gCs5SubmitN=2,gFwRef[8][4]={};
static uint32_t gFwLeakDrops=0,gFwLeakDom=0,gRc6IdleMs=500;
static uint64_t gFwLeakCaller=0,gFwLastGetCaller[8]={};
static int gRc6FwDrop=1,gRc6FwOn=1;
static bool checkKernelArgument(const char *s){return !std::strcmp(s,"-ngreenxefix");}
#define FunctionCast(fn,address) reinterpret_cast<decltype(&fn)>(address)
#include "runtime-under-test.inc"

static bool nativeSleep(void *,int,bool){
    assert(FwIdlePm::gate.snapshot().active==0);++nativeSleepCalls;return true;
}
static void nativeStop(void *,void *){assert(FwIdlePm::gate.snapshot().active==0);++nativeStopCalls;}
static void waitUntil(const std::function<bool()> &test){
    auto end=std::chrono::steady_clock::now()+std::chrono::seconds(5);
    while(!test()&&std::chrono::steady_clock::now()<end)std::this_thread::yield();assert(test());
}
int main(int argc,char **argv){
    assert(argc==2);const std::string scenario=argv[1];
    using namespace FwIdlePm;
    want=initialized=true;ownerLock=IOLockAlloc();assert(gate.initialize());ioProfile=gfxProfile=1;
    originalSleep=reinterpret_cast<uintptr_t>(nativeSleep);originalStop=reinterpret_cast<uintptr_t>(nativeStop);
    std::vector<uint64_t> accelerator(0x1600/8),foreign(0x1600/8);
    std::vector<uint32_t> memory(0x200000/4,0);
    auto *acc=accelerator.data();gFwAccel=acc;
    auto *counts=reinterpret_cast<int32_t *>(reinterpret_cast<uint8_t *>(acc)+0x1290);
    if(scenario=="late-start"){
        assert(sleep(acc,3,true));bind(acc);start(acc,memory.data(),memory.size()*4);
        assert(quiesced&&timer.state()==Timer::New&&nativeSleepCalls==1&&!errors&&!contextRetains);
    }else{
        bind(acc);start(acc,memory.data(),memory.size()*4);
        assert(!errors&&gate.snapshot().running&&timer.state()==Timer::Running&&contextRetains==1);
        assert(timerRuntime.lastDelay==5000);
        if(scenario=="foreign-and-false"){
            assert(sleep(foreign.data(),3,true)&&!quiesced);
            assert(sleep(acc,3,false)&&!quiesced);
            for(unsigned i=0;i<3;++i){counts[i]=1;gFwRef[i][1]=2;}
            for(unsigned i=0;i<6;++i)tick();
            assert(drops==1&&gFwLeakDrops==1&&gFwLeakDom==7);
            for(unsigned i=0;i<3;++i)assert(!counts[i]&&!gFwRef[i][1]);
            for(auto reg:{0xa278U,0xa188U,0xa540U,0xa560U})assert(memory[reg>>2]==0x20000);
            assert(sleep(acc,3,true)&&quiesced&&timer.state()==Timer::Paused&&!errors);
            auto before=memory;counts[0]=7;gFwRef[0][1]=9;tick();assert(memory==before&&counts[0]==7&&gFwRef[0][1]==9);
        }else if(scenario=="inflight-cancel"){
            for(unsigned i=0;i<3;++i){counts[i]=1;gFwRef[i][1]=2;}
            for(unsigned i=0;i<5;++i)tick();
            memory[0xd84>>2]=2;pauseClock=true;
            std::thread body([]{tick();});waitUntil([]{return clockEntered.load();});
            std::atomic<bool> nativeReturned{false};
            std::thread pm([&]{assert(sleep(acc,3,true));nativeReturned=true;});
            waitUntil([]{return !gate.snapshot().running;});assert(!nativeReturned&&!nativeSleepCalls);
            releaseClock=true;body.join();pm.join();assert(cancellations>0&&nativeSleepCalls==1&&!errors);
            assert(gate.snapshot().active==0&&timer.state()==Timer::Paused);
        }else if(scenario=="unavailable-device"){
            for(unsigned i=0;i<3;++i){counts[i]=1;gFwRef[i][1]=2;}
            memory[(0x2000+0x9c)>>2]=0xffffffff;
            for(unsigned i=0;i<8;++i)tick();assert(!drops&&counts[0]==1&&gFwRef[0][1]==2);
            assert(sleep(acc,3,true)&&!errors);
        }else if(scenario=="duplicate-close-stop"){
            std::thread a([&]{assert(sleep(acc,3,true));});
            std::thread b([&]{stop(acc,nullptr);});a.join();b.join();
            assert(nativeSleepCalls==1&&nativeStopCalls==1&&sleeps==1&&stops==1&&!errors);
            assert(timer.state()==Timer::Paused&&!gate.snapshot().active);
        }else if(scenario=="actual-once-callback"){
            timerRuntime.dispatchAllowed();waitUntil([]{return __atomic_load_n(&ticks,__ATOMIC_RELAXED)>=5;});
            assert(sleep(acc,3,true)&&!errors&&timer.state()==Timer::Paused);
            timerRuntime.assertIdle();assert(!gate.snapshot().active);
        }else assert(false);
        assert(timer.shutdown());assert(contextRetains==contextReleases);
    }
    std::printf("{\"scenario\":\"%s\",\"errors\":%u,\"all_passed\":true}\n",scenario.c_str(),errors);
}

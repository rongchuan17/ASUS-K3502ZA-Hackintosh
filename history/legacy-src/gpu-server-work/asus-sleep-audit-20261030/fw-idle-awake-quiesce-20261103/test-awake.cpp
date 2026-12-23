#include "PeriodicThreadCall.hpp"
#include <atomic>
#include <cassert>
#include <chrono>
#include <condition_variable>
#include <cstdio>
#include <functional>
#include <future>
#include <mutex>
#include <string>
#include <thread>

static std::atomic<unsigned> contextRetains{0},contextReleases{0};
#include "MockTimerRuntime.inc"
using IOLock=std::mutex;
static IOLock *IOLockAlloc(){return new IOLock;}
static void IOLockLock(IOLock *l){l->lock();}
static void IOLockUnlock(IOLock *l){l->unlock();}
using thread_call_param_t=void *;
struct Qualifier {void (*fn)(void *,void *);void *context;};
using thread_call_t=Qualifier *;
constexpr unsigned THREAD_CALL_PRIORITY_HIGH=1,THREAD_CALL_OPTIONS_ONCE=1,kMillisecondScale=1;
static unsigned qualifierAllocations=0;
static std::atomic<uint64_t> qualifierDelay{0};
static Qualifier *thread_call_allocate_with_options(void (*f)(void *,void *),void *p,unsigned,unsigned){++qualifierAllocations;return new Qualifier{f,p};}
static bool thread_call_enter_delayed(Qualifier *,uint64_t deadline){qualifierDelay=deadline;return false;}
static void clock_interval_to_deadline(uint32_t ms,unsigned,uint64_t *p){*p=ms;}
static uint64_t mach_absolute_time(){return uint64_t(std::chrono::steady_clock::now().time_since_epoch().count());}
static void absolutetime_to_nanoseconds(uint64_t value,uint64_t *p){*p=value;}
static thread_call_t gFwIdleTc=nullptr;
static int gRc6FwOn=1;
static void *gFwAccel=nullptr;
static std::atomic<unsigned> bodies{0},hardware{0};
static std::atomic<bool> hold{false},entered{false},releaseBody{false},holdEpilogue{false},epilogueEntered{false},releaseEpilogue{false};
static void xeFwIdleWorker(void *,void *){
    assert(!gFwIdleTc);++bodies;entered=true;
    while(hold&&!releaseBody)std::this_thread::yield();
    ++hardware; // stands in for the unchanged body's full hardware/registry work
}
#include "runtime-under-test.inc"
static void waitUntil(const std::function<bool()> &f){
    auto end=std::chrono::steady_clock::now()+std::chrono::seconds(5);
    while(!f()&&std::chrono::steady_clock::now()<end)std::this_thread::yield();assert(f());
}
int main(int argc,char **argv){
    assert(argc==2);std::string test=argv[1];using namespace FwAwakeQuiesce;
    want=initialized=true;ownerLock=IOLockAlloc();int accelerator=0;
    if(test=="allocation-failure")runtime.failAllocate=true;
    if(test=="body-inflight"||test=="epilogue-inflight")hold=true;
    if(test=="epilogue-inflight"){
        holdEpilogue=true;runtime.afterThunk=[] {
            if(holdEpilogue){epilogueEntered=true;while(!releaseEpilogue)std::this_thread::yield();}
        };
    }
    start(&accelerator);
    if(test=="allocation-failure"){
        assert(phase==4&&errors==1&&!contextRetains&&!runtime.item);
        start(&accelerator);assert(qualifierAllocations==1&&phase==4);
        closeWhileAwake(nullptr,nullptr);assert(phase==4);
    }else{
        assert(phase==1&&!errors&&qualifierDelay==60000&&runtime.lastDelay==5000&&gFwAccel==&accelerator);
        assert(contextRetains==1&&timer.state()==Timer::Running&&!gFwIdleTc);
        if(test=="body-inflight"||test=="epilogue-inflight"){
            runtime.dispatchAllowed();waitUntil([]{return entered.load();});
            std::atomic<bool> done{false};std::thread closer([&]{closeWhileAwake(nullptr,nullptr);done=true;});
            waitUntil([]{return timer.state()==Timer::Closing;});assert(phase==2&&!done);
            releaseBody=true;
            if(test=="epilogue-inflight"){
                waitUntil([]{return epilogueEntered.load();});assert(!done&&phase==2);releaseEpilogue=true;
            }
            closer.join();assert(done);
        }else if(test=="concurrent-duplicate-close"){
            std::thread a([]{closeWhileAwake(nullptr,nullptr);});
            std::thread b([]{closeWhileAwake(nullptr,nullptr);});a.join();b.join();
        }else if(test=="actual-once"){
            runtime.dispatchAllowed();waitUntil([]{return bodies.load()>=5;});closeWhileAwake(nullptr,nullptr);
        }else if(test=="pending-cancel"){
            closeWhileAwake(nullptr,nullptr);assert(!bodies);
        }else assert(false);
        auto s=timer.snapshot();assert(phase==3&&!errors&&s.phase==Timer::Paused&&!s.inBody&&s.dispatches==s.completed);
        assert(closedNs>=startedNs&&startedNs);runtime.assertIdle();auto before=hardware.load();
        runtime.deliverStaleWhilePaused();assert(hardware==before);
        start(&accelerator);assert(timer.state()==Timer::Paused&&qualifierAllocations==1&&contextRetains==1);
        assert(timer.shutdown()&&contextReleases==1);
    }
    delete qualifier;
    std::printf("{\"scenario\":\"%s\",\"all_passed\":true}\n",test.c_str());
}

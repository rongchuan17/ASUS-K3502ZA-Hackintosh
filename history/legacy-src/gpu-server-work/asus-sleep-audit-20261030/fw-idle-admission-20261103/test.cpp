#include "HardwareAdmission.hpp"
#include "CancelableForceWakeAck.hpp"
#include <atomic>
#include <cassert>
#include <condition_variable>
#include <cstdio>
#include <functional>
#include <memory>
#include <mutex>
#include <thread>
#include <type_traits>
#include <utility>
#include <vector>

struct Runtime {
    using Lock=std::mutex *;
    std::vector<std::unique_ptr<std::mutex>> locks;
    std::condition_variable cv;
    bool mayWait=true;
    Lock allocateLock(){locks.emplace_back(new std::mutex);return locks.back().get();}
    void acquire(Lock l){l->lock();}
    void unlock(Lock l){l->unlock();}
    void wait(Lock l,void *){std::unique_lock<std::mutex> hold(*l,std::adopt_lock);cv.wait(hold);hold.release();}
    void notify(Lock,void *){cv.notify_all();}
    bool waitAllowed(){return mayWait;}
    uintptr_t currentThread(){static std::atomic<uintptr_t> next{0};thread_local uintptr_t id=++next;return id;}
};
struct MMIO {
    unsigned steps=0,reads=0,writes=0,delays=0,cancelAt=0,readyAt=0;
    bool heldFallback=false;
    std::function<bool()> cancelProbe;
    std::function<void(uint32_t)> afterWrite;
    std::vector<std::pair<uint32_t,uint32_t>> operations;
    bool cancelled(){return (cancelProbe&&cancelProbe())||(cancelAt&&steps>=cancelAt);}
    unsigned deadline(unsigned ms){return steps+ms;}
    bool before(unsigned d){return steps++<d;}
    uint32_t read(uint32_t reg){++reads;++steps;operations.push_back({reg,0});return (heldFallback?0x8000U:0U)|(readyAt&&reads>=readyAt?2U:0U);}
    void write(uint32_t reg,uint32_t val){++writes;++steps;operations.push_back({reg,val});heldFallback=(val&0x8000U)!=0;if(afterWrite)afterWrite(val);}
    void delay(unsigned v){++delays;++steps;operations.push_back({0xffffffffU,v});}
};
using Gate=HardwareAdmission<Runtime>;
static_assert(!std::is_move_constructible<Gate::Lease>::value,"lease must not cross threads by move");
int main(){
    unsigned scenarios=0;
    {
        Runtime rt;Gate g(rt);assert(!g.tryEnter()&&!g.open({1,true}));
        assert(g.initialize()&&!g.initialize()&&g.open(g.initialTicket()));
        auto lease=g.tryEnter();assert(lease&&!lease.cancelled());
        std::thread foreign([&]{assert(!lease&&lease.cancelled());});foreign.join();
        auto close=g.beginClose();assert(lease.cancelled()&&!g.tryEnter());
        assert(!g.drain(close)); // own lease must never wait on itself
        lease.reset();assert(g.drain(close)&&g.open(close));++scenarios;
        close=g.beginClose();auto newer=g.beginClose();assert(!g.drain(close)&&g.drain(newer));
        assert(!g.open(close)&&g.open(newer));++scenarios;
        close=g.beginClose(true);assert(g.drain(close)&&!g.open(close)&&!g.tryEnter());
        assert(g.snapshot().terminal);++scenarios;
    }
    {
        Runtime rt;Gate g(rt);assert(g.initialize()&&g.open(g.initialTicket()));
        auto close=g.beginClose();rt.mayWait=false;assert(!g.drain(close));rt.mayWait=true;
        assert(g.drain(close));++scenarios;
    }
    {
        Runtime rt;Gate g(rt);assert(g.initialize()&&g.open(g.initialTicket()));
        std::atomic<bool> done{false},release{false},inside{false};
        std::thread producer([&]{auto lease=g.tryEnter();assert(lease);inside=true;
            while(!release.load())std::this_thread::yield();
            assert(lease.cancelled());});
        while(!inside.load())std::this_thread::yield();auto close=g.beginClose();
        std::thread drainer([&]{assert(g.drain(close));done=true;});
        assert(!done);release=true;producer.join();drainer.join();assert(done);++scenarios;
    }
    {
        Runtime rt;Gate g(rt);assert(g.initialize()&&g.open(g.initialTicket()));
        std::atomic<bool> done{false};std::atomic<unsigned> hardware{0};std::vector<std::thread> producers;
        for(unsigned i=0;i<4;++i)producers.emplace_back([&]{while(!done){
            auto lease=g.tryEnter();if(lease&&!lease.cancelled())++hardware;
        }});
        for(unsigned i=0;i<300;++i){auto close=g.beginClose();assert(g.drain(close));
            auto frozen=hardware.load();for(unsigned j=0;j<10;++j)std::this_thread::yield();
            assert(hardware==frozen);assert(g.open(close));}
        auto close=g.beginClose(true);assert(g.drain(close));done=true;
        for(auto &t:producers)t.join();assert(!g.snapshot().active);++scenarios;
    }
    {
        MMIO rt;rt.readyAt=1;assert(CancelableForceWakeAck::wait(rt,1,2,2,2,0x8000,5)==CancelableForceWakeAck::Ready);
        assert(rt.writes==0);++scenarios;
    }
    {
        MMIO rt;assert(CancelableForceWakeAck::wait(rt,1,2,2,2,0x8000,5)==CancelableForceWakeAck::TimedOut);
        assert(rt.writes==20&&!rt.heldFallback&&rt.delays==10);++scenarios;
    }
    {
        MMIO rt;rt.readyAt=5;assert(CancelableForceWakeAck::wait(rt,1,2,2,2,0x8000,5)==CancelableForceWakeAck::Ready);
        assert(rt.writes==2&&!rt.heldFallback);++scenarios;
    }
    for(unsigned cancel=1;cancel<300;++cancel){
        MMIO rt;rt.cancelAt=cancel;auto result=CancelableForceWakeAck::wait(rt,1,2,2,2,0x8000,5);
        assert(result==CancelableForceWakeAck::Cancelled||result==CancelableForceWakeAck::TimedOut);
        assert(rt.writes%2==0&&!rt.heldFallback); // every fallback request was cleared
    }++scenarios;
    {
        Runtime rt;Gate g(rt);assert(g.initialize()&&g.open(g.initialTicket()));MMIO io;
        std::atomic<bool> fallbackSet{false},release{false},drained{false};
        io.afterWrite=[&](uint32_t value){if(value&0x8000U){fallbackSet=true;
            while(!release.load())std::this_thread::yield();}};
        std::thread worker([&]{auto lease=g.tryEnter();assert(lease);
            io.cancelProbe=[&]{return lease.cancelled();};
            assert(CancelableForceWakeAck::wait(io,1,2,2,2,0x8000,5)==CancelableForceWakeAck::Cancelled);
            assert(!io.heldFallback);io.cancelProbe={};});
        while(!fallbackSet.load())std::this_thread::yield();auto close=g.beginClose();
        std::thread owner([&]{assert(g.drain(close));assert(!io.heldFallback);drained=true;});
        assert(!drained);release=true;worker.join();owner.join();assert(drained&&io.writes==2);
        ++scenarios;
    }
    std::printf("{\"scenarios\":%u,\"close_open_cycles\":300,\"cancellation_cut_points\":299,\"all_passed\":true}\n",scenarios);
}

#include "V71HardwareGate.hpp"
#include <atomic>
#include <cassert>
#include <chrono>
#include <condition_variable>
#include <cstdio>
#include <functional>
#include <future>
#include <mutex>
#include <thread>
#include <vector>
#include <sys/mman.h>
using namespace std::chrono_literals;

struct Op {
    char kind;uint32_t offset,value;
    bool operator==(const Op &other)const{return kind==other.kind&&offset==other.offset&&value==other.value;}
};
static thread_local unsigned lockDepth=0;
struct Runtime {
    using Lock=std::mutex *;
    std::vector<Lock> owned;
    std::vector<Op> ops;
    bool failAllocation=false;
    std::function<void(char,uint32_t)> beforeAccess;
    ~Runtime(){assert(!lockDepth);for(auto *l:owned)delete l;}
    Lock allocateLock(){if(failAllocation)return nullptr;auto *l=new std::mutex;owned.push_back(l);return l;}
    unsigned acquire(Lock l){l->lock();++lockDepth;return 0;}
    void unlock(Lock l,unsigned){assert(lockDepth==1);--lockDepth;l->unlock();}
    uint32_t read32(volatile uint32_t *bar,uint32_t offset){
        assert(lockDepth==1);if(beforeAccess)beforeAccess('R',offset);
        auto value=bar[offset>>2];ops.push_back({'R',offset,value});return value;
    }
    void write32(volatile uint32_t *bar,uint32_t offset,uint32_t value){
        assert(lockDepth==1);if(beforeAccess)beforeAccess('W',offset);
        bar[offset>>2]=value;ops.push_back({'W',offset,value});
    }
};
using Gate=V71HardwareGate<Runtime>;
struct LegacyDevice {
    uint32_t *bar;std::vector<Op> ops;
    uint32_t readReg32(uint32_t offset){auto v=bar[offset>>2];ops.push_back({'R',offset,v});return v;}
    void writeReg32(uint32_t offset,uint32_t v){bar[offset>>2]=v;ops.push_back({'W',offset,v});}
};
struct NGreen {static LegacyDevice *callback;};
LegacyDevice *NGreen::callback=nullptr;
#define GGTT_PTE_LO(page) (0x800000U+(page)*8U)
#define GGTT_PTE_HI(page) (0x800004U+(page)*8U)
#define SYSLOG(...) ((void)0)
#include "legacy-v71-under-test.inc"
static uint32_t random32(uint32_t &seed){seed^=seed<<13;seed^=seed>>17;seed^=seed<<5;return seed;}
static Gate::Window window(std::vector<uint32_t> &bar,uint64_t phys=0x123456789000ULL){return {bar.data(),bar.size()*4ULL,phys};}

int main(){
    unsigned scenarios=0;uint32_t seed=0xbadc0ffe;
    {
        Runtime rt;Gate gate(rt);assert(gate.run({}).outcome==Gate::Unavailable);
        assert(!gate.capture().epoch&&!gate.close().epoch);
        rt.failAllocation=true;assert(!gate.initialize());rt.failAllocation=false;
        assert(gate.initialize()&&!gate.initialize());assert(!gate.snapshot().open);
        assert(!gate.configureAndOpen({nullptr,Gate::MinimumBytes,1}).epoch);
        assert(!gate.configureAndOpen({reinterpret_cast<uint32_t *>(uintptr_t(0x1001)),Gate::MinimumBytes,1}).epoch);
        assert(!gate.configureAndOpen({reinterpret_cast<uint32_t *>(UINTPTR_MAX&~uintptr_t(3)),Gate::MinimumBytes,1}).epoch);
        std::vector<uint32_t> bar(Gate::MinimumBytes/4);
        assert(!gate.configureAndOpen({bar.data(),Gate::MinimumBytes-1,1}).epoch);
        auto ticket=gate.configureAndOpen(window(bar));assert(ticket.epoch);
        assert(!gate.configureAndOpen(window(bar)).epoch);gate.run(ticket);
        assert(gate.snapshot().configurationRejects==5);++scenarios;
    }
    // Compare the ORIGINAL extracted implementation, final values and entire
    // ordered read/write trace. Expected output is not reconstructed from gate.
    {
        Runtime rt;Gate gate(rt);assert(gate.initialize());
        std::vector<uint32_t> old(Gate::MinimumBytes/4),now(Gate::MinimumBytes/4);
        LegacyDevice legacy{old.data(),{}};NGreen::callback=&legacy;
        Gate::Ticket ticket;
        for(unsigned round=0;round<3000;++round){
            uint64_t phys=round%5?((uint64_t(random32(seed))<<32)|random32(seed)):0;
            const uint32_t registers[]={0x20b4,0x220b4,0x40a0,0x800000,0x800004,0x101008};
            for(auto offset:registers)old[offset>>2]=now[offset>>2]=random32(seed);
            // Cover the old low-match/high-mismatch condition deliberately.
            if(round%5==1)old[0x800000>>2]=now[0x800000>>2]=uint32_t(phys&0xfffff000ULL)|9;
            legacy.ops.clear();rt.ops.clear();
            if(round==0)ticket=gate.configureAndOpen(window(now,phys));
            else ticket=gate.openAfterClose(gate.close(),window(now,phys));
            assert(ticket.epoch);legacyV71(phys,round+1);
            auto report=gate.run(ticket);assert(report.outcome==Gate::Executed);
            assert(rt.ops==legacy.ops);
            for(auto offset:registers)assert(old[offset>>2]==now[offset>>2]);
            unsigned writes=0;for(auto &op:legacy.ops)writes+=op.kind=='W';
            assert(report.repaired==(writes==3));
            if(round%5==1)assert(!writes&&!report.repaired);
        }
        assert(gate.snapshot().runs==3000);++scenarios;
    }
    // Close linearizes AFTER the payload's last store, not after an arbitrary
    // early software enabled check. The deliberate stall is a host-only probe.
    {
        Runtime rt;Gate gate(rt);assert(gate.initialize());std::vector<uint32_t> bar(Gate::MinimumBytes/4);
        auto old=gate.configureAndOpen(window(bar));std::mutex mutex;std::condition_variable changed;
        bool held=false,release=false;
        rt.beforeAccess=[&](char op,uint32_t offset){if(op=='W'&&offset==Gate::PteLow){
            std::unique_lock<std::mutex> guard(mutex);held=true;changed.notify_all();
            assert(changed.wait_for(guard,5s,[&]{return release;}));
        }};
        std::thread body([&]{assert(gate.run(old).repaired);});
        {std::unique_lock<std::mutex> guard(mutex);assert(changed.wait_for(guard,5s,[&]{return held;}));}
        auto closing=std::async(std::launch::async,[&]{return gate.close();});
        assert(closing.wait_for(20ms)==std::future_status::timeout);
        {std::lock_guard<std::mutex> guard(mutex);release=true;changed.notify_all();}
        body.join();auto closed=closing.get();assert(closed.epoch!=old.epoch);
        const auto frozen=rt.ops;assert(frozen.back().kind=='W'&&frozen.back().offset==Gate::TlbFlush);
        assert(gate.run(old).outcome==Gate::Closed&&rt.ops==frozen);
        rt.beforeAccess={};auto fresh=gate.openAfterClose(closed,window(bar));assert(fresh.epoch);
        assert(gate.run(old).outcome==Gate::Stale&&rt.ops==frozen);
        assert(gate.run(fresh).outcome==Gate::Executed);++scenarios;
    }
    // A blocked CPU-only logger after the gate must not stall PM close.
    {
        Runtime rt;Gate gate(rt);assert(gate.initialize());std::vector<uint32_t> bar(Gate::MinimumBytes/4);
        auto ticket=gate.configureAndOpen(window(bar));std::mutex mutex;std::condition_variable changed;
        bool logging=false,release=false;
        std::thread body([&]{gate.run(ticket);assert(!lockDepth);
            std::unique_lock<std::mutex> guard(mutex);logging=true;changed.notify_all();
            assert(changed.wait_for(guard,5s,[&]{return release;}));
        });
        {std::unique_lock<std::mutex> guard(mutex);assert(changed.wait_for(guard,5s,[&]{return logging;}));}
        auto close=std::async(std::launch::async,[&]{return gate.close();});
        assert(close.wait_for(1s)==std::future_status::ready&&close.get().epoch);
        auto frozen=rt.ops;assert(gate.run(ticket).outcome==Gate::Closed&&rt.ops==frozen);
        {std::lock_guard<std::mutex> guard(mutex);release=true;changed.notify_all();}body.join();++scenarios;
    }
    // A stale captured ticket must reject BEFORE the first BAR read, even if
    // the current prepared address is inaccessible. No GPU or kernel code runs.
    {
        Runtime rt;Gate gate(rt);assert(gate.initialize());std::vector<uint32_t> bar(Gate::MinimumBytes/4);
        auto old=gate.configureAndOpen(window(bar));const size_t bytes=0x801000;
        void *poison=mmap(nullptr,bytes,PROT_NONE,MAP_PRIVATE|MAP_ANON,-1,0);assert(poison!=MAP_FAILED);
        auto closed=gate.close();auto fresh=gate.openAfterClose(closed,{static_cast<uint32_t *>(poison),bytes,1});
        assert(fresh.epoch&&gate.run(old).outcome==Gate::Stale&&rt.ops.empty());
        gate.close();assert(gate.run(fresh).outcome==Gate::Closed&&rt.ops.empty());
        assert(munmap(poison,bytes)==0);++scenarios;
    }
    // Late startup configuration, duplicate close and old wake authority.
    {
        Runtime rt;Gate gate(rt);assert(gate.initialize());std::vector<uint32_t> bar(Gate::MinimumBytes/4);
        auto first=gate.close();assert(!gate.configureAndOpen(window(bar)).epoch);
        auto newer=gate.close();assert(newer.epoch!=first.epoch);
        assert(!gate.openAfterClose(first,window(bar)).epoch);
        auto active=gate.openAfterClose(newer,window(bar));assert(active.epoch);
        assert(!gate.openAfterClose(newer,window(bar)).epoch);
        auto last=gate.close();assert(!gate.openAfterClose(newer,window(bar)).epoch);
        assert(gate.openAfterClose(last,window(bar)).epoch);++scenarios;
    }
    // Concurrent close/reopen and captured ticks. While each close is held,
    // readers may finish CPU work but the exact hardware trace stays frozen.
    {
        Runtime rt;Gate gate(rt);assert(gate.initialize());std::vector<uint32_t> bar(Gate::MinimumBytes/4);
        assert(gate.configureAndOpen(window(bar)).epoch);std::atomic<bool> stop{false};
        std::vector<std::thread> bodies;
        for(unsigned j=0;j<4;++j)bodies.emplace_back([&]{while(!stop.load()){
            auto ticket=gate.capture();std::this_thread::yield();gate.run(ticket);
        }});
        for(unsigned i=0;i<200;++i){
            auto authority=gate.close();auto frozen=rt.ops;
            for(unsigned j=0;j<8;++j)std::this_thread::yield();assert(rt.ops==frozen);
            assert(gate.openAfterClose(authority,window(bar,0x12345000ULL+uint64_t(i)*0x1000)).epoch);
        }
        gate.close();stop=true;for(auto &body:bodies)body.join();
        auto snapshot=gate.snapshot();assert(!snapshot.open&&snapshot.closes==201&&snapshot.resumes==200);
        assert(snapshot.runs>0&&snapshot.closedSkips+snapshot.staleSkips>0);++scenarios;
    }
    std::printf("{\"scenarios\":%u,\"legacy_differential_cases\":3000,\"concurrent_close_reopen_cycles\":200,\"all_passed\":true}\n",scenarios);
}

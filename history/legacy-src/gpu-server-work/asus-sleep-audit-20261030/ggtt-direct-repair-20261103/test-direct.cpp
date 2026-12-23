#include "ASUSDirectLrca.hpp"
#include "RetainedBufferSlot.hpp"
#include "DirectLrcaTransactions.hpp"
#include <atomic>
#include <cassert>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <functional>
#include <iterator>
#include <mutex>
#include <thread>
#include <vector>

using mach_vm_address_t=uintptr_t;
static mach_vm_address_t gSmbGetVA=0;
#include "profile-under-test.inc"
#include "legacy-repair-under-test.inc"

struct Object {
    std::atomic<int> refs{1};
    std::atomic<bool> dead{false};
    std::function<void()> onDestroy;
};
static thread_local unsigned lockDepth=0;
struct Runtime {
    using Lock=std::mutex *;
    bool failAllocate=false;
    std::atomic<unsigned> retains{0},releases{0},allocs{0},frees{0};
    std::function<void()> onFence;
    Lock lastAllocated=nullptr;
    Lock allocateLock(){if(failAllocate)return nullptr;++allocs;lastAllocated=new std::mutex;return lastAllocated;}
    void destroyLock(Lock l){assert(lockDepth==0);delete l;lastAllocated=nullptr;++frees;}
    unsigned acquire(Lock l){l->lock();++lockDepth;return 0;}
    void unlock(Lock l,unsigned){assert(lockDepth);--lockDepth;l->unlock();}
    void storeFence(){if(onFence)onFence();std::atomic_thread_fence(std::memory_order_seq_cst);}
    void retain(void *p){auto &o=*static_cast<Object *>(p);assert(!o.dead);assert(o.refs.fetch_add(1)>0);++retains;}
    void release(void *p){
        assert(lockDepth==0);auto &o=*static_cast<Object *>(p);++releases;
        int n=o.refs.fetch_sub(1);assert(n>0);
        if(n==1){o.dead=true;if(o.onDestroy)o.onDestroy();}
    }
};
using Slot=RetainedBufferSlot<Runtime>;
static uint32_t nextRandom(uint32_t &seed){seed^=seed<<13;seed^=seed>>17;seed^=seed<<5;return seed;}

int main(int argc,char **argv){
    assert(argc==2);unsigned scenarios=0;uint32_t seed=0xdecafbad;
    // Differential V509 payload tests use the actual original assignments.
    for(unsigned round=0;round<2000;++round){
        uint32_t old[1024],now[1024];
        for(auto &v:old)v=nextRandom(seed);std::memcpy(now,old,sizeof(old));
        old[1]=now[1]=round%3==0?0x00ffffffU:(round%3==1?0x11001005U:nextRandom(seed));
        const auto start=round%4==0?0:nextRandom(seed),ctl=nextRandom(seed);
        legacyRepair(old,start,ctl);
        ASUSDirectLrca::repair(now,start,ctl);
        assert(!std::memcmp(old,now,sizeof(old)));
    }++scenarios;
    // Every copy condition, including aliasing, preserves old 96-DW behavior.
    for(unsigned round=0;round<2000;++round){
        uint32_t from[96],old[100],now[100];
        for(auto &v:from)v=nextRandom(seed);for(auto &v:old)v=nextRandom(seed);
        from[1]=round&1?0x11001005:0x00ffffff;old[1]=round&2?0x11001003:0x00bfbfbf;
        std::memcpy(now,old,sizeof(old));
        if(!ASUSDirectLrca::headerValid(old[1])&&ASUSDirectLrca::headerValid(from[1]))
            std::memcpy(old,from,sizeof(from));
        ASUSDirectLrca::copy(from,now);assert(!std::memcmp(old,now,sizeof(old)));
        uint32_t alias[96];std::memcpy(alias,from,sizeof(alias));
        ASUSDirectLrca::copy(alias,alias);assert(!std::memcmp(alias,from,sizeof(alias)));
    }++scenarios;
    {
        std::vector<uint32_t> cpu(0x14000/4,0x00ffffff),bar(0x1b000/4,0xa5a5a5a5);
        auto *from=ASUSDirectLrca::source(reinterpret_cast<uintptr_t>(cpu.data()),cpu.size()*4);
        auto *to=ASUSDirectLrca::target(reinterpret_cast<uintptr_t>(bar.data()),bar.size()*4);
        assert(from==cpu.data()+0x400 && to==bar.data()+0x6400);
        ASUSDirectLrca::repair(from,0,0);assert(ASUSDirectLrca::copy(from,to)==ASUSDirectLrca::Copied);
        for(unsigned i=0;i<0x1000/4;++i)assert(bar[i]==0xa5a5a5a5); // VA0 was untouched
        assert(bar[0x6400+96]==0xa5a5a5a5);
        assert(!ASUSDirectLrca::source(reinterpret_cast<uintptr_t>(cpu.data()),0x117f));
        assert(!ASUSDirectLrca::target(reinterpret_cast<uintptr_t>(bar.data()),0x19fff));
        assert(!ASUSDirectLrca::source(0,cpu.size()*4));
        assert(!ASUSDirectLrca::source(UINTPTR_MAX-0xfff,UINT64_MAX));
        assert(!ASUSDirectLrca::source(reinterpret_cast<uintptr_t>(cpu.data())+1,cpu.size()*4));
        ++scenarios;
    }
    {
        std::ifstream f(argv[1],std::ios::binary);std::vector<uint8_t> image((std::istreambuf_iterator<char>(f)),{});
        assert(image.size()>0x13e8e);gSmbGetVA=reinterpret_cast<uintptr_t>(image.data()+0x10b60);
        assert(directNativeProfile(image.data(),image.size()));++scenarios;
        const auto mutate=[&](size_t at){image[at]^=1;assert(!directNativeProfile(image.data(),image.size()));image[at]^=1;};
        mutate(0);mutate(0x10b60);mutate(0x10b67);mutate(16);
        size_t at=32;bool found=false;
        for(unsigned i=0;i<*reinterpret_cast<uint32_t *>(image.data()+16);++i){
            uint32_t cmd,size;std::memcpy(&cmd,image.data()+at,4);std::memcpy(&size,image.data()+at+4,4);
            if(cmd==0x1b){mutate(at+8);found=true;break;}at+=size;
        }assert(found);++scenarios;
        ++gSmbGetVA;assert(!directNativeProfile(image.data(),image.size()));--gSmbGetVA;
        assert(!directNativeProfile(image.data(),0x100));assert(!directNativeProfile(nullptr,image.size()));++scenarios;
    }
    {
        Runtime rt;Slot slot(rt);rt.failAllocate=true;assert(!slot.initialize());
        rt.failAllocate=false;assert(slot.initialize()&&!slot.initialize());
        assert(!slot.acquire().get()&&!slot.publish(nullptr));slot.close();assert(slot.destroyQuiesced());
        assert(!slot.initialize()&&slot.destroyQuiesced()&&rt.allocs==rt.frees);++scenarios;
    }
    {
        Runtime rt;Slot slot(rt);Object a,b;assert(slot.initialize()&&slot.publish(&a));
        rt.release(&a);assert(a.refs==1);auto lease=slot.acquire();assert(a.refs==2);
        assert(slot.publish(&b)&&a.refs==1&&!a.dead);lease.reset();assert(a.dead);
        assert(slot.publish(&b)&&b.refs==2);slot.close();assert(b.refs==1);
        rt.release(&b);assert(b.dead&&slot.destroyQuiesced()&&rt.allocs==rt.frees);++scenarios;
    }
    {
        Runtime rt;Slot slot(rt);Object a;assert(slot.initialize()&&slot.publish(&a));
        rt.release(&a);auto lease=slot.acquire();slot.close();
        a.onDestroy=[&]{assert(!slot.acquire().get());assert(slot.activeLeases()==1);assert(!slot.destroyQuiesced());slot.close();};
        assert(!slot.destroyQuiesced()&&!a.dead);lease.reset();assert(a.dead&&slot.destroyQuiesced());++scenarios;
    }
    {
        Runtime rt;Slot slot(rt);Object a;int firstContext=0,secondContext=0;
        assert(slot.initialize());rt.retain(&a); // two native context owners
        assert(slot.publish(&a,&firstContext)&&slot.publish(&a,&secondContext));
        assert(!slot.clearIf(&a,&firstContext));rt.release(&a); // old context free
        assert(a.refs==2&&!a.dead);auto lease=slot.acquire();
        assert(slot.clearIf(&a,&secondContext)); // before native second-context release
        assert(a.refs==2);rt.release(&a);assert(a.refs==1&&!a.dead);
        lease.reset();assert(a.dead);slot.close();assert(slot.destroyQuiesced());++scenarios;
    }
    {
        Runtime rt;Slot slot(rt);Object a,b;assert(slot.initialize()&&slot.publish(&a));
        std::atomic<bool> start{false};std::atomic<unsigned> accesses{0};std::vector<std::thread> readers;
        for(unsigned j=0;j<4;++j)readers.emplace_back([&]{while(!start.load())std::this_thread::yield();
            for(unsigned i=0;i<2000;++i){auto lease=slot.acquire();auto *p=static_cast<Object *>(lease.get());
                if(p){assert(!p->dead&&p->refs>0);++accesses;}}});
        start=true;for(unsigned i=0;i<500;++i)assert(slot.publish(i&1?&a:&b));slot.close();
        for(auto &t:readers)t.join();assert(a.refs==1&&b.refs==1&&slot.activeLeases()==0);
        assert(slot.destroyQuiesced());rt.release(&a);rt.release(&b);assert(a.dead&&b.dead);++scenarios;
    }
    // Exercise the same content transaction as the kernel integration. Both
    // sources carry valid but distinct complete images; the shared slot must
    // never be observed as a mixture after a transaction.
    {
        Runtime rt;DirectLrcaTransactions<Runtime> tx(rt);assert(tx.initialize());
        uint32_t sourceA[96],sourceB[96],target[96],lo=1,hi=0;
        for(unsigned i=0;i<96;++i){sourceA[i]=0x11110000+i;sourceB[i]=0x22220000+i;target[i]=0;}
        sourceA[1]=0x11001005;sourceB[1]=0x11001003;
        const auto body=[&](uint32_t *from){for(unsigned i=0;i<2000;++i){
            tx.copy(from,target,&lo,&hi);
            auto token=rt.acquire(rt.lastAllocated);
            bool a=true,b=true;
            for(unsigned j=0;j<96;++j)if(j!=1){a&=target[j]==sourceA[j];b&=target[j]==sourceB[j];}
            assert(a||b);
            assert(target[1]==0x00ffffff||ASUSDirectLrca::headerValid(target[1]));
            target[1]=0x00ffffff;rt.unlock(rt.lastAllocated,token);
        }};
        // Test runtime exposes its one allocated lock only for observations;
        // production payloads use tx.copy()/repairFromRegisters().
        std::thread a(body,sourceA),b(body,sourceB);a.join();b.join();
        tx.close();assert(tx.destroyQuiesced()&&rt.allocs==rt.frees);++scenarios;
    }
    {
        Runtime rt;DirectLrcaTransactions<Runtime> tx(rt);assert(tx.initialize());
        uint32_t source[96],target[96]={},expected[96],lo=1,hi=0,start=0x402eb000,ctl=0;
        for(auto &v:source)v=0x00ffffff;std::memcpy(expected,source,sizeof(source));
        ASUSDirectLrca::repair(expected,start,ctl);
        std::thread repair([&]{for(unsigned i=0;i<1000;++i){
            auto token=rt.acquire(rt.lastAllocated);for(auto &v:source)v=0x00ffffff;rt.unlock(rt.lastAllocated,token);
            tx.repairFromRegisters(source,&start,&ctl);
        }});
        std::thread copy([&]{for(unsigned i=0;i<2000;++i){
            tx.copy(source,target,&lo,&hi);auto token=rt.acquire(rt.lastAllocated);
            if(ASUSDirectLrca::headerValid(target[1]))assert(!std::memcmp(target,expected,sizeof(target)));
            rt.unlock(rt.lastAllocated,token);
        }});
        repair.join();copy.join();tx.close();
        uint32_t frozen[96];std::memcpy(frozen,source,sizeof(source));
        assert(!tx.repairFromRegisters(source,&start,&ctl));
        assert(tx.copy(source,target,&lo,&hi).result==ASUSDirectLrca::Invalid);
        assert(!std::memcmp(frozen,source,sizeof(source)));
        assert(tx.destroyQuiesced()&&!tx.initialize());++scenarios;
    }
    {
        Runtime rt;DirectLrcaTransactions<Runtime> tx(rt);assert(tx.initialize());
        uint32_t source[96]={},target[96]={},lo=1,hi=0;source[1]=0x11001005;
        rt.onFence=[&]{lo=0x1001;}; // model a non-cooperating native PTE writer
        auto report=tx.copy(source,target,&lo,&hi);
        assert(report.result==ASUSDirectLrca::Copied&&report.present&&!report.stable&&report.readback);
        // The copy has already happened: detection is not prevention.
        assert(!std::memcmp(source,target,sizeof(source)));
        rt.onFence={};tx.close();assert(tx.destroyQuiesced());++scenarios;
    }
    // A retained old object must not write after a context switch/free. Use
    // inaccessible non-null PTE addresses to prove stale rejection occurs
    // before the first hardware read. Reusing the same object also retires
    // its old ticket, avoiding pointer-identity ABA.
    {
        Runtime rt;Slot slot(rt);DirectLrcaTransactions<Runtime> tx(rt);
        Object a,b;int keyA=0,keyB=0;assert(slot.initialize()&&tx.initialize());
        const auto publish=[&](Object *p,void *key){
            rt.retain(p);Slot::Exchange ex{false,nullptr};
            assert(tx.metadata([&]{ex=slot.exchangeRetained(p,key);}));
            if(!ex.accepted)rt.release(p);if(ex.retired)rt.release(ex.retired);
            assert(ex.accepted);
        };
        publish(&a,&keyA);auto old=slot.acquire();assert(slot.isCurrent(old.get(),old.ticket()));
        publish(&b,&keyB);
        uint32_t source[96]={},target[96]={};source[1]=0x11001005;
        auto *bad=reinterpret_cast<const volatile uint32_t *>(uintptr_t(1));
        auto report=tx.copyIf(source,target,bad,bad,[&]{return slot.isCurrent(old.get(),old.ticket());});
        assert(!report.current&&target[1]==0);old.reset();
        auto first=slot.acquire();publish(&b,&keyB);
        assert(!slot.isCurrent(first.get(),first.ticket()));first.reset();
        auto latest=slot.acquire();void *retired=nullptr;
        assert(tx.metadata([&]{retired=slot.takeIf(&b,&keyA);}));assert(!retired);
        assert(slot.isCurrent(latest.get(),latest.ticket()));
        assert(tx.metadata([&]{retired=slot.takeIf(&b,&keyB);}));assert(retired==&b);
        rt.release(retired);
        report=tx.copyIf(source,target,bad,bad,[&]{return slot.isCurrent(latest.get(),latest.ticket());});
        assert(!report.current&&target[1]==0);latest.reset();
        tx.close();slot.close();assert(slot.destroyQuiesced()&&tx.destroyQuiesced());
        rt.release(&a);rt.release(&b);assert(a.dead&&b.dead&&rt.allocs==rt.frees);++scenarios;
    }
    // Publish/free and image payloads share one gate, with all native releases
    // outside both locks. A retired reader can either finish before retirement
    // or skip; it cannot overwrite an image after the new cohort is visible.
    {
        Runtime rt;Slot slot(rt);DirectLrcaTransactions<Runtime> tx(rt);
        Object a,b;assert(slot.initialize()&&tx.initialize());
        uint32_t sourceA[96],sourceB[96],target[96]={},lo=1,hi=0;
        for(unsigned i=0;i<96;++i){sourceA[i]=0x11110000+i;sourceB[i]=0x22220000+i;}
        sourceA[1]=sourceB[1]=0x11001005;
        Object *visible=nullptr;std::atomic<unsigned> completed{0},skipped{0};
        const auto publish=[&](Object *p){
            rt.retain(p);Slot::Exchange ex{false,nullptr};
            assert(tx.metadata([&]{ex=slot.exchangeRetained(p);visible=p;target[1]=0x00ffffff;}));
            if(!ex.accepted)rt.release(p);if(ex.retired)rt.release(ex.retired);assert(ex.accepted);
        };
        publish(&a);
        std::vector<std::thread> readers;
        for(unsigned j=0;j<4;++j)readers.emplace_back([&]{for(unsigned i=0;i<2000;++i){
            auto lease=slot.acquire();if(!lease.get())continue;
            auto *from=lease.get()==&a?sourceA:sourceB;
            auto report=tx.copyIf(from,target,&lo,&hi,[&]{return slot.isCurrent(lease.get(),lease.ticket());});
            if(report.current){assert(report.present&&report.stable&&report.readback);++completed;}else ++skipped;
            assert(tx.metadata([&]{if(ASUSDirectLrca::headerValid(target[1])){
                auto *expected=visible==&a?sourceA:sourceB;assert(!std::memcmp(target,expected,sizeof(target)));
            }}));
        }});
        for(unsigned i=0;i<500;++i)publish(i&1?&a:&b);
        for(auto &thread:readers)thread.join();assert(completed+skipped==8000);
        void *retired=nullptr;assert(tx.metadata([&]{retired=slot.takeIf(visible);}));
        assert(retired);rt.release(retired);tx.close();slot.close();
        assert(slot.destroyQuiesced()&&tx.destroyQuiesced());rt.release(&a);rt.release(&b);
        assert(a.dead&&b.dead&&rt.allocs==rt.frees);++scenarios;
    }
    std::printf("{\"scenarios\":%u,\"repair_differential_cases\":2000,\"copy_differential_cases\":2000,\"buffer_swaps\":500,\"all_passed\":true}\n",scenarios);
}

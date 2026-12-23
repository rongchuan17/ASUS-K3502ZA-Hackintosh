#include <cassert>
#include <cstdio>
#include <cstring>
#include <cstdint>
#include "ASUSCcsRecovery.hpp"
#include "ASUSStrandedChannelDiag.hpp"
#include "ASUSResetPendingReplay.hpp"
#include "ASUSCcsRestoreCheck.hpp"
namespace ASUSWakeEpochTrace {
static uint32_t epoch=1;
static uint32_t currentEpochValue(){return epoch;}
}
struct Stamp {
    uint64_t time, flags, machine, accelerator, scheduler, schedulerVtable;
    uint32_t valid, count, displayMin, displayMax, submitted, returned, cached;
    uint32_t reserved;
};
struct Context {
    uint64_t object, channel, ring;
    uint32_t valid, id, channelIndex, ringIndex;
};
struct Active {
    uint64_t scheduler, streamer, descriptor, elapsed, slots[4], progress;
    uint32_t valid, engine, current, descriptorEngine;
    Context first, second;
};
struct Record {
    uint32_t begin, index;
    Stamp before, after;
    Active active;
    uint64_t result;
    uint32_t activeCalls, end;
};

static uint64_t schedulerVtable=0x1234;
static bool ready=true;
static Record *scope=nullptr;
static uint64_t ns=1000000;
static uint64_t now(){return ns;}
struct Model {
    uint8_t machine[0x800],acc[0x1400],sched[0xe00],cs[0x1d00],ring[0x4080],desc[8];
    uint64_t stamps[64];
    uint32_t done[64];
} m;
template<class T> void put(uint8_t *base,size_t offset,T v) { memcpy(base+offset,&v,sizeof v); }
static unsigned reads,failAt,mutateAt;
template<class T> static bool read(uint64_t p,uint64_t off,T &v){
    if (++reads==failAt || !p) return false;
    if (reads==mutateAt) ++m.done[31];
    assert(p+off>=uint64_t(&m) && p+off+sizeof(T)<=uint64_t(&m)+sizeof(m));
    memcpy(&v,(void *)(p+off),sizeof v); return true;
}
static unsigned notifies,natives;
static bool notify(uint64_t s,uint32_t e){assert(e==1 && s==uint64_t(m.sched));++notifies;return true;}
static bool (*notifyEngineFn)(uint64_t,uint32_t)=notify;
static void stamp(Stamp &s,void *machine,uint32_t index) {
    s.time=now(); s.machine=reinterpret_cast<uint64_t>(machine);
    if (!read(s.machine,0x10,s.accelerator) || !read(s.machine,0x30,s.count)) return;
    s.valid|=1;
    if (read(s.accelerator,0x1190,s.flags) && read(s.accelerator,0x1250,s.scheduler) &&
        read(s.scheduler,0,s.schedulerVtable) && read(s.accelerator,0x11a0,s.displayMin) &&
        read(s.accelerator,0x11a4,s.displayMax)) s.valid|=2;
    uint64_t array=0,p=0;
    if (index>=s.count || index>=64) return;
    if (read(s.machine,0x104+index*24,s.submitted) &&
        read(s.machine,0x100+index*24,s.cached)) s.valid|=4;
    if (read(s.machine,0x28,array) && read(array,index*8,p) && read(p,0,s.returned)) s.valid|=8;
}

namespace Recovery = ASUSCcsRecovery;
static Recovery::Proof proofs[8]{};
static uint64_t resetTicket=0, resumeTicket=0, resetScheduler=0;
static uint32_t resetEpoch=0, duplicateCount=0, resumeNotifyCount=0;
static uint64_t sibResumeTicket=0, sibResumeScheduler=0;
static uint32_t sibResumeEpoch=0, sibResumeMask=0, rcsSibResumeNotifyCount=0;
static inline void invalidateRecovery() {
    __atomic_store_n(&resetTicket,0ULL,__ATOMIC_RELEASE);
    __atomic_store_n(&resumeTicket,0ULL,__ATOMIC_RELEASE);
    __atomic_store_n(&sibResumeTicket,0ULL,__ATOMIC_RELEASE);
    __atomic_store_n(&sibResumeMask,0u,__ATOMIC_RELEASE);
}
static inline void armRecovery(uint64_t scheduler) {
    if (!__atomic_load_n(&ready,__ATOMIC_ACQUIRE)) return;
    const uint64_t t=now();
    __atomic_store_n(&resetScheduler,scheduler,__ATOMIC_RELAXED);
    __atomic_store_n(&resetEpoch,ASUSWakeEpochTrace::currentEpochValue(),__ATOMIC_RELAXED);
    __atomic_store_n(&resetTicket,t,__ATOMIC_RELEASE);
    __atomic_store_n(&resumeTicket,t,__ATOMIC_RELEASE);
}
static inline void armSiblingResume(uint64_t scheduler,uint32_t sib) {
    if (!scheduler || sib>1u) return;
    const uint64_t t=now();
    __atomic_store_n(&sibResumeScheduler,scheduler,__ATOMIC_RELAXED);
    __atomic_store_n(&sibResumeEpoch,ASUSWakeEpochTrace::currentEpochValue(),__ATOMIC_RELAXED);
    __atomic_fetch_or(&sibResumeMask,1u<<sib,__ATOMIC_RELEASE);
    __atomic_store_n(&sibResumeTicket,t,__ATOMIC_RELEASE);
}
static uint64_t ticket(uint64_t scheduler) {
    const auto t=__atomic_load_n(&resetTicket,__ATOMIC_ACQUIRE);
    return t && scheduler==__atomic_load_n(&resetScheduler,__ATOMIC_RELAXED) &&
        ASUSWakeEpochTrace::currentEpochValue()==__atomic_load_n(&resetEpoch,__ATOMIC_RELAXED)
        ? t : 0;
}
static bool snapshot(const Stamp &s,uint32_t i,Recovery::Sample &sample) {
    return Recovery::sample(s,i,schedulerVtable,
        [](uint64_t p,uint64_t off,auto &v){return read(p,off,v);},sample);
}
static bool unchanged(void *machine,const Recovery::Sample &s,uint64_t t) {
    Stamp fresh{};
    stamp(fresh,machine,s.index);
    Recovery::Sample b{};
    return snapshot(fresh,s.index,b) && Recovery::same(s,b) && ticket(fresh.scheduler)==t;
}
static inline bool siblingNeedsNotify(uint64_t scheduler,uint32_t eng) {
    if (!scheduler || eng>1u) return false;
    uint64_t acc=0,engines=0,cs=0,back=0,desc=0,hws=0,slots[4]={};
    uint32_t csbHead=0,csbWritePtr=0;
    uint8_t kind=0xffu,paused=1u,flag=0u;
    if (!read(scheduler,0x10u,acc) || !acc ||
        !read(acc,0x1300u,engines) || !((engines>>eng)&1ULL) ||
        !read(scheduler,0xca0u+static_cast<uint64_t>(eng)*8u,cs) || !cs ||
        !read(cs,0x10u,back) || back!=acc ||
        !read(cs,0x20u,back) || back!=scheduler ||
        !read(cs,0x28u,desc) || !desc || !read(desc,0u,kind) || kind!=static_cast<uint8_t>(eng) ||
        !read(cs,0x1c00u,paused) || paused!=0u ||
        !read(cs,0x1c3cu,flag) || !read(cs,0x30u,slots)) return false;
    if (read(cs,0x1c04u,csbHead) && read(cs,0x68u,hws) && hws &&
        read(hws,0xbcu,csbWritePtr) && csbWritePtr<=5u && csbHead!=csbWritePtr) return true;
    if (slots[0] || slots[1] || slots[2] || slots[3] || flag==0u) return true;
    uint64_t workMask=0,waitMask=0;
    if (!read(cs,0x240u,workMask) || !read(cs,0x3c0u,waitMask)) return false;
    const uint32_t minIdx=(eng==0u) ? 0u : 24u;
    const uint32_t maxIdx=(eng==0u) ? 24u : 32u;
    const uint64_t readyMask=workMask & ~waitMask;
    for (uint32_t ch=minIdx;ch<maxIdx;++ch) {
        if (!((readyMask>>ch)&1ULL)) continue;
        uint32_t bindings=0;
        uint64_t q=0,head=0,tail=0;
        if (read(cs,0x280u+static_cast<uint64_t>(ch)*4u,bindings) && bindings!=0u &&
            read(scheduler,0xaa0u+static_cast<uint64_t>(ch)*8u,q) && q &&
            read(q,0x4040u,head) && head<512u &&
            read(q,0x4048u,tail) && tail<512u && head!=tail) return true;
    }
    return false;
}
// 3906c -> 3ad82 only clears pause. Both CSB interrupts (3aa7a) and pushes
// while paused can lose their notification. Drain armed sibling engines and
// runnable CCS queues once after resume.
static inline void afterResume(uint64_t scheduler) {
    auto notify=__atomic_load_n(&notifyEngineFn,__ATOMIC_ACQUIRE);
    bool notifiedCcs=false;
    auto st=__atomic_load_n(&sibResumeTicket,__ATOMIC_ACQUIRE);
    if (st && notify &&
        scheduler==__atomic_load_n(&sibResumeScheduler,__ATOMIC_RELAXED) &&
        ASUSWakeEpochTrace::currentEpochValue()==__atomic_load_n(&sibResumeEpoch,__ATOMIC_RELAXED) &&
        Recovery::recent(now(),st) &&
        __atomic_compare_exchange_n(&sibResumeTicket,&st,0ULL,false,__ATOMIC_ACQ_REL,__ATOMIC_RELAXED)) {
        const uint32_t mask=__atomic_exchange_n(&sibResumeMask,0u,__ATOMIC_ACQ_REL);
        for (uint32_t eng=0u;eng<2u;++eng) {
            if (!(mask & (1u<<eng))) continue;
            if (siblingNeedsNotify(scheduler,eng) && notify(scheduler,eng)) {
                if (eng==1u) {
                    notifiedCcs=true;
                    __atomic_fetch_add(&resumeNotifyCount,1u,__ATOMIC_RELAXED);
                } else {
                    __atomic_fetch_add(&rcsSibResumeNotifyCount,1u,__ATOMIC_RELAXED);
                }
            }
        }
    }
    auto t=__atomic_load_n(&resumeTicket,__ATOMIC_ACQUIRE);
    if (!t || ticket(scheduler)!=t || !Recovery::recent(now(),t) ||
        !__atomic_compare_exchange_n(&resumeTicket,&t,0ULL,false,__ATOMIC_ACQ_REL,__ATOMIC_RELAXED)) return;
    if (notifiedCcs) return;
    uint64_t acc=0,machine=0;
    if (!notify || !read(scheduler,0x10,acc) || !read(acc,0x380,machine) || !machine) return;
    for (uint32_t i=24;i<32;++i) {
        Stamp s{};
        auto *m=reinterpret_cast<void *>(machine);
        stamp(s,m,i);
        Recovery::Sample a{};
        if (s.scheduler==scheduler && snapshot(s,i,a) && Recovery::runnable(a) && unchanged(m,a,t)) {
            if (notify(scheduler,1)) __atomic_fetch_add(&resumeNotifyCount,1u,__ATOMIC_RELAXED);
            break;
        }
    }
}
// IOAF 14b77cfb sets type 4 on a finish timeout. Only type 2
// takes the periodic check at 14b77dd3. A stronger queued request
// (14b781b8) or an unreadable entry must take the native path too.
static bool periodicRequest(uint64_t machine,uint32_t i) {
    uint32_t active[2]={},queued=0;
    uint64_t requests=0;
    return read(machine,0x90,active) && active[0]==i && active[1]==2 &&
        read(machine,0x98,requests) && requests && read(requests,4*i,queued) && queued==2;
}
static void *resolveTimeout(void *machine,Record &r,void *(*original)(void *,int32_t),bool &reused) {
    const uint32_t i=r.index;
    const uint64_t t=(i>=24 && i<32) ? ticket(r.before.scheduler) : 0;
    Recovery::Sample a{};
    bool eligible=t && snapshot(r.before,i,a) && periodicRequest(r.before.machine,i);
    // Reuse only an empty queue's NULL result. Pending work, waiters
    // and any occupied slot always get the full poll and P0-2 rescue.
    // IOAF still reports skipped, clears restart state and rearms its timer.
    if (eligible && a.head==a.tail &&
        Recovery::duplicate(proofs[i-24],t,r.before.time,a,[&]() {
            // Use the final sample as the exit record. An inconclusive
            // recheck also invalidates the proof across native fallback.
            Stamp finalStamp{};
            Recovery::Sample last{};
            eligible=unchanged(machine,a,t);
            if (eligible) {
                stamp(finalStamp,machine,i);
                eligible=snapshot(finalStamp,i,last) && Recovery::same(a,last) &&
                    ticket(last.scheduler)==t && periodicRequest(finalStamp.machine,i);
            }
            if (eligible) r.after=finalStamp;
            return eligible;
        })) {
        reused=true;
        __atomic_fetch_add(&duplicateCount,1u,__ATOMIC_RELAXED);
        return nullptr;
    }
    scope=&r;
    void *result=original(machine,static_cast<int32_t>(i));
    scope=nullptr;
    r.result=reinterpret_cast<uint64_t>(result);
    stamp(r.after,machine,i);
    if (i>=24 && i<32) {
        Recovery::Sample b{};
        const bool verified=eligible && Recovery::emptyNative(r,a) &&
            snapshot(r.after,i,b) && Recovery::same(a,b) && ticket(b.scheduler)==t &&
            periodicRequest(r.after.machine,i);
        Recovery::observe(proofs[i-24],t,r.before.time,r.after.time,a,verified);
    }
    return result;
}


static void init(bool detached=false){
#if !defined(FIX) || FIX
    (void)&armSiblingResume;
#endif
    m={};ns=1000000;reads=failAt=mutateAt=notifies=natives=0;
    ASUSWakeEpochTrace::epoch=1;
    invalidateRecovery();duplicateCount=resumeNotifyCount=0;
    for(auto &p:proofs)p={};
    put(m.machine,0x10,uint64_t(m.acc)); put(m.machine,0x28,uint64_t(m.stamps));put(m.machine,0x30,64u);
    put(m.acc,0x1190,0x1c2468c4f01ULL); put(m.acc,0x1250,uint64_t(m.sched));
    put(m.acc,0x380,uint64_t(m.machine));put(m.acc,0x1300,7ULL);
    put(m.acc,0x11a0,60u);put(m.acc,0x11a4,63u);
    put(m.sched,0,schedulerVtable);put(m.sched,0x10,uint64_t(m.acc));put(m.sched,0xca8,uint64_t(m.cs));
    put(m.cs,0x28,uint64_t(m.desc));m.desc[0]=1;m.cs[0x1c3c]=1;put(m.cs,0x1c04,7u);
    if (!detached) {
        put(m.cs,0x240,1ULL<<31);put(m.cs,0x280+4*31,1u);
        put(m.sched,0xaa0+8*31,uint64_t(m.ring));
    }
    put(m.machine,0x90,31u);put(m.machine,0x94,2u);
    put(m.machine,0x98,uint64_t(m.machine+0x600));put(m.machine,0x600+4*31,2u);
    m.stamps[31]=uint64_t(m.done+31);m.done[31]=662;
    put(m.machine,0x104+24*31,677u); put(m.machine,0x100+24*31,662u);
}
static Stamp get(){Stamp s{};stamp(s,m.machine,31);return s;}
#ifdef UNIT
int main(){
    (void)&resolveTimeout;
    init(); auto s=get();Recovery::Sample a{};
    reads=0;assert(snapshot(s,31,a));const unsigned count=reads;
    for(unsigned n=1;n<=count;++n){reads=0;failAt=n;assert(!snapshot(s,31,a));}
    failAt=0;
    for(unsigned i=0;i<64;i++)if(i<24||i>31)assert(!snapshot(s,i,a));
    for(unsigned bits=0;bits<1024;bits++){
        init();
        for(int k=0;k<4;k++)if(bits&(1<<k))put(m.cs,0x30+8*k,99ULL);
        m.cs[0x1c00]=!!(bits&16); m.cs[0x1c3c]=!!(bits&32);
        if(bits&64)put(m.cs,0x3c0,1ULL<<31);
        put(m.cs,0x50,unsigned(!!(bits&128)));
        if(bits&256)put(m.ring,0x4048,1ULL);
        if(bits&512)put(m.cs,0x280+4*31,0u);
        const bool valid=snapshot(get(),31,a);
        assert(valid==!(bits&(15|16|64|512)));
        if(valid)assert(Recovery::runnable(a)==bool((bits&32)&&(bits&256)));
    }
    init();s=get();s.returned=s.submitted;assert(!snapshot(s,31,a));
    s.returned=0xffffffff;s.submitted=1;assert(snapshot(s,31,a));
    s.returned=0x80000001;assert(!snapshot(s,31,a));
    s=get();s.flags|=0x8000;assert(!snapshot(s,31,a));
    s=get();s.displayMin=31;assert(!snapshot(s,31,a));
    put(m.ring,0x4048,512ULL);assert(!snapshot(get(),31,a));
    init(true);assert(snapshot(get(),31,a)&&!Recovery::runnable(a));
    put(m.cs,0x240,1ULL<<31);put(m.cs,0x280+4*31,1u);assert(!snapshot(get(),31,a));
    init();put(m.ring,0x4048,1ULL);armRecovery(uint64_t(m.sched));afterResume(uint64_t(m.sched));afterResume(uint64_t(m.sched));assert(notifies==1);
    for(int k=0;k<7;k++){
        init();if(k!=0)put(m.ring,0x4048,1ULL);
        armRecovery(uint64_t(m.sched));
        if(k==1)m.cs[0x1c00]=1;
        if(k==2)m.cs[0x1c3c]=0;
        if(k==3)++ASUSWakeEpochTrace::epoch;
        if(k==4)ns+=Recovery::Window+1;
        if(k==5)invalidateRecovery();
        if(k==6)put(m.cs,0x40,1ULL);
        afterResume(uint64_t(m.sched));assert(!notifies);
    }
    printf("PASS unit: 1024 slot/paused/flag/wait/bank/head/binding combinations, %u failed reads, stamp wrap, identity, detached, resume once + 7 exclusions\n",count);
}
#else
static int outcome;
static unsigned delay;
static void *native(void *machine,int32_t idx){
    assert(scope && machine==m.machine && idx==int(scope->index));++natives;
    scope->before.reserved=1;scope->after.reserved=outcome==1?2:1;
    ns+=uint64_t(delay)*1000000;
    if(outcome==1)return nullptr;
    auto &a=scope->active;scope->activeCalls=1;a.engine=a.descriptorEngine=1;a.valid=3;
    a.scheduler=uint64_t(m.sched);a.streamer=uint64_t(m.cs);
    memcpy(a.slots,m.cs+0x30,32);memcpy(&a.current,m.cs+0x50,4);memcpy(&a.progress,m.cs+0x1c40,8);
    if(outcome==2){a.first.object=99;return m.ring;}
    if(outcome==3)++m.done[31];
    if(outcome==4)a.slots[2]=1;
    return nullptr;
}
static bool run(int how=0,unsigned idx=31){
    outcome=how;Record r{};r.index=idx;stamp(r.before,m.machine,idx);
    bool reused=false;auto *res=resolveTimeout(m.machine,r,native,reused);
    assert(res==(how==2?m.ring:nullptr));assert(!scope);
    if(reused)assert(!r.activeCalls && !r.before.reserved && !r.after.reserved);
    return reused;
}
static void reset(){
    using namespace ASUSResetPendingReplay;
    invalidateRecovery();
    auto d=evaluateSharedDomainReset(ResetClass::ConfirmedReset,0x40005000,0);
    auto h=ASUSCcsRestoreCheck::check(0x40005000,0x40005000,0x40005000,false,true,true,
        []{return 0u;},[](uint32_t){assert(false);});
    assert(d.confirmedGdrst && d.sibLost && h==ASUSCcsRestoreCheck::Match);
    armRecovery(uint64_t(m.sched));afterResume(uint64_t(m.sched));
}
static void seed(){
    init();reset();delay=3150;assert(!run());ns+=1001000000;assert(!run());ns+=2002000000;
}
int main(int argc,char **argv){
    assert(argc==4);
    for(unsigned j=2;j<4;++j){
        FILE *f=fopen(argv[j],"rb");assert(f);
        ASUSStrandedChannelDiag::State st{};assert(fread(&st,sizeof st,1,f)==1);fclose(f);
        assert(st.magic==0x31445354 && st.next<=16);
        unsigned hits=0;
        for(unsigned i=0;i<st.next;i++){
            auto &o=st.records[i];if(o.engine!=1)continue;
            assert(o.inWorkQueue && !o.inWaitQueue && o.slotsEmpty && o.valid==9 && o.flag1c3c==1);
            assert(o.chanHead==o.chanTail && !ASUSStrandedChannelDiag::decideWakeKind(o,st));
            ++hits; printf("historical ch%u %u/%u bank=%u head=tail=%u wake=0\n",o.index,o.returned,o.submitted,o.curBank,o.chanHead);
        }
        assert(hits==(j==2?1u:2u));
    }
    for(int mode=0;mode<5;mode++){
        init(mode==1);if(mode!=3)reset();
        if(mode==2)put(m.cs,0x40,1ULL);
        if(mode==4)put(m.ring,0x4048,1ULL);
        FILE *f=fopen(argv[1],"r");assert(f);char line[128];assert(fgets(line,sizeof line,f));
        unsigned t=0,n=0,saved=0;
        while(fgets(line,sizeof line,f)){
            assert(sscanf(line,"%u,%u,",&t,&delay)==2);
            ns=1000000+uint64_t(t)*1000000;
            bool skipped=run();if(skipped)saved+=delay;
            assert(m.done[31]==662 && get().submitted==677 && !notifies);
            ++n;
        }
        fclose(f);assert(n==144 && natives+duplicateCount==n);
        assert(duplicateCount==(mode<2?138u:0u));
        printf("replay %s n=%u native=%u reused_NULL=%u original_intervals_ms=%u stamp=662/677\n",
        mode==0?"empty":mode==1?"detached":mode==2?"pending":mode==3?"no_reset":"queued",n,natives,duplicateCount,saved);
    }
    for(int k=0;k<15;k++){
        seed();
        switch(k){
        case 0:++m.done[31];break;
        case 1:put(m.cs,0x1c40,1ULL);break;
        case 2:put(m.cs,0x30,1ULL);break;
        case 3:put(m.cs,0x40,1ULL);break;
        case 4:++ASUSWakeEpochTrace::epoch;break;
        case 5:invalidateRecovery();break;
        case 6:put(m.ring,0x4048,9ULL);break;
        case 7:put(m.cs,0x3c0,1ULL<<31);break;
        case 8:ns+=Recovery::Window;break;
        case 9:put(m.cs,0x50,1u);break;
        case 10:put(m.sched,0xaa0+8*31,0ULL);break;
        case 11:put(m.machine,0x104+24*31,678u);break;
        case 12:m.cs[0x1c3c]=0;break;
        case 13:put(m.cs,0x1c04,0u);break;
        case 14:mutateAt=reads+39;break;
        }
        assert(!run(2));assert(natives==3);
    }
    for(int how=1;how<=4;how++){
        init();reset();delay=2;for(int k=0;k<4;k++)assert(!run(how));
    }
    seed();assert(!run(0,1)&&!run(0,32)&&!run(0,24));assert(!run()); // gap > 10s
    seed();delay=100;assert(!run(0,1)&&!run(0,32)&&!run(0,24));assert(run());
    printf("PASS actual resolveTimeout bridge: transitions, native progress/non-null, pending, wake, late completion, other channels\n");
}
#endif

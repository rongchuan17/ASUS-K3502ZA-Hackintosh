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
static void invalidateRecovery() {
    __atomic_store_n(&resetTicket,0ULL,__ATOMIC_RELEASE);
    __atomic_store_n(&resumeTicket,0ULL,__ATOMIC_RELEASE);
}
static void armRecovery(uint64_t scheduler) {
    if (!__atomic_load_n(&ready,__ATOMIC_ACQUIRE)) return;
    const uint64_t t=now();
    __atomic_store_n(&resetScheduler,scheduler,__ATOMIC_RELAXED);
    __atomic_store_n(&resetEpoch,ASUSWakeEpochTrace::currentEpochValue(),__ATOMIC_RELAXED);
    __atomic_store_n(&resetTicket,t,__ATOMIC_RELEASE);
    __atomic_store_n(&resumeTicket,t,__ATOMIC_RELEASE);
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
// 3906c -> 3ad82 only clears pause. A push while paused can lose its
// notification at 3aa7e. Request one native evaluation after resume.
static void afterResume(uint64_t scheduler) {
    auto t=__atomic_load_n(&resumeTicket,__ATOMIC_ACQUIRE);
    if (!t || ticket(scheduler)!=t || !Recovery::recent(now(),t) ||
        !__atomic_compare_exchange_n(&resumeTicket,&t,0ULL,false,__ATOMIC_ACQ_REL,__ATOMIC_RELAXED)) return;
    uint64_t acc=0,machine=0;
    auto notify=__atomic_load_n(&notifyEngineFn,__ATOMIC_ACQUIRE);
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
static void *resolveTimeout(void *machine,Record &r,void *(*original)(void *,int32_t),bool &reused) {
    const uint32_t i=r.index;
    const uint64_t t=(i>=24 && i<32) ? ticket(r.before.scheduler) : 0;
    Recovery::Sample a{};
    const bool eligible=t && snapshot(r.before,i,a);
    // Reuse only an empty queue's NULL result. Pending work, waiters
    // and any occupied slot always get the full poll and P0-2 rescue.
    // IOAF still reports skipped, clears restart state and rearms its timer.
    if (eligible && a.head==a.tail &&
        Recovery::duplicate(proofs[i-24],t,r.before.time,a,[&]() {
            return unchanged(machine,a,t) && unchanged(machine,a,t);
        })) {
        reused=true;
        __atomic_fetch_add(&duplicateCount,1u,__ATOMIC_RELAXED);
        stamp(r.after,machine,i);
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
            snapshot(r.after,i,b) && Recovery::same(a,b) && ticket(b.scheduler)==t;
        Recovery::observe(proofs[i-24],t,r.before.time,r.after.time,a,verified);
    }
    return result;
}


static void init(bool detached=false){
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
// Necessary-condition filter only. Archived records do not contain all
// pre/post Sample fields. Never chase a pointer from a historical dump.
static void records(const char *path,int id){
    FILE *f=fopen(path,"rb");assert(f);
    uint32_t header[8]={};Record r[8]={};
    static_assert(sizeof(Record)==352);
    assert(fread(header,sizeof header,1,f)==1 && fread(r,sizeof r,1,f)==1);
    assert(fgetc(f)==EOF);fclose(f);
    assert(header[0]==0x31474955 && header[1]==1 && header[2]==8 && header[4]==352);
    int partial=0,ccs=0,candidates=0,adjacent=0;
    bool previous[8]={};
    for(unsigned j=0;j<header[3] && j<8;++j){
        auto &a=r[j];if(a.begin!=j+1 || a.end!=j+1){++partial;continue;}
        if(a.index<24||a.index>31)continue;
        ++ccs;
        Recovery::Sample s{};
        s.scheduler=a.before.scheduler;
        // Optimistically grant missing fields the best values compatible with
        // the paused observation. False still rules out this record.
        s.cs=a.active.streamer;s.progress=a.active.progress;s.bank=a.active.current;
        bool possible=Recovery::emptyNative(a,s);
        unsigned ix=a.index-24;
        adjacent+=possible&&previous[ix];previous[ix]=possible;candidates+=possible;
        printf("archive=%d seq=%u idx=%u actual/target=%u/%u poll_calls=%u result_code=%u active_calls=%u nonnull=%u could_be_empty=%d\n",
              id,j+1,a.index,a.before.returned,a.before.submitted,a.before.reserved,a.after.reserved,
              a.activeCalls,unsigned(a.result!=0),int(possible));
    }
    printf("archive=%d incomplete=%d published_ccs=%d possible=%d pairs=%d\n",id,partial,ccs,candidates,adjacent);
    assert(!adjacent);
    if(id==159)assert(ccs==2 && candidates==0);
    if(id==183)assert(ccs==2 && candidates==1);
    if(id==230)assert(ccs==1 && candidates==0);
    if(id==231)assert(!header[3]);
    if(id==0)assert(partial==1 && !ccs);
}
#include <initializer_list>
// Added after the exact CCS2 bridge and fixture from 231. Mock device only.
// All times in ms relative to 21:24:27.681. Single unchanged unfinished stamp.
struct Event {int signal, start, end, next;};
static Event trace[144];
static bool pending(uint32_t sent,uint32_t real) {return int32_t(sent-real)>0;}
static int ticks(int elapsed,int tick) {
    int k=1;
    while(elapsed+k*tick<5000)++k;
    return k;
}
// One unfinished entry from Fast2::finishEvent. No model of other entries,
// following cleanup or device termination. "advance" only exits this entry.
struct Finish {
    enum State {outside,waiting,restarting,advance} state=outside;
    uint32_t target=677;
    void enter(uint32_t cache,uint32_t real){
        assert(state==outside);
        state=(pending(target,cache)&&pending(target,real))?waiting:advance;
    }
    void result(uint32_t code,uint32_t real){
        assert(state==waiting);
        if(code){
            assert(code==0xe00002e9 || code==0xe00002d6);
            state=restarting;
        }else{
            assert(!pending(target,real));state=advance;
        }
    }
    void restarted(){
        assert(state==restarting);state=waiting;
    }
    bool blocked()const{return state==waiting||state==restarting;}
};
static void finishCases(){
    unsigned tested=0;
    for(unsigned k=0;k<2;++k)for(unsigned j=0;j<2;++j)for(unsigned phase=0;phase<10;++phase){
        init();reset();delay=3150;assert(!run());ns+=1001000000;assert(!run());
        Finish task;task.enter(662,662);
        for(unsigned round=0;round<10;++round){
            ns+=uint64_t(round==0?2002:5002)*1000000;
            if(round==phase && !j)m.done[31]=677; // test fixture input, not a driver write
            if(!pending(677,m.done[31])){task.result(0,m.done[31]);break;}
            task.result(k?0xe00002e9:0xe00002d6,m.done[31]);
            assert(task.blocked() && run());
            if(round==phase && j)m.done[31]=677;
            task.restarted();assert(task.blocked());
            if(!pending(677,m.done[31])){task.result(0,m.done[31]);break;}
        }
        assert(task.state==Finish::advance && duplicateCount==phase+j);++tested;
    }
    printf("PASS %u late completion positions across two error returns and two phases\n",tested);
}
// A single changed sample after the initial ticket window invalidates a proof.
// Check the now-stable new state for a further twelve rounds.
static void changeCases(){
    for(int i=0;i<8;++i){
        seed();assert(run());ns+=5002000000;
        switch(i){
            case 0:put(m.cs,0x1c40,1ULL);break;
            case 1:put(m.cs,0x50,1u);break;
            case 2:put(m.ring,0x4000,1ULL);break;
            case 3:put(m.cs,0x240,0ULL);put(m.cs,0x280+4*31,0u);put(m.sched,0xaa0+8*31,0ULL);break;
            case 4:++m.done[31];break;
            case 5:put(m.ring,0x4048,1ULL);break;
            case 6:++ASUSWakeEpochTrace::epoch;break;
            case 7:put(m.cs,0x3c0,1ULL<<31);break;
        }
        for(int j=0;j<12;++j){
            assert(!run());ns+=2002000000;assert(!proofs[7].misses);
        }
        assert(natives==14 && duplicateCount==1);
    }
    printf("PASS 8 post-window changes x 12 callbacks, all native until new qualifying reset\n");
}
static void scenario(const char *label,int fast,int tick,bool detached,bool occupied,bool arm,bool race){
    init(detached);if(arm)reset();
    if(occupied)put(m.cs,0x30,1ULL);
    const int horizon=trace[143].end, stop=trace[135].start;
    int start=0, signal=trace[0].signal, count=0, full=0, reused=0, cost=0, stopPoll=0;
    int after=0, type4=0, lastFull=-1, maxGap=0, streak=0;
    Finish task;bool localTimeout=false;
    while(start<horizon){
        assert(count<160);
        // Beyond the last measured row use 3159 ms and 2 ms residual.
        const Event extra={0,0,3159,5161};
        const Event &e=count<144?trace[count]:extra;
        if(start>=stop && task.state==Finish::outside)task.enter(662,m.done[31]);
        const bool holding=task.blocked();
        if(holding)task.result(localTimeout?0xe00002d6:0xe00002e9,m.done[31]);
        ns=uint64_t(1+start)*1000000;
        delay=e.end-e.start;
        assert(pending(get().submitted,m.done[31]));
        const bool dup=run();
        if(holding)task.restarted();
        const int dur=dup?fast:int(delay);
        if(dup){++reused;++streak;assert(streak<=32);}
        else{
            ++full;streak=0;
            if(lastFull>=0 && start-lastFull>maxGap)maxGap=start-lastFull;
            lastFull=start;
        }
        assert(m.done[31]==662 && get().submitted==677 && !notifies);
        if(!arm||occupied)assert(!dup && e.start==start && e.signal==signal);
        int end=start+dur;
        int clipped=(end>horizon?horizon:end)-start;
        cost+=clipped;
        if(holding){++after;stopPoll+=clipped;}
        // Preserve the residual scheduling delays measured on the original pass.
        int residual=e.next-e.end-(count?2000:1000);
        int dispatch=(count<143?trace[count+1].start-e.next:0);
        int wait=ticks(end-signal,tick)*tick+residual+dispatch;
        // On stop, the waiter can expire before the next periodic check.
        // This branch tests who wins the race, not a second simultaneous error.
        localTimeout=holding && race && wait>=5000 && end+5000<horizon;
        if(localTimeout){
            ++type4;start=end+5000;
            // A type-4 restart does not itself refresh checkGPUProgress time.
        }else{
            signal=end+wait-dispatch;start=signal+dispatch;
        }
        ++count;
    }
    assert(task.blocked() && pending(677,m.done[31]) && count==full+reused && full==int(natives));
    if(!arm||occupied)assert(full==144 && cost==456123 && after==9 && !reused);
    else assert(full==6 && reused>=130 && maxGap>=160000);
    printf("%s tick=%d fast=%d calls=%d full=%d reuse=%d callback_ms=%d max_full_gap_ms=%d stop_calls=%d stop_callback_ms=%d type4=%d stop_pending=1\n",
        label,tick,fast,count,full,reused,cost,maxGap,after,stopPoll,type4);
}
int main(int argc,char **argv){
    assert(argc==6);
    records(argv[1],159);records(argv[2],183);records(argv[3],0);
    records(argv[4],230);records(argv[5],231);
    finishCases();changeCases();
    FILE *f=fopen("evidence/events.csv","r");assert(f);
    char line[180];assert(fgets(line,sizeof line,f));
    for(auto &e:trace){
        assert(fgets(line,sizeof line,f));
        assert(sscanf(line,"%d,%d,%d,%d",&e.signal,&e.start,&e.end,&e.next)==4);
    }
    assert(!fgets(line,sizeof line,f));fclose(f);
    assert(trace[143].end==741399 && trace[135].start==696995);
    scenario("no-ticket",0,1000,false,false,false,false);
    scenario("occupied",0,1000,false,true,true,false);
    for(int fast:{0,1,10,100}){
        scenario("empty",fast,1000,false,false,true,false);
        scenario("detached",fast,1000,true,false,true,false);
    }
    scenario("waiter-wins",1,1000,false,false,true,true);
    scenario("slow-tick",1,1001,false,false,true,false);
    // A late device update between waits may satisfy this event alone.
    for(unsigned i=0;i<=16;++i){
        seed();assert(run());assert(m.done[31]==662);
        m.done[31]=662+i;
        assert(pending(677,m.done[31])==(i<15));
        if(i>0 && i<15)assert(!run());
    }
    assert(pending(1,0xffffffffu)&&!pending(0xffffffffu,1)&&!pending(1,1));
    seed();ns=proofs[7].last+Recovery::Window;assert(run());
    seed();ns=proofs[7].last+Recovery::Window+1;assert(!run());
    seed();put(m.cs,0x1c40,1ULL);assert(!run());
    seed();put(m.ring,0x4048,1ULL);assert(!run());
    seed();put(m.sched,0xaa0+31*8,0ULL);assert(!run());
    seed();assert(!run(0,32));assert(m.done[31]==662);
    printf("PASS 144 timing transitions, 44404 ms stop window, 17 mock returns, wrap, expiry, progress, queued, binding, index\n");
}

#endif

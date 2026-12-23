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

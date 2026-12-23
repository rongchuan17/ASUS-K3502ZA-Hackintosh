// Offline, single-context test. All object addresses refer to this fixture.
// No hardware commands are submitted. Device work is represented by tokens.
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <initializer_list>
#include "ASUSStrandedChannelDiag.hpp"
#include "ASUSCsbSemWaitFix.hpp"
#include "ASUSResetPendingReplay.hpp"
using byte=uint8_t;
struct alignas(16) Model {
    alignas(16) byte cs[0x1d00],desc[0x80],acc[0x1400],sched[0xe00],hw[0x120];
    alignas(16) byte shadow[32],q[0x4100],ctx[0x100],chan[0x180],ring[0x100],buf[0x50],image[0x2000],store[0x8000];
    uint32_t sent, actual, idx, firstTail, issued, count, clears, marker[514];
    uint64_t item;byte machine[0x800],array[512],errors[256];
} m;
template<class T> static T get(const void *p,unsigned o) {
    T v{};memcpy(&v,static_cast<const byte*>(p)+o,sizeof v);return v;
}
template<class T> static void put(void *p,unsigned o,T v) {
    memcpy(static_cast<byte*>(p)+o,&v,sizeof v);
}
static uint32_t word(const void*p,unsigned o){return get<uint32_t>(p,o);}
static uint64_t ptr(const void*p,unsigned o){return get<uint64_t>(p,o);}
static bool local(uint64_t a){return a>=uint64_t(&m)&&a<uint64_t(&m)+sizeof m;}
extern "C" {
void streamReset(void *);
void unbindContext(void *,void *);
void begin(void *p){assert(p==m.ctx);}
void *storage(void *p){assert(p==m.buf||p==m.store);return p==m.buf?m.image:m.store;}
void *zeroRing(void *p,int value,size_t n){
    assert(p==m.store && !value && n==sizeof m.store);++m.clears;
    return memset(p,value,n);
}
bool sameContext(void *a,void *b){return a==b;}
void noteRef(int n,void *p){assert(n==1 && p==m.ctx+0x62);}
void enableIRQ(void *p,unsigned i){assert(p==m.cs && i==m.idx);}
void initAddress(void *p){
    assert(p==m.ctx);m.firstTail=word(m.image,0x101c);
    assert(m.firstTail>0);
}
void control(void *p,bool enabled){assert(p==m.ctx && enabled);}
unsigned space(void *p){assert(p==m.ring);return 24;}
bool reserve(void *p,unsigned n){assert(p==m.ring&&n==24);return true;}
void emit(void *p,unsigned v){
    assert(p==m.ring);auto tail=word(p,0x64);assert(tail<=sizeof m.store-4);
    put(m.store,tail,v);put(p,0x64,tail+4);
}
void marker(void *p,uint32_t value,int armed){
    assert(p==m.ring && armed==1 && m.count<514);
    m.marker[m.count++]=value;
    // Distinct local sentinel, NOT an encoded GPU command or a completion write.
    emit(p,0xdecafbad);emit(p,value);
}
void observeSubmit(void *p,unsigned flags){
    assert(p==m.cs && flags==0x80 && m.ctx[0xc9]==1);++m.issued;
    assert(!word(m.image,0x101c) && !word(m.image,0x1014));
    assert(word(m.ring,0x64)>0 && m.firstTail>0 && m.count>0);
    assert(ptr(m.cs,0x30+16*(1-word(m.cs,0x50)))==m.item);
    m.cs[0x1c3c]=0;m.ctx[0xc9]=0; // 3a87d, 3a7c0
}
}
static void setup(unsigned bank,unsigned idx,unsigned head,unsigned n,uint32_t sent,uint32_t real,unsigned mode){
    m={};m.idx=idx;m.sent=sent;m.actual=real;
    assert(n && n<512 && idx>=24 && idx<32 && head<512 && bank<=1);
    put(m.cs,0x10,m.acc);put(m.cs,0x20,m.sched);put(m.cs,0x28,m.desc);m.desc[0]=1;
    put(m.cs,0x50,bank);put(m.cs,0x68,m.hw);put(m.cs,0x1c04,5u);put(m.hw,0xbc,5u);
    m.cs[0x1c3c]=1;put(m.cs,0x240,1ULL<<idx);put(m.cs,0x280+4*idx,1u);
    put(m.sched,0x10,m.acc);put(m.sched,0xca8,m.cs);put(m.sched,0xaa0+8*idx,m.q);
    m.ctx[0x6c]=1;put(m.ctx,0xb8,m.chan);put(m.chan,0x20,idx);put(m.chan,0x130,m.ring);
    put(m.ring,0x18,m.shadow);put(m.ring,0x38,idx);put(m.ring,0x80,m.store);put(m.ring,0x8c,unsigned(sizeof m.store));
    put(m.ctx,0x98,m.buf);put(m.buf,0x38,m.image);put(m.buf,0x20,uint64_t(sizeof m.image));
    put(m.image,0x1010,0x1a034u);put(m.image,0x1018,0x1a030u);
    put(m.image,0x1014,0x10u);put(m.image,0x101c,0x350u);
    memset(m.store,0xa5,sizeof m.store);
    unsigned start=(head+512-n)%512;
    put(m.q,0x4000,uint64_t(start));put(m.q,0x4040,uint64_t(head));put(m.q,0x4048,uint64_t(head));
    for(unsigned k=0;k<n;++k){
        unsigned off=32*((start+k)%512);
        put(m.q,off,m.ctx);put(m.q,off+8,0x350u);put(m.q,off+12,77u);
        put(m.q,off+16,uint64_t((start+k+1)%512));
        put(m.q,off+24,sent-n+1+k);
        // bit1 set for stamp-bearing pushes. Mixed mask for flag branch tests.
        put(m.q,off+28,(mode==0||(mode==2&&k%2==0))?3u:1u);
        m.item=uint64_t(m.q+off);
    }
    put(m.cs,0x30+16*bank,m.item);
}
#include "probe.inc"
static unsigned rescue(){
    using namespace ASUSStrandedChannelDiag;
    struct Sample {uint64_t time,machine,scheduler,schedulerVtable,flags;uint32_t submitted,returned,valid,count;};
    Sample s{1,1,uint64_t(m.sched),9,5ULL<<23,m.sent,m.actual,15,64};
    auto o=inspect(s,m.idx,9,[](uint64_t p,uint64_t off,auto &v){
        assert(local(p)&&local(p+off+sizeof v-1));memcpy(&v,reinterpret_cast<void*>(p+off),sizeof v);return true;
    });
    assert(o.slotsEmpty && !o.inWaitQueue && o.flag1c3c==1);
    State state{};return decideWakeKind(o,state);
}
static void completeSwitch(unsigned bank){
    // Conditional external input: valid IDLE->ACTIVE then ACTIVE->IDLE,
    // no wait bit, no new push. Does not model a physical GPU.
    unsigned b=word(m.cs,0x50);assert(b==1-bank);
    put(m.cs,0x50,bank);m.cs[0x1c3c]=1;
    using namespace ASUSCsbSemWaitFix;
    uint32_t ev[2]={0x18,0},patched[2]={};State guard{};
    guard.engines[1].sameCount=1;
    assert(inspectAndPatchActiveToIdle(m.cs,ev,patched,guard,local,[](unsigned){assert(false);})==Action::PassThrough);
    assert(!guard.engines[1].sameCount); // fast path HEAD == TAIL == 0
    put(m.q,0x4000,ptr(reinterpret_cast<void*>(m.item),16));
    put(m.cs,0x1c40,ptr(m.cs,0x1c40)+1);put(m.cs,0x30+16*bank,0ULL);
    assert(rescue()==0);
}
static void test(unsigned bank,unsigned idx,unsigned head,unsigned n,uint32_t sent,uint32_t real,unsigned mode,bool verbose){
    setup(bank,idx,head,n,sent,real,mode);
    uint64_t before[4];memcpy(before,m.cs+0x30,32);
    auto pre=ASUSResetPendingReplay::capturePreReset(bank,1,before);
    assert(ASUSResetPendingReplay::willNativeProcessGpuResetFlip(pre));
    connect();
    auto a=snap(); O::Sample x{};auto acc=uint64_t(m.acc);
    assert(O::sample(acc,a,bank,rd,x));
    assert(x.index==idx && x.item.stamp==sent && x.sent==sent && x.done==real && x.queued==2);
    assert(x.work && x.empty && !x.wait && x.bindings==1 && x.tail==0x350 && x.head==0x10);
    assert(O::compare(acc,a,snap(),x,false,rd)==O::BeforeReplay);
    put(m.errors,4*idx,4u);assert(!O::compare(acc,a,snap(),x,false,rd));put(m.errors,4*idx,2u);
    streamReset(m.cs);
    assert(O::compare(acc,a,snap(),x,true,rd)==0xf000000);
    assert(m.clears==1&&m.issued==1&&m.marker[0]==sent&&m.actual==real);
    assert(word(m.cs,0x1c04)==7 && word(m.hw,0xbc)==7 && word(m.cs,0x50)==1-bank);
    assert(!ASUSResetPendingReplay::shouldAllowPostResetResubmit(pre,1-bank));
    unsigned encoded=1,ignored=0;
    for(unsigned k=0;k<n;++k){
        unsigned o=32*((head+512-n+k)%512);
        if(mode==0||(mode==2 && k%2==0)){
            assert(m.marker[encoded++]==sent-n+1+k);
            assert(word(m.q,o+8)>0 && word(m.q,o+12)==0);
        }else{assert(word(m.q,o+28)&8);++ignored;}
    }
    assert(encoded==m.count && word(m.store,sizeof m.store-4)==0);
    assert(ptr(m.q,0x4040)==head && ptr(m.q,0x4048)==head);
    completeSwitch(bank);
    assert(m.actual==real && m.sent==sent && ptr(m.cs,0x1c40)==1);
    if(verbose)printf("idx=%u bank=%u head=%u items=%u markers=%u flagged=%u imageTailBeforeEnd=%u imageHeadTailAtSubmit=0/0 actual/target=%u/%u wake=0\n",
        idx,bank,head,n,m.count,ignored,m.firstTail,real,sent);
    // A new queue item and a real detach are different controls.
    put(m.q,0x4048,uint64_t((head+1)%512));assert(rescue()==2);
    put(m.q,0x4048,uint64_t(head));
    put(m.cs,0x280+4*idx,2u);
    unbindContext(m.sched,m.ctx);
    assert(word(m.cs,0x280+4*idx)==1 && ptr(m.cs,0x240)==(1ULL<<idx));
    assert(ptr(m.sched,0xaa0+8*idx)==uint64_t(m.q) && rescue()==0);
    unbindContext(m.sched,m.ctx);
    assert(!word(m.cs,0x280+4*idx) && !ptr(m.cs,0x240));
    assert(ptr(m.sched,0xaa0+8*idx)==uint64_t(m.q) && rescue()==0);
    put(m.sched,0xaa0+8*idx,0ULL); // separate destructive teardown fixture only
    assert(rescue()==0);
}
int main(){
    faults();
    test(0,25,270,1,11534,11533,0,true);test(1,29,371,1,1907,1906,0,true);
    test(1,31,5,15,677,662,0,true);test(0,31,5,1,677,662,0,true);
    unsigned ct=0;
    for(unsigned b:{0u,1u})for(unsigned idx=24;idx<32;idx++)for(unsigned head:{0u,5u,270u,371u,511u})
        for(unsigned n:{1u,2u,15u,255u,511u})for(unsigned flag=0;flag<3;++flag){
            test(b,idx,head,n,1,1-n,flag,false);++ct;
        }
    for(unsigned b:{0u,1u})for(bool pend:{false,true}){
        setup(b,31,5,15,677,662,0);put(m.cs,0x30+16*b,0ULL);
        if(pend){put(m.cs,0x30+16*(1-b),m.item);m.cs[0x1c3c]=0;}
        streamReset(m.cs);
        assert(!m.clears&&!m.issued&&!m.count&&word(m.image,0x101c)==0x350 && word(m.store,0)==0xa5a5a5a5);
        assert(word(m.cs,0x1c04)==7 && word(m.hw,0xbc)==7);
    }
    printf("PASS %u active EL0 cases + 4 early returns, both banks, wrapped queue and stamp, CCS4 attribution, semaphore, wake and native 2->1->0 binding controls\n",ct);
}

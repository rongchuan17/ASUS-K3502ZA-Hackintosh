#include <cstdint>
#include <cassert>
#include <vector>
#include <utility>
#include <cstring>
#include <cstdio>
#include <thread>
#include <atomic>
using namespace std;
#define GGTT_PTE_LO(i) (0x800000+(i)*8)
#define GGTT_PTE_HI(i) (GGTT_PTE_LO(i)+4)
static uint64_t fakeClock;
uint64_t mach_absolute_time(){return ++fakeClock;}
void absolutetime_to_nanoseconds(uint64_t x,uint64_t*p){*p=x;}
#include "AsusSlot1.hpp"
#include "AsusCtx2.hpp"
static uint32_t epochNow=5,gRecResets=0;
namespace ASUSWakeEpochTrace {uint32_t currentEpochValue(){return epochNow;}}
struct Dev{
 uint32_t cpu[3][1024]{};
 uint64_t dirty[3]{};
 int changes=0;
 uint64_t mmioLength(){return 0x1000000;}
 void sync(int i){
  for(unsigned j=0;j<64;j++)if(dirty[i]&(1ULL<<j))memcpy(&pages[i][j*16],&cpu[i][j*16],64);
  dirty[i]=0;
 }
 void all(){assert(!current);sync(1);sync(2);++flush;}

 uint32_t pages[3][1024]{},regs[2]{1,33},temp[1024]{};
 volatile uint32_t *aperturePtr=temp; size_t apertureLen=4096;
 unsigned current=0,flush=0,fence=0,mappedLogs=0,logs=0,flags=0;
 vector<pair<uint32_t,uint32_t>> writes;
 void setApertureIfNecessary(){}
 void log(){logs++;mappedLogs+=current!=0;}
 uint32_t readReg32(uint32_t addr){
  switch(addr){
  case GGTT_PTE_LO(0):return regs[0];case GGTT_PTE_HI(0):return regs[1];
  case GGTT_PTE_LO(0x19):return flags&1?0:139;case GGTT_PTE_HI(0x19):return 35;
  case GGTT_PTE_LO(0x41):return flags&2?0:139;case GGTT_PTE_HI(0x41):return 34;
  case 0x2038:return flags&4?0:12345;case 0x203C:case 0x2040:return 456;
  default:abort();
  }
 }
 void writeReg32(uint32_t addr,uint32_t val){
  writes.emplace_back(addr,val);
  if(addr==GGTT_PTE_LO(0)){regs[0]=val;return;}
  if(addr==GGTT_PTE_HI(0)){regs[1]=val;return;}
  assert(addr==0x101008&&val==1);
  memcpy(pages[current],temp,sizeof(temp));current=regs[1]-33;
  assert(current<3&&regs[1]==33+current);memcpy(temp,pages[current],sizeof(temp));
 }
};
#define SYSLOG(...) cb->log()
#define IOLog(...) cb->log()
struct AsusCtxPhase {
    uint64_t calls, elapsedNs, flushNs, repairs, invalid;
    void record(uint64_t start, uint64_t flushed, uint64_t end, bool repaired, bool bad) {
        uint64_t elapsed=0,flush=0;
        absolutetime_to_nanoseconds(end-start,&elapsed);
        absolutetime_to_nanoseconds(flushed-start,&flush);
        __atomic_fetch_add(&elapsedNs,elapsed,__ATOMIC_RELAXED);
        __atomic_fetch_add(&flushNs,flush,__ATOMIC_RELAXED);
        if (repaired) __atomic_fetch_add(&repairs,1ULL,__ATOMIC_RELAXED);
        if (bad) __atomic_fetch_add(&invalid,1ULL,__ATOMIC_RELAXED);
        __atomic_fetch_add(&calls,1ULL,__ATOMIC_RELAXED);
    }
};
static AsusCtxPhase asusInitCtx={},asusSlotCtx={};


static Dev *dev;
static uint64_t q2Failure[3]={}; static uint64_t slot2Stats[9]={}; static uint64_t slot1Stats[AsusSlot1::Count],slotProof;
static uint64_t base=0xffff800000000000ULL,limit=base+(1ULL<<39);
int valid(uint32_t p){assert(p==0x2300000);return !(dev->flags&8);}
uint32_t simFind(void*,uint64_t va){assert(va==base+0x2300000000ULL);return dev->flags&16?0:0x2300000;}
void simFlush(uint64_t pa,unsigned len,int phys){
 assert(pa==0x2300000000ULL&&phys==1&&len==4096&&!dev->current);
 dev->sync(2);
 if(dev->flags&128)epochNow++;
}
void *kp=&base;
uintptr_t slotValid=(uintptr_t)&valid,slotBase=(uintptr_t)&base,slotLimit=(uintptr_t)&limit,slotFlush=(uintptr_t)&simFlush,gKernelPmap=(uintptr_t)&kp,gPmapFindPhys=(uintptr_t)&simFind;
AsusCtx2::Result tryCtx2(Dev *d,uint32_t i,uint64_t &exp){
 assert(i==0x41);exp=0x220000008bULL;
 if(gRecResets||d->flags&32)return AsusCtx2::Guard;
 if(((d->dirty[1]&1?d->cpu[1][1]:d->pages[1][1])&0x1f801000)!=0x11001000)return AsusCtx2::Header;
 d->sync(1);return AsusCtx2::Target;
}
void A(Dev*cb){auto *ctx=cb;uint32_t lrcaGpuVa=0x40000;
	if (!lrcaGpuVa) { SYSLOG("ngreen", "V509: LRCA GPU VA zero"); return; }
	uint32_t ctxPage1Idx = (lrcaGpuVa >> 12) + 1;

	cb->setApertureIfNecessary();
	if (!cb->aperturePtr || cb->apertureLen < 0x1000) return;

	uint32_t slotLo = cb->readReg32(GGTT_PTE_LO(0x19));
	uint32_t slotHi = cb->readReg32(GGTT_PTE_HI(0x19));
	uint32_t ctxLo  = cb->readReg32(GGTT_PTE_LO(ctxPage1Idx));
	uint32_t ctxHi  = cb->readReg32(GGTT_PTE_HI(ctxPage1Idx));
	if (!(slotLo & 1) || !(ctxLo & 1)) return;

	const uint64_t started=mach_absolute_time();
	cb->all();
	const uint64_t flushed=mach_absolute_time();

	volatile uint32_t *ap = cb->aperturePtr;
	uint32_t saveLo = cb->readReg32(GGTT_PTE_LO(0));
	uint32_t saveHi = cb->readReg32(GGTT_PTE_HI(0));

	// Pass 1: read DW[0..95] from actual context buffer page1 into stack buffer.
	uint32_t buf[96];
	cb->writeReg32(GGTT_PTE_LO(0), ctxLo);
	cb->writeReg32(GGTT_PTE_HI(0), ctxHi);
	cb->writeReg32(0x101008, 0x1);
	for (int i = 0; i < 96; i++) buf[i] = ap[i];

	// Pass 2: map submission slot, check validity, copy if needed.
	cb->writeReg32(GGTT_PTE_LO(0), slotLo);
	cb->writeReg32(GGTT_PTE_HI(0), slotHi);
	cb->writeReg32(0x101008, 0x1);

    const bool needsCopy=(ap[1] & 0x1F801000) != 0x11001000;
    const bool validSource=(buf[1] & 0x1F801000) == 0x11001000;
    if (needsCopy && validSource) {
        for (int i = 0; i < 96; i++) ap[i] = buf[i];
        ++cb->fence;
    }

	cb->writeReg32(GGTT_PTE_LO(0), saveLo);
	cb->writeReg32(GGTT_PTE_HI(0), saveHi);
	cb->writeReg32(0x101008, 0x1);
    asusSlotCtx.record(started,flushed,mach_absolute_time(),needsCopy && validSource,needsCopy && !validSource);
    if (needsCopy && !validSource) SYSLOG("ngreen", "CTX1: invalid slot and source, skipped");
    return;
}
void B(Dev*cb){auto *ctx=cb;uint32_t lrcaGpuVa=0x40000;
	if (!lrcaGpuVa) { SYSLOG("ngreen", "V509: LRCA GPU VA zero"); return; }
	uint32_t ctxPage1Idx = (lrcaGpuVa >> 12) + 1;

	cb->setApertureIfNecessary();
	if (!cb->aperturePtr || cb->apertureLen < 0x1000) return;

	if (ctxPage1Idx >= (1U<<20) ||
        uint64_t(GGTT_PTE_HI(ctxPage1Idx))+4>cb->mmioLength() ||
        uint64_t(GGTT_PTE_HI(0x19))+4>cb->mmioLength()) return;
    uint32_t slotLo = cb->readReg32(GGTT_PTE_LO(0x19));
	uint32_t slotHi = cb->readReg32(GGTT_PTE_HI(0x19));
	uint32_t ctxLo  = cb->readReg32(GGTT_PTE_LO(ctxPage1Idx));
	uint32_t ctxHi  = cb->readReg32(GGTT_PTE_HI(ctxPage1Idx));
	if (!(slotLo & 1) || !(ctxLo & 1)) return;

	const uint64_t started=mach_absolute_time();
    auto epoch=ASUSWakeEpochTrace::currentEpochValue();
    auto pair=[](uint32_t lo,uint32_t hi){return (uint64_t(hi)<<32)|lo;};
    auto slot=pair(slotLo,slotHi);
    const auto src=pair(ctxLo,ctxHi);
    auto stable=[&]{
        return epoch==ASUSWakeEpochTrace::currentEpochValue() &&
            cb->readReg32(GGTT_PTE_LO(0x19))==slotLo && cb->readReg32(GGTT_PTE_HI(0x19))==slotHi &&
            cb->readReg32(GGTT_PTE_LO(ctxPage1Idx))==ctxLo && cb->readReg32(GGTT_PTE_HI(ctxPage1Idx))==ctxHi;
    };
    auto choice=AsusSlot1::Guard;
    if (slotValid && slotBase && slotLimit && slotFlush && gKernelPmap && gPmapFindPhys &&
        __atomic_load_n(&asusSlotCtx.calls,__ATOMIC_RELAXED)>=32) {
        const auto proof=__atomic_load_n(&slotProof,__ATOMIC_ACQUIRE);
        if (!proof || epoch!=uint32_t(proof>>32) || slot!=(AsusSlot1::unpack(proof)))
            __atomic_fetch_add(&slot2Stats[!proof?0:(epoch!=uint32_t(proof>>32)?1:2)],1ULL,__ATOMIC_RELAXED);
        choice=AsusSlot1::attempt(slot,src,AsusSlot1::unpack(proof),epoch,uint32_t(proof>>32),
            *reinterpret_cast<const uint64_t*>(slotBase),*reinterpret_cast<const uint64_t*>(slotLimit),
            [](uint32_t ppn,uint64_t va){
                auto *kp=*reinterpret_cast<void **>(gKernelPmap);
                if (!kp) __atomic_fetch_add(&q2Failure[0],1ULL,__ATOMIC_RELAXED);
                else if (reinterpret_cast<int(*)(uint32_t)>(slotValid)(ppn)!=1)
                    __atomic_fetch_add(&q2Failure[1],1ULL,__ATOMIC_RELAXED);
                else if (reinterpret_cast<uint32_t(*)(void*,uint64_t)>(gPmapFindPhys)(kp,va)!=ppn)
                    __atomic_fetch_add(&q2Failure[2],1ULL,__ATOMIC_RELAXED);
                else return true;
                return false;
            },stable,[&]{
                uint64_t expected=0;
                return tryCtx2(ctx,ctxPage1Idx,expected)==AsusCtx2::Target && expected==src;
            },[](uint64_t addr){reinterpret_cast<void(*)(uint64_t,unsigned,int)>(slotFlush)(addr,4096,1);});
    }
    // Full writeback for initial validation, fallback, and any repair.
    bool retried=false;
    for (unsigned pass=0;pass<3;++pass) {
    const bool ready=stable();
    if (choice!=AsusSlot1::Target && ready) cb->all();
    if (!ready || !stable() || (choice==AsusSlot1::Target && __atomic_load_n(&gRecResets,__ATOMIC_RELAXED))) {
        if (!retried) {
            retried=true;
            choice=AsusSlot1::Changed;
            epoch=ASUSWakeEpochTrace::currentEpochValue();
            slotLo=cb->readReg32(GGTT_PTE_LO(0x19));
            slotHi=cb->readReg32(GGTT_PTE_HI(0x19));
            ctxLo=cb->readReg32(GGTT_PTE_LO(ctxPage1Idx));
            ctxHi=cb->readReg32(GGTT_PTE_HI(ctxPage1Idx));
            slot=pair(slotLo,slotHi);
            if ((slotLo&1) && (ctxLo&1)) continue;
        }
        __atomic_store_n(&slotProof,0ULL,__ATOMIC_RELEASE);
        __atomic_fetch_add(&slot1Stats[AsusSlot1::Changed],1ULL,__ATOMIC_RELAXED);
        return;
    }
    const uint64_t flushed=mach_absolute_time();

    volatile uint32_t *ap = cb->aperturePtr;
	uint32_t saveLo = cb->readReg32(GGTT_PTE_LO(0));
	uint32_t saveHi = cb->readReg32(GGTT_PTE_HI(0));

	// Pass 1: read DW[0..95] from actual context buffer page1 into stack buffer.
	uint32_t buf[96];
	cb->writeReg32(GGTT_PTE_LO(0), ctxLo);
	cb->writeReg32(GGTT_PTE_HI(0), ctxHi);
	cb->writeReg32(0x101008, 0x1);
	for (int i = 0; i < 96; i++) buf[i] = ap[i];

	// Pass 2: map submission slot, check validity, copy if needed.
	cb->writeReg32(GGTT_PTE_LO(0), slotLo);
	cb->writeReg32(GGTT_PTE_HI(0), slotHi);
	cb->writeReg32(0x101008, 0x1);

    const bool needsCopy=(ap[1] & 0x1F801000) != 0x11001000;
    const bool validSource=(buf[1] & 0x1F801000) == 0x11001000;
    if (choice==AsusSlot1::Target && (needsCopy || !validSource)) {
        cb->writeReg32(GGTT_PTE_LO(0), saveLo);
        cb->writeReg32(GGTT_PTE_HI(0), saveHi);
        cb->writeReg32(0x101008, 0x1);
        choice=AsusSlot1::Repair;
        continue;
    }
    if (needsCopy && validSource) {
        for (int i = 0; i < 96; i++) ap[i] = buf[i];
        ++cb->fence;
    }

	cb->writeReg32(GGTT_PTE_LO(0), saveLo);
	cb->writeReg32(GGTT_PTE_HI(0), saveHi);
	cb->writeReg32(0x101008, 0x1);
    if (choice!=AsusSlot1::Target) {
        const bool proven=!needsCopy && validSource && AsusSlot1::normal(slot,pair(ctxLo,ctxHi)) && stable();
        const unsigned reason=needsCopy?3:!validSource?4:!AsusSlot1::normal(slot,pair(ctxLo,ctxHi))?5:!proven?6:7;
        __atomic_fetch_add(&slot2Stats[reason],1ULL,__ATOMIC_RELAXED);
        // Only PTE attributes and range classifications, never physical page numbers.
        auto attrs=[](uint64_t p){return (p&4095ULL) | (p>>39?4096ULL:0ULL) |
            ((p&AsusSlot1::mask)<0x100000ULL?8192ULL:0ULL);};
        __atomic_store_n(&slot2Stats[8],attrs(slot)|(attrs(pair(ctxLo,ctxHi))<<16),__ATOMIC_RELAXED);
        __atomic_store_n(&slotProof,proven?AsusSlot1::pack(epoch,slot):0ULL,__ATOMIC_RELEASE);

    }
    __atomic_fetch_add(&slot1Stats[choice],1ULL,__ATOMIC_RELAXED);
    asusSlotCtx.record(started,flushed,mach_absolute_time(),needsCopy && validSource,needsCopy && !validSource);
    if (needsCopy && !validSource) SYSLOG("ngreen", "CTX1: invalid slot and source, skipped");
        return;
    }
    return;
}
static uint32_t seed=6;
uint32_t rnd(){return seed=seed*1664525u+1013904223u;}
int main(){
 const uint32_t h[]={0x11081019,0xffffff,0x11001005,0,0xbfbfbf,0x11001003,0x11000005,~0u};
 unsigned saved=0;
 for(unsigned t=0;t<65536;t++){
  Dev a;epochNow=5;gRecResets=(t%37==0);
  a.flags=t%9==0?1:t%11==0?2:t%13==0?8:t%17==0?16:t%19==0?32:t%23==0?128:0;
  for(int i:{1,2}){
   for(int j=0;j<1024;j++){a.cpu[i][j]=rnd();a.pages[i][j]=rnd();}
   a.cpu[i][1]=h[rnd()>>29];a.pages[i][1]=h[rnd()>>29];
   a.dirty[i]=((uint64_t)rnd()<<32)|(rnd()&~1U)|((t>>i)&1);
  }
  Dev b=a;b.aperturePtr=b.temp;dev=&b;
  asusSlotCtx={};A(&a);auto ref=asusSlotCtx;
  asusSlotCtx={};asusSlotCtx.calls=t%29==0?31:32;
  slotProof=(uint64_t(t%31==0?4:5)<<32)|0xa300000;
  B(&b);
  assert(!a.current&&!b.current&&a.fence==b.fence&&a.regs[0]==b.regs[0]&&a.regs[1]==b.regs[1]);
  assert(!memcmp(a.pages,b.pages,sizeof(a.pages))&&!memcmp(a.dirty,b.dirty,sizeof(a.dirty)));
  assert(ref.repairs==asusSlotCtx.repairs&&ref.invalid==asusSlotCtx.invalid);
  if((ref.repairs||ref.invalid||gRecResets||(b.flags&128))&&a.flush!=b.flush){fprintf(stderr,"case %u flags %u flush %u %u epoch %u\n",t,b.flags,a.flush,b.flush,epochNow);abort();}
  if(a.flush>b.flush){saved++;assert(!ref.repairs&&!ref.invalid&&!b.flags);}
  if(a.writes!=b.writes){
   assert(b.writes.size()==2*a.writes.size());
   for(unsigned j=0;j<b.writes.size();j++)assert(b.writes[j]==a.writes[j%a.writes.size()]);
  }
 }
 assert(saved&&saved==slot1Stats[AsusSlot1::Target]);
 printf("65536 cases, avoided %u full flushes. bins:",saved);
 for(auto v:slot1Stats)printf(" %llu",v);
 puts("");
}

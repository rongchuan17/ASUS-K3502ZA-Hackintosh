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

int main(){
 for(uint32_t e:{0U,1U,0xFFFFFFFFU})for(uint64_t p:{0x100000ULL,0x7ffffff000ULL})for(unsigned a:{1,139}){
  auto q=AsusSlot1::pack(e,p|a);
  assert((q>>32)==e && AsusSlot1::unpack(q)==(p|a));
 }
 for(unsigned a=0;a<4096;a++)for(unsigned b=0;b<4096;b++){
  assert(AsusSlot1::normal(0x2300000000ULL|a,0x2200000000ULL|b)==(a==1||(a==139&&b==139)));
 }
 for(int i=39;i<64;i++){
  assert(!AsusSlot1::normal((1ULL<<i)|0x230000008bULL,0x220000008bULL));
  assert(!AsusSlot1::normal(0x230000008bULL,(1ULL<<i)|0x220000008bULL));
 }
 Dev d;dev=&d;epochNow=5;gRecResets=0;
 d.pages[1][1]=d.pages[2][1]=0x11081019;
 slotProof=0;asusSlotCtx.calls=32;
 B(&d);assert(d.flush==1&&slot2Stats[7]==1&&slot2Stats[8]==0x8b008b);
 B(&d);assert(d.flush==1&&slot1Stats[AsusSlot1::Target]==1);
 slotProof=AsusSlot1::pack(5,0x2300000001ULL);
 B(&d);assert(d.flush==2&&slot2Stats[2]==1);
 ++epochNow;
 B(&d);assert(d.flush==3&&slot2Stats[1]==1);
 gRecResets=1;
 B(&d);assert(d.flush==4&&!d.current);
 puts("16777216 flag pairs, high bits, proof, remap, epoch and reset PASS");
}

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
#include "page.hpp"
struct Dev{
 uint32_t cpu[1024]{},other[1024]{};
 uint64_t dirty=0;
 void writeback(unsigned line){
  if(dirty&(1ULL<<line)){
   memcpy(pages[1]+line*16,cpu+line*16,64);
   dirty &= ~(1ULL<<line);
  }
 }
 void all(){for(unsigned i=0;i<64;i++)writeback(i);++flush;}

 uint32_t pages[3][1024]{},regs[2]{1,33},temp[1024]{};
 volatile uint32_t *aperturePtr=temp; size_t apertureLen=4096;
 unsigned current=0,flush=0,fence=0,mappedLogs=0,logs=0,flags=0;
 vector<pair<uint32_t,uint32_t>> writes;
 void setApertureIfNecessary(){}
 void log(){logs++;mappedLogs+=current!=0;}
 uint32_t readReg32(uint32_t addr){
  switch(addr){
  case GGTT_PTE_LO(0):return regs[0];case GGTT_PTE_HI(0):return regs[1];
  case GGTT_PTE_LO(0x19):return flags&1?0:5;case GGTT_PTE_HI(0x19):return 35;
  case GGTT_PTE_LO(0x41):return flags&2?0:3;case GGTT_PTE_HI(0x41):return 34;
  case 0x2038:return flags&4?0:12345;case 0x203C:case 0x2040:return 456;
  default:abort();
  }
 }
 void writeReg32(uint32_t addr,uint32_t val){
  writes.emplace_back(addr,val);
  if(addr==GGTT_PTE_LO(0)){regs[0]=val;return;}
  if(addr==GGTT_PTE_HI(0)){regs[1]=val;return;}
  assert(addr==0x101008&&val==1);
  memcpy(pages[current],temp,sizeof(temp));current=regs[0]>>1;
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


static uint64_t ctx2Stats[AsusCtx2::Count];
static AsusCtx2::Result tryCtx2(Dev *d,uint32_t idx,uint64_t &expected){
 expected=0x2200000003ULL; if(d->flags&16)expected^=4096;
 constexpr uint64_t va=0xffffff8000050000ULL;
 return AsusCtx2::attempt(va,idx,[d](uint64_t){return d->flags&8?0u:0x2200000u;},
 [d](uint32_t i){return uint64_t(d->readReg32(GGTT_PTE_HI(i)))<<32|d->readReg32(GGTT_PTE_LO(i));},
 [d](uint64_t){return d->dirty&1?d->cpu[1]:d->pages[1][1];},
 [d](uint64_t){for(unsigned i=0;i<4096;i+=64)d->writeback(i/64);});
}
void AInit(Dev*cb){auto *that=cb;uint32_t lrcaGpuVa=0x40000;
	if (!lrcaGpuVa) {
		SYSLOG("ngreen", "V509: LRCA GPU VA zero, skipping repair");
		return;
	}
	uint32_t page1Idx = (lrcaGpuVa >> 12) + 1;

	// Flush CPU caches so aperture (UC) sees true DRAM content written by initWithOptions.
	const uint64_t started=mach_absolute_time();
	cb->all();
	const uint64_t flushed=mach_absolute_time();
	cb->setApertureIfNecessary();
	uint32_t p1Lo = cb->readReg32(GGTT_PTE_LO(page1Idx));
	uint32_t p1Hi = cb->readReg32(GGTT_PTE_HI(page1Idx));
	if (!(p1Lo & 1) || !cb->aperturePtr || cb->apertureLen < 0x1000) {
		SYSLOG("ngreen", "V509: LRCA page1 PTE not present (idx=%u lo=%08x), skipping", page1Idx, p1Lo);
		return;
	}

	volatile uint32_t *ap = cb->aperturePtr;
	uint32_t saveLo = cb->readReg32(GGTT_PTE_LO(0));
	uint32_t saveHi = cb->readReg32(GGTT_PTE_HI(0));
	cb->writeReg32(GGTT_PTE_LO(0), p1Lo);
	cb->writeReg32(GGTT_PTE_HI(0), p1Hi);
	cb->writeReg32(0x101008, 0x1);

    const bool repair = ap[1] == 0x00ffffff;
    bool invalid = false;
    if (repair) {
		// Read ring setup from live MMIO — Apple's ring-setup code runs before context creation.
		uint32_t rcsStart = cb->readReg32(0x2038);   // RCS RING_START
		uint32_t rcsCtl   = cb->readReg32(0x2040);   // RCS RING_CTL (bit0=0 when stopped)
		if (!rcsStart) rcsStart = 0x402eb000;         // fallback from HANGCHECK


		// Zero DW0-DW79 (replaces 0x00ffffff GEM-fill with MI_NOOPs).
		for (int i = 0; i < 80; i++) ap[i] = 0;

		// LRI block 0 (DW0-DW7): CTX_CTRL | RING_HEAD | RING_TAIL  — 3 pairs, force-posted.
		// Gen12 MI_LRI_FORCE_POSTED = bit 12 (confirmed from else-branch header 0x11001003).
		ap[1]  = 0x11001005;   // MI_LRI(3) | FORCE_POSTED
		ap[2]  = 0x00002090;   // RING_CONTEXT_CONTROL addr (RCS)
		ap[3]  = 0xffff0001;   // CTX_CTRL: inhibit sync ctx switch (from initWithOptions decompile)
		ap[4]  = 0x00002034;   // RING_HEAD addr
		ap[5]  = 0x00000000;   // RING_HEAD = 0
		ap[6]  = 0x00002030;   // RING_TAIL addr
		ap[7]  = 0x00000000;   // RING_TAIL = 0

		// LRI block 1 (DW8-DW12): RING_START | RING_CTL  — 2 pairs, force-posted.
		ap[8]  = 0x11001003;   // MI_LRI(2) | FORCE_POSTED
		ap[9]  = 0x00002038;   // RING_START addr
		ap[10] = rcsStart;     // RING_START value (from live MMIO)
		ap[11] = 0x00002040;   // RING_CTL addr
		ap[12] = rcsCtl | 1;   // RING_CTL | RING_VALID

		// Apple context-image valid marker at DW80 (from initWithOptions decompile:
		// *(pSVar10 + 0x1140) = 0x5000001, where 0x1140 - 0x1000 = 0x140 = 80*4).
		ap[80] = 0x05000001;

		++cb->fence;
		invalid = ap[1] != 0x11001005; // preserve post-fence readback
	}

	cb->writeReg32(GGTT_PTE_LO(0), saveLo);
	cb->writeReg32(GGTT_PTE_HI(0), saveHi);
	cb->writeReg32(0x101008, 0x1);
    asusInitCtx.record(started,flushed,mach_absolute_time(),repair,invalid);
    if (invalid) SYSLOG("ngreen", "CTX1: context repair readback mismatch");
    return;
}
void ASlot(Dev*cb){auto *that=cb;uint32_t lrcaGpuVa=0x40000;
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
void BInit(Dev*cb){auto *that=cb;uint32_t lrcaGpuVa=0x40000;
	if (!lrcaGpuVa) {
		SYSLOG("ngreen", "V509: LRCA GPU VA zero, skipping repair");
		return;
	}
	uint32_t page1Idx = (lrcaGpuVa >> 12) + 1;

	// Flush CPU caches so aperture (UC) sees true DRAM content written by initWithOptions.
	const uint64_t started=mach_absolute_time();
	uint64_t expected=0;
    auto choice=tryCtx2(that,page1Idx,expected);
    if (choice!=AsusCtx2::Target) cb->all();
	uint64_t flushed=mach_absolute_time();
	cb->setApertureIfNecessary();
	uint32_t p1Lo = cb->readReg32(GGTT_PTE_LO(page1Idx));
	uint32_t p1Hi = cb->readReg32(GGTT_PTE_HI(page1Idx));
	if (choice==AsusCtx2::Target && ((uint64_t(p1Hi)<<32)|p1Lo)!=expected) {
        choice=AsusCtx2::Changed;
        cb->all();
        flushed=mach_absolute_time();
        p1Lo=cb->readReg32(GGTT_PTE_LO(page1Idx));
        p1Hi=cb->readReg32(GGTT_PTE_HI(page1Idx));
    }
    if (!(p1Lo & 1) || !cb->aperturePtr || cb->apertureLen < 0x1000) {
		SYSLOG("ngreen", "V509: LRCA page1 PTE not present (idx=%u lo=%08x), skipping", page1Idx, p1Lo);
		return;
	}

	volatile uint32_t *ap = cb->aperturePtr;
	uint32_t saveLo = cb->readReg32(GGTT_PTE_LO(0));
	uint32_t saveHi = cb->readReg32(GGTT_PTE_HI(0));
	cb->writeReg32(GGTT_PTE_LO(0), p1Lo);
	cb->writeReg32(GGTT_PTE_HI(0), p1Hi);
	cb->writeReg32(0x101008, 0x1);

    const bool repair = ap[1] == 0x00ffffff;
    bool invalid = false;
    if (repair) {
		// Read ring setup from live MMIO — Apple's ring-setup code runs before context creation.
		uint32_t rcsStart = cb->readReg32(0x2038);   // RCS RING_START
		uint32_t rcsCtl   = cb->readReg32(0x2040);   // RCS RING_CTL (bit0=0 when stopped)
		if (!rcsStart) rcsStart = 0x402eb000;         // fallback from HANGCHECK


		// Zero DW0-DW79 (replaces 0x00ffffff GEM-fill with MI_NOOPs).
		for (int i = 0; i < 80; i++) ap[i] = 0;

		// LRI block 0 (DW0-DW7): CTX_CTRL | RING_HEAD | RING_TAIL  — 3 pairs, force-posted.
		// Gen12 MI_LRI_FORCE_POSTED = bit 12 (confirmed from else-branch header 0x11001003).
		ap[1]  = 0x11001005;   // MI_LRI(3) | FORCE_POSTED
		ap[2]  = 0x00002090;   // RING_CONTEXT_CONTROL addr (RCS)
		ap[3]  = 0xffff0001;   // CTX_CTRL: inhibit sync ctx switch (from initWithOptions decompile)
		ap[4]  = 0x00002034;   // RING_HEAD addr
		ap[5]  = 0x00000000;   // RING_HEAD = 0
		ap[6]  = 0x00002030;   // RING_TAIL addr
		ap[7]  = 0x00000000;   // RING_TAIL = 0

		// LRI block 1 (DW8-DW12): RING_START | RING_CTL  — 2 pairs, force-posted.
		ap[8]  = 0x11001003;   // MI_LRI(2) | FORCE_POSTED
		ap[9]  = 0x00002038;   // RING_START addr
		ap[10] = rcsStart;     // RING_START value (from live MMIO)
		ap[11] = 0x00002040;   // RING_CTL addr
		ap[12] = rcsCtl | 1;   // RING_CTL | RING_VALID

		// Apple context-image valid marker at DW80 (from initWithOptions decompile:
		// *(pSVar10 + 0x1140) = 0x5000001, where 0x1140 - 0x1000 = 0x140 = 80*4).
		ap[80] = 0x05000001;

		++cb->fence;
		invalid = ap[1] != 0x11001005; // preserve post-fence readback
	}

	cb->writeReg32(GGTT_PTE_LO(0), saveLo);
	cb->writeReg32(GGTT_PTE_HI(0), saveHi);
	cb->writeReg32(0x101008, 0x1);
    const uint64_t ended=mach_absolute_time();
    __atomic_fetch_add(&ctx2Stats[choice],1ULL,__ATOMIC_RELAXED);
    asusInitCtx.record(started,flushed,ended,repair,invalid);
    if (invalid) SYSLOG("ngreen", "CTX1: context repair readback mismatch");
    return;
}
void BSlot(Dev*cb){auto *that=cb;uint32_t lrcaGpuVa=0x40000;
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

static uint32_t r=821;
uint32_t rand32(){return r=r*1664525u+1013904223u;}
int main(){
 const uint32_t h[]={0x11081019,0xffffff,0x11001005,0,0xbfbfbf,0x11001003,0x11000005,~0u};
 unsigned saved=0;
 for(unsigned t=0;t<65536;t++){
  Dev x;x.flags=t%16+((t>>14)&1)*16;
  for(unsigned j=0;j<1024;j++){
   x.cpu[j]=rand32();x.pages[1][j]=rand32();x.pages[2][j]=rand32();
  }
  x.pages[1][1]=h[(t>>4)&7];x.cpu[1]=h[(t>>7)&7];x.pages[2][1]=h[(t>>10)&7];
  x.dirty=(uint64_t(rand32())<<32)|(rand32()&~1U)|((t>>13)&1U);
  Dev y=x;y.aperturePtr=y.temp;
  AInit(&x);BInit(&y);
  auto check=[&]{
    assert(!x.current&&!y.current&&x.dirty==y.dirty);
    assert(!memcmp(x.pages,y.pages,sizeof(x.pages)));
    assert(x.fence==y.fence && x.writes==y.writes);
  };
  assert(!x.dirty && !y.dirty);check();saved+=x.flush-y.flush;
  x.cpu[1]=y.cpu[1]=h[rand32()>>29];
  x.dirty=y.dirty=t&1;
  ASlot(&x);BSlot(&y);check();
 }
 assert(ctx2Stats[AsusCtx2::Changed]==3072);assert(saved==3072 && saved==ctx2Stats[AsusCtx2::Target]);
 printf("65536 paired init+slot runs PASS; targeted=%u full=%u\n",saved,65536-saved);
}

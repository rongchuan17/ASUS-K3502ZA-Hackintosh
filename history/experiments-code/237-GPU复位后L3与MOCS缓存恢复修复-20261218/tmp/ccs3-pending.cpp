#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>
#include "ASUSRcsResetWa.hpp"
#include "ASUSResetPendingReplay.hpp"
#include "ASUSCcsRestoreCheck.hpp"
#if !defined(OLD) || !OLD
#include "ASUSCcsSiblingTailFix.hpp"
#endif
using mach_vm_address_t=uint64_t;
static bool gAsusBcsNofaultCopy=true;
static uint32_t epoch=1,armCount=0,extra=0;
static uint64_t now=10000000;
static uint64_t mach_absolute_time(){return now;}
static void absolutetime_to_nanoseconds(uint64_t x,uint64_t *p){*p=x;}
static void *threadId=(void*)1;
static void *current_thread(){return threadId;}
static void IODelay(uint32_t){}
struct IORegistryEntry {static IORegistryEntry *getRegistryRoot(){return nullptr;} bool setProperty(const char *,void*){return true;}};
struct OSData {static OSData *withBytesNoCopy(void*,size_t){return nullptr;}void release(){}};
struct IOService {void setProperty(const char*,uint32_t,unsigned){}};
#define IOLog(...) ((void)0)
#define xeEv(...) ((void)0)
#define FunctionCast(f,p) reinterpret_cast<decltype(&f)>(p)
static int failAt=-1, reads; static unsigned elMask,elIndex,slotReads;
namespace ASUSUiTimeoutDiag {
template<class T>static bool read(uint64_t p,uint64_t off,T &v){
 if (!p || (++reads==failAt))return false;
 memcpy(&v,(void*)(p+off),sizeof(v));
 if(elMask && off==0x30 && sizeof(v)==32 && (elMask & (1u<<slotReads++))){
  uint64_t el=0x1234;
  memcpy((uint8_t*)&v+elIndex*8,&el,8);
 }
 return true;
}
static void invalidateRecovery(){}
static void armRecovery(uint64_t){armCount++;}
static void armSiblingResume(uint64_t,uint32_t){}
}
namespace ASUSWakeEpochTrace{static uint32_t currentEpochValue(){return epoch;}}
#include "ASUSGpuResetDiag.hpp"
static uint64_t gRecPostTicket,gRecList[2],gRecGetDef,gRecSfw,gRecS5Proc,gOrgS5Proc;
static uint32_t gRecGood[2][64],gRecResets,gRecSibRestores,gRecSibReplays,gRecOwnFix,gRecSkipKick,gRecLast,gRecExFix,gRecExLastRcu;
static bool gRecGoodOk[2];
static uint32_t gDiag801Published=1;
static ASUSRcsResetWa::Diag801Record gDiag801{};
static void *volatile gRecPendAcc;
static volatile uint8_t *volatile gRecPendMmio;
static const uint32_t kXeRecEx[]={0x14800};
static std::string seq;
static bool badHws;
static uint32_t reg[0x20000/4],rcsWrites,ccsWrites,first,second;
static int scenario;
static uint32_t xeRecRd(volatile uint8_t*,uint32_t a){assert(a<sizeof(reg));return reg[a/4];}
static void xeRecWr(volatile uint8_t*,uint32_t a,uint32_t v){
 assert(a<sizeof(reg));
 if(a==0x2080){++rcsWrites;seq+='L';if(scenario==13&&rcsWrites==1)return;}
 if(a==0x1a080){++ccsWrites;seq+='l';}
 reg[a/4]=(badHws && a==0x1a080)?0x40009000u:v;
}
static void xeFwGraceFlush(void*){}
static uint32_t xeRecCcsOn(void*){return 1;}
static void xeRecExSnapshot(void*,volatile uint8_t*){}
static uint32_t xeRecExFix(void*,volatile uint8_t*){seq+='W';return 256;}
static uint32_t xeRecReapplyAdlpRenderWa(void*,volatile uint8_t*){seq+='w';return 1;}
static uint64_t gOrgCs5Submit;
namespace ASUSCsbSemWaitFix { constexpr uint32_t kRingOffsetMask=0x001ffffc; }
static bool xeRecResubmitPendingIfDropped(void*,uint32_t,const ASUSResetPendingReplay::PreResetState&);
static bool asusBcsOriginalReset(void*,void*);
static int gRecOn = 0, gRecExOn = 0, gRecPendFixOn = 0, gRecWaReapplyOn = 0;
static volatile uint32_t gRecPendResubmits = 0, gRecWaReapplies = 0, gRecWaLastMask = 0;
static uint32_t gRecCcsMotionSkips = 0, gRecCcsItemSkips = 0, gRecCcsSampleFailures = 0, gRecCcsExtraCalls = 0;
static volatile uint32_t gRecUnknownSkips = 0, gRecPendUnstableSkips = 0, gRecPendReadFailSkips = 0, gRecPendCompletedSkips = 0;
static volatile uint32_t gRecPendBankFlipSkips = 0, gRecPendIdentitySkips = 0;
static volatile uint32_t gRecCcsRestoreResult = 0, gRecCcsRestoreActions = 0;
static uint32_t gRecCcsOrder=0, gRecCcsRcsCb=0, gRecCcsRcsUs=0;
static uint64_t gRecCcsRcsStart=0, gRecCcsRcsStreamer=0;
static uint32_t gRecCcsRcsEpoch=0;
static ASUSCcsSiblingTailFix::Gate gSibTailGate{};
static uint32_t gRecSibTailFixes[2] = {}, gRecSibTailLastStage[2] = {}, gRecSibTailLastValue[2] = {};

uint32_t gRec801Seen = 0;
uint32_t gRec801BlockedOnly = 0;
uint32_t gRecWa22011802037Applied = 0;
uint32_t gRecWa22011802037IdleOk = 0;
uint32_t gRecRcsResetOk = 0;
uint32_t gRecRcsResetFail = 0;
uint32_t gRec801RecoverOk = 0;
uint32_t gRec801RecoverFail = 0;
uint32_t gRec801PostResubmitOk = 0;
uint32_t gRecRcsPostCbOk = 0;
uint32_t gRec801PostCbOk = 0;
uint32_t gRec801PostCbLatencyUs = 0;

static uint64_t gRecPostSerial = 0;
static uint32_t gRecPostWriter = 0;
static uint32_t gRecPostWait = 0, gRecPostPatched = 0, gRecPostOther = 0;
static uint32_t gRecPostStale = 0, gRecPostDropped = 0, gRecPostReplaced = 0;
static uint32_t gRecExtraByEngine[6] = {};

static inline bool xeRecTryPostWriter() {
	uint32_t zero = 0;
	if (__atomic_compare_exchange_n(&gRecPostWriter, &zero, 1u, false, __ATOMIC_ACQUIRE, __ATOMIC_RELAXED))
		return true;
	__atomic_fetch_add(&gRecPostDropped, 1u, __ATOMIC_RELAXED);
	return false;
}
static inline void xeRecEndPostWriter() {
	__atomic_store_n(&gRecPostWriter, 0u, __ATOMIC_RELEASE);
}
static inline uint64_t xeRecStartObservation() {
	const uint64_t serial = __atomic_add_fetch(&gRecPostSerial, 1ull, __ATOMIC_ACQ_REL);
	if (__atomic_exchange_n(&gRecPostTicket, 0ull, __ATOMIC_ACQ_REL))
		__atomic_fetch_add(&gRecPostReplaced, 1u, __ATOMIC_RELAXED);
	return serial;
}
static inline void xeRecArmObservation(uint64_t serial, bool success, bool is801, uint64_t ns) {
	if (!xeRecTryPostWriter()) return; // the ticket remains invalid on contention
	if (serial == __atomic_load_n(&gRecPostSerial, __ATOMIC_ACQUIRE)) {
		__atomic_store_n(&gRec801PostCbLatencyUs, 0u, __ATOMIC_RELAXED);
		ASUSRcsResetWa::armPostResetAwait(gDiag801, is801, success ? ns : 0ull);
		if (success) {
			const uint64_t ticket = (serial << 2) | (is801 ? 2u : 1u);
			__atomic_store_n(&gRecPostTicket, ticket, __ATOMIC_RELEASE);
		} else {
			gDiag801.postResetAwaitKind = 0u;
		}
	} else {
		__atomic_fetch_add(&gRecPostStale, 1u, __ATOMIC_RELAXED);
	}
	xeRecEndPostWriter();
}
// Kind 3 measures only the first unmodified RCS complete A2I after a
// CCS-owned sibling replay. It is not proof that the original CCS stamp retired.
static inline void xeRecObserveSibling(uint64_t serial, uint64_t start, uint64_t streamer) {
    if (!serial || !streamer || !xeRecTryPostWriter()) return;
    if (serial==__atomic_load_n(&gRecPostSerial,__ATOMIC_ACQUIRE)) {
        gRecCcsRcsStart=start;
        gRecCcsRcsStreamer=streamer;
        gRecCcsRcsEpoch=ASUSWakeEpochTrace::currentEpochValue();
        __atomic_store_n(&gRecCcsRcsUs,0u,__ATOMIC_RELAXED);
        __atomic_store_n(&gRecPostTicket,(serial<<2)|3u,__ATOMIC_RELEASE);
    }
    xeRecEndPostWriter();
}
static inline uint32_t xeRecCurrentKind() {
	const uint64_t ticket = __atomic_load_n(&gRecPostTicket, __ATOMIC_ACQUIRE);
	return (ticket >> 2) == __atomic_load_n(&gRecPostSerial, __ATOMIC_ACQUIRE) ? static_cast<uint32_t>(ticket & 3u) : 0u;
}
static inline void xeRecNoteRcsCsbComplete(void *that, uint64_t ticket, uint32_t type, bool patched) {
	if (!that || !ticket) return;
	auto *c28 = *reinterpret_cast<uint8_t *const *>(static_cast<const uint8_t *>(that) + 0x28);
	if (!c28 || c28[0] != 0u) return;
	// Input is the effective native event, never the pre-patch completion bit.
	// Track only the known active-to-idle + complete encoding (0x18).
	if (patched || type != 0x18u) {
        if ((ticket & 3u)==3u) return;
		auto *counter = patched ? &gRecPostPatched : ((type & 0x80u) ? &gRecPostWait : &gRecPostOther);
		__atomic_fetch_add(counter, 1u, __ATOMIC_RELAXED);
		return;
	}
	if (!xeRecTryPostWriter()) return;
	const uint32_t kind = static_cast<uint32_t>(ticket & 3u);
	uint64_t expected = ticket;
	if ((ticket >> 2) != __atomic_load_n(&gRecPostSerial, __ATOMIC_ACQUIRE) ||
	    !__atomic_compare_exchange_n(&gRecPostTicket, &expected, 0ull, false, __ATOMIC_ACQ_REL, __ATOMIC_ACQUIRE)) {
		__atomic_fetch_add(&gRecPostStale, 1u, __ATOMIC_RELAXED);
		xeRecEndPostWriter();
		return;
	}
	const uint64_t nowNs = ASUSGpuResetDiag::nowNs();
	if (kind==3u) {
        if (gRecCcsRcsStreamer!=reinterpret_cast<uint64_t>(that) ||
            gRecCcsRcsEpoch!=ASUSWakeEpochTrace::currentEpochValue() || nowNs<gRecCcsRcsStart) {
            __atomic_fetch_add(&gRecPostStale,1u,__ATOMIC_RELAXED);
            xeRecEndPostWriter();
            return;
        }
        const uint64_t delta=(nowNs-gRecCcsRcsStart)/1000u;
        __atomic_store_n(&gRecCcsRcsUs,delta>UINT32_MAX ? UINT32_MAX : static_cast<uint32_t>(delta),__ATOMIC_RELAXED);
        __atomic_fetch_add(&gRecCcsRcsCb,1u,__ATOMIC_RELAXED);
        xeRecEndPostWriter();
        return;
    }
    ASUSRcsResetWa::recordPostResetRcsCbComplete(gDiag801, nowNs);
	const uint64_t us = gDiag801.lastPostCbLatencyUs;
	__atomic_store_n(&gRec801PostCbLatencyUs, us > UINT32_MAX ? UINT32_MAX : static_cast<uint32_t>(us), __ATOMIC_RELAXED);
	__atomic_fetch_add(&gRecRcsPostCbOk, 1u, __ATOMIC_RELAXED);
	if (kind == 2u) __atomic_fetch_add(&gRec801PostCbOk, 1u, __ATOMIC_RELAXED);
	xeRecEndPostWriter();
}


static inline bool xeRecList(int i, uint64_t &n, uint8_t *&d) {
	auto *v = reinterpret_cast<uint8_t *>(gRecList[i]);
	if (!v) return false;
	n = *reinterpret_cast<uint64_t *>(v);
	d = *reinterpret_cast<uint8_t **>(v + 0x10);
	return d && n > 0 && n <= 64 && *reinterpret_cast<uint32_t *>(d) == (i == 0 ? 0x2080u : 0x1a080u);  // entry 0 = HWS_PGA
}
static inline uint32_t xeRecReg(uint8_t *d, uint64_t i) { return *reinterpret_cast<uint32_t *>(d + i * 0x24); }
static inline bool xeRecMasked(uint8_t *d, uint64_t i) { return d[i * 0x24 + 8] != 0; }

struct XeRecReadback { uint32_t target, value; };
static XeRecReadback xeRecWriteList(void *acc, volatile uint8_t *mmio, uint8_t *d, uint64_t n, const uint32_t *src) {
	auto getDef = reinterpret_cast<uint32_t (*)(void *, uint32_t)>(gRecGetDef);
	uint32_t target = 0;
	for (uint64_t i = 0; i < n; i++) {
		uint32_t reg = xeRecReg(d, i), v = getDef(acc, reg);
		if (!v) v = src[i];
		if (i == 0) target = v;
		if (xeRecMasked(d, i)) v |= 0xffff0000u;
		xeRecWr(mmio, reg, v);
	}
	return {target, xeRecRd(mmio, xeRecReg(d, 0))};  // retain the single posting read
}


#include "ASUSSharedResetOrder.hpp"
#include "ASUSCcsReplayOrigin.hpp"
namespace ReplayOrigin = ASUSCcsReplayOrigin;
namespace SharedOrder = ASUSSharedResetOrder;
static SharedOrder::Gate gCcsOrderGate{};
static bool xeRecRcsLayout(uint8_t *data,uint64_t n) {
    return data && SharedOrder::layout(n,[&](unsigned i){return xeRecReg(data,i);},
        [&](unsigned i){return data[i*0x24+8];});
}
static bool xeRecOrderCheck(const SharedOrder::Window &w, void *acc,volatile uint8_t *mmio) {
    if (!acc || !mmio || reinterpret_cast<uint64_t>(acc)!=w.acc ||
        reinterpret_cast<uint64_t>(mmio)!=w.mmio || !gAsusBcsNofaultCopy) return false;
    uint64_t n=0, sched=0, vt=0, proc=0, parent=0, base=0;
    uint8_t *data=nullptr;
    uint8_t paused=0, a=0, b=0;
    // 3900a, 39030, 3ad78. Both streamers must still be paused.
    using ASUSUiTimeoutDiag::read;
    if (!xeRecList(0,n,data) || reinterpret_cast<uint64_t>(data)!=w.list ||
        !xeRecRcsLayout(data,n) || !read(w.acc,0x1250,sched) || sched!=w.scheduler ||
        !read(w.acc,0x1240,base) || base!=w.mmio ||
        !read(sched,0x10,parent) || parent!=w.acc ||
        !read(sched,0,vt) || !vt || !read(vt,0x190,proc) || proc!=gRecS5Proc ||
        !read(sched,0xa88,paused) || paused!=1 ||
        !read(w.ccs,0x1c00,a) || a!=1 || !read(w.rcs,0x1c00,b) || b!=1) return false;
    const auto def=reinterpret_cast<uint32_t (*)(void *,uint32_t)>(gRecGetDef)(acc,0x2080u);
    if (def && def!=w.image[0]) return false;
    ASUSGpuResetDiag::StreamerSnap c{},r{};
    ASUSGpuResetDiag::snapStreamer(acc,1,c);
    ASUSGpuResetDiag::snapStreamer(acc,0,r);
    return SharedOrder::unchanged(c,w.ccs,w.ccsBank,w.ccsItem) &&
        SharedOrder::unchanged(r,w.rcs,w.rcsBank,w.rcsItem);
}
// IGScheduler5::processGPUReset is called by resetGraphicsEngine right after GDRST + list restore (file 0x43842) and by
// our sibling replay. Re-enable the CCS before Apple resubmits to ELSP.
static void xeRecProc(void *sched, uint32_t type, void *ctx) {
	auto orig = FunctionCast(xeRecProc, gOrgS5Proc);
	auto *acc=gRecPendAcc;
    auto *mmio=gRecPendMmio;
    if (type<=1u && acc && mmio) {
        auto *w=gCcsOrderGate.current(reinterpret_cast<uint64_t>(current_thread()));
        if (w) {
            SharedOrder::beforeReplay(*w,type,reinterpret_cast<uint64_t>(sched),reinterpret_cast<uint64_t>(ctx),
                [&](){return xeRecOrderCheck(*w,acc,mmio);},
                [&](uint32_t reg){return xeRecRd(mmio,reg);},
                [&](){return xeRecWriteList(acc,mmio,reinterpret_cast<uint8_t *>(w->list),32,w->image);});
        }
        const auto applied=xeRecExFix(acc,mmio);
        if (w && w->stage==SharedOrder::Verified) w->exDid=applied;
    }
	orig(sched, type, ctx);
}

static ASUSResetPendingReplay::PreResetState xeRecCapturePreReset(void *acc, uint32_t engine) {
	ASUSResetPendingReplay::PreResetState pre{};
	if (!acc || engine >= 6 || !gAsusBcsNofaultCopy) return pre;
	uint64_t sched = 0, cs = 0, descPtr = 0;
	if (!ASUSUiTimeoutDiag::read(reinterpret_cast<uint64_t>(acc), 0x1250, sched) || !sched) return pre;
	if (!ASUSUiTimeoutDiag::read(sched, 0xca0 + static_cast<uint64_t>(engine) * 8, cs) || !cs) return pre;
	uint8_t descEng = 0xff;
	if (!ASUSUiTimeoutDiag::read(cs, 0x28, descPtr) || !descPtr ||
	    !ASUSUiTimeoutDiag::read(descPtr, 0, descEng) || descEng != static_cast<uint8_t>(engine)) return pre;
	uint32_t curBank = 0;
	uint8_t flag1c3c = 0;
	uint64_t slots[4] = {};
	if (!ASUSUiTimeoutDiag::read(cs, 0x50, curBank) ||
	    !ASUSUiTimeoutDiag::read(cs, 0x1c3c, flag1c3c) ||
	    !ASUSUiTimeoutDiag::read(cs, 0x30, slots)) return pre;
	pre = ASUSResetPendingReplay::capturePreReset(curBank, flag1c3c, slots);
    pre.streamer = cs;
    if (!ASUSResetPendingReplay::shouldAllowPostResetResubmit(pre, curBank)) return pre;
    if (engine == 1u) {
        // submitExecList reads both pending entries (3a695..3a6b3).
        // A second entry cannot be validated with the EL0 proof.
        if (slots[(1u - curBank) * 2u + 1u] ||
            !ASUSUiTimeoutDiag::read(cs, 0x1c40, pre.ccsProgress) ||
            !ASUSUiTimeoutDiag::read(pre.pendingWorkItem, 0, pre.ccsItem) || !pre.ccsItem.context) {
            pre.valid = false;
            return pre;
        }
        pre.pendingCtx = pre.ccsItem.context;
        pre.pendingTail = pre.ccsItem.tail;
    } else if (!ASUSUiTimeoutDiag::read(pre.pendingWorkItem, 0, pre.pendingCtx) || !pre.pendingCtx ||
               !ASUSUiTimeoutDiag::read(pre.pendingWorkItem, 8, pre.pendingTail)) pre.valid = false;
    return pre;
}


static bool xeRecResetGraphicsEngine(void *ring, void *ctx) {
    auto orig = asusBcsOriginalReset;
	auto *r = static_cast<uint8_t *>(ring);
	if (gRecOn != 1 || !r) return orig(ring, ctx);
	auto *acc = *reinterpret_cast<uint8_t **>(r + 0x10);
	auto *mmio = *reinterpret_cast<volatile uint8_t **>(r + 0x50);
	uint32_t mask = *reinterpret_cast<uint32_t *>(r + 0x70);
	mach_vm_address_t ownList = *reinterpret_cast<mach_vm_address_t *>(r + 0x78);
	uint8_t type = r[0x40];
	int own = ownList == gRecList[0] ? 0 : ownList == gRecList[1] ? 1 : -1;
	if (!acc || !mmio || !(mask & 2) || own < 0 || type != (uint8_t)own) return orig(ring, ctx);
	ASUSUiTimeoutDiag::invalidateRecovery();
	int sib = 1 - own;
	uint64_t sn = 0, on = 0; uint8_t *sd = nullptr, *od = nullptr;
	if (!xeRecList(sib, sn, sd) || !xeRecList(own, on, od)) return orig(ring, ctx);

	auto sfw = reinterpret_cast<void (*)(void *, bool, uint32_t)>(gRecSfw);
	xeFwGraceFlush(acc);
	sfw(acc, true, 7);  // hold render/media/GT across the whole reset (Apple takes and drops its own inside)
	uint32_t snap[64], osnap[64];
	for (uint64_t i = 0; i < sn; i++) snap[i] = xeRecRd(mmio, xeRecReg(sd, i));
	for (uint64_t i = 0; i < on; i++) osnap[i] = xeRecRd(mmio, xeRecReg(od, i));
	if (snap[0] && snap[0] != UINT32_MAX) { for (uint64_t i = 0; i < sn; i++) gRecGood[sib][i] = snap[i]; gRecGoodOk[sib] = true; }
	if (osnap[0] && osnap[0] != UINT32_MAX) { for (uint64_t i = 0; i < on; i++) gRecGood[own][i] = osnap[i]; gRecGoodOk[own] = true; }
	// resetGraphicsEngine's "ring wait" path (engine flags 0x4/0x8 at ring->0x8b8[type]+0xa4) only kicks RING_CTL and may
	// not reach GDRST. Classify explicitly into ConfirmedReset / KickOnly / Unknown.
	uint64_t engPtr = 0;
	uint32_t engFlags = 0;
	bool ptrOk = false, flagsOk = false;
	if (gAsusBcsNofaultCopy) {
		ptrOk = ASUSUiTimeoutDiag::read(reinterpret_cast<uint64_t>(r), 0x8b8u + static_cast<uint64_t>(type) * 8u, engPtr);
		flagsOk = ptrOk && engPtr != 0u && ASUSUiTimeoutDiag::read(engPtr, 0xa4u, engFlags);
	} else {
		auto *eng = *reinterpret_cast<uint8_t **>(r + 0x8b8 + (uint64_t)type * 8);
		ptrOk = true;
		engPtr = reinterpret_cast<uint64_t>(eng);
		if (eng) {
			engFlags = *reinterpret_cast<uint32_t *>(eng + 0xa4);
			flagsOk = true;
		}
	}
	const auto resetCls = ASUSResetPendingReplay::classifyReset(ptrOk, engPtr, flagsOk, engFlags);
	const bool kick = (resetCls == ASUSResetPendingReplay::ResetClass::KickOnly);
	const bool confirmedReset = (resetCls == ASUSResetPendingReplay::ResetClass::ConfirmedReset);

	ASUSGpuResetDiag::Record diagRec{};
	diagRec.own = (uint32_t)own; diagRec.sib = (uint32_t)sib;
	diagRec.timeBeforeNs = ASUSGpuResetDiag::nowNs();
	ASUSGpuResetDiag::snapStreamer(acc, (uint32_t)own, diagRec.ownBefore);
	ASUSGpuResetDiag::snapStreamer(acc, (uint32_t)sib, diagRec.sibBefore);
	xeRecExSnapshot(acc, mmio);
	const uint64_t postSerial = !kick ? xeRecStartObservation() : 0ull;
	bool rcsIs801 = false;
	bool rcsAppliedWa = false;
	bool rcsWaIdleOk = false;
	auto rcs801Kind = ASUSRcsResetWa::MatchKind::None;
	if (own == 0 && !kick) {
		ASUSRcsResetWa::inspectAndPrepareReset(
			[mmio](uint32_t reg) { return xeRecRd(mmio, reg); },
			[mmio](uint32_t reg, uint32_t val) { xeRecWr(mmio, reg, val); },
			[](uint32_t us) { IODelay(us); },
			ASUSGpuResetDiag::nowNs(),
			confirmedReset,
			gDiag801, &rcsIs801, &rcsAppliedWa, &rcsWaIdleOk, &rcs801Kind);
		if (rcsIs801) __atomic_fetch_add(&gRec801Seen, 1u, __ATOMIC_RELAXED);
		if (rcs801Kind == ASUSRcsResetWa::MatchKind::BlockedResetOnly) {
			__atomic_fetch_add(&gRec801BlockedOnly, 1u, __ATOMIC_RELAXED);
		}
		if (rcsAppliedWa) {
			__atomic_fetch_add(&gRecWa22011802037Applied, 1u, __ATOMIC_RELAXED);
			if (rcsWaIdleOk) __atomic_fetch_add(&gRecWa22011802037IdleOk, 1u, __ATOMIC_RELAXED);
		}
		if (!__atomic_load_n(&gDiag801Published, __ATOMIC_ACQUIRE)) {
			if (auto *root = IORegistryEntry::getRegistryRoot()) {
				if (auto *d801 = OSData::withBytesNoCopy(&gDiag801, sizeof(gDiag801))) {
					if (root->setProperty("asus-rcs-801-diag-v4", d801)) {
						__atomic_store_n(&gDiag801Published, 1u, __ATOMIC_RELEASE);
					}
					d801->release();
				}
			}
		}
	}
	const auto preOwn = xeRecCapturePreReset(acc, static_cast<uint32_t>(own));
    const auto preShared = xeRecCapturePreReset(acc, static_cast<uint32_t>(sib));
    ReplayOrigin::Sample origin{};
    const auto originRead=[](uint64_t p,uint64_t off,auto &v){return ASUSUiTimeoutDiag::read(p,off,v);};
    const auto addr=reinterpret_cast<uint64_t>(acc);
    const auto &initial=diagRec.sibBefore;
    const bool captured=own==0 && confirmedReset && SharedOrder::active(initial) &&
        __atomic_load_n(&ASUSGpuResetDiag::buffer.next,__ATOMIC_RELAXED)<8 &&
        ReplayOrigin::sample(addr,initial,initial.currentBank,originRead,origin);
    // At +0x190 the native CCS list is already installed, but no replay has
    // yet started. Move the existing RCS list there only for the observed pair.
    const auto threadKey=reinterpret_cast<uint64_t>(current_thread());
    const bool held=gCcsOrderGate.enter(threadKey);
    if (held && own==1 && mask==2 && confirmedReset && gRecExOn==1 && gRecWaReapplyOn==1 &&
        gAsusBcsNofaultCopy && on==4 && xeRecRcsLayout(sd,sn)) {
        auto &w=gCcsOrderGate.window;
        w.acc=reinterpret_cast<uint64_t>(acc);
        w.mmio=reinterpret_cast<uint64_t>(mmio);
        w.ctx=reinterpret_cast<uint64_t>(ctx);
        w.list=reinterpret_cast<uint64_t>(sd);
        if (ASUSUiTimeoutDiag::read(w.acc,0x1250,w.scheduler))
            SharedOrder::prepare(w,diagRec.ownBefore,diagRec.sibBefore,osnap[0],snap);
    } else if (!held) {
        if (auto *outer=gCcsOrderGate.current(threadKey)) {
            if (outer->stage==SharedOrder::Armed) outer->stage=SharedOrder::Rejected;
        }
    }
    gRecPendAcc = acc; gRecPendMmio = mmio;     // xeRecProc() re-applies the extras between GDRST and Apple's replay
	bool ret = orig(ring, ctx);
	gRecPendAcc = nullptr; gRecPendMmio = nullptr;
	const auto earlyEx=held ? gCcsOrderGate.window.exDid : 0u;
    const auto stage=held ? gCcsOrderGate.leave(threadKey) : SharedOrder::Legacy;
    // Successful early preparation already applied the shared WAs. Avoid
    // programming the same shared registers after the active CCS ELSP.
    uint32_t exDid = stage==SharedOrder::Verified ? earlyEx : xeRecExFix(acc, mmio);
	ASUSGpuResetDiag::snapStreamer(acc, (uint32_t)own, diagRec.ownAfterOrig);
	ASUSGpuResetDiag::snapStreamer(acc, (uint32_t)sib, diagRec.sibAfterOrig);

	const uint32_t afterHws=xeRecRd(mmio,xeRecReg(sd,0));
    const auto order=SharedOrder::finish(stage,snap[0],afterHws);
    const bool early=SharedOrder::restored(order,snap[0],afterHws);
    // Preserve the zero actually observed before the early write. A good
    // readback must never suppress the single existing RCS replay.
    const uint32_t sibHws=early ? 0u : afterHws;
    diagRec.pad=static_cast<uint32_t>(order); // CCS2 order stage, same record size
    if (own==1) __atomic_store_n(&gRecCcsOrder,diagRec.pad,__ATOMIC_RELAXED);
	const auto sharedDec = ASUSResetPendingReplay::evaluateSharedDomainReset(resetCls, snap[0], sibHws);
	const bool lost = sharedDec.sibLost;
	const bool gdrst = sharedDec.confirmedGdrst;
    const bool ownResubmitted = ret && gdrst && (own != 1 || confirmedReset) &&
        xeRecResubmitPendingIfDropped(acc, (uint32_t)own, preOwn);
	if (own == 0 && !kick) {
		if (!ret || !gdrst) xeRecArmObservation(postSerial, false, rcsIs801, 0ull);
		ASUSRcsResetWa::recordResetOutcome(gDiag801, rcsIs801, ret, gdrst, lost, ownResubmitted);
		if (ret && gdrst) {
			const uint64_t resetDoneNs = ASUSGpuResetDiag::nowNs();
			xeRecArmObservation(postSerial, true, rcsIs801, resetDoneNs);
			__atomic_fetch_add(&gRecRcsResetOk, 1u, __ATOMIC_RELAXED);
			if (rcsIs801) {
				__atomic_fetch_add(&gRec801RecoverOk, 1u, __ATOMIC_RELAXED);
				if (ownResubmitted) __atomic_fetch_add(&gRec801PostResubmitOk, 1u, __ATOMIC_RELAXED);
			}
		} else if (!ret || lost) {
			__atomic_fetch_add(&gRecRcsResetFail, 1u, __ATOMIC_RELAXED);
			if (rcsIs801) __atomic_fetch_add(&gRec801RecoverFail, 1u, __ATOMIC_RELAXED);
		}
	}
	if (ret && resetCls == ASUSResetPendingReplay::ResetClass::Unknown && !gdrst) {
		__atomic_fetch_add(&gRecUnknownSkips, 1u, __ATOMIC_RELAXED);
	}
	gRecResets++;
	uint32_t ccsReadback = ASUSCcsRestoreCheck::NotChecked;
	uint32_t did = 0;
	if (ret && gdrst && lost) {
		// lost implies a valid pre-reset sibling HWS address. Use this reset's image only.
		const auto hws = early ? XeRecReadback{snap[0],afterHws} : xeRecWriteList(acc, mmio, sd, sn, snap);
		if (own == 0 && sib == 1 && xeRecReg(sd, 0) == 0x1a080u) {
			const bool enabled = (xeRecCcsOn(acc) == 1u) &&
			    ASUSCcsRestoreCheck::validMode(xeRecRd(mmio, kXeRecEx[0]), 1u);
			ccsReadback = ASUSCcsRestoreCheck::check(
				snap[0], hws.target, hws.value,
				xeRecMasked(sd, 0), confirmedReset, enabled,
				[&]() { return xeRecRd(mmio, xeRecReg(sd, 0)); },
				[&](uint32_t val) { xeRecWr(mmio, xeRecReg(sd, 0), val); });
		}
		gRecSibRestores++; did |= 1;
		// own engine: Apple restored from what it saved; if that was already broken (HWS_PGA 0), use the known-good copy
		if (xeRecRd(mmio, xeRecReg(od, 0)) == 0 && gRecGoodOk[own]) {
			xeRecWriteList(acc, mmio, od, on, gRecGood[own]);
			gRecOwnFix++; did |= 2;
		}
		// 0x20ec and 0x2580 are part of the RCS table. In the early case
        // the existing scheduler hook has already reapplied the WAs after it.
        if (early ? (earlyEx & 0x100u) : xeRecReapplyAdlpRenderWa(acc, mmio)) did |= 32;
		// replay the sibling: IGScheduler5::processGPUReset(type, ctx) -> IGHardwareCommandStreamer5::processGPUReset
		auto *sched = *reinterpret_cast<uint8_t **>(acc + 0x1250);
		auto *vt = sched ? *reinterpret_cast<mach_vm_address_t **>(sched) : nullptr;
		auto *cs = sched ? *reinterpret_cast<uint8_t **>(sched + 0xca0 + (uint64_t)sib * 8) : nullptr;
		auto *desc = cs ? *reinterpret_cast<uint8_t **>(cs + 0x28) : nullptr;
		if (vt && vt[0x190 / 8] == gRecS5Proc && desc && desc[0] == (uint8_t)sib) {
			const auto preSib = xeRecCapturePreReset(acc, static_cast<uint32_t>(sib));
            if (captured && ccsReadback==ASUSCcsRestoreCheck::Match) {
                ReplayOrigin::encode(diagRec,origin);
                diagRec.flags |= ReplayOrigin::compare(addr,initial,diagRec.sibAfterOrig,origin,false,originRead);
            }
            const bool sibHwsOk = (sib == 1)
                ? (ccsReadback == ASUSCcsRestoreCheck::Match ||
                   ccsReadback == ASUSCcsRestoreCheck::Delayed ||
                   ccsReadback == ASUSCcsRestoreCheck::Repaired)
                : (hws.target == snap[0] && hws.value == snap[0]);
            bool sibTailHeld = false;
            if (confirmedReset && gAsusBcsNofaultCopy && sibHwsOk && gSibTailGate.enter(threadKey)) {
                if (ASUSCcsSiblingTailFix::prepare(gSibTailGate.window, addr, static_cast<uint32_t>(sib), originRead)) {
                    sibTailHeld = true;
                } else {
                    gSibTailGate.leave(threadKey);
                }
            }
			reinterpret_cast<void (*)(void *, uint32_t, void *)>(gRecS5Proc)(sched, (uint32_t)sib, nullptr);
            if (sibTailHeld) {
                uint32_t restoredTail = 0u;
                const auto tailStage = gSibTailGate.leave(threadKey, &restoredTail);
                __atomic_store_n(&gRecSibTailLastStage[sib], static_cast<uint32_t>(tailStage), __ATOMIC_RELAXED);
                if (tailStage == ASUSCcsSiblingTailFix::Applied) {
                    __atomic_fetch_add(&gRecSibTailFixes[sib], 1u, __ATOMIC_RELAXED);
                    __atomic_store_n(&gRecSibTailLastValue[sib], restoredTail, __ATOMIC_RELAXED);
                    did |= 64u;
                }
            }
			gRecSibReplays++; did |= 4;
            if (own==1 && confirmedReset)
                xeRecObserveSibling(postSerial,ASUSGpuResetDiag::nowNs(),reinterpret_cast<uint64_t>(cs));
            // Only the optional sibling CCS replay requires this identity
            // and HWS proof. The native callback above remains unconditional.
            const bool ccsQualified = sib != 1 ||
                ((ccsReadback == ASUSCcsRestoreCheck::Match || ccsReadback == ASUSCcsRestoreCheck::Delayed ||
                  ccsReadback == ASUSCcsRestoreCheck::Repaired) &&
                 ASUSResetPendingReplay::sameCcsPending(preShared, preSib));
            if (ccsQualified && preShared.valid && preShared.streamer == preSib.streamer &&
                ASUSResetPendingReplay::shouldAllowPostResetResubmit(preShared, preSib.currentBank) &&
                preShared.pendingWorkItem == preSib.pendingWorkItem && preShared.pendingCtx == preSib.pendingCtx &&
                preShared.pendingTail == preSib.pendingTail &&
                xeRecResubmitPendingIfDropped(acc, (uint32_t)sib, preSib)) did |= 16;
			ASUSGpuResetDiag::snapStreamer(acc, (uint32_t)sib, diagRec.sibAfterReplay);
            if (diagRec.flags & ReplayOrigin::BeforeReplay)
                diagRec.flags |= ReplayOrigin::compare(addr,initial,diagRec.sibAfterReplay,origin,true,originRead);
            if (confirmedReset && sibHwsOk)
                ASUSUiTimeoutDiag::armSiblingResume(reinterpret_cast<uint64_t>(sched), static_cast<uint32_t>(sib));
            if (own == 0 && confirmedReset && ccsReadback == ASUSCcsRestoreCheck::Match)
                ASUSUiTimeoutDiag::armRecovery(reinterpret_cast<uint64_t>(sched));
		}
	} else if (kick && !gdrst) {
		gRecSkipKick++;
	}
	if (exDid) did |= 8;
	sfw(acc, false, 7);
	gRecLast = (uint32_t)own | ((uint32_t)ret << 4) | ((uint32_t)kick << 5) | (did << 8) | ((snap[0] >> 12) << 12);
	diagRec.timeAfterNs = ASUSGpuResetDiag::nowNs();
	__atomic_store_n(&gRecCcsRestoreActions, did, __ATOMIC_RELAXED);
	__atomic_store_n(&gRecCcsRestoreResult, ccsReadback, __ATOMIC_RELAXED);
	diagRec.reserved = ccsReadback;
	diagRec.did = did; diagRec.exDid = exDid; diagRec.snapHws = snap[0]; diagRec.sibHws = sibHws; diagRec.rcuAfter = gRecExLastRcu;
	diagRec.flags |= (ret ? 1u : 0u) | (kick ? 2u : 0u) | (gdrst ? 4u : 0u) | (lost ? 8u : 0u)
	              | (ASUSGpuResetDiag::hasEmptyCurrentWithPending(diagRec.sibAfterOrig) ? 16u : 0u)
	              | (ASUSGpuResetDiag::hasEmptyCurrentWithPending(diagRec.sibAfterReplay) ? 32u : 0u)
	              | (ownResubmitted ? 64u : 0u);
	{
		uint32_t slot = __atomic_fetch_add(&ASUSGpuResetDiag::buffer.next, 1u, __ATOMIC_RELAXED);
		if (slot < 8) {
			auto &dst = ASUSGpuResetDiag::buffer.records[slot];
			diagRec.begin = slot + 1;
			dst = diagRec;
			__atomic_store_n(&dst.end, slot + 1, __ATOMIC_RELEASE);
		}
	}
	xeEv('GREC', gRecLast, snap[0], sibHws);
	if (gRecResets <= 32)
		IOLog("XeNG GPUREC: reset %s ret=%d kick=%d sibHWS %x->%x restore=%d ownfix=%d replay=%d (n=%u)\n", own ? "CCS" : "RCS",
		      ret, kick, snap[0], sibHws, !!(did & 1), !!(did & 2), !!(did & 4), gRecResets);
	auto *svc = reinterpret_cast<IOService *>(acc);
	svc->setProperty("xe-rec-resets", gRecResets, 32);
	svc->setProperty("xe-rec-sibrestores", gRecSibRestores, 32);
	svc->setProperty("xe-rec-sibreplays", gRecSibReplays, 32);
	svc->setProperty("xe-rec-ownfix", gRecOwnFix, 32);
	svc->setProperty("xe-rec-last", gRecLast, 32);
	svc->setProperty("xe-rec-exfix", gRecExFix, 32);
	svc->setProperty("xe-rec-rcu", gRecExLastRcu, 32);    // RCU_MODE seen right after the last reset (bit0 0 = CCS was off)
	return ret;
}


static bool xeRecResubmitPendingIfDropped(void *acc, uint32_t engine, const ASUSResetPendingReplay::PreResetState &pre) {
	if (gRecPendFixOn != 1 || !acc || engine >= 6 || !gOrgCs5Submit || !gAsusBcsNofaultCopy) return false;
	uint64_t sched = 0, cs = 0, descPtr = 0;
	if (!ASUSUiTimeoutDiag::read(reinterpret_cast<uint64_t>(acc), 0x1250, sched) || !sched) return false;
	if (!ASUSUiTimeoutDiag::read(sched, 0xca0 + static_cast<uint64_t>(engine) * 8, cs) || !cs) return false;
	uint8_t descEng = 0xff;
	if (!ASUSUiTimeoutDiag::read(cs, 0x28, descPtr) || !descPtr ||
	    !ASUSUiTimeoutDiag::read(descPtr, 0, descEng) || descEng != (uint8_t)engine) return false;
	auto readState = [&](ASUSResetPendingReplay::State &out) -> ASUSResetPendingReplay::ReadResult {
		if (!ASUSUiTimeoutDiag::read(cs, 0x50, out.currentBank) ||
		    !ASUSUiTimeoutDiag::read(cs, 0x1c3c, out.flag1c3c) ||
		    !ASUSUiTimeoutDiag::read(cs, 0x30, out.slots))
			return ASUSResetPendingReplay::ReadResult::ReadFail;
		if (out.currentBank > 1u)
			return ASUSResetPendingReplay::ReadResult::InvalidBank;
		const uint32_t pend = 1u - out.currentBank;
		out.pendingWorkItem = out.slots[pend * 2];
		if (!out.pendingWorkItem)
			return ASUSResetPendingReplay::ReadResult::CompletedEmpty;
		if (!ASUSUiTimeoutDiag::read(out.pendingWorkItem, 0, out.pendingCtx) || !out.pendingCtx)
			return ASUSResetPendingReplay::ReadResult::ReadFail;
		return ASUSResetPendingReplay::ReadResult::Ok;
	};
	ASUSResetPendingReplay::State st1{}, st2{};
	if (readState(st1) != ASUSResetPendingReplay::ReadResult::Ok) return false;
	const bool st1Eligible = ASUSResetPendingReplay::shouldResubmit(st1);
	struct CcsObservation {
		uint64_t progress;
		uint32_t csbHead;
		uint32_t ringTail;
	};
	auto sampleCcs = [&](CcsObservation &v) -> bool {
		if (ASUSUiTimeoutDiag::read(cs, 0x1c40, v.progress) &&
		    ASUSUiTimeoutDiag::read(cs, 0x1c04, v.csbHead) &&
		    ASUSUiTimeoutDiag::read(st1.pendingWorkItem, 0x08, v.ringTail)) return true;
		__atomic_fetch_add(&gRecCcsSampleFailures, 1u, __ATOMIC_RELAXED);
		__atomic_fetch_add(&gRecPendReadFailSkips, 1u, __ATOMIC_RELAXED);
		return false;
	};
	CcsObservation firstCcs{}, lastCcs{};
	if (engine == 1u && st1Eligible && !sampleCcs(firstCcs)) return false;
	if (!st1Eligible) return false;
    if (!ASUSResetPendingReplay::shouldAllowPostResetResubmit(pre, st1.currentBank) ||
        pre.streamer != cs || pre.pendingWorkItem != st1.pendingWorkItem || pre.pendingCtx != st1.pendingCtx) {
        if (ASUSResetPendingReplay::willNativeProcessGpuResetFlip(pre) && pre.currentBank != st1.currentBank)
            __atomic_fetch_add(&gRecPendBankFlipSkips, 1u, __ATOMIC_RELAXED);
        else __atomic_fetch_add(&gRecPendIdentitySkips, 1u, __ATOMIC_RELAXED);
		return false;
	}
    if (engine == 1u && !ASUSResetPendingReplay::sameCcsPending(pre, xeRecCapturePreReset(acc, engine))) {
        __atomic_fetch_add(&gRecCcsItemSkips, 1u, __ATOMIC_RELAXED);
        return false;
    }
	uint8_t curForceRestore = 0;
	if (!ASUSUiTimeoutDiag::read(st1.pendingCtx, 0xc9, curForceRestore)) {
		if (st1Eligible) __atomic_fetch_add(&gRecPendReadFailSkips, 1u, __ATOMIC_RELAXED);
		return false;
	}
	const auto st2Res = readState(st2);
	if (st2Res == ASUSResetPendingReplay::ReadResult::CompletedEmpty) {
		if (st1Eligible) __atomic_fetch_add(&gRecPendCompletedSkips, 1u, __ATOMIC_RELAXED);
		return false;
	}
	if (st2Res != ASUSResetPendingReplay::ReadResult::Ok) {
		if (st1Eligible) __atomic_fetch_add(&gRecPendReadFailSkips, 1u, __ATOMIC_RELAXED);
		return false;
	}
	if (!ASUSResetPendingReplay::shouldResubmitGuarded(pre, st1, st2)) {
		if (st1Eligible) {
			__atomic_fetch_add(&gRecPendUnstableSkips, 1u, __ATOMIC_RELAXED);
		}
		return false;
	}
	if (engine == 1u) {
		if (!sampleCcs(lastCcs)) return false;
        // 3a3a9 always resets the head to 7, even on the 3a3c8 early exit.
        const bool moved = firstCcs.progress != pre.ccsProgress || lastCcs.progress != pre.ccsProgress ||
            firstCcs.csbHead != 7u || lastCcs.csbHead != 7u;
        const bool changed = st1.slots[1] || st1.slots[3] || st2.slots[1] || st2.slots[3] ||
            firstCcs.ringTail != pre.pendingTail || lastCcs.ringTail != pre.pendingTail ||
            !ASUSResetPendingReplay::sameCcsPending(pre, xeRecCapturePreReset(acc, engine));
		if (moved || changed) {
			if (moved) __atomic_fetch_add(&gRecCcsMotionSkips, 1u, __ATOMIC_RELAXED);
			if (changed) __atomic_fetch_add(&gRecCcsItemSkips, 1u, __ATOMIC_RELAXED);
			__atomic_fetch_add(&gRecPendUnstableSkips, 1u, __ATOMIC_RELAXED);
			return false;
		}
	}
	uint32_t finalTail = 0;
    if (!ASUSUiTimeoutDiag::read(st2.pendingWorkItem, 8, finalTail) || pre.pendingTail != finalTail) {
        __atomic_fetch_add(&gRecPendIdentitySkips, 1u, __ATOMIC_RELAXED);
        return false;
    }
    // Match native processGPUReset (0x3a4bd + 0x3a526): request FORCE_RESTORE and resubmit pending bank with flags=0x80.
	*reinterpret_cast<uint8_t *>(st2.pendingCtx + 0xc9) = 1;
	reinterpret_cast<void (*)(void *, uint32_t)>(gOrgCs5Submit)(reinterpret_cast<void *>(cs), 0x80u);
	if (engine == 1u) __atomic_fetch_add(&gRecCcsExtraCalls, 1u, __ATOMIC_RELAXED);
	__atomic_fetch_add(&gRecPendResubmits, 1u, __ATOMIC_RELAXED);
	__atomic_fetch_add(&gRecExtraByEngine[engine], 1u, __ATOMIC_RELAXED);
	return true;
}

alignas(8) static uint8_t ring[0x900],acc[0x1400],sched[0xd00],cs[2][0x1d00],vt[0x200],eng[0xb0],desc[2]={0,1},tables[2][32*36],vec[2][24];
static ASUSGpuResetDiag::Record rec;
static int fw=0;
static void sfw(void*,bool get,uint32_t mask){assert(mask==7);fw+=get?1:-1;}
static uint32_t def(void*,uint32_t){return 0;}
template<class V> void put(uint8_t *p,unsigned off,V v){memcpy(p+off,&v,sizeof(v));}
static void native(void*,uint32_t,void*);
static void init(int test){
 scenario=test;
 seq.clear();extra=first=second=armCount=ccsWrites=rcsWrites=0;
 gRecOn=gRecExOn=gRecWaReapplyOn=1;
 ASUSGpuResetDiag::buffer={};
 gRecSfw=(uint64_t)sfw;gRecS5Proc=(uint64_t)xeRecProc;gOrgS5Proc=(uint64_t)native;gRecGetDef=(uint64_t)def;
 for(unsigned i=0;i<2;i++){
  gRecList[i]=(uint64_t)vec[i];put(vec[i],0,uint64_t(i?4:32));put(vec[i],16,(uint64_t)tables[i]);
  put(sched,0xca0+8*i,(uint64_t)cs[i]);put(cs[i],0x28,(uint64_t)(desc+i));
  auto &sn=i?rec.ownBefore:rec.sibBefore;
  put(cs[i],0x50,sn.currentBank);memcpy(cs[i]+0x30,sn.slots,32);
  put(cs[i],0x1c04,sn.csbHead);put(cs[i],0x1c40,sn.progress);
  cs[i][0x1c3c]=sn.flag1c3c;cs[i][0x1c00]=1;
 }
 sched[0xa88]=1;put(sched,0,(uint64_t)vt);put(vt,0x190,gRecS5Proc);put(sched,0x10,(uint64_t)acc);
 put(acc,0x1250,(uint64_t)sched);put(acc,0x1240,(uint64_t)reg);
 put(ring,0x10,(uint64_t)acc);put(ring,0x50,(uint64_t)reg);put(ring,0x70,2u);
 ring[0x40]=(test==2)?0:1;put(ring,0x78,gRecList[ring[0x40]]);
 put(ring,0x8b8+8*ring[0x40],(uint64_t)eng);put(eng,0xa4,test==4?4u:0u);
 memset(reg,0,sizeof(reg));reg[0x2080/4]=rec.snapHws;reg[0x1a080/4]=0x40005000;reg[0x229c/4]=0x8000;reg[0x14800/4]=1;
 if(test==1)gRecWaReapplyOn=0;
 if(test==15)reg[0x209c/4]=0x100;
 if(test==16)reg[0x229c/4]=0;
 if(test==17)put(vec[0],0,uint64_t(31));
}
alignas(8) static uint8_t item[2][32],ct[2][256],other[32],ctOther[256];
static unsigned change,when,owner,bank,manual,early,nativeActive;

static void mutate(){
 switch(change) {
  case 0:break;
  case 1:put(item[1],0x18,678u);break;
  case 2:put(item[1],0x10,uint64_t(372));break;
  case 3:put(item[1],0x1c,9u);break;
  case 4:put(cs[1],0x1c40,uint64_t(26050));break;
  case 5:put(cs[1],0x38+16*(1-bank),uint64_t(other));break;
  case 6:put(item[1],8,0x1960u);break;
  case 7:put(item[1],0,uint64_t(ctOther));break;
  case 8:put(cs[1],0x30+16*(1-bank),uint64_t(0));break;
  case 9:put(cs[1],0x30+16*bank,uint64_t(other));break;
  case 10:cs[1][0x1c3c]=1;break;
  case 11:put(cs[1],0x1c04,3u);break;
  case 12:put(cs[1],0x30+16*(1-bank),uint64_t(other));break;
  case 13:put(cs[1],0x38+16*bank,uint64_t(other));break;
  case 14:put(item[1],0xc,4u);break;
 }
}
static void manualSubmit(void *ptr,uint32_t f){
 assert(ptr==cs[1] && f==0x80 && fw==1);
 ++manual;
}
static void native(void *s,uint32_t e,void*){
 assert(s==sched && fw==1 && e<2);
 put(cs[e],0x1c04,7u);
 uint32_t b;memcpy(&b,cs[e]+0x50,4);
 uint64_t el;memcpy(&el,cs[e]+0x30+16*b,8);
 if(!el){
  if(e==1)++early; // 3a3c8
 }else{
  if(e==1)++nativeActive;
  if(cs[e][0x1c3c])put(cs[e],0x50,1u-b);
  cs[e][0x1c3c]=0; // 3a511, 3a87d
 }
 if(e==1 && when==1)mutate();
}
static bool asusBcsOriginalReset(void*,void *ctx){
 if(when==0)mutate();
 reg[(owner?0x2080:0x1a080)/4]=0;
 xeRecProc(sched,owner,ctx);
 return true;
}
static void setup(unsigned own,unsigned n,unsigned phase,unsigned variant,bool active){
 owner=own;bank=n;when=phase;change=variant;
 manual=early=nativeActive=0;reads=0;failAt=-1;
 init(own?0:2);
 gRecPendFixOn=1;gOrgCs5Submit=(uint64_t)manualSubmit;
 memset(item,0,sizeof(item));memset(ct,0,sizeof(ct));put(other,0,uint64_t(ctOther));ctOther[0xc9]=0;
 for(unsigned i=0;i<2;i++){
  memset(cs[i]+0x30,0,32);put(cs[i],0x50,bank);put(cs[i],0x1c40,uint64_t(26049));
  put(cs[i],0x1c04,5u);
  put(item[i],0,uint64_t(ct[i]));put(item[i],8,0x1968u);
  put(item[i],0x10,uint64_t(371));put(item[i],0x18,677u);put(item[i],0x1c,1u);
  bool pending=i==1&&!active;
  put(cs[i],0x30+16*(pending?1-bank:bank),uint64_t(item[i]));
  cs[i][0x1c3c]=pending?0:1;
 }
}
int main(){
 FILE *in=fopen("tmp/fixture","rb");assert(in);
 assert(fread(&rec,384,1,in)==1&&rec.own==1&&rec.sib==0);
 assert(fread(tables[0],32*36,1,in)==1&&fread(tables[1],4*36,1,in)==1);fclose(in);
 unsigned changed=0,valid=0,tests=0;
 for(unsigned own:{0u,1u})for(unsigned n:{0u,1u})for(unsigned phase:{0u,1u}){
  for(unsigned v=0;v<=14;v++){
   setup(own,n,phase,v,false);
   assert(xeRecResetGraphicsEngine(ring,ct[own])&&!fw&&!gCcsOrderGate.owner);
   assert(manual<=1);
   bool unchanged=v==0||(v==11&&phase==0);
   if(unchanged){assert(manual==1&&early==1);++valid;}
   else if(manual){++changed;assert(OLD);}
   assert(ct[1][0xc9]==manual && !ctOther[0xc9]);
   if(!own&&!n)printf("phase=%u variant=%u nativeEarly=%u manual=%u\n",phase,v,early,manual);
   ++tests;
  }
  setup(own,n,phase,0,true);assert(xeRecResetGraphicsEngine(ring,ct[own]));
  assert(nativeActive==1&&!manual&&!early&&!ct[1][0xc9]&&!fw);++tests;
 }
 printf("outer tests=%u valid_replayed=%u changed_replayed=%u\n",tests,valid,changed);
 assert(valid==12 && changed==(OLD?52:0));
 // Distinguish a failed sibling readback from a legitimate delayed write.
 for (unsigned n:{0u,1u}){
  setup(0,n,1,0,false);badHws=true;
  assert(xeRecResetGraphicsEngine(ring,ct[0])&&!fw&&early==1);
  assert(ASUSGpuResetDiag::buffer.records[0].reserved==ASUSCcsRestoreCheck::Mismatch);
  assert(manual==unsigned(OLD));badHws=false;
  setup(1,n,1,0,false);put(eng,0xa4,4u);
  assert(xeRecResetGraphicsEngine(ring,ct[1])&&!fw&&early==1);
  assert(manual==unsigned(OLD));
 }
 printf("HWS mismatch and kick + sibling loss: %d/4 manual\n",OLD?4:0);
 if(!OLD){
  unsigned blocked=0,transient=0;
  sfw(acc,true,7); // Direct helper tests hold the same reference as the outer wrapper.
  for (unsigned n:{0u,1u}){
   setup(1,n,1,0,false);
   auto pre=xeRecCapturePreReset(acc,1);
   assert(pre.valid);
   const int preReads=reads;
   put(cs[1],0x1c04,7u);reads=0;
   assert(xeRecResubmitPendingIfDropped(acc,1,pre)&&manual==1);
   const int postReads=reads;
   for(int i=1;i<=preReads+postReads;i++){
    setup(1,n,1,0,false);failAt=i;
    auto before=xeRecCapturePreReset(acc,1);
    put(cs[1],0x1c04,7u);
    assert(!xeRecResubmitPendingIfDropped(acc,1,before));
    assert(!manual&&!ct[1][0xc9]);++blocked;
   }
   for(unsigned bit=0;bit<256;++bit){
    setup(1,n,1,0,false);auto before=xeRecCapturePreReset(acc,1);
    put(cs[1],0x1c04,7u);item[1][bit/8]^=uint8_t(1u<<(bit%8));
    assert(!xeRecResubmitPendingIfDropped(acc,1,before));
    assert(!manual&&!ct[1][0xc9]);
   }
   for(unsigned m=1;m<16;m++){
    setup(1,n,1,0,false);auto before=xeRecCapturePreReset(acc,1);
    put(cs[1],0x1c04,7u);elMask=m;elIndex=1+2*(1-n);slotReads=0;
    bool ok=xeRecResubmitPendingIfDropped(acc,1,before);elMask=0;
    if(ok){printf("transient EL1 admitted: bank=%u mask=%u\n",n,m);++transient;}
    assert(manual==unsigned(ok) && ct[1][0xc9]==manual);
   }
   setup(1,n,1,0,false);
   put(cs[1],0x38+16*(1-n),uint64_t(other));
   auto paired=xeRecCapturePreReset(acc,1);
   assert(!paired.valid);
  }
  sfw(acc,false,7);assert(!fw);
  printf("transient EL1 accepted=%u/30\n",transient);
  assert(!transient);
  printf("PASS fault reads=%u, 512 single-bit item changes, two stable EL1 pairs refused\n",blocked);
 }
}

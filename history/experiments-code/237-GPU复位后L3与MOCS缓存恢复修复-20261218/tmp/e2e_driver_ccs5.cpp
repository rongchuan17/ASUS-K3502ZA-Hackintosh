// End-to-end integration test linking the ACTUAL extracted kern_gen11.cpp functions
// (gSibTailGate, xeSibTailBeforeSubmit, xeRecProc, xeRecResetGraphicsEngine) directly
// against Apple's ACTUAL extracted x86-64 machine code (tmp/local.o: streamReset,
// clearRing, buildMarker, updateTail, finishReset, initRegs, clearHead).
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <initializer_list>
#include <string>
#include "ASUSRcsResetWa.hpp"
#include "ASUSResetPendingReplay.hpp"
#include "ASUSCcsRestoreCheck.hpp"
#include "ASUSCcsSiblingTailFix.hpp"

using mach_vm_address_t = uint64_t;
static bool gAsusBcsNofaultCopy = true;
static uint32_t gEpoch = 1, gArmRecCount = 0, gArmSibMask = 0, gArmSibCount[2] = {};
static uint64_t gNow = 10000000;
static uint64_t mach_absolute_time() { return gNow; }
static void absolutetime_to_nanoseconds(uint64_t x, uint64_t *p) { *p = x; }
static void *gThreadId = reinterpret_cast<void *>(1);
static void *current_thread() { return gThreadId; }
static void IODelay(uint32_t) {}
struct IORegistryEntry {
    static IORegistryEntry *getRegistryRoot() { return nullptr; }
    bool setProperty(const char *, void *) { return true; }
};
struct OSData {
    static OSData *withBytesNoCopy(void *, size_t) { return nullptr; }
    void release() {}
};
struct IOService {
    void setProperty(const char *, uint32_t, unsigned) {}
};
#define IOLog(...) ((void)0)
#define xeEv(...) ((void)0)
#define FunctionCast(f, p) reinterpret_cast<decltype(&f)>(p)

namespace ASUSUiTimeoutDiag {
template <class T> static bool read(uint64_t p, uint64_t off, T &v) {
    if (!p || p > UINT64_MAX - off) return false;
    memcpy(&v, reinterpret_cast<const void *>(p + off), sizeof(v));
    return true;
}
static void invalidateRecovery() {}
static void armRecovery(uint64_t) { ++gArmRecCount; }
static void armSiblingResume(uint64_t, uint32_t sib) {
    assert(sib < 2u);
    gArmSibMask |= (1u << sib);
    ++gArmSibCount[sib];
}
} // namespace ASUSUiTimeoutDiag

namespace ASUSWakeEpochTrace {
static uint32_t currentEpochValue() { return gEpoch; }
} // namespace ASUSWakeEpochTrace

#include "ASUSGpuResetDiag.hpp"

static uint64_t gRecPostTicket, gRecList[2], gRecGetDef, gRecSfw, gRecS5Proc, gOrgS5Proc;
static uint32_t gRecGood[2][64], gRecResets, gRecSibRestores, gRecSibReplays, gRecOwnFix, gRecSkipKick, gRecLast, gRecExFix, gRecExLastRcu;
static bool gRecGoodOk[2];
static uint32_t gDiag801Published = 1;
static ASUSRcsResetWa::Diag801Record gDiag801{};
static void *volatile gRecPendAcc;
static volatile uint8_t *volatile gRecPendMmio;
static const uint32_t kXeRecEx[] = {0x14800};

static bool gBadCcsHws = false;
static uint32_t gReg[0x20000 / 4];
static uint32_t xeRecRd(volatile uint8_t *, uint32_t a) {
    assert(a < sizeof(gReg));
    return gReg[a / 4];
}
static void xeRecWr(volatile uint8_t *, uint32_t a, uint32_t v) {
    assert(a < sizeof(gReg));
    if (gBadCcsHws && a == 0x1a080u) {
        gReg[a / 4] = 0x40009000u;
        return;
    }
    gReg[a / 4] = v;
}
static void xeFwGraceFlush(void *) {}
static uint32_t xeRecCcsOn(void *) { return 1; }
static void xeRecExSnapshot(void *, volatile uint8_t *) {}
static uint32_t xeRecExFix(void *, volatile uint8_t *) { return 256; }
static uint32_t xeRecReapplyAdlpRenderWa(void *, volatile uint8_t *) { return 1; }
static bool xeRecResubmitPendingIfDropped(void *, uint32_t, const ASUSResetPendingReplay::PreResetState &) { return false; }
static bool asusBcsOriginalReset(void *, void *);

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

static void xeSibTailBeforeSubmit(void *that, uint32_t x) {
	if (!gSibTailGate.hasOwner() || !that || !gAsusBcsNofaultCopy) return;
	auto *w = gSibTailGate.current(reinterpret_cast<uint64_t>(current_thread()));
	if (!w) return;
	ASUSCcsSiblingTailFix::beforeSubmit(
		*w, reinterpret_cast<uint64_t>(that), x,
		[](uint64_t p, uint64_t off, auto &v) { return ASUSUiTimeoutDiag::read(p, off, v); },
		[](uint64_t addr, uint32_t val) {
			__atomic_store_n(reinterpret_cast<uint32_t *>(addr), val, __ATOMIC_RELEASE);
		});
}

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



struct alignas(16) Fixture {
    alignas(16) uint8_t ringObj[0x900], acc[0x1400], sched[0xe00], vt[0x200], eng[0xb0];
    alignas(16) uint8_t cs[2][0x1d00], desc[2][0x80], hws[2][0x120];
    alignas(16) uint8_t tables[2][32 * 36], vec[2][24];
    alignas(16) uint8_t machine[0x800], array[512], errors[256];
    alignas(16) uint8_t q[2][0x4100], ctx[2][0x100], chan[2][0x180], rb[2][0x100];
    alignas(16) uint8_t buf[2][0x50], image[2][0x2000], store[2][0x8000], shadow[2][32];
    uint32_t actual[2], sent[2], idx[2];
    uint64_t el0[2];
} fx;

static ASUSGpuResetDiag::Record gCapRec;
static int gFw = 0;
static unsigned gActiveSib = 1;
static unsigned gNativeSubmitCalls = 0;
static bool gKickOnly = false;

template <class V> static void put(void *p, unsigned off, V v) {
    memcpy(static_cast<uint8_t *>(p) + off, &v, sizeof v);
}
template <class V> static V get(const void *p, unsigned off) {
    V v{};
    memcpy(&v, static_cast<const uint8_t *>(p) + off, sizeof v);
    return v;
}

static void sfw(void *, bool on, uint32_t mask) {
    assert(mask == 7u);
    gFw += on ? 1 : -1;
}
static uint32_t def(void *, uint32_t) { return 0; }

extern "C" {
void streamReset(void *);
void begin(void *p) { assert(p == fx.ctx[gActiveSib]); }
void *storage(void *p) {
    for (unsigned s = 0; s < 2; ++s) {
        if (p == fx.buf[s]) return fx.image[s];
        if (p == fx.store[s]) return fx.store[s];
    }
    assert(false);
    return nullptr;
}
void *zeroRing(void *p, int value, size_t n) {
    assert(p == fx.store[gActiveSib] && !value && n == sizeof(fx.store[0]));
    return memset(p, value, n);
}
bool sameContext(void *a, void *b) { return a == b; }
void noteRef(int n, void *p) { assert(n == 1 && p == fx.ctx[gActiveSib] + 0x62); }
void enableIRQ(void *p, unsigned i) { assert(p == fx.cs[gActiveSib] && i == fx.idx[gActiveSib]); }
void initAddress(void *p) { assert(p == fx.ctx[gActiveSib]); }
void control(void *p, bool enabled) { assert(p == fx.ctx[gActiveSib] && enabled); }
unsigned space(void *p) {
    assert(p == fx.rb[gActiveSib]);
    return 24;
}
bool reserve(void *p, unsigned n) {
    assert(p == fx.rb[gActiveSib] && n == 24);
    return true;
}
void emit(void *p, unsigned v) {
    assert(p == fx.rb[gActiveSib]);
    auto tail = get<uint32_t>(p, 0x64);
    assert(tail <= sizeof(fx.store[0]) - 4);
    put(fx.store[gActiveSib], tail, v);
    put(p, 0x64, tail + 4);
}
void marker(void *p, uint32_t value, int armed) {
    assert(p == fx.rb[gActiveSib] && armed == 1);
    emit(p, 0xdecafbadu);
    emit(p, value);
}
void observeSubmit(void *p, unsigned flags) {
    assert(p == fx.cs[gActiveSib] && flags == 0x80u);
    ++gNativeSubmitCalls;
    // Call the REAL extracted xeSibTailBeforeSubmit from source/kern_gen11.cpp!
    xeSibTailBeforeSubmit(p, flags);
    fx.cs[gActiveSib][0x1c3c] = 0;
    fx.ctx[gActiveSib][0xc9] = 0;
}
}

static void nativeProc(void *schedPtr, uint32_t type, void *) {
    assert(schedPtr == fx.sched && gFw == 1 && type < 2u);
    if (type == gActiveSib) {
        // Run Apple's REAL extracted x86-64 IGHardwareCommandStreamer5::processGPUReset()!
        streamReset(fx.cs[type]);
    } else {
        // Primary engine reset replay (already tested by order.cpp).
        put(fx.cs[type], 0x1c04, 7u);
        uint32_t b = get<uint32_t>(fx.cs[type], 0x50);
        if (fx.cs[type][0x1c3c]) put(fx.cs[type], 0x50, 1u - b);
        fx.cs[type][0x1c3c] = 0;
    }
}

static bool asusBcsOriginalReset(void *, void *ctx) {
    const uint32_t own = fx.ringObj[0x40];
    if (gKickOnly) return true;
    // GDRST(0x2) clears sibling HWS_PGA!
    gReg[(own ? 0x2080 : 0x1a080) / 4] = 0;
    xeRecProc(fx.sched, own, ctx);
    return true;
}

static unsigned runGpuRing(unsigned sib, uint32_t &execBytes) {
    const uint32_t head = get<uint32_t>(fx.image[sib], 0x1014) & 0x1ffffcu;
    const uint32_t tail = get<uint32_t>(fx.image[sib], 0x101c) & 0x1ffffcu;
    assert(head <= tail && tail <= sizeof(fx.store[sib]));
    unsigned n = 0;
    for (uint32_t off = head; off + 8 <= tail; off += 4) {
        if (get<uint32_t>(fx.store[sib], off) == 0xdecafbadu) {
            fx.actual[sib] = get<uint32_t>(fx.store[sib], off + 4);
            ++n;
            off += 4;
        }
    }
    execBytes = tail - head;
    put(fx.image[sib], 0x1014, tail);
    return n;
}

static void setupE2E(unsigned own, unsigned sibIdx, unsigned bank, unsigned el0Items, unsigned unconsItems,
                     uint32_t sent, uint32_t real, bool sibActive, bool badHws, bool kickOnly) {
    const unsigned sib = 1u - own;
    gActiveSib = sib;
    gBadCcsHws = badHws;
    gKickOnly = kickOnly;
    gNativeSubmitCalls = 0;
    gArmRecCount = 0;
    gArmSibMask = 0;
    gArmSibCount[0] = gArmSibCount[1] = 0;
    gFw = 0;
    gRecOn = gRecExOn = gRecWaReapplyOn = 1;
    ASUSGpuResetDiag::buffer = {};
    gRecSfw = uint64_t(sfw);
    gRecS5Proc = uint64_t(xeRecProc);
    gOrgS5Proc = uint64_t(nativeProc);
    gRecGetDef = uint64_t(def);

    memset(&fx.ringObj, 0, sizeof(fx.ringObj));
    memset(&fx.acc, 0, sizeof(fx.acc));
    memset(&fx.sched, 0, sizeof(fx.sched));
    memset(&fx.cs, 0, sizeof(fx.cs));
    memset(&fx.q, 0, sizeof(fx.q));
    memset(&fx.ctx, 0, sizeof(fx.ctx));
    memset(&fx.chan, 0, sizeof(fx.chan));
    memset(&fx.rb, 0, sizeof(fx.rb));
    memset(&fx.buf, 0, sizeof(fx.buf));
    memset(&fx.image, 0, sizeof(fx.image));
    memset(&fx.store, 0xa5, sizeof(fx.store));
    memset(&fx.machine, 0, sizeof(fx.machine));
    memset(&fx.array, 0, sizeof(fx.array));
    memset(&fx.errors, 0, sizeof(fx.errors));
    memset(&fx.eng, 0, sizeof(fx.eng));

    put(fx.acc, 0x380, fx.machine);
    put(fx.acc, 0x1250, fx.sched);
    put(fx.acc, 0x1240, gReg);
    put(fx.machine, 0x10, fx.acc);
    put(fx.machine, 0x30, 64u);
    put(fx.machine, 0x28, fx.array);
    put(fx.machine, 0x98, fx.errors);

    fx.sched[0xa88] = 1;
    put(fx.sched, 0, fx.vt);
    put(fx.vt, 0x190, gRecS5Proc);
    put(fx.sched, 0x10, fx.acc);

    for (unsigned e = 0; e < 2; ++e) {
        gRecList[e] = uint64_t(fx.vec[e]);
        put(fx.vec[e], 0, uint64_t(e ? 4 : 32));
        put(fx.vec[e], 16, uint64_t(fx.tables[e]));
        put(fx.sched, 0xca0 + 8 * e, fx.cs[e]);
        put(fx.cs[e], 0x10, fx.acc);
        put(fx.cs[e], 0x20, fx.sched);
        put(fx.cs[e], 0x28, fx.desc[e]);
        fx.desc[e][0] = uint8_t(e);
        put(fx.cs[e], 0x68, fx.hws[e]);
        put(fx.cs[e], 0x50, bank);
        put(fx.cs[e], 0x1c04, 5u);
        put(fx.hws[e], 0xbc, 5u);
        fx.cs[e][0x1c3c] = 1;
        fx.cs[e][0x1c00] = 1;
    }

    // Set up primary engine (own) with an active slot (required for CCS2 early-order check when own==1).
    put(fx.cs[own], 0x30 + 16 * bank, uint64_t(fx.q[own]));
    put(fx.q[own], 0, fx.ctx[own]);

    // Set up sibling engine (sib) channel, ring, LRC image, work queue, and EL0.
    fx.idx[sib] = sibIdx;
    fx.sent[sib] = sent;
    fx.actual[sib] = real;
    const uint32_t eb = (sib == 0) ? 0x2000u : 0x1a000u;
    put(fx.array, sibIdx * 8, &fx.actual[sib]);
    put(fx.machine, 0x104 + sibIdx * 24, sent);
    put(fx.errors, sibIdx * 4, 2u);
    put(fx.sched, 0xaa0 + sibIdx * 8, fx.q[sib]);
    put(fx.cs[sib], 0x240, 1ULL << sibIdx);
    put(fx.cs[sib], 0x280 + 4 * sibIdx, 1u);

    fx.ctx[sib][0x6c] = uint8_t(sib);
    put(fx.ctx[sib], 0xb8, fx.chan[sib]);
    put(fx.chan[sib], 0x20, sibIdx);
    put(fx.chan[sib], 0x130, fx.rb[sib]);
    put(fx.rb[sib], 0x18, fx.shadow[sib]);
    put(fx.rb[sib], 0x38, sibIdx);
    fx.rb[sib][0x40] = uint8_t(sib);
    put(fx.rb[sib], 0x80, fx.store[sib]);
    put(fx.rb[sib], 0x8c, uint32_t(sizeof(fx.store[sib])));

    put(fx.ctx[sib], 0x98, fx.buf[sib]);
    put(fx.buf[sib], 0x20, uint64_t(sizeof(fx.image[sib])));
    put(fx.buf[sib], 0x38, fx.image[sib]);
    put(fx.image[sib], 0x1010, eb + 0x34u);
    put(fx.image[sib], 0x1018, eb + 0x30u);
    put(fx.image[sib], 0x1014, 0x10u);
    put(fx.image[sib], 0x101c, 0x350u);

    if (sibActive) {
        const unsigned total = el0Items + unconsItems;
        const unsigned start = 20u;
        const unsigned consume = start + el0Items;
        const unsigned prod = consume + unconsItems;
        put(fx.q[sib], 0x4000, uint64_t(start));
        put(fx.q[sib], 0x4040, uint64_t(consume));
        put(fx.q[sib], 0x4048, uint64_t(prod));
        for (unsigned k = 0; k < total; ++k) {
            const unsigned pos = (start + k) % 512u;
            const unsigned off = pos * 32u;
            put(fx.q[sib], off, fx.ctx[sib]);
            put(fx.q[sib], off + 8, 0x350u);
            put(fx.q[sib], off + 12, 77u);
            put(fx.q[sib], off + 16, uint64_t((pos + 1u) % 512u));
            put(fx.q[sib], off + 24, sent - total + 1u + k);
            put(fx.q[sib], off + 28, 3u);
            if (k + 1u == el0Items) fx.el0[sib] = uint64_t(fx.q[sib] + off);
        }
        put(fx.cs[sib], 0x30 + 16 * bank, fx.el0[sib]);
    }

    put(fx.ringObj, 0x10, fx.acc);
    put(fx.ringObj, 0x50, gReg);
    put(fx.ringObj, 0x70, 2u);
    fx.ringObj[0x40] = uint8_t(own);
    put(fx.ringObj, 0x78, gRecList[own]);
    put(fx.ringObj, 0x8b8 + 8 * own, fx.eng);
    put(fx.eng, 0xa4, kickOnly ? 4u : 0u);

    memset(gReg, 0, sizeof(gReg));
    gReg[0x2080 / 4] = gCapRec.snapHws;
    gReg[0x1a080 / 4] = 0x40005000u;
    gReg[0x229c / 4] = 0x8000u;
    gReg[0x14800 / 4] = 1u;
}

int main() {
    FILE *in = fopen("tmp/fixture", "rb");
    assert(in);
    assert(fread(&gCapRec, 384, 1, in) == 1 && gCapRec.own == 1 && gCapRec.sib == 0);
    assert(fread(fx.tables[0], 32 * 36, 1, in) == 1 && fread(fx.tables[1], 4 * 36, 1, in) == 1);
    fclose(in);

    // Scenario 1: RCS primary reset -> active CCS sibling ch 31 (15 items, 662/677 — 21:24:27 incident!)
    setupE2E(0, 31, 1, 15, 0, 677, 662, true, false, false);
    assert(xeRecResetGraphicsEngine(fx.ringObj, fx.ctx[0]));
    assert(gFw == 0 && !gSibTailGate.hasOwner() && !gCcsOrderGate.owner);
    assert(gNativeSubmitCalls == 1);
    assert(gRecSibTailFixes[1] == 1u);
    assert(gRecSibTailLastStage[1] == ASUSCcsSiblingTailFix::Applied);
    assert(gRecSibTailLastValue[1] == get<uint32_t>(fx.rb[1], 0x64) && gRecSibTailLastValue[1] == 0x100u);
    assert(gArmRecCount == 1u && gArmSibMask == 2u && gArmSibCount[1] == 1u);
    const auto &r1 = ASUSGpuResetDiag::buffer.records[0];
    assert((r1.did & 64u) != 0u);
    assert((r1.flags & ReplayOrigin::BeforeReplay) != 0u);
    assert((r1.flags & ReplayOrigin::AfterReplay) != 0u);
    assert((r1.flags & (1u << 25)) == 0u); // bit 25 (!head && !tail) is 0 because CCS5 restored RING_TAIL!
    uint32_t bytes1 = 0;
    const unsigned stamps1 = runGpuRing(1, bytes1);
    assert(bytes1 == 0x100u && stamps1 == 16u && fx.actual[1] == 677u);
    printf("E2E-1 RCS->CCS ch31: fixes=%u stage=%u tail=0x%x bit25=0 gpu_stamp=%u/677 (markers=%u)\n",
           gRecSibTailFixes[1], gRecSibTailLastStage[1], gRecSibTailLastValue[1], fx.actual[1], stamps1);

    // Scenario 2: CCS primary reset -> active RCS sibling ch 3 (2 EL0 items + 1 unconsumed, CCS2 early order!)
    setupE2E(1, 3, 0, 2, 1, 900, 897, true, false, false);
    assert(xeRecResetGraphicsEngine(fx.ringObj, fx.ctx[1]));
    assert(gFw == 0 && !gSibTailGate.hasOwner() && !gCcsOrderGate.owner);
    assert(gNativeSubmitCalls == 1);
    assert(gRecSibTailFixes[0] == 1u);
    assert(gRecSibTailLastStage[0] == ASUSCcsSiblingTailFix::Applied);
    const uint32_t rcsEl0Tail = get<uint32_t>(reinterpret_cast<void *>(fx.el0[0]), 8u);
    assert(gRecSibTailLastValue[0] == rcsEl0Tail && rcsEl0Tail < get<uint32_t>(fx.rb[0], 0x64));
    assert(gArmRecCount == 0u && gArmSibMask == 1u && gArmSibCount[0] == 1u);
    const auto &r2 = ASUSGpuResetDiag::buffer.records[0];
    assert(r2.pad == 5u && (r2.did & 64u) != 0u); // CCS2 stage=5 AND CCS5 did|=64!
    uint32_t bytes2 = 0;
    runGpuRing(0, bytes2);
    assert(bytes2 == rcsEl0Tail && fx.actual[0] == 899u);
    // Unconsumed 3rd item dispatches next:
    put(fx.image[0], 0x101c, get<uint32_t>(fx.rb[0], 0x64));
    runGpuRing(0, bytes2);
    assert(fx.actual[0] == 900u);
    printf("E2E-2 CCS->RCS ch3: ccs2_stage=%u fixes=%u tail=0x%x gpu_stamp=%u/900\n",
           r2.pad, gRecSibTailFixes[0], gRecSibTailLastValue[0], fx.actual[0]);

    // Scenario 3: RCS reset -> IDLE CCS sibling (el0==0): gate released immediately, counters untouched.
    setupE2E(0, 31, 1, 0, 0, 677, 677, false, false, false);
    assert(xeRecResetGraphicsEngine(fx.ringObj, fx.ctx[0]));
    assert(gFw == 0 && !gSibTailGate.hasOwner() && gNativeSubmitCalls == 0);
    assert(gRecSibTailFixes[1] == 1u && gRecSibTailLastStage[1] == ASUSCcsSiblingTailFix::Applied);
    assert((ASUSGpuResetDiag::buffer.records[0].did & 64u) == 0u);
    assert(gArmSibMask == 2u && gArmRecCount == 1u);

    // Scenario 4: RCS reset -> active CCS sibling with FAILED HWS readback (badHws): no tail fix, no resume arm.
    setupE2E(0, 31, 1, 1, 0, 677, 662, true, true, false);
    assert(xeRecResetGraphicsEngine(fx.ringObj, fx.ctx[0]));
    assert(gFw == 0 && !gSibTailGate.hasOwner() && gNativeSubmitCalls == 1);
    assert(gRecSibTailFixes[1] == 1u); // unchanged
    assert(get<uint32_t>(fx.image[1], 0x101c) == 0u); // untouched by CCS5 because HWS failed!
    assert(gArmSibMask == 0u && gArmRecCount == 0u);
    assert((ASUSGpuResetDiag::buffer.records[0].did & 64u) == 0u);

    // Scenario 5: Kick without GDRST -> completely untouched.
    setupE2E(0, 31, 1, 1, 0, 677, 662, true, false, true);
    assert(xeRecResetGraphicsEngine(fx.ringObj, fx.ctx[0]));
    assert(gFw == 0 && !gSibTailGate.hasOwner() && gNativeSubmitCalls == 0);
    assert(gRecSibTailFixes[1] == 1u && gArmSibMask == 0u && gArmRecCount == 0u);

    puts("PASS ALL 5 E2E extracted kern_gen11.cpp + native Apple x86-64 assembly scenarios");
    return 0;
}

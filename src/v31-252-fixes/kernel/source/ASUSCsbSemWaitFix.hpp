// CCS40: key the short retry budget to the submitting EL0 tail. Advancing
// a queued image is not evidence of execution. Bound aggregate retries
// while the same CCS context HEAD stays put, even if either tail changes.
// ASUS K3502ZA V9as: Missing CSB WAIT_ON_SEMAPHORE recovery on ACTIVE_TO_IDLE.
//
// Root cause proven across both 2026-12-10 (v9af) and 2026-12-11 (v9ag) freezes:
//   BCS ctx 6 executes a 3-part ring (+0xd0): writeStamp(N-1) -> waitForSemaphore(RCS)
//   -> blit + writeStamp(N). While RCS is still running (~140-160 us remaining), BCS
//   context-switches out at MI_SEMAPHORE_WAIT with RING_HEAD != RING_TAIL saved in its
//   LRC image, but CSB[5] is observed as (0x03ff8018, 0x00030000) -> type 0x18
//   (ACTIVE_TO_IDLE | COMPLETE) instead of (0x03ff801c, 0x00030004) -> type 0x888
//   (ACTIVE_TO_IDLE | WAIT_ON_SEMAPHORE). Native csbProcessActiveToIdle checks bit 7
//   (0x80) before calling moveItemToWaitQueue; without bit 7, it abandons ctx 6 with
//   0x80 unexecuted ring bytes, stamp N never completes, and eventTimeout(32) spins
//   indefinitely holding the IntelAccelerator mutex until WindowServer watchdog fires.
//
// Fix (v9as):
//   1. Insert an lfence barrier before reading HWS CSB entries in xeCsbDetail.
//   2. Separate wait identity (waitIdx, waitStamp) from ring progress (ctxId, imgHead,
//      imgTail) so a distinct wait descriptor receives its own 4-retry budget, while an
//      alternating A/B wait with zero ring progress is bounded by kMaxStagnantAlreadySignaled.
#ifndef ASUS_CSB_SEM_WAIT_FIX_HPP
#define ASUS_CSB_SEM_WAIT_FIX_HPP

#include <stdint.h>
#include <stddef.h>

namespace ASUSCsbSemWaitFix {

static constexpr uint32_t kRingOffsetMask = 0x001ffffcu;
static constexpr uint32_t kMaxEngines = 6;
static constexpr uint32_t kMaxChannels = 64;
static constexpr uint32_t kSettlePolls = 5;
static constexpr uint32_t kSettleDelayUs = 2;
static constexpr uint32_t kMaxConsecutiveAlreadySignaled = 4;
// Bounds alternating A/B already-signaled waits when (ctxId, imgHead, imgTail) makes
// zero forward progress, while permitting multiple distinct waits (each up to 4 retries)
// at the same head before flagging stagnation.
static constexpr uint32_t kMaxStagnantAlreadySignaled = 12;

enum class Action : uint32_t {
	PassThrough = 0,
	PatchWaitOnSemaphore = 1,
};

struct EngineGuardState {
	uint32_t lastCtxId;
	uint32_t lastHead;
	uint32_t lastTail;
	uint32_t lastWaitIndex;
	uint32_t lastWaitStamp;
	uint32_t sameCount;
	uint32_t stagnantCount;
};

struct Stats {
	uint32_t fixCount;
	uint32_t bcsFixCount;
	uint32_t settledCount;
	uint32_t staleHwsCount;
	uint32_t abortCount;
	uint32_t invalidWaitSlotCount;
	uint32_t lastEngine;
	uint32_t lastHead;
	uint32_t lastTail;
	uint32_t lastWaitIdx;
	uint32_t lastWaitStamp;
	uint32_t stagnantAbortCount;
};

struct State {
	EngineGuardState engines[kMaxEngines];
	Stats stats;
};

static inline void readFence() {
#if defined(__x86_64__) || defined(__i386__)
	__asm__ volatile("lfence" ::: "memory");
#else
	__atomic_thread_fence(__ATOMIC_ACQUIRE);
#endif
}

static inline uint32_t engineBaseForType(uint8_t eng) {
	switch (eng) {
		case 0: return 0x2000u;    // RCS0
		case 1: return 0x1a000u;   // CCS0
		case 2: return 0x22000u;   // BCS0
		case 3: return 0x1c0000u;  // VCS0
		case 4: return 0x1d0000u;  // VCS2
		case 5: return 0x1c8000u;  // VECS0
		default: return 0u;
	}
}

template <typename IsKptrFn, typename DelayUsFn>
static inline Action inspectAndPatchActiveToIdle(
	const uint8_t *cs,
	const uint32_t *e,
	uint32_t patchedOut[2],
	State &state,
	IsKptrFn &&isKptr,
	DelayUsFn &&delayUs) {
	if (!cs || !e) return Action::PassThrough;
	// Already marked WAIT_ON_SEMAPHORE (bit 7): native csbProcessActiveToIdle handles it.
	if ((e[0] & 0x80u) != 0u) return Action::PassThrough;

	const auto *acc = *reinterpret_cast<const uint8_t *const *>(cs + 0x10);
	const auto *desc = *reinterpret_cast<const uint8_t *const *>(cs + 0x28);
	if (!isKptr(reinterpret_cast<uint64_t>(acc)) || !isKptr(reinterpret_cast<uint64_t>(desc)))
		return Action::PassThrough;

	// Native csbProcessActiveToIdle only runs moveItemToWaitQueue when !(flags & 0x18000).
	const uint32_t accFlags = *reinterpret_cast<const uint32_t *>(acc + 0x1190);
	if ((accFlags & 0x18000u) != 0u) return Action::PassThrough;

	const uint8_t eng = desc[0];
	const uint32_t eb = engineBaseForType(eng);
	if (eng >= kMaxEngines || eb == 0u) return Action::PassThrough;

	const uint32_t cur = *reinterpret_cast<const uint32_t *>(cs + 0x50);
	if (cur > 1u) return Action::PassThrough;

	const auto *el0 = *reinterpret_cast<const uint8_t *const *>(cs + 0x30 + static_cast<uint64_t>(cur) * 16u);
	if (!isKptr(reinterpret_cast<uint64_t>(el0))) return Action::PassThrough;

	const auto *ctx = *reinterpret_cast<const uint8_t *const *>(el0);
	if (!isKptr(reinterpret_cast<uint64_t>(ctx))) return Action::PassThrough;

	const auto *buf = *reinterpret_cast<const uint8_t *const *>(ctx + 0x98);
	if (!isKptr(reinterpret_cast<uint64_t>(buf))) return Action::PassThrough;

	const uint64_t bufLen = *reinterpret_cast<const uint64_t *>(buf + 0x20);
	const auto *img = *reinterpret_cast<const uint8_t *const *>(buf + 0x38);
	if (bufLen < 0x1400u || bufLen > 0x100000u ||
	    !isKptr(reinterpret_cast<uint64_t>(img)) ||
	    (reinterpret_cast<uint64_t>(img) & 3u) != 0u)
		return Action::PassThrough;

	// Self-validate exact LRC register tags before trusting offsets +0x1014/+0x101c.
	const uint32_t regHead = *reinterpret_cast<const volatile uint32_t *>(img + 0x1010);
	const uint32_t regTail = *reinterpret_cast<const volatile uint32_t *>(img + 0x1018);
	if (regHead != (eb + 0x34u) || regTail != (eb + 0x30u))
		return Action::PassThrough;

	readFence();
	uint32_t imgHead = *reinterpret_cast<const volatile uint32_t *>(img + 0x1014) & kRingOffsetMask;
	const uint32_t imgTail = *reinterpret_cast<const volatile uint32_t *>(img + 0x101c) & kRingOffsetMask;
	// v9al (P1-1): WorkItem+0x08 stores el0's own submitted ringTail (verified at base evalWorkQueues
	// 0x3bcd8 and RCS evalWorkQueues 0x3d40f). If a pipelined EL[pend] already advanced img+0x101c
	// for the same context, imgHead == el0Tail proves el0 completed cleanly (zero delay, no false positive).
	const uint32_t el0Tail = *reinterpret_cast<const volatile uint32_t *>(el0 + 0x08) & kRingOffsetMask;

	// Fast path (normal completion): RING_HEAD reached either imgTail or el0's own submitted ringTail.
	if (imgHead == imgTail || imgHead == el0Tail) {
		state.engines[eng].sameCount = 0;
		state.engines[eng].stagnantCount = 0;
		return Action::PassThrough;
	}

	// Slow path: rule out late LRC context-save DMA visibility (up to 10 us).
	for (uint32_t i = 0; i < kSettlePolls; ++i) {
		delayUs(kSettleDelayUs);
		readFence();
		imgHead = *reinterpret_cast<const volatile uint32_t *>(img + 0x1014) & kRingOffsetMask;
		if (imgHead == imgTail || imgHead == el0Tail) {
			__atomic_fetch_add(&state.stats.settledCount, 1u, __ATOMIC_RELAXED);
			state.engines[eng].sameCount = 0;
			state.engines[eng].stagnantCount = 0;
			return Action::PassThrough;
		}
	}

	// Diagnostic check: in HWS mode, did CSB[csbHead] update to reason==4 after the delay?
	if ((accFlags & 0x80u) == 0u) {
		const uint32_t csbHead = *reinterpret_cast<const uint32_t *>(cs + 0x1c04);
		const auto *hws = *reinterpret_cast<const uint8_t *const *>(cs + 0x68);
		if (csbHead < 6u && isKptr(reinterpret_cast<uint64_t>(hws))) {
			const uint32_t hwsHi = *reinterpret_cast<const volatile uint32_t *>(hws + 0x44 + csbHead * 8u);
			if ((hwsHi & 0xfu) == 4u)
				__atomic_fetch_add(&state.stats.staleHwsCount, 1u, __ATOMIC_RELAXED);
		}
	}

	// Validate channel index and HWS semaphore-wait descriptor (kernelTask->0x288->0x38 + (0x40+chIdx)*64)
	// before invoking native moveItemToWaitQueue(..., isSemaphoreWait=true).
	const auto *channel = *reinterpret_cast<const uint8_t *const *>(ctx + 0xb8);
	if (!isKptr(reinterpret_cast<uint64_t>(channel))) {
		__atomic_fetch_add(&state.stats.invalidWaitSlotCount, 1u, __ATOMIC_RELAXED);
		return Action::PassThrough;
	}
	const uint32_t chIdx = *reinterpret_cast<const uint32_t *>(channel + 0x20);
	const auto *kernelTask = *reinterpret_cast<const uint8_t *const *>(acc + 0x150);
	if (chIdx >= kMaxChannels || !isKptr(reinterpret_cast<uint64_t>(kernelTask))) {
		__atomic_fetch_add(&state.stats.invalidWaitSlotCount, 1u, __ATOMIC_RELAXED);
		return Action::PassThrough;
	}
	const auto *stampBuf = *reinterpret_cast<const uint8_t *const *>(kernelTask + 0x288);
	if (!isKptr(reinterpret_cast<uint64_t>(stampBuf))) {
		__atomic_fetch_add(&state.stats.invalidWaitSlotCount, 1u, __ATOMIC_RELAXED);
		return Action::PassThrough;
	}
	const auto *stampBase = *reinterpret_cast<const uint8_t *const *>(stampBuf + 0x38);
	if (!isKptr(reinterpret_cast<uint64_t>(stampBase))) {
		__atomic_fetch_add(&state.stats.invalidWaitSlotCount, 1u, __ATOMIC_RELAXED);
		return Action::PassThrough;
	}

	const uint8_t *waitSlot = stampBase + static_cast<uint64_t>(0x40u + chIdx) * 64u;
	const uint32_t waitStamp = *reinterpret_cast<const volatile uint32_t *>(waitSlot + 0u);
	const uint16_t waitIdx = *reinterpret_cast<const volatile uint16_t *>(waitSlot + 4u);
	// v9al (P1-1): Reject zero-initialized HWS wait slots (waitStamp == 0). GPU stamps start at 1,
	// so (waitStamp=0, waitIdx=0) is never a real MI_SEMAPHORE_WAIT and would risk signed-wrap deadlock.
	if (waitStamp == 0u || waitIdx >= kMaxChannels || waitIdx == chIdx) {
		__atomic_fetch_add(&state.stats.invalidWaitSlotCount, 1u, __ATOMIC_RELAXED);
		return Action::PassThrough;
	}

	const uint32_t curWaitStamp = *reinterpret_cast<const volatile uint32_t *>(
		stampBase + static_cast<uint64_t>(waitIdx) * 64u);
	const bool alreadySignaled = static_cast<int32_t>(curWaitStamp - waitStamp) >= 0;
	const uint32_t ctxId = *reinterpret_cast<const uint32_t *>(ctx + 0x7c);

	EngineGuardState &eg = state.engines[eng];
	const bool compute = eng == 1u;
	const uint32_t workTail = compute ? el0Tail : imgTail;
	const bool sameHead = (eg.stagnantCount > 0 || eg.sameCount > 0) &&
	    eg.lastCtxId == ctxId && eg.lastHead == imgHead;
	const bool sameRingPos = sameHead && eg.lastTail == workTail;
	const bool stagnant = sameHead;
	const bool sameWait =
	    sameRingPos &&
	    eg.sameCount > 0 &&
	    eg.lastWaitIndex == waitIdx &&
	    eg.lastWaitStamp == waitStamp;

	if (alreadySignaled) {
		if (stagnant && eg.stagnantCount >= kMaxStagnantAlreadySignaled) {
			__atomic_fetch_add(&state.stats.stagnantAbortCount, 1u, __ATOMIC_RELAXED);
			__atomic_fetch_add(&state.stats.abortCount, 1u, __ATOMIC_RELAXED);
			return Action::PassThrough;
		}
		if (sameWait) {
			if (eg.sameCount >= kMaxConsecutiveAlreadySignaled) {
				__atomic_fetch_add(&state.stats.abortCount, 1u, __ATOMIC_RELAXED);
				return Action::PassThrough;
			}
			eg.sameCount++;
			eg.stagnantCount++;
		} else if (stagnant) {
			eg.lastTail = workTail;
			// Distinct wait identity at the same ring head/tail: give this wait its own
			// 4-attempt budget while continuing to accumulate no-progress stagnation count.
			eg.lastWaitIndex = waitIdx;
			eg.lastWaitStamp = waitStamp;
			eg.sameCount = 1u;
			eg.stagnantCount++;
		} else {
			// Start a new guard interval for this context and position.
			eg.lastCtxId = ctxId;
			eg.lastHead = imgHead;
			eg.lastTail = workTail;
			eg.lastWaitIndex = waitIdx;
			eg.lastWaitStamp = waitStamp;
			eg.sameCount = 1u;
			eg.stagnantCount = 1u;
		}
	} else {
		eg.lastCtxId = ctxId;
		eg.lastHead = imgHead;
		eg.lastTail = workTail;
		eg.lastWaitIndex = waitIdx;
		eg.lastWaitStamp = waitStamp;
		eg.sameCount = 0u;
		if (!stagnant) {
			eg.stagnantCount = 0u;
		}
	}

	patchedOut[0] = (e[0] & ~0x10u) | 0x880u;
	patchedOut[1] = e[1];

	__atomic_fetch_add(&state.stats.fixCount, 1u, __ATOMIC_RELAXED);
	if (eng == 2u) __atomic_fetch_add(&state.stats.bcsFixCount, 1u, __ATOMIC_RELAXED);
	__atomic_store_n(&state.stats.lastEngine, static_cast<uint32_t>(eng), __ATOMIC_RELAXED);
	__atomic_store_n(&state.stats.lastHead, imgHead, __ATOMIC_RELAXED);
	__atomic_store_n(&state.stats.lastTail, workTail, __ATOMIC_RELAXED);
	__atomic_store_n(&state.stats.lastWaitIdx, static_cast<uint32_t>(waitIdx), __ATOMIC_RELAXED);
	__atomic_store_n(&state.stats.lastWaitStamp, waitStamp, __ATOMIC_RELAXED);

	return Action::PatchWaitOnSemaphore;
}

} // namespace ASUSCsbSemWaitFix

#endif // ASUS_CSB_SEM_WAIT_FIX_HPP

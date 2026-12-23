#pragma once

#include <stdint.h>

namespace ASUSRcsPriSched {

static constexpr int kPriTiers = 4;
static constexpr uint64_t kPriStride = 0x180ULL;
static constexpr uint64_t kSchedReadyMaskBase = 0x480ULL;
static constexpr uint64_t kSchedBindCountBase = 0x4c0ULL;
static constexpr uint64_t kSchedCursorBase = 0x5c0ULL;
static constexpr uint64_t kSchedCreditsBase = 0x5c8ULL;
static constexpr uint64_t kSchedMaxCreditsBase = 0x5ccULL;
static constexpr uint64_t kSchedChannelsBase = 0xaa0ULL;

static constexpr uint64_t kChanRingEntries = 512ULL;
static constexpr uint64_t kChanRingMask = 0x1ffULL;
static constexpr uint64_t kChanItemStride = 0x20ULL;
static constexpr uint64_t kChanItemFlagsOff = 0x1cULL;
static constexpr uint64_t kChanHeadOff = 0x4040ULL;
static constexpr uint64_t kChanTailOff = 0x4048ULL;

static constexpr uint64_t kCsWaitItemsBase = 0x1400ULL;
static constexpr uint64_t kCsWaitItemStride = 0x20ULL;
static constexpr uint64_t kHwCtxPriorityOff = 0x78ULL;

static inline void atomicHideBits(uint64_t *maskPtr, uint64_t hideBits) {
	if (maskPtr && hideBits) {
		__atomic_fetch_and(maskPtr, ~hideBits, __ATOMIC_ACQ_REL);
	}
}

// Only reconcile bits hidden by this invocation. Re-read counts AFTER each
// publication: unbind may have cleared the bit between the count read and OR,
// and a rebind may race the correcting AND. Keep unrelated bits untouched.
static inline uint64_t boundSubset(uint64_t bits, const volatile uint32_t *counts) {
    uint64_t bound = 0;
    while (bits) {
        const int b = __builtin_ctzll(bits);
        bits &= bits - 1ULL;
        if (__atomic_load_n(&counts[b], __ATOMIC_ACQUIRE)) bound |= 1ULL << b;
    }
    return bound;
}
static uint32_t reconcileBusy = 0;

static inline void atomicRestoreBoundBits(
    uint64_t *maskPtr, uint64_t hiddenBits, const volatile uint32_t *bindCounts) {
    if (!maskPtr || !hiddenBits) return;
    if (!bindCounts) {
        __atomic_fetch_or(maskPtr, hiddenBits, __ATOMIC_ACQ_REL);
        return;
    }
    uint64_t repair = hiddenBits;
    uint64_t want = boundSubset(repair, bindCounts);
    // Common case: one OR and one validation, no retry or blocking.
    for (unsigned pass = 0; pass < 4; ++pass) {
        const uint64_t toRestore = repair & want;
        const uint64_t remove = repair & ~want;
        if (toRestore) __atomic_fetch_or(maskPtr, toRestore, __ATOMIC_ACQ_REL);
        if (remove && (__atomic_load_n(maskPtr, __ATOMIC_ACQUIRE) & remove))
            __atomic_fetch_and(maskPtr, ~remove, __ATOMIC_ACQ_REL);
        const uint64_t observed = __atomic_load_n(maskPtr, __ATOMIC_ACQUIRE);
        want = boundSubset(repair, bindCounts);
        repair &= observed ^ want;
        if (!repair) return;
    }
    // Avoid unbounded spinning if native writers churn continuously.
    __atomic_fetch_add(&reconcileBusy, 1u, __ATOMIC_RELAXED);
}

static inline uint64_t pickNextBit(uint64_t mask, int32_t cursor) {
	if (!mask) return 0;
	if (cursor >= 0 && cursor < 64) {
		uint64_t bit = 1ULL << cursor;
		if (mask & bit) return bit;
		uint64_t upper = mask & ~(bit - 1ULL);
		if (upper) return upper & -upper;
	}
	return mask & -mask;
}

static inline int32_t nextCursorAfter(uint64_t mask, uint64_t picked) {
	if (!mask) return 0;
	int bit = __builtin_ctzll(picked);
	if (bit < 63) {
		uint64_t upper = mask & (~0ULL << (bit + 1));
		if (upper) return __builtin_ctzll(upper);
	}
	return __builtin_ctzll(mask);
}

static inline uint8_t readWaitBitPriority(const uint8_t *cs, int bit) {
	if (!cs || bit < 0 || bit >= 64) return 0xffu;
	auto *workItem = *reinterpret_cast<uint8_t *const *>(cs + kCsWaitItemsBase + static_cast<uint64_t>(bit) * kCsWaitItemStride);
	if (!workItem) return 0xffu;
	auto *hwCtx = *reinterpret_cast<uint8_t *const *>(workItem);
	if (!hwCtx) return 0xffu;
	return hwCtx[kHwCtxPriorityOff];
}

template <typename GetPriFn>
static inline uint64_t pickNextPriorityBit(uint64_t remaining, int32_t cursor, GetPriFn getPri, bool *outPromoted) {
	if (outPromoted) *outPromoted = false;
	if (!remaining) return 0;
	const uint64_t rrPick = pickNextBit(remaining, cursor);
	// Read each priority once. Scan ties in cyclic cursor order. Zero has
	// absolute priority, so later entries cannot change the result.
	uint64_t pick = rrPick;
	uint8_t best = getPri(__builtin_ctzll(rrPick));
	uint64_t scan = remaining & ~(rrPick - 1ULL) & ~rrPick;
	uint64_t wrap = remaining & (rrPick - 1ULL);
	while (best && (scan || wrap)) {
		if (!scan) { scan = wrap; wrap = 0; }
		const int bit = __builtin_ctzll(scan);
		const uint8_t pri = getPri(bit);
		if (pri < best) { best = pri; pick = 1ULL << bit; }
		scan &= scan - 1ULL;
	}
	if (outPromoted) *outPromoted = pick != rrPick;
	return pick;
}

static inline void syncHighPriCredits(int32_t *credits0, int32_t *maxCredits0, int32_t requestedMax) {
	if (!credits0 || !maxCredits0 || requestedMax <= 0) return;
	if (requestedMax < 1) requestedMax = 1;
	if (requestedMax > 64) requestedMax = 64;
	const int32_t oldMax = *maxCredits0;
	if (oldMax != requestedMax) {
		*maxCredits0 = requestedMax;
		if (*credits0 > requestedMax) {
			*credits0 = requestedMax;
		} else if (requestedMax > oldMax && *credits0 > 0 && *credits0 == oldMax) {
			*credits0 = requestedMax;
		}
	}
}

// v9ak + v9bf2: Strictly blocks BOTH cross-bit AND same-bit dual-context EL[1] packing on RCS
// WITHOUT ever zeroing tierMaxCredits. Uses atomic mask RMW + bindCount reconciliation (K3),
// exact Wait39b rotation/visited retry (K10), and non-empty peer cursor advance (KP2).
struct QueueSamples {
    uint32_t emptyProbes, nonemptyCalls, multipleQueued, noProgress, advancedPastSnapshot;
};
template <typename CallOrigFn>
static inline uint64_t evalRcsWorkQueuesSingleEl(
	void **el0Slot,
	void **el1Slot,
	uint64_t *tierMasks[kPriTiers],
	int32_t *tierCursors[kPriTiers],
	int32_t *tierCredits[kPriTiers],
	int32_t *tierMaxCredits0,
	uint8_t *const *schedChannels,
	uint64_t waitMask,
	uint32_t flags,
	const bool *thr,
	int32_t highPriCredits,
	CallOrigFn callOrig,
	uint32_t *singleElBlocks,
	uint32_t *rcsSingleElBlocks,
	uint32_t *rcsEl1Seen, QueueSamples *samples = nullptr,
	const uint64_t *liveWaitMask = nullptr,
	const volatile uint32_t *const tierBindCounts[kPriTiers] = nullptr) {
	if (highPriCredits > 0) {
		syncHighPriCredits(tierCredits[0], tierMaxCredits0, highPriCredits);
	}
	if (*el0Slot != nullptr) {
		if (singleElBlocks) __atomic_fetch_add(singleElBlocks, 1u, __ATOMIC_RELAXED);
		if (rcsSingleElBlocks) __atomic_fetch_add(rcsSingleElBlocks, 1u, __ATOMIC_RELAXED);
		return static_cast<uint64_t>(flags | 0x08u);
	}

	uint64_t orig[kPriTiers];
	uint64_t ready[kPriTiers];
	uint32_t totalReadyBits = 0;
	bool anyThrottled = false;
	for (int p = 0; p < kPriTiers; ++p) {
		orig[p] = __atomic_load_n(tierMasks[p], __ATOMIC_ACQUIRE);
		ready[p] = orig[p] & ~waitMask;
		if (thr && thr[p]) {
			anyThrottled = true;
		} else {
			totalReadyBits += static_cast<uint32_t>(__builtin_popcountll(ready[p]));
		}
	}

	auto finishIdle = [&]() -> uint64_t {
		if (!anyThrottled) {
			return 0ULL;
		}
		uint64_t savedNonThr[kPriTiers] = {};
		for (int q = 0; q < kPriTiers; ++q) {
			if (!thr || !thr[q]) {
				savedNonThr[q] = __atomic_load_n(tierMasks[q], __ATOMIC_ACQUIRE);
				atomicHideBits(tierMasks[q], savedNonThr[q]);
			}
		}
		const uint64_t r = callOrig();
		for (int q = 0; q < kPriTiers; ++q) {
			if (!thr || !thr[q]) {
				atomicRestoreBoundBits(tierMasks[q], savedNonThr[q],
				                       tierBindCounts ? tierBindCounts[q] : nullptr);
			}
		}
		if (el1Slot && *el1Slot != nullptr && rcsEl1Seen) {
			__atomic_fetch_add(rcsEl1Seen, 1u, __ATOMIC_RELAXED);
		}
		return r;
	};

	if (totalReadyBits == 0u) {
		return finishIdle();
	}

	auto tryTier = [&](int p, uint64_t &outRet) -> bool {
		auto cursor = [&]() -> uint32_t {
			const auto raw = static_cast<uint32_t>(*tierCursors[p]);
			return raw < 64u ? raw : 0u;
		};
		uint32_t start = cursor();
		uint64_t visited = 0;
		uint64_t rem = __builtin_rotateright64(ready[p], start);
		while (rem) {
			const int bit = static_cast<int>((start + static_cast<uint32_t>(__builtin_ctzll(rem))) & 63u);
			rem &= rem - 1ULL;

			uint8_t *ch = (schedChannels && bit >= 0 && bit < 64) ? schedChannels[bit] : nullptr;
			if (!ch) {
				continue;
			}
			bool armedBit4 = false;
			uint64_t firstIdx = 0;
			uint64_t clearCount = 0;
			const uint64_t origHead = *reinterpret_cast<const uint64_t *>(ch + kChanHeadOff) & kChanRingMask;
			const uint64_t tail = *reinterpret_cast<const uint64_t *>(ch + kChanTailOff) & kChanRingMask;
			uint64_t idx = origHead;
			uint32_t steps = 0;
			while (idx != tail && steps < kChanRingEntries) {
				const uint32_t f = *reinterpret_cast<const uint32_t *>(ch + idx * kChanItemStride + kChanItemFlagsOff);
				if ((f & 0x8u) == 0u) break;
				idx = (idx + 1ULL) & kChanRingMask;
				steps++;
			}
			if (idx == tail || steps >= kChanRingEntries) {
				if (samples) ++samples->emptyProbes;
				if (origHead != tail && idx == tail) {
					uint64_t expectedHead = *reinterpret_cast<uint64_t *>(ch + kChanHeadOff);
					if ((expectedHead & kChanRingMask) == origHead) {
						__atomic_compare_exchange_n(reinterpret_cast<uint64_t *>(ch + kChanHeadOff),
							&expectedHead, (expectedHead & ~kChanRingMask) | idx,
							false, __ATOMIC_ACQ_REL, __ATOMIC_RELAXED);
					}
				}
				continue;
			}
			const uint64_t pick = 1ULL << bit;
			firstIdx = idx;
			auto *firstFlags = reinterpret_cast<uint32_t *>(ch + firstIdx * kChanItemStride + kChanItemFlagsOff);
			if ((__atomic_load_n(firstFlags, __ATOMIC_ACQUIRE) & 0x4u) == 0u) {
				clearCount = 1;
				const uint64_t available = (tail - firstIdx) & kChanRingMask;
				for (; clearCount < available; ++clearCount) {
					const uint64_t pos = (firstIdx + clearCount) & kChanRingMask;
					const auto sf = __atomic_load_n(reinterpret_cast<const uint32_t *>(ch + pos * kChanItemStride + kChanItemFlagsOff), __ATOMIC_ACQUIRE);
					if ((sf & 0xcu) == 0x4u) break;
				}
				__atomic_fetch_or(firstFlags, 0x4u, __ATOMIC_ACQ_REL);
				armedBit4 = true;
			}

			uint64_t hidden[kPriTiers];
			for (int q = 0; q < kPriTiers; ++q) {
				const uint64_t liveMask = __atomic_load_n(tierMasks[q], __ATOMIC_ACQUIRE);
				hidden[q] = (orig[q] | liveMask) & ~(q == p ? pick : 0ULL);
				atomicHideBits(tierMasks[q], hidden[q]);
			}

			if (samples) {
				++samples->nonemptyCalls;
				if (((tail - firstIdx) & kChanRingMask) > 1u) ++samples->multipleQueued;
			}
			const uint64_t r = callOrig();
			if (armedBit4) {
				const uint64_t newHead = *reinterpret_cast<const uint64_t *>(ch + kChanHeadOff) & kChanRingMask;
				const uint64_t span = (tail - origHead) & kChanRingMask;
				const uint64_t advanced = (newHead - origHead) & kChanRingMask;
				const uint64_t prefix = (firstIdx - origHead) & kChanRingMask;
				const bool forwardInWindow = (newHead != origHead) && (advanced <= span);
				const uint64_t used = (forwardInWindow && advanced > prefix) ? (advanced - prefix) : 0ULL;
				if (samples && !used) ++samples->noProgress;
				if (samples && newHead != origHead && advanced > span)
					++samples->advancedPastSnapshot;
				// Never clear bit 0x4 on firstFlags when head advanced past snapshot tail (ring wraparound).
				if (forwardInWindow || newHead == origHead) {
					__atomic_fetch_and(firstFlags, ~0x4u, __ATOMIC_ACQ_REL);
				}
				if (forwardInWindow) {
					for (uint64_t off = 1; off < used && off < clearCount; ++off) {
						const uint64_t pos = (firstIdx + off) & kChanRingMask;
						auto *fp = reinterpret_cast<uint32_t *>(ch + pos * kChanItemStride + kChanItemFlagsOff);
						if (!(__atomic_load_n(fp, __ATOMIC_ACQUIRE) & 0x8u)) {
							__atomic_fetch_and(fp, ~0x4u, __ATOMIC_ACQ_REL);
						}
					}
				}
			}

			for (int q = 0; q < kPriTiers; ++q) {
				atomicRestoreBoundBits(tierMasks[q], hidden[q],
				                       tierBindCounts ? tierBindCounts[q] : nullptr);
			}
			if (*el0Slot != nullptr) {
				if (totalReadyBits > 1u) {
					if (singleElBlocks) __atomic_fetch_add(singleElBlocks, 1u, __ATOMIC_RELAXED);
					if (rcsSingleElBlocks) __atomic_fetch_add(rcsSingleElBlocks, 1u, __ATOMIC_RELAXED);
				}
				if (el1Slot && *el1Slot != nullptr && rcsEl1Seen) {
					__atomic_fetch_add(rcsEl1Seen, 1u, __ATOMIC_RELAXED);
				}
				const uint64_t peerHidden = ready[p] & ~pick;
				if (peerHidden) {
					int32_t nextCur = -1;
					if (schedChannels) {
						const uint32_t nextStart = static_cast<uint32_t>((bit + 1) & 63);
						uint64_t rot = __builtin_rotateright64(peerHidden, nextStart);
						while (rot) {
							const int cand = static_cast<int>((nextStart + static_cast<uint32_t>(__builtin_ctzll(rot))) & 63u);
							rot &= rot - 1ULL;
							const uint8_t *pch = schedChannels[cand];
							if (!pch) continue;
							const uint64_t pHead = *reinterpret_cast<const uint64_t *>(pch + kChanHeadOff) & kChanRingMask;
							const uint64_t pTail = *reinterpret_cast<const uint64_t *>(pch + kChanTailOff) & kChanRingMask;
							if (pHead != pTail) {
								nextCur = cand;
								break;
							}
						}
						if (nextCur < 0) nextCur = bit;
					} else {
						nextCur = nextCursorAfter(peerHidden, pick);
					}
					*tierCursors[p] = nextCur;
				}
				outRet = r;
				return true;
			}
			outRet = 0;
			visited |= ready[p] & ~__builtin_rotateleft64(rem, start);
			const uint64_t waiting = liveWaitMask ? __atomic_load_n(liveWaitMask, __ATOMIC_ACQUIRE) : waitMask;
			totalReadyBits = 0;
			for (int q = 0; q < kPriTiers; ++q) {
				orig[q] = __atomic_load_n(tierMasks[q], __ATOMIC_ACQUIRE);
				ready[q] = orig[q] & ~waiting;
				if (!thr || !thr[q])
					totalReadyBits += static_cast<uint32_t>(__builtin_popcountll(ready[q]));
			}
			start = cursor();
			rem = __builtin_rotateright64(ready[p] & ~visited, start);
		}
		return false;
	};

	uint64_t ret = 0;
	for (int p = 0; p < kPriTiers; ++p) {
		if ((thr && thr[p]) || !ready[p] || *tierCredits[p] <= 0) continue;
		if (tryTier(p, ret)) return ret;
	}
	for (int p = 0; p < kPriTiers; ++p) {
		if ((thr && thr[p]) || !ready[p] || *tierCredits[p] > 0) continue;
		if (tryTier(p, ret)) return ret;
	}

	return finishIdle();
}

} // namespace ASUSRcsPriSched

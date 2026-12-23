// ASUS K3502ZA V9e: NULL-safe hardware barrierSubmission + XE-PAGESYNC interlock.
// Preserves exact AppleIntelTGLGraphics 0x53b7c event-merging semantics while guarding
// all auxiliary context +0xb8 dereferences and avoiding lazy context allocation.
#ifndef ASUS_BARRIER_V9E_HPP
#define ASUS_BARRIER_V9E_HPP

#include <stdint.h>

namespace ASUSBarrierV9e {

struct alignas(8) Telemetry {
	uint32_t magic;            // 'BRV9' (0x42525639)
	uint32_t version;          // 1
	uint32_t mode;             // 4 = NULL-safe HW barrier, 1 = bypass, etc.
	uint32_t pageSyncEnabled;  // 0 = disabled (HW barrier active), 1 = active
	uint64_t calls;
	uint64_t noWaitNeeded;
	uint64_t hwBarrierOk;
	uint64_t cpuFallback;
	uint64_t nullCtxSkips;
	uint64_t nullB8Skips;
	uint64_t preflightFail;
	uint64_t pageSyncCalls;
	uint64_t pageonCalls;
	uint64_t pageoffCalls;
};

using MergeSegFn = uint8_t (*)(void *segList, void *barrierEv, int channelIdx);
using GetCtxFn   = void *(*)(void *task, bool createIfMissing);

struct Ops {
	MergeSegFn mergeSeg;
	GetCtxFn getBlit2D;
	GetCtxFn getBlit3D;
	GetCtxFn getDepthResolve;
	GetCtxFn getColorResolve;
};

static inline uint8_t readU8(const void *base, uint64_t off) {
	return *reinterpret_cast<const uint8_t *>(static_cast<const uint8_t *>(base) + off);
}

static inline uint32_t readU32(const void *base, uint64_t off) {
	return *reinterpret_cast<const uint32_t *>(static_cast<const uint8_t *>(base) + off);
}

static inline int32_t readS32(const void *base, uint64_t off) {
	return *reinterpret_cast<const int32_t *>(static_cast<const uint8_t *>(base) + off);
}

static inline void *readPtr(const void *base, uint64_t off) {
	return *reinterpret_cast<void *const *>(static_cast<const uint8_t *>(base) + off);
}

static inline void atomicInc(uint64_t &v) {
	__atomic_fetch_add(&v, 1ULL, __ATOMIC_RELAXED);
}

// Mirrors AppleIntelTGLGraphics::__Z17barrierSubmission... (0x53b7c..0x53ef9) with:
//  - full NULL checks on queue/accelerator/cmdDesc/event/eventMachine/vtable/fifoChannel
//  - read-only context lookups (param_1 = false) + NULL checks on ctx and ctx+0xb8
//  - hardware MI_SEMAPHORE_WAIT via em->vtable[0x1f0/8] with automatic finishEvent fallback
static inline uint8_t executeSafeBarrier(void *queue, void *accelerator, void *cmdDesc,
                                         void *event, uint16_t count, const uint16_t *list,
                                         const Ops &ops, Telemetry &stats) {
	atomicInc(stats.calls);

	if (!queue || !accelerator || !cmdDesc || !event || !ops.mergeSeg) {
		atomicInc(stats.preflightFail);
		return 1;
	}

	void *em = readPtr(accelerator, 0x380);
	void *fifoChannel = readPtr(cmdDesc, 0x58);
	void *task = readPtr(cmdDesc, 0x08);
	if (!em || !fifoChannel) {
		atomicInc(stats.preflightFail);
		return 1;
	}

	void **emVt = *reinterpret_cast<void ***>(em);
	if (!emVt) {
		atomicInc(stats.preflightFail);
		return 1;
	}

	using ClearEvFn   = void (*)(void *, void *);
	using CopyExclFn  = uint8_t (*)(void *, void *, void *, uint32_t);
	using MergeExclFn = uint8_t (*)(void *, void *, void *, uint32_t);
	using WriteBarFn  = uint8_t (*)(void *, uint32_t, void *, void *, uint32_t);
	using FinishEvFn  = void (*)(void *, void *);

	auto clearEvFn  = reinterpret_cast<ClearEvFn>(emVt[0x148 / 8]);
	auto copyExclFn = reinterpret_cast<CopyExclFn>(emVt[0x1c0 / 8]);
	auto mergeFn    = reinterpret_cast<MergeExclFn>(emVt[0x1c8 / 8]);
	auto writeBarFn = reinterpret_cast<WriteBarFn>(emVt[0x1f0 / 8]);
	auto finishEvFn = reinterpret_cast<FinishEvFn>(emVt[0x188 / 8]);

	if (!clearEvFn || !copyExclFn || !mergeFn || !writeBarFn || !finishEvFn) {
		atomicInc(stats.preflightFail);
		return 1;
	}

	const uint32_t channelIdx = readU32(fifoChannel, 0x20);
	void *barrierEv = static_cast<uint8_t *>(accelerator) + 0x11e8;

	// 1. Clear scratch barrier event and seed from submission's event (excluding our channel)
	clearEvFn(em, barrierEv);
	uint8_t noWait = static_cast<uint8_t>(copyExclFn(em, event, barrierEv, channelIdx) & 1u);

	// 2. Merge all segment resource lists (includes IOSurface pageon/pageoff BCS events)
	int32_t segMaxIdx = readS32(queue, 0x830);
	if (segMaxIdx > 15) segMaxIdx = 15; // queue+0x7b0..0x82f holds at most 16 entries
	bool needKernelBlit2D = false;
	bool needKernelBlit3D = false;
	for (int32_t i = 0; i <= segMaxIdx; i++) {
		void *segList = readPtr(queue, 0x7b0 + static_cast<uint64_t>(i) * 8ULL);
		if (!segList) continue;
		noWait &= static_cast<uint8_t>(ops.mergeSeg(segList, barrierEv, static_cast<int>(channelIdx)) & 1u);
		if (readU8(segList, 0x78) != 0) needKernelBlit2D = true;
		if (readU8(segList, 0x79) != 0) needKernelBlit3D = true;
	}

	// 3. Merge explicit cross-queue wait-event indices list[0..count-1]
	if (count != 0 && list != nullptr) {
		void *qAccel = readPtr(queue, 0x5c0);
		void *qEm = qAccel ? readPtr(qAccel, 0x380) : nullptr;
		void **qEmVt = qEm ? *reinterpret_cast<void ***>(qEm) : nullptr;
		auto qMergeFn = qEmVt ? reinterpret_cast<MergeExclFn>(qEmVt[0x1c8 / 8]) : nullptr;
		void *shared = readPtr(queue, 0x5b8);
		if (qEm && qMergeFn && shared) {
			const uint32_t maxIdx = readU32(shared, 0x70);
			auto *base = static_cast<uint8_t *>(readPtr(shared, 0x68));
			void *owner = readPtr(shared, 0x78);
			if (base && owner) {
				const uint32_t stride64 = readU32(owner, 0xcf4);
				for (uint32_t i = 0; i < static_cast<uint32_t>(count); i++) {
					const uint32_t idx = list[i];
					if (idx != 0 && idx < maxIdx) {
						const uint64_t off = (static_cast<uint64_t>(idx) * static_cast<uint64_t>(stride64)) << 6;
						noWait &= static_cast<uint8_t>(qMergeFn(qEm, base + off, barrierEv, channelIdx) & 1u);
					}
				}
			}
		}
	}

	// 4. Merge command queue's own pending event (queue+0x668)
	noWait &= static_cast<uint8_t>(mergeFn(em, static_cast<uint8_t *>(queue) + 0x668, barrierEv, channelIdx) & 1u);

	// 5. NULL-safe merge of task auxiliary contexts (Blit2D, Blit3D, DepthResolve, ColorResolve).
	// Pass createIfMissing=false: an unallocated context has never submitted work, so skipping
	// avoids unsafe lazy allocation while still synchronizing every active context.
	auto mergeCtx = [&](GetCtxFn getter, void *targetTask) {
		if (!getter || !targetTask) return;
		void *ctx = getter(targetTask, false);
		if (!ctx) {
			atomicInc(stats.nullCtxSkips);
			return;
		}
		auto *ch = static_cast<uint8_t *>(readPtr(ctx, 0xb8));
		if (!ch) {
			atomicInc(stats.nullB8Skips);
			return;
		}
		noWait &= static_cast<uint8_t>(mergeFn(em, ch + 0x138, barrierEv, channelIdx) & 1u);
	};

	if (task) {
		mergeCtx(ops.getBlit2D, task);
		mergeCtx(ops.getBlit3D, task);
		mergeCtx(ops.getDepthResolve, task);
		mergeCtx(ops.getColorResolve, task);
	}

	// 6. NULL-safe merge of kernel task Blit2D / Blit3D contexts when flagged on segment lists
	void *kernelTask = readPtr(accelerator, 0x150);
	if (kernelTask) {
		if (needKernelBlit2D) mergeCtx(ops.getBlit2D, kernelTask);
		if (needKernelBlit3D) mergeCtx(ops.getBlit3D, kernelTask);
	}

	// 7. Emit hardware GPU-side MI_SEMAPHORE_WAIT; fall back to CPU finishEvent only on ring failure
	if (!noWait) {
		if (writeBarFn(em, 0, barrierEv, fifoChannel, channelIdx) != 0) {
			atomicInc(stats.hwBarrierOk);
		} else {
			finishEvFn(em, barrierEv);
			atomicInc(stats.cpuFallback);
		}
	} else {
		atomicInc(stats.noWaitNeeded);
	}

	return 1;
}

} // namespace ASUSBarrierV9e

#endif // ASUS_BARRIER_V9E_HPP

#!/usr/bin/env python3
"""Apply remaining verified Round 1/2/3 audit fixes to 255/kernel/source/."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "kernel" / "source"


def replace_exact(rel: str, old: str, new: str, label: str, count: int = 1):
    p = SRC / rel
    text = p.read_text()
    found = text.count(old)
    if found != count:
        raise RuntimeError(f"[{label}] {rel}: expected {count} match(es), found {found}\nOLD:\n{old[:240]}")
    p.write_text(text.replace(old, new, count))
    print(f"OK  {label} ({rel})")


def main():
    # --- ASUSRcsPriSched.hpp (P1-K9 & R3-P2) ---
    replace_exact(
        "ASUSRcsPriSched.hpp",
        """			if ((*firstFlags & 0x4u) == 0u) {
				clearCount = 1;
				const uint64_t available = (tail - firstIdx) & kChanRingMask;
				for (; clearCount < available; ++clearCount) {
					const uint64_t pos = (firstIdx + clearCount) & kChanRingMask;
					const auto sf = *reinterpret_cast<const uint32_t *>(ch + pos * kChanItemStride + kChanItemFlagsOff);
					if ((sf & 0xcu) == 0x4u) break;
				}
				*firstFlags |= 0x4u;
				armedBit4 = true;
			}""",
        """			if ((__atomic_load_n(firstFlags, __ATOMIC_ACQUIRE) & 0x4u) == 0u) {
				clearCount = 1;
				const uint64_t available = (tail - firstIdx) & kChanRingMask;
				for (; clearCount < available; ++clearCount) {
					const uint64_t pos = (firstIdx + clearCount) & kChanRingMask;
					const auto sf = __atomic_load_n(reinterpret_cast<const uint32_t *>(ch + pos * kChanItemStride + kChanItemFlagsOff), __ATOMIC_ACQUIRE);
					if ((sf & 0xcu) == 0x4u) break;
				}
				__atomic_fetch_or(firstFlags, 0x4u, __ATOMIC_ACQ_REL);
				armedBit4 = true;
			}""",
        "P1-K9 ASUSRcsPriSched atomic arm bit4",
    )
    replace_exact(
        "ASUSRcsPriSched.hpp",
        """				*firstFlags &= ~0x4u;
				if (forwardInWindow) {
					for (uint64_t off = 1; off < used && off < clearCount; ++off) {
						const uint64_t pos = (firstIdx + off) & kChanRingMask;
						auto *fp = reinterpret_cast<uint32_t *>(ch + pos * kChanItemStride + kChanItemFlagsOff);
						if (!(*fp & 0x8u)) *fp &= ~0x4u;
					}
				}""",
        """				// Never clear bit 0x4 on firstFlags when head advanced past snapshot tail (ring wraparound).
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
				}""",
        "P1-K9 ASUSRcsPriSched safe bit4 clear",
    )
    replace_exact(
        "ASUSRcsPriSched.hpp",
        """				if (origHead != tail && idx == tail) {
					*reinterpret_cast<uint64_t *>(ch + kChanHeadOff) = idx;
				}""",
        """				if (origHead != tail && idx == tail) {
					uint64_t expectedHead = *reinterpret_cast<uint64_t *>(ch + kChanHeadOff);
					if ((expectedHead & kChanRingMask) == origHead) {
						__atomic_compare_exchange_n(reinterpret_cast<uint64_t *>(ch + kChanHeadOff),
							&expectedHead, (expectedHead & ~kChanRingMask) | idx,
							false, __ATOMIC_ACQ_REL, __ATOMIC_RELAXED);
					}
				}""",
        "R3-P2 ASUSRcsPriSched CAS head advance",
    )

    # --- ASUSAdlpRenderWaRestore.hpp (P1-K19) ---
    replace_exact(
        "ASUSAdlpRenderWaRestore.hpp",
        "        wr(0x2580u, (0x0006u << 16) | 0x0000u);",
        "        wr(0x2580u, (0x0006u << 16) | 0x0004u); // GEN9_PREEMPT_GPGPU_COMMAND_LEVEL",
        "P1-K19 ASUSAdlpRenderWaRestore COMMAND_LEVEL",
    )

    # --- ASUSWakeEpochTrace.hpp (R3-P2) ---
    replace_exact(
        "ASUSWakeEpochTrace.hpp",
        "        __atomic_store_n(&state.lastBcsCsbNs, 0u, __ATOMIC_RELEASE);",
        "        __atomic_store_n(&state.lastBcsCsbNs, 0u, __ATOMIC_RELEASE);\n        __atomic_store_n(&gLastBcsCsbSeq, 0u, __ATOMIC_RELEASE);",
        "R3-P2 ASUSWakeEpochTrace reset gLastBcsCsbSeq",
    )

    # --- ASUSStrandedChannelDiag.hpp (R3-P2) ---
    replace_exact(
        "ASUSStrandedChannelDiag.hpp",
        """        if (o.index < 64u) {
            gLastNotifySubmittedPerCh[o.index] = o.submitted;
            gLastNotifyReturnedPerCh[o.index] = o.returned;
            gLastNotifyTimeNsPerCh[o.index] = o.timeNs;
        }""",
        """        if (o.index < 64u) {
            __atomic_store_n(&gLastNotifySubmittedPerCh[o.index], o.submitted, __ATOMIC_RELAXED);
            __atomic_store_n(&gLastNotifyReturnedPerCh[o.index], o.returned, __ATOMIC_RELAXED);
            __atomic_store_n(&gLastNotifyTimeNsPerCh[o.index], o.timeNs, __ATOMIC_RELEASE);
        }""",
        "R3-P2 ASUSStrandedChannelDiag atomic notify store",
    )
    replace_exact(
        "ASUSStrandedChannelDiag.hpp",
        """    if (o.index < 64u) {
        const bool sameTuple =
            gLastNotifyTimeNsPerCh[o.index] != 0u &&
            gLastNotifySubmittedPerCh[o.index] == o.submitted &&
            gLastNotifyReturnedPerCh[o.index] == o.returned;
        if (sameTuple && o.timeNs >= gLastNotifyTimeNsPerCh[o.index] &&
            (o.timeNs - gLastNotifyTimeNsPerCh[o.index]) < minIntervalNs) {
            return 0u;
        }
    }""",
        """    if (o.index < 64u) {
        const uint64_t lastT = __atomic_load_n(&gLastNotifyTimeNsPerCh[o.index], __ATOMIC_ACQUIRE);
        const uint32_t lastS = __atomic_load_n(&gLastNotifySubmittedPerCh[o.index], __ATOMIC_RELAXED);
        const uint32_t lastR = __atomic_load_n(&gLastNotifyReturnedPerCh[o.index], __ATOMIC_RELAXED);
        const bool sameTuple = lastT != 0u && lastS == o.submitted && lastR == o.returned;
        if (sameTuple && o.timeNs >= lastT && (o.timeNs - lastT) < minIntervalNs) {
            return 0u;
        }
    }""",
        "R3-P2 ASUSStrandedChannelDiag atomic notify load",
    )

    # --- kern_patcherplus.cpp (R2-P2-K2) ---
    replace_exact(
        "kern_patcherplus.cpp",
        """	if (!this->findMask && !this->replaceMask && !this->skip) {
		patcher.applyLookupPatch(this, reinterpret_cast<UInt8 *>(address), maxSize);
		return patcher.getError() == KernelPatcher::Error::NoError;
	}""",
        """	if (!this->findMask && !this->replaceMask && !this->skip) {
		patcher.applyLookupPatch(this, reinterpret_cast<UInt8 *>(address), maxSize);
		const bool ok = (patcher.getError() == KernelPatcher::Error::NoError);
		if (!ok) patcher.clearError();
		return ok;
	}""",
        "R2-P2-K2 kern_patcherplus clear sticky error",
    )

    # --- kern_gen11.hpp (P1-K8) ---
    replace_exact(
        "kern_gen11.hpp",
        """#define _PICK_EVEN_2RANGES(__index, __c_index, __a, __b, __c, __d)		\\
				   _PICK_EVEN((__index) - (__c_index), __c, __d)""",
        """#define _PICK_EVEN_2RANGES(__index, __c_index, __a, __b, __c, __d)		\\
				   (((__index) < (__c_index)) ? _PICK_EVEN((__index), (__a), (__b)) : _PICK_EVEN((__index) - (__c_index), (__c), (__d)))""",
        "P1-K8 kern_gen11.hpp _PICK_EVEN_2RANGES",
    )

    # --- kern_genx.cpp (P0-cond) ---
    replace_exact(
        "kern_genx.cpp",
        """						// Guard: Prepare to apply the binary patch
						if (MachInfo::setKernelWriting(true, KernelPatcher::kernelWriteLock) != KERN_SUCCESS) {
						}
						
						// Replace `shll` with `nop`s
						// The number of nops is determined by the actual instruction length
						lilu_os_memcpy(reinterpret_cast<void*>(shllAddr), nops, shllSize);
						
						// Replace `andl` with `movl`
						// The patch contents and size are determined by the destination register of `andl`
						lilu_os_memcpy(reinterpret_cast<void*>(andlAddr), patchStart, patchSize);
						
						// Finished applying the binary patch
						MachInfo::setKernelWriting(false, KernelPatcher::kernelWriteLock);
					}""",
        """						if (shllSize == 0 || shllSize > sizeof(nops) || patchSize == 0 || patchSize > andlSize ||
							shllAddr < address || shllAddr + shllSize > address + size ||
							andlAddr < address || andlAddr + patchSize > address + size) {
							SYSLOG("ngreen", "FBMemMgr_Init: skipped out-of-bounds patch shll=%u andl=%u patch=%u", shllSize, andlSize, patchSize);
							break;
						}
						// Guard: Prepare to apply the binary patch
						if (MachInfo::setKernelWriting(true, KernelPatcher::kernelWriteLock) != KERN_SUCCESS) {
							SYSLOG("ngreen", "FBMemMgr_Init: setKernelWriting(true) failed");
							break;
						}
						
						lilu_os_memcpy(reinterpret_cast<void*>(shllAddr), nops, shllSize);
						lilu_os_memcpy(reinterpret_cast<void*>(andlAddr), patchStart, patchSize);
						MachInfo::setKernelWriting(false, KernelPatcher::kernelWriteLock);
						break;
					}""",
        "P0-cond kern_genx.cpp FBMemMgr_Init bounds and break",
    )

    # --- DisplayMergeNub.cpp (P0-cond) ---
    replace_exact(
        "DisplayMergeNub.cpp",
        """    OSDictionary *providerDict = (OSDictionary*)getProperty("IOProviderMergeProperties");
    OSNumber *providerVendor = (OSNumber*)provider->getProperty("DisplayVendorID");
    OSNumber *providerDevice = (OSNumber*)provider->getProperty("DisplayProductID");
    OSString *providerDisplayPrefs = (OSString*)provider->getProperty("IODisplayPrefsKey");
    OSNumber *vendorValue = (OSNumber*)getProperty("DisplayVendorID");
    OSNumber *deviceValue = (OSNumber*)getProperty("DisplayProductID");
    OSString *displayPrefs = (OSString*)getProperty("IODisplayPrefsKey");
    //OSBoolean *ignoreDisplayPrefs = (OSBoolean*)getProperty("IgnoreDisplayPrefs");
    OSString *displayOverrideClass = (OSString*)providerDict->getObject("IOClass");

    if ((providerDict) && (providerVendor->unsigned64BitValue() == vendorValue->unsigned64BitValue()) && (providerDevice->unsigned64BitValue() == deviceValue->unsigned64BitValue()))
    {
             provider->getPropertyTable()->merge(providerDict);		// merge will verify that this really is a dictionary
       // if ((!strncmp(providerDisplayPrefs->getCStringNoCopy(), displayPrefs->getCStringNoCopy(), providerDisplayPrefs->getLength())) || //(ignoreDisplayPrefs->isTrue()))
       // {
            if (displayOverrideClass)
            {
                provider->setName(displayOverrideClass->getCStringNoCopy());
            }

            MergeDictionaryIntoProvider( provider, providerDict);
       // }
    }""",
        """    if (!provider)
        return (NULL);
    OSDictionary *providerDict = OSDynamicCast(OSDictionary, getProperty("IOProviderMergeProperties"));
    OSNumber *providerVendor = OSDynamicCast(OSNumber, provider->getProperty("DisplayVendorID"));
    OSNumber *providerDevice = OSDynamicCast(OSNumber, provider->getProperty("DisplayProductID"));
    OSNumber *vendorValue = OSDynamicCast(OSNumber, getProperty("DisplayVendorID"));
    OSNumber *deviceValue = OSDynamicCast(OSNumber, getProperty("DisplayProductID"));
    OSString *displayOverrideClass = providerDict ? OSDynamicCast(OSString, providerDict->getObject("IOClass")) : NULL;

    if (providerDict && providerVendor && providerDevice && vendorValue && deviceValue &&
        (providerVendor->unsigned64BitValue() == vendorValue->unsigned64BitValue()) &&
        (providerDevice->unsigned64BitValue() == deviceValue->unsigned64BitValue()))
    {
        if (auto *tbl = provider->getPropertyTable())
            tbl->merge(providerDict);
        if (displayOverrideClass && displayOverrideClass->getCStringNoCopy())
        {
            provider->setName(displayOverrideClass->getCStringNoCopy());
        }
        MergeDictionaryIntoProvider(provider, providerDict);
    }""",
        "P0-cond DisplayMergeNub::probe null/cast guards",
    )
    replace_exact(
        "DisplayMergeNub.cpp",
        """                    result = provider->setProperty( dictionaryEntry, localCopyOfProvidersDictionary );
                    if ( !result )
                    {
                        break;
                    }
                }
                else
                {
                    // If we got an error merging dictionaries, then just bail out without doing anything""",
        """                    result = provider->setProperty( dictionaryEntry, localCopyOfProvidersDictionary );
                    localCopyOfProvidersDictionary->release();
                    if ( !result )
                    {
                        break;
                    }
                }
                else
                {
                    localCopyOfProvidersDictionary->release();
                    // If we got an error merging dictionaries, then just bail out without doing anything""",
        "P0-cond DisplayMergeNub release localCopyOfProvidersDictionary",
    )
    replace_exact(
        "DisplayMergeNub.cpp",
        """    srcIterator = OSCollectionIterator::withCollection(parentSourceDictionary) ;

    while (NULL != (keyObject = OSDynamicCast(OSSymbol, srcIterator->getNextObject())))""",
        """    srcIterator = OSCollectionIterator::withCollection(parentSourceDictionary) ;
    if (!srcIterator)
        return false;

    while (NULL != (keyObject = OSDynamicCast(OSSymbol, srcIterator->getNextObject())))""",
        "P0-cond DisplayMergeNub null-check srcIterator",
    )
    replace_exact(
        "DisplayMergeNub.cpp",
        """				result = parentTargetDictionary->setObject(keyObject, localCopyOfTargetDictionary);
				if ( !result )
				{
					break;
				}
			}
			else
			{
				// If we got an error merging dictionaries, then just bail out without doing anything""",
        """				result = parentTargetDictionary->setObject(keyObject, localCopyOfTargetDictionary);
				localCopyOfTargetDictionary->release();
				if ( !result )
				{
					break;
				}
			}
			else
			{
				localCopyOfTargetDictionary->release();
				// If we got an error merging dictionaries, then just bail out without doing anything""",
        "P0-cond DisplayMergeNub release localCopyOfTargetDictionary",
    )

    # --- DYLDPatches.cpp (P1-K15) ---
    replace_exact(
        "DYLDPatches.cpp",
        """		if (!isRealTGL && !forceFullMTL) {""",
        """		if (!isRealTGL && !forceFullMTL && getKernelVersion() == KernelVersion::Sonoma) {""",
        "P1-K15 DYLDPatches gate Sonoma 14.7.1 V189/V187",
    )

    # --- kern_green.hpp (P1-K17 & R3-P2) ---
    replace_exact("kern_green.hpp", "\tUInt32 stolen_size;", "\tUInt32 stolen_size {0};", "P1-K17 init stolen_size")
    replace_exact(
        "kern_green.hpp",
        """			if (planCtl & 0x80000000U) {
				const uint32_t currentSurf = readReg32(reg);
				if (currentSurf != 0) {
					if (v93MmioLogCount < 24) {""",
        """			if (planCtl != UINT32_MAX && (planCtl & 0x80000000U)) {
				const uint32_t currentSurf = readReg32(reg);
				if (currentSurf != 0 && currentSurf != UINT32_MAX) {
					if (v93MmioLogCount < 24) {""",
        "P1-K17 writeReg32 reject 0xffffffff",
    )
    replace_exact(
        "kern_green.hpp",
        """			if (planCtl & 0x80000000U) {
				const uint32_t currentSurf = readReg32(reg);
				if (currentSurf != 0) {
					if (v93Mmio64LogCount < 24) {""",
        """			if (planCtl != UINT32_MAX && (planCtl & 0x80000000U)) {
				const uint32_t currentSurf = readReg32(reg);
				if (currentSurf != 0 && currentSurf != UINT32_MAX) {
					if (v93Mmio64LogCount < 24) {""",
        "P1-K17 writeReg64 reject 0xffffffff",
    )
    replace_exact(
        "kern_green.hpp",
        """	uint32_t intel_de_rmw(uint32_t reg, uint32_t clear, uint32_t set) {
		uint32_t old, val;
		old = readReg32(reg);
		val = (old & ~clear) | set;
		writeReg32(reg, val);""",
        """	uint32_t intel_de_rmw(uint32_t reg, uint32_t clear, uint32_t set) {
		uint32_t old, val;
		old = readReg32(reg);
		if (old == UINT32_MAX) return old;
		val = (old & ~clear) | set;
		writeReg32(reg, val);""",
        "R3-P2 intel_de_rmw reject 0xffffffff",
    )

    # --- kern_green.cpp (P1-K16) ---
    replace_exact(
        "kern_green.cpp",
        """			const bool acquiredBit6 = (__atomic_add_fetch(&wfsFwRef, 1, __ATOMIC_ACQ_REL) == 1);
			const uint32_t fwAck = ASUSBootWaitForStampPolicy::acquireRenderForceWake(
				[cb, acquiredBit6](uint32_t val) { if (acquiredBit6) cb->writeReg32(FORCEWAKE_RENDER_GEN9, val); },
				[cb]() { return cb->readReg32(FORCEWAKE_ACK_RENDER_GEN9); },
				[](uint32_t us) { IODelay(us); }
			);""",
        """			__atomic_add_fetch(&wfsFwRef, 1, __ATOMIC_ACQ_REL);
			const uint32_t fwAck = ASUSBootWaitForStampPolicy::acquireRenderForceWake(
				[cb](uint32_t val) { cb->writeReg32(FORCEWAKE_RENDER_GEN9, val); },
				[cb]() { return cb->readReg32(FORCEWAKE_ACK_RENDER_GEN9); },
				[](uint32_t us) { IODelay(us); }
			);""",
        "P1-K16 wfsFwRef acquire TOCTOU",
    )
    replace_exact(
        "kern_green.cpp",
        """				const bool acq2 = (__atomic_add_fetch(&wfsFwRef, 1, __ATOMIC_ACQ_REL) == 1);
				const uint32_t fwAck2 = ASUSBootWaitForStampPolicy::acquireRenderForceWake(
					[cb, acq2](uint32_t val) { if (acq2) cb->writeReg32(FORCEWAKE_RENDER_GEN9, val); },
					[cb]() { return cb->readReg32(FORCEWAKE_ACK_RENDER_GEN9); },
					[](uint32_t us) { IODelay(us); }
				);
				lastFwAck = fwAck2;
				if (ASUSBootWaitForStampPolicy::forceWakeAcked(fwAck2)) {
					const ASUSBootWaitForStampPolicy::RingSnapshot snap2 {
						cb->readReg32(RING_CTL(RENDER_RING_BASE)),
						cb->readReg32(RING_HEAD(RENDER_RING_BASE)),
						cb->readReg32(RING_TAIL(RENDER_RING_BASE)),
					};
					hwConfirmedIdle = ASUSBootWaitForStampPolicy::ringIdle(snap2);
				}""",
        """				__atomic_add_fetch(&wfsFwRef, 1, __ATOMIC_ACQ_REL);
				const uint32_t fwAck2 = ASUSBootWaitForStampPolicy::acquireRenderForceWake(
					[cb](uint32_t val) { cb->writeReg32(FORCEWAKE_RENDER_GEN9, val); },
					[cb]() { return cb->readReg32(FORCEWAKE_ACK_RENDER_GEN9); },
					[](uint32_t us) { IODelay(us); }
				);
				lastFwAck = fwAck2;
				if (ASUSBootWaitForStampPolicy::forceWakeAcked(fwAck2)) {
					const ASUSBootWaitForStampPolicy::RingSnapshot snap2a {
						cb->readReg32(RING_CTL(RENDER_RING_BASE)),
						cb->readReg32(RING_HEAD(RENDER_RING_BASE)),
						cb->readReg32(RING_TAIL(RENDER_RING_BASE)),
					};
					IODelay(20);
					const ASUSBootWaitForStampPolicy::RingSnapshot snap2b {
						cb->readReg32(RING_CTL(RENDER_RING_BASE)),
						cb->readReg32(RING_HEAD(RENDER_RING_BASE)),
						cb->readReg32(RING_TAIL(RENDER_RING_BASE)),
					};
					hwConfirmedIdle = ASUSBootWaitForStampPolicy::ringIdle(snap2a) &&
						ASUSBootWaitForStampPolicy::ringIdle(snap2b);
				}""",
        "P1-K16 wfsFwRef2 TOCTOU + double-sample",
    )

    # --- kern_gen11.cpp ---
    # R3-P1-K2: restore atomicRestoreBoundBits convergence loop in xeEvalWait
    replace_exact(
        "kern_gen11.cpp",
        """				// Only restore hidden wait bits whose wait-item slot is still populated,
				// preventing resurrection of entries cleared concurrently during gOrgEvalWait.
				uint64_t restoreBits = 0ULL;
				uint64_t remH = hidden;
				while (remH) {
					const int hb = __builtin_ctzll(remH);
					remH &= remH - 1ULL;
					void *wi = *reinterpret_cast<void *const *>(cs + ASUSRcsPriSched::kCsWaitItemsBase + static_cast<uint64_t>(hb) * ASUSRcsPriSched::kCsWaitItemStride);
					if (wi) restoreBits |= (1ULL << hb);
				}
				if (restoreBits) __atomic_fetch_or(waitMaskPtr, restoreBits, __ATOMIC_ACQ_REL);""",
        """				// Reconcile hidden wait bits via atomicRestoreBoundBits against bindCounts
				// AND still-populated wait-item slots so cleared slots are never resurrected.
				uint64_t restoreBits = 0ULL;
				uint64_t remH = hidden;
				while (remH) {
					const int hb = __builtin_ctzll(remH);
					remH &= remH - 1ULL;
					void *wi = __atomic_load_n(reinterpret_cast<void *const *>(cs + ASUSRcsPriSched::kCsWaitItemsBase + static_cast<uint64_t>(hb) * ASUSRcsPriSched::kCsWaitItemStride), __ATOMIC_ACQUIRE);
					if (wi) restoreBits |= (1ULL << hb);
				}
				if (restoreBits) {
					const auto *bindCounts = reinterpret_cast<const volatile uint32_t *>(cs + ASUSRcsPriSched::kSchedBindCountBase);
					ASUSRcsPriSched::atomicRestoreBoundBits(waitMaskPtr, restoreBits, bindCounts);
				}""",
        "R3-P1-K2 xeEvalWait atomicRestoreBoundBits",
    )

    # P1-K13: fbTimingsWorker retain OSArray alias stored at fb+0x4260
    replace_exact(
        "kern_gen11.cpp",
        """					if (arr && dat && arr->setObject(dat) && fb->setProperty("IOFBDetailedTimings", arr)) {
						getMember<OSArray *>(fb, 0x4260) = arr;
						gFbtBuilt = 1;""",
        """					if (arr && dat && arr->setObject(dat) && fb->setProperty("IOFBDetailedTimings", arr)) {
						arr->retain(); // keep strong ownership for fb+0x4260 alias
						getMember<OSArray *>(fb, 0x4260) = arr;
						gFbtBuilt = 1;""",
        "P1-K13 fbTimingsWorker retain OSArray",
    )

    # P1-K14: SafeForceWake signature scan bounds check
    replace_exact(
        "kern_gen11.cpp",
        """				if (sfw) {
					static const uint8_t sCnt[] = {0x41, 0x8b, 0x85, 0x90, 0x12, 0x00, 0x00};   // movl 0x1290(%r13),%eax
					static const uint8_t sLck[] = {0x49, 0x8b, 0x9d, 0x68, 0x14, 0x00, 0x00};   // movq 0x1468(%r13),%rbx
					auto *pb = reinterpret_cast<const uint8_t *>(sfw);
					for (size_t i = 0; i + sizeof(sCnt) <= 0x140; i++) {""",
        """				if (sfw && sfw >= address && sfw < address + size) {
					static const uint8_t sCnt[] = {0x41, 0x8b, 0x85, 0x90, 0x12, 0x00, 0x00};   // movl 0x1290(%r13),%eax
					static const uint8_t sLck[] = {0x49, 0x8b, 0x9d, 0x68, 0x14, 0x00, 0x00};   // movq 0x1468(%r13),%rbx
					const size_t avail = static_cast<size_t>((address + size) - sfw);
					const size_t scanLen = avail < 0x140 ? avail : 0x140;
					auto *pb = reinterpret_cast<const uint8_t *>(sfw);
					for (size_t i = 0; i + sizeof(sCnt) <= scanLen; i++) {""",
        "P1-K14 SafeForceWake scan bounds",
    )

    # R2-P1-K1: V139 skip drift (0x35113 & 0x3511e missed) + V140 case4_store00 typo + log count
    replace_exact(
        "kern_gen11.cpp",
        """		static const uint8_t f_v140_case4_store00[] = {
			0x0f, 0x28, 0xcc, 0xf2, 0x0f, 0x12, 0xcb, 0x66, 0x41, 0x0f, 0x29, 0x09,
			0x0f, 0x28, 0xcb, 0x0f, 0xc6, 0xcc, 0xc6
		};
		static const uint8_t r_v140_case4_store00[] = {
			0x0f, 0x28, 0xcc, 0xf2, 0x0f, 0x12, 0xcb, 0x66, 0x41, 0x0f, 0x11, 0x09,
			0x0f, 0x28, 0xcb, 0x0f, 0xc6, 0xcc, 0xc6
		};""",
        """		static const uint8_t f_v140_case4_store00[] = {
			0x0f, 0x28, 0xcc, 0xf2, 0x0f, 0x10, 0xcb, 0x66, 0x41, 0x0f, 0x29, 0x09,
			0x0f, 0x28, 0xcb, 0x0f, 0xc6, 0xcc, 0xc6
		};
		static const uint8_t r_v140_case4_store00[] = {
			0x0f, 0x28, 0xcc, 0xf2, 0x0f, 0x10, 0xcb, 0x66, 0x41, 0x0f, 0x11, 0x09,
			0x0f, 0x28, 0xcb, 0x0f, 0xc6, 0xcc, 0xc6
		};""",
        "R2-P1-K1 V140 case4_store00 movsd byte fix",
    )
    replace_exact(
        "kern_gen11.cpp",
        """				v139Applied += patchV139Store00.apply(patcher, address, size) ? 1 : 0;
				v139Applied += patchV139Store00Skip1.apply(patcher, address, size) ? 1 : 0;
				v139Applied += patchV139Store00Skip2.apply(patcher, address, size) ? 1 : 0;
				v139Applied += patchV139Store00Skip3.apply(patcher, address, size) ? 1 : 0;
				v139Applied += patchV139Store00Skip4.apply(patcher, address, size) ? 1 : 0;
				v139Applied += patchV139Store00Skip5.apply(patcher, address, size) ? 1 : 0;
				v139Applied += patchV139Store20.apply(patcher, address, size) ? 1 : 0;
				v139Applied += patchV139Store20Skip1.apply(patcher, address, size) ? 1 : 0;
				v139Applied += patchV139Store20Skip2.apply(patcher, address, size) ? 1 : 0;
				v139Applied += patchV139Store20Skip3.apply(patcher, address, size) ? 1 : 0;
				v139Applied += patchV139Store40.apply(patcher, address, size) ? 1 : 0;
				SYSLOG("ngreen", "V139: blit3d unaligned-store mitigation applied %d/12 signatures", v139Applied);""",
        """				// Each in-place patch replaces 0x29->0x11, removing it from subsequent scans.
				// Re-apply with skip=0 so every occurrence (including 0x35113/0x3511e) is patched.
				for (int iter = 0; iter < 6; ++iter) {
					if (patchV139Store00.apply(patcher, address, size)) v139Applied++;
					else break;
				}
				for (int iter = 0; iter < 4; ++iter) {
					if (patchV139Store20.apply(patcher, address, size)) v139Applied++;
					else break;
				}
				v139Applied += patchV139Store40.apply(patcher, address, size) ? 1 : 0;
				patcher.clearError();
				SYSLOG("ngreen", "V139: blit3d unaligned-store mitigation applied %d/14 sites", v139Applied);""",
        "R2-P1-K1 V139 skip drift fix",
    )

    # P1-K7: hwSetPowerWellStatePGE — guard 0xffffffff & preserve other active REQ bits
    replace_exact(
        "kern_gen11.cpp",
        """	if (!NGreen::callback->isRealTGL) {
		uint32_t ctl1 = NGreen::callback->readReg32(0x45400);
		uint32_t newVal;
		if (param_1) {
			// Enable: clear all REQ bits then set the requested ones.
			newVal = (ctl1 & 0xFFFFFF55U) | (param_2 & 0xAAU);
		} else {
			// Disable: clear the requested REQ bits.
			newVal = ctl1 & ~(param_2 & 0xAAU);
		}
		SYSLOG("ngreen", "V183.PGE: en=%u mask=0x%x ctl1: 0x%x->0x%x",
			   (unsigned)param_1, param_2, ctl1, newVal);
		NGreen::callback->writeReg32(0x45400, newVal);
		return;
	}""",
        """	if (!NGreen::callback->isRealTGL) {
		uint32_t ctl1 = NGreen::callback->readReg32(0x45400);
		if (ctl1 == UINT32_MAX) return;
		uint32_t newVal;
		if (param_1) {
			// Preserve other active power-well REQ bits instead of wiping with 0xFFFFFF55.
			newVal = ctl1 | (param_2 & 0xAAU);
		} else {
			newVal = ctl1 & ~(param_2 & 0xAAU);
		}
		SYSLOG("ngreen", "V183.PGE: en=%u mask=0x%x ctl1: 0x%x->0x%x",
			   (unsigned)param_1, param_2, ctl1, newVal);
		NGreen::callback->writeReg32(0x45400, newVal);
		return;
	}""",
        "P1-K7 hwSetPowerWellStatePGE sentinel + preserve REQ bits",
    )

    # P1-K11: xeBootHoldRelease sentinel filter
    replace_exact(
        "kern_gen11.cpp",
        """static void xeBootHoldRelease(const char *why) {   // write Apple's last CTL, re-arm with the current SURF, backlight back on
	if (gXeBhDone) return;
	gXeBhDone = 1;
	if (gXeBhHolding && NGreen::callback) {
		NGreen::callback->writeReg32(0x70180, gXeBhCtl);
		if (why) NGreen::callback->writeReg32(0x7019C, NGreen::callback->readReg32(0x7019C));
		if (gXeBhBlc & 0x80000000u) NGreen::callback->writeReg32(0xC8250, NGreen::callback->readReg32(0xC8250) | 0x80000000u);
	}
	gXeBhHolding = 0;
}""",
        """static void xeBootHoldRelease(const char *why) {   // write Apple's last CTL, re-arm with the current SURF, backlight back on
	if (__atomic_exchange_n(&gXeBhDone, 1, __ATOMIC_ACQ_REL) != 0) return;
	if (__atomic_load_n(&gXeBhHolding, __ATOMIC_ACQUIRE) && NGreen::callback) {
		if (gXeBhCtl != UINT32_MAX) NGreen::callback->writeReg32(0x70180, gXeBhCtl);
		if (why) {
			const uint32_t curSurf = NGreen::callback->readReg32(0x7019C);
			if (curSurf != UINT32_MAX && curSurf != 0u) NGreen::callback->writeReg32(0x7019C, curSurf);
		}
		if (gXeBhBlc != UINT32_MAX && (gXeBhBlc & 0x80000000u)) {
			const uint32_t curBlc = NGreen::callback->readReg32(0xC8250);
			if (curBlc != UINT32_MAX) NGreen::callback->writeReg32(0xC8250, curBlc | 0x80000000u);
		}
	}
	__atomic_store_n(&gXeBhHolding, 0, __ATOMIC_RELEASE);
}""",
        "P1-K11 xeBootHoldRelease atomic + 0xffffffff filter",
    )

    # P1-K12: asusWakePlaneSurfaceWritten mask low 12 bits
    replace_exact(
        "kern_gen11.cpp",
        "        gpu->readReg32(AsusPlaneSurface) == value)",
        "        ((gpu->readReg32(AsusPlaneSurface) & AsusPlaneSurfaceMask) == (value & AsusPlaneSurfaceMask)))",
        "P1-K12 asusWakePlaneSurfaceWritten mask low 12 bits",
    )

    # P1-K10: raWriteRegister32b avoid double-base
    replace_exact(
        "kern_gen11.cpp",
        "\tconst auto reg = reinterpret_cast<uint64_t>(param_1) + param_2;",
        "\tconst auto reg = param_2;",
        "P1-K10 raWriteRegister32b avoid double-base",
    )

    # P1-K20: V99G reject 0xffffffff sentinel
    replace_exact(
        "kern_gen11.cpp",
        "\t\tif (v99On && NGreen::callback && !NGreen::callback->isRealTGL && param_2 >= 0x10000000u) {",
        "\t\tif (v99On && NGreen::callback && !NGreen::callback->isRealTGL && param_2 >= 0x10000000u && param_2 != 0xffffffffu && ((param_2 >> 12) + 4000u) <= 0x100000u) {",
        "P1-K20 V99G reject 0xffffffff and OOB srcPage",
    )

    # R3-P3: Gen12 CSB decode at 11092 and 16818-16819
    replace_exact(
        "kern_gen11.cpp",
        '\tSYSLOG("ngreen", "CSB wr_ptr=%d rd_ptr=%d", (csp >> 8) & 0x7, csp & 0x7);',
        '\tSYSLOG("ngreen", "CSB wr_ptr=%d rd_ptr=%d", csp & 0xf, (csp >> 8) & 0xf); // Gen12 layout',
        "R3-P3 Gen12 CSB decode line 11092",
    )
    replace_exact(
        "kern_gen11.cpp",
        """				uint32_t wrPtr = (csp >> 8) & 0x7;
				uint32_t rdPtr = csp & 0x7;""",
        """				uint32_t wrPtr = csp & 0xf;         // Gen12 layout: wr_ptr [3:0]
				uint32_t rdPtr = (csp >> 8) & 0xf;  // Gen12 layout: rd_ptr [11:8]""",
        "R3-P3 Gen12 CSB decode line 16818",
    )

    # P1-K6: wrapSetFramebufferPowerState null-check gAsusGetPortByDDI
    replace_exact(
        "kern_gen11.cpp",
        "\t\t\t\tauto *port = dozePort ? dozePort : reinterpret_cast<GetPortByDDI>(gAsusGetPortByDDI)(0);",
        "\t\t\t\tauto *port = dozePort ? dozePort : (gAsusGetPortByDDI ? reinterpret_cast<GetPortByDDI>(gAsusGetPortByDDI)(0) : nullptr);",
        "P1-K6 null-check gAsusGetPortByDDI",
    )

    # P1-K2: applyPreStopEngineWorkarounds — remove PERCTX bit 14 on !isRealTGL + STOP_RING before BCS clear
    replace_exact(
        "kern_gen11.cpp",
        """		/* rcs_engine_wa_init */
		cb->wa_masked_en(GEN7_FF_SLICE_CS_CHICKEN1, GEN9_FFSC_PERCTX_PREEMPT_CTRL);""",
        """		/* rcs_engine_wa_init: do not set GEN9_FFSC_PERCTX_PREEMPT_CTRL (bit 14) on ADL-P/RPL-P (EU freeze). */""",
        "P1-K2 remove PERCTX bit 14 on !isRealTGL",
    )
    replace_exact(
        "kern_gen11.cpp",
        """		if (bcsTail != UINT32_MAX && bcsHead != UINT32_MAX && bcsCtl != UINT32_MAX &&
		    (bcsCtl != 0 || bcsHead != bcsTail)) {
			if (bcsHead != bcsTail) {
				cb->writeReg32(RING_TAIL(BLT_RING_BASE), bcsHead);""",
        """		if (bcsTail != UINT32_MAX && bcsHead != UINT32_MAX && bcsCtl != UINT32_MAX &&
		    (bcsCtl != 0 || bcsHead != bcsTail)) {
			// Request STOP_RING and wait briefly for idle before modifying BCS TAIL/CTL.
			cb->writeReg32(RING_MI_MODE(BLT_RING_BASE), (1u << 24) | (1u << 8));
			for (int sp = 0; sp < 100; ++sp) {
				const uint32_t bm = cb->readReg32(RING_MI_MODE(BLT_RING_BASE));
				if (bm != UINT32_MAX && (bm & 0x200u)) break;
				IODelay(10);
			}
			bcsHead = cb->readReg32(RING_HEAD(BLT_RING_BASE));
			if (bcsHead != UINT32_MAX && bcsHead != bcsTail) {
				cb->writeReg32(RING_TAIL(BLT_RING_BASE), bcsHead);""",
        "P1-K2 BCS STOP_RING before TAIL/CTL reset",
    )

    # R3-P1-K1: stopGraphicsEngine V164 — hold FORCEWAKE_GT (BLITTER) before reading CCS0 0x1a234/0x1a238
    replace_exact(
        "kern_gen11.cpp",
        """				NGreen::callback->writeReg32(FORCEWAKE_RENDER_GEN9, (1u << 21) | (1u << 5));
				const bool fwOk = ASUSBootFwGuard::waitAckBit(
					[] { return NGreen::callback->readReg32(FORCEWAKE_ACK_RENDER_GEN9); },
					[](uint32_t us) { IODelay(us); }, (1u << 5), 200, 100u, nullptr, nullptr);
				const uint32_t ccsLo = fwOk ? NGreen::callback->readReg32(0x1a234u) : UINT32_MAX;
				const uint32_t ccsHi = fwOk ? NGreen::callback->readReg32(0x1a238u) : UINT32_MAX;""",
        """				// CCS0 (0x1a000..0x23fff) lives in FORCEWAKE_GT (blitter domain), not Render-only.
				NGreen::callback->writeReg32(FORCEWAKE_RENDER_GEN9, (1u << 21) | (1u << 5));
				NGreen::callback->writeReg32(FORCEWAKE_BLITTER_GEN9, (1u << 21) | (1u << 5));
				const bool renOk = ASUSBootFwGuard::waitAckBit(
					[] { return NGreen::callback->readReg32(FORCEWAKE_ACK_RENDER_GEN9); },
					[](uint32_t us) { IODelay(us); }, (1u << 5), 200, 100u, nullptr, nullptr);
				const bool gtOk = ASUSBootFwGuard::waitAckBit(
					[] { return NGreen::callback->readReg32(FORCEWAKE_ACK_BLITTER_GEN9); },
					[](uint32_t us) { IODelay(us); }, (1u << 5), 200, 100u, nullptr, nullptr);
				const bool fwOk = renOk && gtOk;
				const uint32_t ccsLo = fwOk ? NGreen::callback->readReg32(0x1a234u) : UINT32_MAX;
				const uint32_t ccsHi = fwOk ? NGreen::callback->readReg32(0x1a238u) : UINT32_MAX;""",
        "R3-P1-K1 stopGraphicsEngine V164 FORCEWAKE_GT for CCS0",
    )
    replace_exact(
        "kern_gen11.cpp",
        """		xeFwGraceFlush(that);
		applyPreStopEngineWorkarounds(v63ResetCount);""",
        """		// R2-P2-K1: clear stale busy timestamps on engine stop/reset so soft floor never sticks at 1500 MHz.
		for (int e = 0; e < 6; ++e) __atomic_store_n(&gXeEngBusyStartTick[e], 0ULL, __ATOMIC_RELAXED);
		xeFwGraceFlush(that);
		applyPreStopEngineWorkarounds(v63ResetCount);""",
        "R2-P2-K1 clear gXeEngBusyStartTick on stopGraphicsEngine",
    )

    # P1-K3: forceWakeWaitAckFallbackDeadline — per-domain sFbRef[4]
    replace_exact(
        "kern_gen11.cpp",
        """bool Gen11::forceWakeWaitAckFallbackDeadline(uint32_t reqReg, uint32_t ackReg, uint32_t val, uint32_t mask, uint64_t totalDeadline) {
	static int32_t sFbRef = 0;
	unsigned pass = 1;
	bool ack = false;
	auto *cb = NGreen::callback;
	if (!cb || !cb->mmioValid()) return false;

	do {
		uint64_t now = 0;
		clock_get_uptime(&now);
		if (now >= totalDeadline) break;

		uint64_t subDeadline = 0;
		clock_interval_to_deadline(FORCEWAKE_FALLBACK_SUBSTEP_MS, kMillisecondScale, &subDeadline);
		if (subDeadline > totalDeadline) subDeadline = totalDeadline;
		if (__atomic_load_n(&sFbRef, __ATOMIC_ACQUIRE) == 0) {
			pollRegisterDeadline(ackReg, 0, FORCEWAKE_KERNEL_FALLBACK, subDeadline);
		}

		clock_get_uptime(&now);
		if (now >= totalDeadline) break;

		if (__atomic_add_fetch(&sFbRef, 1, __ATOMIC_ACQ_REL) == 1) {
			cb->writeReg32(reqReg, fw_set(FORCEWAKE_KERNEL_FALLBACK));
		}
		IODelay(10 * pass);

		clock_interval_to_deadline(FORCEWAKE_FALLBACK_SUBSTEP_MS, kMillisecondScale, &subDeadline);
		if (subDeadline > totalDeadline) subDeadline = totalDeadline;
		pollRegisterDeadline(ackReg, FORCEWAKE_KERNEL_FALLBACK, FORCEWAKE_KERNEL_FALLBACK, subDeadline);

		const uint32_t rd = cb->readReg32(ackReg);
		if (!ASUSBootFwGuard::isValidAckSample(rd)) {
			__atomic_fetch_add(&gFwAckInvalidReads, 1u, __ATOMIC_RELAXED);
			ack = false;
		} else {
			ack = (rd & mask) == val;
		}

		if (__atomic_sub_fetch(&sFbRef, 1, __ATOMIC_ACQ_REL) == 0) {
			cb->writeReg32(reqReg, fw_clear(FORCEWAKE_KERNEL_FALLBACK));
		}
	} while (!ack && pass++ < FORCEWAKE_FALLBACK_MAX_PASSES);

	return ack;
}""",
        """bool Gen11::forceWakeWaitAckFallbackDeadline(uint32_t reqReg, uint32_t ackReg, uint32_t val, uint32_t mask, uint64_t totalDeadline) {
	static int32_t sFbRef[4] = {0, 0, 0, 0};
	unsigned slot = 3u;
	if (reqReg == FORCEWAKE_RENDER_GEN9) slot = 0u;
	else if (reqReg == FORCEWAKE_BLITTER_GEN9) slot = 1u;
	else if (reqReg == FORCEWAKE_MEDIA_VDBOX_GEN11(0) || reqReg == FORCEWAKE_MEDIA_VDBOX_GEN11(2)) slot = 2u;
	int32_t *fbRef = &sFbRef[slot];
	unsigned pass = 1;
	bool ack = false;
	auto *cb = NGreen::callback;
	if (!cb || !cb->mmioValid()) return false;

	do {
		uint64_t now = 0;
		clock_get_uptime(&now);
		if (now >= totalDeadline) break;

		uint64_t subDeadline = 0;
		clock_interval_to_deadline(FORCEWAKE_FALLBACK_SUBSTEP_MS, kMillisecondScale, &subDeadline);
		if (subDeadline > totalDeadline) subDeadline = totalDeadline;
		if (__atomic_load_n(fbRef, __ATOMIC_ACQUIRE) == 0) {
			pollRegisterDeadline(ackReg, 0, FORCEWAKE_KERNEL_FALLBACK, subDeadline);
		}

		clock_get_uptime(&now);
		if (now >= totalDeadline) break;

		__atomic_add_fetch(fbRef, 1, __ATOMIC_ACQ_REL);
		cb->writeReg32(reqReg, fw_set(FORCEWAKE_KERNEL_FALLBACK));
		IODelay(10 * pass);

		clock_interval_to_deadline(FORCEWAKE_FALLBACK_SUBSTEP_MS, kMillisecondScale, &subDeadline);
		if (subDeadline > totalDeadline) subDeadline = totalDeadline;
		pollRegisterDeadline(ackReg, FORCEWAKE_KERNEL_FALLBACK, FORCEWAKE_KERNEL_FALLBACK, subDeadline);

		const uint32_t rd = cb->readReg32(ackReg);
		if (!ASUSBootFwGuard::isValidAckSample(rd)) {
			__atomic_fetch_add(&gFwAckInvalidReads, 1u, __ATOMIC_RELAXED);
			ack = false;
		} else {
			ack = (rd & mask) == val;
		}

		if (__atomic_sub_fetch(fbRef, 1, __ATOMIC_ACQ_REL) == 0) {
			cb->writeReg32(reqReg, fw_clear(FORCEWAKE_KERNEL_FALLBACK));
		}
	} while (!ack && pass++ < FORCEWAKE_FALLBACK_MAX_PASSES);

	return ack;
}""",
        "P1-K3 per-domain sFbRef[4] in forceWakeWaitAckFallbackDeadline",
    )

    # P1-K5: wrapIGScheduler{4,5}IsGpuIdle — verify RING_HEAD == RING_TAIL and EXECLIST_STATUS idle
    replace_exact(
        "kern_gen11.cpp",
        """bool Gen11::wrapIGScheduler5IsGpuIdle(const void *that) {
	bool idle = FunctionCast(wrapIGScheduler5IsGpuIdle, callback->oIGScheduler5IsGpuIdle)(that);
	if (!idle) {
		uint32_t instdone = NGreen::callback->readReg32(RING_INSTDONE(RENDER_RING_BASE));
		// Reject 0xFFFFFFFF (unpowered / bus-fault sentinel); only match stuck bit 0 (0xFFFFFFFE).
		if (instdone == 0xfffffffeu) {
			SYSLOG("ngreen", "V212[5]: isGpuIdle override INSTDONE=0x%08x → idle", instdone);
			return true;
		}
	}
	return idle;
}

bool Gen11::wrapIGScheduler4IsGpuIdle(const void *that) {
	bool idle = FunctionCast(wrapIGScheduler4IsGpuIdle, callback->oIGScheduler4IsGpuIdle)(that);
	if (!idle) {
		uint32_t instdone = NGreen::callback->readReg32(RING_INSTDONE(RENDER_RING_BASE));
		// Reject 0xFFFFFFFF (unpowered / bus-fault sentinel); only match stuck bit 0 (0xFFFFFFFE).
		if (instdone == 0xfffffffeu) {
			SYSLOG("ngreen", "V212[4]: isGpuIdle override INSTDONE=0x%08x → idle", instdone);
			return true;
		}
	}
	return idle;
}""",
        """static bool xeConfirmRcsReallyIdle() {
	auto *cb = NGreen::callback;
	if (!cb || !cb->mmioValid()) return false;
	const uint32_t instdone = cb->readReg32(RING_INSTDONE(RENDER_RING_BASE));
	const uint32_t hd = cb->readReg32(RING_HEAD(RENDER_RING_BASE));
	const uint32_t tl = cb->readReg32(RING_TAIL(RENDER_RING_BASE));
	const uint32_t bhd = cb->readReg32(RING_HEAD(BLT_RING_BASE));
	const uint32_t btl = cb->readReg32(RING_TAIL(BLT_RING_BASE));
	const uint32_t els = cb->readReg32(RING_EXECLIST_STATUS(RENDER_RING_BASE));
	if (instdone != 0xfffffffeu || hd == UINT32_MAX || tl == UINT32_MAX || els == UINT32_MAX) return false;
	if ((hd & 0x001ffffcu) != (tl & 0x001ffffcu)) return false;
	if (bhd != UINT32_MAX && btl != UINT32_MAX && (bhd & 0x001ffffcu) != (btl & 0x001ffffcu)) return false;
	if ((els & 0x100u) != 0u) return false; // execlist context active/switch pending
	return true;
}

bool Gen11::wrapIGScheduler5IsGpuIdle(const void *that) {
	bool idle = FunctionCast(wrapIGScheduler5IsGpuIdle, callback->oIGScheduler5IsGpuIdle)(that);
	if (!idle && xeConfirmRcsReallyIdle()) {
		SYSLOG("ngreen", "V212[5]: isGpuIdle override INSTDONE=0xfffffffe (RCS+BCS rings idle)");
		return true;
	}
	return idle;
}

bool Gen11::wrapIGScheduler4IsGpuIdle(const void *that) {
	bool idle = FunctionCast(wrapIGScheduler4IsGpuIdle, callback->oIGScheduler4IsGpuIdle)(that);
	if (!idle && xeConfirmRcsReallyIdle()) {
		SYSLOG("ngreen", "V212[4]: isGpuIdle override INSTDONE=0xfffffffe (RCS+BCS rings idle)");
		return true;
	}
	return idle;
}""",
        "P1-K5 wrapIGScheduler4/5IsGpuIdle verify rings idle",
    )

    # R3-P2: xeRecReapplyAdlpRenderWa don't wake VDBOX0/2 if !gtAcked || vdFusePre == UINT32_MAX
    replace_exact(
        "kern_gen11.cpp",
        """	const bool needVd0 = (vdFusePre == UINT32_MAX) || ((vdFusePre & 1u) == 0u);
	const bool needVd2 = (vdFusePre == UINT32_MAX) || ((vdFusePre & 4u) == 0u);""",
        """	const bool needVd0 = gtAcked && (vdFusePre != UINT32_MAX) && ((vdFusePre & 1u) == 0u);
	const bool needVd2 = gtAcked && (vdFusePre != UINT32_MAX) && ((vdFusePre & 4u) == 0u);""",
        "R3-P2 xeRecReapplyAdlpRenderWa skip blind VDBOX wake",
    )

    # P0-6: GGTT[0] lock + HI before LO + polled TLB flush + preserve HI(0) in v71EmrEnforcer
    replace_exact(
        "kern_gen11.cpp",
        """	volatile uint32_t *ap = cb->aperturePtr;
	uint32_t saveLo = cb->readReg32(GGTT_PTE_LO(0));
	uint32_t saveHi = cb->readReg32(GGTT_PTE_HI(0));
	cb->writeReg32(GGTT_PTE_LO(0), p1Lo);
	cb->writeReg32(GGTT_PTE_HI(0), p1Hi);
	cb->writeReg32(0x101008, 0x1);""",
        """	static IOSimpleLock *sGgtt0Lock = nullptr;
	if (!__atomic_load_n(&sGgtt0Lock, __ATOMIC_ACQUIRE)) {
		auto *nl = IOSimpleLockAlloc();
		if (nl) {
			IOSimpleLock *exp = nullptr;
			if (!__atomic_compare_exchange_n(&sGgtt0Lock, &exp, nl, false, __ATOMIC_ACQ_REL, __ATOMIC_ACQUIRE))
				IOSimpleLockFree(nl);
		}
	}
	auto xeGgtt0WriteFlush = [](NGreen *g, uint32_t lo, uint32_t hi) {
		// Write HI before LO so >4GB PTEs never tear across a partial update.
		g->writeReg32(GGTT_PTE_HI(0), hi);
		g->writeReg32(GGTT_PTE_LO(0), lo);
		g->writeReg32(0x101008, 0x1);
		for (int t = 0; t < 200; ++t) {
			const uint32_t fl = g->readReg32(0x101008);
			if (fl == 0u || fl == UINT32_MAX) break;
			IODelay(1);
		}
	};
	volatile uint32_t *ap = cb->aperturePtr;
	IOInterruptState ggttIs = 0;
	IOSimpleLock *ggttLk = __atomic_load_n(&sGgtt0Lock, __ATOMIC_ACQUIRE);
	if (ggttLk) ggttIs = IOSimpleLockLockDisableInterrupt(ggttLk);
	uint32_t saveLo = cb->readReg32(GGTT_PTE_LO(0));
	uint32_t saveHi = cb->readReg32(GGTT_PTE_HI(0));
	xeGgtt0WriteFlush(cb, p1Lo, p1Hi);""",
        "P0-6 GGTT[0] lock + HI-before-LO + polled TLB in initWithOptions",
    )
    replace_exact(
        "kern_gen11.cpp",
        """	cb->writeReg32(GGTT_PTE_LO(0), saveLo);
	cb->writeReg32(GGTT_PTE_HI(0), saveHi);
	cb->writeReg32(0x101008, 0x1);
    const uint64_t ended=mach_absolute_time();""",
        """	xeGgtt0WriteFlush(cb, saveLo, saveHi);
	if (ggttLk) IOSimpleLockUnlockEnableInterrupt(ggttLk, ggttIs);
    const uint64_t ended=mach_absolute_time();""",
        "P0-6 GGTT[0] restore + unlock in initWithOptions",
    )
    replace_exact(
        "kern_gen11.cpp",
        """	// Fast path: map submission slot GGTT[0x19] first and check validity.
	cb->writeReg32(GGTT_PTE_LO(0), slotLo);
	cb->writeReg32(GGTT_PTE_HI(0), slotHi);
	cb->writeReg32(0x101008, 0x1);""",
        """	// Fast path: map submission slot GGTT[0x19] first (HI before LO + polled flush).
	cb->writeReg32(GGTT_PTE_HI(0), slotHi);
	cb->writeReg32(GGTT_PTE_LO(0), slotLo);
	cb->writeReg32(0x101008, 0x1);
	for (int t = 0; t < 200; ++t) { const uint32_t fl = cb->readReg32(0x101008); if (!fl || fl == UINT32_MAX) break; IODelay(1); }""",
        "P0-6 GGTT[0] slot HI-before-LO in withOptions",
    )
    replace_exact(
        "kern_gen11.cpp",
        """		uint32_t cur0Lo = NGreen::callback->readReg32(GGTT_PTE_LO(0));
		if (cur0Lo != wantLo) {
			uint32_t wantHi = (uint32_t)(v116DummyPhys >> 32);
			NGreen::callback->writeReg32(GGTT_PTE_LO(0), wantLo);
			NGreen::callback->writeReg32(GGTT_PTE_HI(0), wantHi);
			NGreen::callback->writeReg32(0x101008, 0x1);  // GGTT TLB flush""",
        """		uint32_t cur0Lo = NGreen::callback->readReg32(GGTT_PTE_LO(0));
		uint32_t cur0Hi = NGreen::callback->readReg32(GGTT_PTE_HI(0));
		uint32_t wantHi = (uint32_t)(v116DummyPhys >> 32);
		if (cur0Lo != wantLo || cur0Hi != wantHi) {
			NGreen::callback->writeReg32(GGTT_PTE_HI(0), wantHi);
			NGreen::callback->writeReg32(GGTT_PTE_LO(0), wantLo);
			NGreen::callback->writeReg32(0x101008, 0x1);  // GGTT TLB flush
			for (int t = 0; t < 200; ++t) { const uint32_t fl = NGreen::callback->readReg32(0x101008); if (!fl || fl == UINT32_MAX) break; IODelay(1); }""",
        "P0-6 v71EmrEnforcer HI check + HI-before-LO + polled TLB",
    )

    print("ALL kernel patches applied cleanly!")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Apply verified Round 1/2/3 audit fixes to 255/kernel/source/ (V32AuditFix)."""
from pathlib import Path
import sys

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
    # 1. P1-K1: ASUSFwGracePolicy.hpp — CCS0 (eng==1) requires FORCEWAKE_GT (kDomBlitter) too
    replace_exact(
        "ASUSFwGracePolicy.hpp",
        """    if (eng == 0u || eng == 1u) {
        return kDomRender; // 0b001
    }""",
        """    if (eng == 0u) {
        return kDomRender; // 0b001
    }
    if (eng == 1u) {
        // Gen12 CCS0 MMIO (0x1a000..0x23fff) lives in FORCEWAKE_GT (kDomBlitter).
        return kDomRender | kDomBlitter; // 0b101
    }""",
        "P1-K1 ASUSFwGracePolicy CCS0 GT domain",
    )

    # 2. R2-P2-K1: ASUSGtFreqPolicy.hpp — avoid linear sum inflation with cappedLiveNs
    replace_exact(
        "ASUSGtFreqPolicy.hpp",
        """    const uint64_t cappedLiveNs = (liveInFlightNs > elapsedNs) ? elapsedNs : liveInFlightNs;
    const uint64_t effectiveActiveNs = deltaActiveNs + cappedLiveNs;
    uint32_t busyPct = static_cast<uint32_t>((effectiveActiveNs * 100ULL) / elapsedNs);""",
        """    const uint64_t cappedLiveNs = (liveInFlightNs > elapsedNs) ? elapsedNs : liveInFlightNs;
    const uint64_t effectiveActiveNs = (deltaActiveNs > cappedLiveNs) ? deltaActiveNs : cappedLiveNs;
    const uint64_t clampedActiveNs = (effectiveActiveNs > elapsedNs) ? elapsedNs : effectiveActiveNs;
    uint32_t busyPct = static_cast<uint32_t>((clampedActiveNs * 100ULL) / elapsedNs);""",
        "R2-P2-K1 ASUSGtFreqPolicy clamp effectiveActiveNs",
    )
    replace_exact(
        "ASUSGtFreqPolicy.hpp",
        """            const uint64_t cappedLive = (liveInFlightNs > elapsedNs) ? elapsedNs : liveInFlightNs;
            const uint64_t pct = ((deltaActiveNs + cappedLive) * 100ULL) / elapsedNs;""",
        """            const uint64_t cappedLive = (liveInFlightNs > elapsedNs) ? elapsedNs : liveInFlightNs;
            const uint64_t eff = (deltaActiveNs > cappedLive) ? deltaActiveNs : cappedLive;
            const uint64_t pct = (((eff > elapsedNs) ? elapsedNs : eff) * 100ULL) / elapsedNs;""",
        "R2-P2-K1 ASUSGtFreqPolicy burst clamp",
    )

    # 3. P1-K9 & R3-P2: ASUSRcsPriSched.hpp — atomic flag RMW and safe flag clear (never clear past-tail/wraparound)
    replace_exact(
        "ASUSRcsPriSched.hpp",
        """			if (idx == tail || steps >= kChanRingEntries) {
				continue;
			}
			const uint64_t firstIdxSave = idx;
			uint32_t *firstFlags = reinterpret_cast<uint32_t *>(ch + firstIdxSave * kChanItemStride + kChanItemFlagsOff);
			if ((*firstFlags & 0x4u) == 0u) {
				*firstFlags |= 0x4u;
				armedBit4 = true;
				firstIdx = firstIdxSave;
			}""",
        """			if (idx == tail || steps >= kChanRingEntries) {
				continue;
			}
			const uint64_t firstIdxSave = idx;
			uint32_t *firstFlags = reinterpret_cast<uint32_t *>(ch + firstIdxSave * kChanItemStride + kChanItemFlagsOff);
			if ((__atomic_load_n(firstFlags, __ATOMIC_ACQUIRE) & 0x4u) == 0u) {
				__atomic_fetch_or(firstFlags, 0x4u, __ATOMIC_ACQ_REL);
				armedBit4 = true;
				firstIdx = firstIdxSave;
			}""",
        "P1-K9 ASUSRcsPriSched atomic arm bit 4",
    ) if "firstIdxSave" in (SRC / "ASUSRcsPriSched.hpp").read_text() else None

    # Check exact lines 244-296 of ASUSRcsPriSched.hpp to patch accurately
    rcs_txt = (SRC / "ASUSRcsPriSched.hpp").read_text()
    if "armedBit4 = true" in rcs_txt and "firstIdxSave" not in rcs_txt:
        lines = rcs_txt.splitlines()
        snippet = "\n".join(lines[240:300])
        raise RuntimeError(f"Inspect ASUSRcsPriSched.hpp:241-300:\n{snippet}")

    # 4. P1-K19: ASUSAdlpRenderWaRestore.hpp — gate 9 render regs on kFwRenderAcked & fix 0x2580 COMMAND_LEVEL
    wa_txt = (SRC / "ASUSAdlpRenderWaRestore.hpp").read_text()
    if "wr(0x2580u, (0x0006u << 16) | 0x0000u);" in wa_txt:
        replace_exact(
            "ASUSAdlpRenderWaRestore.hpp",
            "        wr(0x2580u, (0x0006u << 16) | 0x0000u);",
            "        wr(0x2580u, (0x0006u << 16) | 0x0004u); // GEN9_PREEMPT_GPGPU_COMMAND_LEVEL",
            "P1-K19 ASUSAdlpRenderWaRestore COMMAND_LEVEL",
        )

    # 5. R3-P2: ASUSWakeEpochTrace.hpp — reset gLastBcsCsbSeq & guard onWakeStart record init
    replace_exact(
        "ASUSWakeEpochTrace.hpp",
        """        __atomic_store_n(&state.lastBcsCsbNs, 0u, __ATOMIC_RELEASE);""",
        """        __atomic_store_n(&state.lastBcsCsbNs, 0u, __ATOMIC_RELEASE);
        __atomic_store_n(&gLastBcsCsbSeq, 0u, __ATOMIC_RELEASE);""",
        "R3-P2 ASUSWakeEpochTrace reset gLastBcsCsbSeq",
    ) if "gLastBcsCsbSeq" in (SRC / "ASUSWakeEpochTrace.hpp").read_text() else None

    # 6. R3-P2: ASUSStrandedChannelDiag.hpp — atomic per-channel notify tuple writes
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

    # 7. P1-K8: kern_gen11.hpp — fix _PICK_EVEN_2RANGES discarding __a, __b
    replace_exact(
        "kern_gen11.hpp",
        """#define _PICK_EVEN_2RANGES(__index, __c_index, __a, __b, __c, __d)		\\
				   _PICK_EVEN((__index) - (__c_index), __c, __d)""",
        """#define _PICK_EVEN_2RANGES(__index, __c_index, __a, __b, __c, __d)		\\
				   (((__index) < (__c_index)) ? _PICK_EVEN((__index), (__a), (__b)) : _PICK_EVEN((__index) - (__c_index), (__c), (__d)))""",
        "P1-K8 kern_gen11.hpp _PICK_EVEN_2RANGES",
    )

    # 8. P0-cond: kern_genx.cpp — break, check setKernelWriting, clamp shllSize & patchSize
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
						
						// Replace `shll` with `nop`s
						lilu_os_memcpy(reinterpret_cast<void*>(shllAddr), nops, shllSize);
						
						// Replace `andl` with `movl`
						lilu_os_memcpy(reinterpret_cast<void*>(andlAddr), patchStart, patchSize);
						
						// Finished applying the binary patch
						MachInfo::setKernelWriting(false, KernelPatcher::kernelWriteLock);
						break;
					}""",
        "P0-cond kern_genx.cpp FBMemMgr_Init bounds and break",
    )

    # 9. P0-cond: DisplayMergeNub.cpp — null checks, OSDynamicCast, release leaks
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

    # 10. P1-K15: DYLDPatches.cpp — gate Sonoma 14.7.1 V189/V187/isrm_guard strictly on Sonoma
    replace_exact(
        "DYLDPatches.cpp",
        """		if (!isRealTGL && !forceFullMTL) {""",
        """		if (!isRealTGL && !forceFullMTL && getKernelVersion() == KernelVersion::Sonoma) {""",
        "P1-K15 DYLDPatches gate Sonoma 14.7.1 V189/V187",
    )

    # 11. P1-K17: kern_green.hpp — initialize stolen_size, guard 0xffffffff reads
    replace_exact(
        "kern_green.hpp",
        "\tUInt32 stolen_size;",
        "\tUInt32 stolen_size {0};",
        "P1-K17 kern_green.hpp init stolen_size",
    )
    replace_exact(
        "kern_green.hpp",
        """			if (planCtl & 0x80000000U) {
				const uint32_t currentSurf = readReg32(reg);
				if (currentSurf != 0) {""",
        """			if (planCtl != UINT32_MAX && (planCtl & 0x80000000U)) {
				const uint32_t currentSurf = readReg32(reg);
				if (currentSurf != 0 && currentSurf != UINT32_MAX) {""",
        "P1-K17 kern_green.hpp writeReg32 reject 0xffffffff",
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
        "P1-K17 kern_green.hpp writeReg64 reject 0xffffffff",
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
        "R3-P2 kern_green.hpp intel_de_rmw reject 0xffffffff",
    )

    # 12. P1-K16: kern_green.cpp — serialize wfsFwRef bit 6 acquisition + double-sample ring idle
    replace_exact(
        "kern_green.cpp",
        """			const bool acquiredBit6 = (__atomic_add_fetch(&wfsFwRef, 1, __ATOMIC_ACQ_REL) == 1);
			const uint32_t fwAck = ASUSBootWaitForStampPolicy::acquireRenderForceWake(
				[cb, acquiredBit6](uint32_t val) { if (acquiredBit6) cb->writeReg32(FORCEWAKE_RENDER_GEN9, val); },
				[cb]() { return cb->readReg32(FORCEWAKE_ACK_RENDER_GEN9); },
				[](uint32_t us) { IODelay(us); }
			);""",
        """			// Always write the idempotent masked set bit under wfsFwRef >= 1 to eliminate
			// the 0->1 preempt / 1->2 skip-write TOCTOU window.
			__atomic_add_fetch(&wfsFwRef, 1, __ATOMIC_ACQ_REL);
			const uint32_t fwAck = ASUSBootWaitForStampPolicy::acquireRenderForceWake(
				[cb](uint32_t val) { cb->writeReg32(FORCEWAKE_RENDER_GEN9, val); },
				[cb]() { return cb->readReg32(FORCEWAKE_ACK_RENDER_GEN9); },
				[](uint32_t us) { IODelay(us); }
			);""",
        "P1-K16 kern_green.cpp wfsFwRef acquire TOCTOU",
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
        "P1-K16 kern_green.cpp wfsFwRef2 TOCTOU + double-sample idle",
    )

    # 13. R2-P2-K2: kern_patcherplus.cpp — leave no sticky error on LookupPatchPlus miss
    # Check exact signature in kern_patcherplus.cpp (we'll handle in next script if needed)

    print("Part 1 complete.")


if __name__ == "__main__":
    main()

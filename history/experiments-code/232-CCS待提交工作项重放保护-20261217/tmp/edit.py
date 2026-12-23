from pathlib import Path
p=Path('source/ASUSResetPendingReplay.hpp')
s=p.read_text().replace('struct PreResetState {','''// IGHwCsWorkItem5, 32 bytes (38cf7..38d28). Track the entire value, not
// just its address. +10 is the reclaim endpoint (3be10, 3ca1b), +18 the
// stamp used by processGPUReset (3a42f), +1c contains replay flags (3a475).
struct CcsItem {
    uint64_t context;
    uint32_t tail, detail;
    uint64_t endpoint;
    uint32_t stamp, flags;
};
static_assert(sizeof(CcsItem) == 32, "IGHwCsWorkItem5 layout");

struct PreResetState {''')
s=s.replace('    uint32_t pendingTail;','''    uint32_t pendingTail;
    uint64_t ccsProgress;
    CcsItem ccsItem;''')
s=s.replace('static inline bool shouldResubmit(const State &s) {','''// Only for the optional extra CCS submission, never Apple's own replay.
// The CSB cursor itself resets to 7 in processGPUReset. Progress must not
// advance. Both snapshots must have a sole pending EL0 with readable data.
static inline bool sameCcsPending(const PreResetState &a, const PreResetState &b) {
    if (!shouldAllowPostResetResubmit(a, b.currentBank) ||
        !shouldAllowPostResetResubmit(b, b.currentBank) ||
        !a.streamer || a.streamer != b.streamer || a.pendingWorkItem != b.pendingWorkItem ||
        !a.pendingCtx || a.pendingCtx != b.pendingCtx || a.pendingTail != b.pendingTail ||
        a.ccsProgress != b.ccsProgress) return false;
    const auto &x = a.ccsItem;
    const auto &y = b.ccsItem;
    return x.context == a.pendingCtx && x.context == y.context &&
        x.tail == a.pendingTail && x.tail == y.tail && x.detail == y.detail &&
        x.endpoint == y.endpoint && x.stamp == y.stamp && x.flags == y.flags;
}

static inline bool shouldResubmit(const State &s) {''')
p.write_text(s)
p=Path('source/kern_gen11.cpp')
s=p.read_text()
def sub(a,b):
 global s
 assert s.count(a)==1,a
 s=s.replace(a,b)
sub('''    if (ASUSResetPendingReplay::shouldAllowPostResetResubmit(pre, curBank) &&
        (!ASUSUiTimeoutDiag::read(pre.pendingWorkItem, 0, pre.pendingCtx) || !pre.pendingCtx ||
         !ASUSUiTimeoutDiag::read(pre.pendingWorkItem, 8, pre.pendingTail))) pre.valid = false;''','''    if (!ASUSResetPendingReplay::shouldAllowPostResetResubmit(pre, curBank)) return pre;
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
               !ASUSUiTimeoutDiag::read(pre.pendingWorkItem, 8, pre.pendingTail)) pre.valid = false;''')
sub('''		uint32_t ringTail;
	};
	auto sampleCcs''','''	};
	auto sampleCcs''')
sub('''		    ASUSUiTimeoutDiag::read(cs, 0x1c04, v.csbHead) &&
		    ASUSUiTimeoutDiag::read(st1.pendingWorkItem, 0x08, v.ringTail)) return true;''','''		    ASUSUiTimeoutDiag::read(cs, 0x1c04, v.csbHead)) return true;''')
sub('''	uint8_t curForceRestore = 0;''','''    if (engine == 1u && !ASUSResetPendingReplay::sameCcsPending(pre, xeRecCapturePreReset(acc, engine))) {
        __atomic_fetch_add(&gRecCcsItemSkips, 1u, __ATOMIC_RELAXED);
        return false;
    }
	uint8_t curForceRestore = 0;''')
sub('''		const bool moved = firstCcs.progress != lastCcs.progress || firstCcs.csbHead != lastCcs.csbHead;
		const bool changed = st1.slots[1] != st2.slots[1] || st1.slots[3] != st2.slots[3] ||
		    ((firstCcs.ringTail ^ lastCcs.ringTail) & ASUSCsbSemWaitFix::kRingOffsetMask) != 0;''','''        // 3a3a9 always resets the head to 7, even on the 3a3c8 early exit.
        const bool moved = firstCcs.progress != pre.ccsProgress || lastCcs.progress != pre.ccsProgress ||
            firstCcs.csbHead != 7u || lastCcs.csbHead != 7u;
        const bool changed = !ASUSResetPendingReplay::sameCcsPending(pre, xeRecCapturePreReset(acc, engine));''')
sub('''	const bool ownResubmitted = ret && gdrst && xeRecResubmitPendingIfDropped(acc, (uint32_t)own, preOwn);''','''    const bool ownResubmitted = ret && gdrst && (own != 1 || confirmedReset) &&
        xeRecResubmitPendingIfDropped(acc, (uint32_t)own, preOwn);''')
sub('''			if (preShared.valid && preShared.streamer == preSib.streamer &&''','''            // Only the optional sibling CCS replay requires this identity
            // and HWS proof. The native callback above remains unconditional.
            const bool ccsQualified = sib != 1 ||
                ((ccsReadback == ASUSCcsRestoreCheck::Match || ccsReadback == ASUSCcsRestoreCheck::Delayed ||
                  ccsReadback == ASUSCcsRestoreCheck::Repaired) &&
                 ASUSResetPendingReplay::sameCcsPending(preShared, preSib));
            if (ccsQualified && preShared.valid && preShared.streamer == preSib.streamer &&''')
p.write_text(s)
p=Path('source/ASUSUiTimeoutInstall.hpp')
s=p.read_text().replace('ui-timeout-v9bf3-ccs2','ui-timeout-v9bf3-ccs3')
p.write_text(s)

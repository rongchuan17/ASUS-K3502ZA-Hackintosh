"""Independent v9be2 candidate. No EFI, install, module-load or system-setting actions."""
from history import *
import shutil,difflib
lab=r/'候选/kernel-replay36'
def tree(d):return {str(p.relative_to(d)):sha(p) for p in d.rglob('*') if p.is_file()}
def sub(s,k,v):must(s.count(k)==1,k);return s.replace(k,v)
def setup():
 must(tree(be/'source')==json.loads((be/'candidate-build/source-manifest-after.json').read_text()),'reference')
 must(not lab.exists(),'preserve previous work')
 shutil.copytree(be/'source',lab/'source')
 (lab/'build.py').write_text(sub((be/'build.py').read_text(),'NootedGreenK3502ZAV9be2Flow.kext','NootedGreenK3502ZAReplay36.kext'))
 f=lab/'source/kern_gen11.cpp';s=f.read_text()
 s=sub(s,'v9be2-rcs-bounded-restore','v9be2-ccs-replay36')
 s=sub(s,'static volatile uint32_t gRecUnknownSkips =', '''// Recovery-path counters only. A returned submit call does not certify a fence.
static uint32_t gRecCcsMotionSkips = 0, gRecCcsItemSkips = 0, gRecCcsSampleFailures = 0, gRecCcsExtraCalls = 0;
static volatile uint32_t gRecUnknownSkips =''')
 p='			pub32("xe-rec-pend-unstable-skips",'
 s=sub(s,p,'''			pub32("xe-rec-ccs-motion-skips", __atomic_load_n(&gRecCcsMotionSkips, __ATOMIC_RELAXED));
			pub32("xe-rec-ccs-item-skips", __atomic_load_n(&gRecCcsItemSkips, __ATOMIC_RELAXED));
			pub32("xe-rec-ccs-sample-fail", __atomic_load_n(&gRecCcsSampleFailures, __ATOMIC_RELAXED));
			pub32("xe-rec-ccs-extra-calls", __atomic_load_n(&gRecCcsExtraCalls, __ATOMIC_RELAXED));
'''+p)
 p='	uint8_t curForceRestore = 0;'
 s=sub(s,p,'''	// CCS only. Do not modify a pending context if its item or streamer moved
	// during the original two-read gate. No additional slot or retry is issued.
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
	if (engine == 1 && st1Eligible && !sampleCcs(firstCcs)) return false;
'''+p)
 p='	// Match native processGPUReset (0x3a4bd + 0x3a526):'
 s=sub(s,p,'''	if (engine == 1) {
		if (!sampleCcs(lastCcs)) return false;
		const bool moved = firstCcs.progress != lastCcs.progress || firstCcs.csbHead != lastCcs.csbHead;
		const bool changed = st1.slots[1] != st2.slots[1] || st1.slots[3] != st2.slots[3] ||
		    ((firstCcs.ringTail ^ lastCcs.ringTail) & ASUSCsbSemWaitFix::kRingOffsetMask) != 0;
		if (moved || changed) {
			if (moved) __atomic_fetch_add(&gRecCcsMotionSkips, 1u, __ATOMIC_RELAXED);
			if (changed) __atomic_fetch_add(&gRecCcsItemSkips, 1u, __ATOMIC_RELAXED);
			__atomic_fetch_add(&gRecPendUnstableSkips, 1u, __ATOMIC_RELAXED);
			return false;
		}
	}
'''+p)
 p='	__atomic_fetch_add(&gRecPendResubmits, 1u, __ATOMIC_RELAXED);'
 s=sub(s,p,'''	if (engine == 1) __atomic_fetch_add(&gRecCcsExtraCalls, 1u, __ATOMIC_RELAXED);
'''+p)
 f.write_text(s)
 (lab/'changes.diff').write_text(''.join(difflib.unified_diff((be/'source'/f.name).read_text().splitlines(True),s.splitlines(True),fromfile='a/'+f.name,tofile='b/'+f.name)))
if __name__=='__main__':setup()

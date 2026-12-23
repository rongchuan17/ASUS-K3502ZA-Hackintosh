from pathlib import Path
import difflib
root=Path(__file__).resolve().parents[1]
src=next((root.parent/'07-增量诊断').glob('20261214-v9bc-审计20*/kernel-v9bc'))
dst=root/'候选/kernel-v9be'
patch=[]
def read(name):return (src/name).read_text()
def save(name,s):
 orig=read(name)
 (dst/name).write_text(s)
 patch.extend(difflib.unified_diff(orig.splitlines(True),s.splitlines(True),fromfile='a/'+name,tofile='b/'+name))
def change(s,a,b):
 if s.count(a)!=1:raise RuntimeError((s.count(a),a))
 return s.replace(a,b)
n='source/ASUSRcsPriSched.hpp'
s=read(n)
i=s.index('\tuint8_t bestPri =',s.index('static inline uint64_t pickNextPriorityBit'))
j=s.index('\n\treturn pick;',i)
s=s[:i]+'''	// Read each priority once. Scan ties in cyclic cursor order. Zero has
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
	if (outPromoted) *outPromoted = pick != rrPick;'''+s[j:]
save(n,s)
n='source/ASUSBcsTrace.hpp'
s=change(read(n),'    void append(','''    bool full() const { return __atomic_load_n(&next, __ATOMIC_RELAXED) >= Capacity; }
    void append(''')
save(n,s)
n='source/ASUSBcsImageTrace.hpp'
s=change(read(n),'    Record *reserve() {','''    bool full() const { return __atomic_load_n(&next, __ATOMIC_RELAXED) >= 16u; }
    Record *reserve() {''')
save(n,s)
n='source/kern_gen11.cpp'
s=change(read(n),'v9bc-vdboxwa-postcb-ambdiag','v9be-rr1-fwstat-bounded')
for label in ('Submit','Csb'):
 s=change(s,'__atomic_load_n(&gAsusBcs'+label+'Frozen,__ATOMIC_ACQUIRE)) return;\n    uint64_t now=', '__atomic_load_n(&gAsusBcs'+label+'Frozen,__ATOMIC_ACQUIRE) || gAsusBcs'+label+'.full()) return;\n    uint64_t now=')
s=change(s,'    if (ring) gAsusBcsRing.append', '    if (ring) gAsusBcsRing.append')
s=change(s,'    uint64_t now=0; absolutetime_to_nanoseconds(mach_absolute_time(), &now);\n    if (ring)', '    if (ring ? gAsusBcsRing.full() : gAsusBcsLife.full()) return;\n    uint64_t now=0; absolutetime_to_nanoseconds(mach_absolute_time(), &now);\n    if (ring)')
s=change(s,'static void asusBcsImageSlots(void *that,uint32_t phase) {','''static void asusBcsImageSlots(void *that,uint32_t phase) {
    // Boot images are append-only. Never inspect slots once all 16 are reserved.
    if (gAsusBcsImages.full()) return;''')
s=change(s,'static volatile uint32_t gCsStateStarted = 0;', '''static volatile uint32_t gCsStateStarted = 0;
// Only xeCsStateWorker consumes the legacy EV/CSB rings. Keep the independent
// wake, BCS, reset and timeout streams live after the final worker tick.
static uint32_t gLegacyTraceDone = 0;
static inline bool xeLegacyTraceLive() {
    return !__atomic_load_n(&gLegacyTraceDone, __ATOMIC_ACQUIRE);
}''')
s=change(s,'thread_call_enter_delayed(gCsStateTc, deadline);\n\t}', '''thread_call_enter_delayed(gCsStateTc, deadline);
	} else if (tick >= 2400) {
		__atomic_store_n(&gLegacyTraceDone, 1u, __ATOMIC_RELEASE);
	}''')
s=change(s,'if (gCsStateTc && __atomic_exchange_n(&gCsStateStarted','if (gCsStateTc && !__atomic_load_n(&gCsStateStarted, __ATOMIC_RELAXED) &&\n        __atomic_exchange_n(&gCsStateStarted')
s=change(s,'\tuint32_t k = __atomic_fetch_add(&gCsbN,','\tif (!xeLegacyTraceLive()) return r;\n\tuint32_t k = __atomic_fetch_add(&gCsbN,')
s=change(s,'\tuint32_t k = __atomic_fetch_add(&gEvN,','\tif (!xeLegacyTraceLive()) return;\n\tuint32_t k = __atomic_fetch_add(&gEvN,')
s=change(s,'static void xeFwGraceSyncAtomicStats() {','''// Called under gFwGraceLock. Begin changes only hits/misses and activeSubmitters.
// For the common nonzero-grace end with an armed timer, activeSubmitters is
// the only published counter changed. Every other transition uses full sync.
static inline void xeFwGracePublishBegin(bool miss) {
    if (miss) __atomic_store_n(&gXeFwGraceMisses, gFwGraceState.misses, __ATOMIC_RELAXED);
    else __atomic_store_n(&gXeFwGraceHits, gFwGraceState.hits, __ATOMIC_RELAXED);
    __atomic_store_n(&gXeFwActiveSubmitters, gFwGraceState.activeSubmitters, __ATOMIC_RELAXED);
}
static void xeFwGraceSyncAtomicStats() {''')
s=change(s,'&needWake, &fwTok);\n\t\t\txeFwGraceSyncAtomicStats();','&needWake, &fwTok);\n\t\t\txeFwGracePublishBegin(needWake != 0u);')
s=change(s,'&dropNow, &armDeadlineNs);\n\t\txeFwGraceSyncAtomicStats();','''&dropNow, &armDeadlineNs);
		if (endGraceNs != 0 && !dropNow && !armDeadlineNs)
			__atomic_store_n(&gXeFwActiveSubmitters, gFwGraceState.activeSubmitters, __ATOMIC_RELAXED);
		else
			xeFwGraceSyncAtomicStats();''')
save(n,s)
n='build.py'
s=read(n).replace('V9bcFullFix','V9beFlow').replace('v9bc full-stack systematic fix','v9be scheduling and diagnostic efficiency')
s=s.replace('if BUILD.exists():\n    shutil.rmtree(BUILD)','if BUILD.exists():\n    raise FileExistsError("Preserve existing builds in a separate directory first")')
save(n,s)
s=read('verify_v9bc_host.py').replace('v9bc-vdboxwa-postcb-ambdiag','v9be-rr1-fwstat-bounded').replace('kernel-v9bc','kernel-v9be').replace('verify_v9bc_host.json','verify_v9be_host.json').replace('V9BC OFFLINE','V9BE OFFLINE').replace('assert "asusWillShutdown" not in nm_out','assert "asusWillShutdown" not in nm_out\nassert "v9bc-vdboxwa-postcb-ambdiag" not in strings_out')
(dst/'verify_v9be_host.py').write_text(s)
(dst/'v9bc-to-v9be.diff').write_text(''.join(patch))

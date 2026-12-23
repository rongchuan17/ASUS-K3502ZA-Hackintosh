//  XE-PM: CPU performance and idle power profile for hybrid Alder Lake / Raptor Lake (and Tiger Lake) under XCPM.
//  Opt-in with -ngreenpm. Everything is applied 20 s after the patcher loads (system up), re-checked at 60 s.
//
//  1. HWP units (hybrid P-cores). XCPM writes IA32_HWP_REQUEST (0x774) max/desired in 100 MHz ratio units (max = the
//     TURBO_RATIO_LIMIT value, 50 on an i7-1360P). On hybrid P-cores one HWP performance unit is ~78.7 MHz (Linux
//     intel_pstate hybrid scaling factor 78741; HWP_CAPABILITIES highest = 64 for 5.0 GHz), so max 50 caps them at
//     ~3.9 GHz. The static XCPM routine at _xcpm_enable_pstate_ctrs+0x1190 (macOS 26.7.1 25G241) takes the target
//     multiplier and writes the local CPU's request; it is routed, and after Apple's write the request is rescaled on
//     cores whose highest perf exceeds the requested max (max -> highest, desired -> desired * highest / max). The
//     route is installed only after the prologue and the write site match byte for byte.
//  2. EPP. XCPM's frequency vector asks EPP 0x80. On ADL/RPL mobile parts that clips one-core turbo (Intel, Linux 5.17
//     intel_pstate: EPP <= 102 needed). The profile writes EPP 0 (ngreenpmepp=N to choose, sysctl debug.xepm.epp).
//  3. Energy-efficient turbo off (MSR_POWER_CTL 0x1FC bit 19).
//  4. XCPM idle table (_xcpm_cstate_table): for the spoofed CPU it has C8 (0x40) and C10 (0x60) disabled and C3 (0x10,
//     not an ADL/RPL/TGL state) enabled, so cores stop at C6 or fall back to C1. C8/C10 are enabled and C3 disabled,
//     only if the three entries carry exactly those hints.
//  5. D3hot for PCI functions macOS has no driver for (IPU camera, GNA, ISH, DPTF participant, Thunderbolt/USB4 DMA),
//     by device id, only when nothing is attached (or only a client that never matched).
//  6. Optional sustained power limit: ngreenpm=W (profile + PL1) or ngreenpmpl1=W writes PL1 in the MCHBAR RAPL register (0x59A0; the MSR 0x610 PL1
//     is already higher on these machines and the lower of the two applies). Left alone without the boot-arg. On the
//     XPS 13 Plus, 22 W gave +23 % on a 45 s all-core load at ~85 C; 25 W and 28 W reached 93-94 C and ran slower.
//  Measured on a Dell XPS 13 Plus 9320 (i7-1360P): Geekbench 7 single-core 1269 -> 1697, multi-core 5859 -> 6148,
//  one-thread clock 3.3 -> 4.3-4.85 GHz, idle package ~4.6 -> ~3.3 W.
#include <Headers/kern_api.hpp>
#include <Headers/kern_patcher.hpp>
#include <IOKit/IOLib.h>
#include <IOKit/IOMemoryDescriptor.h>
#include <IOKit/pci/IOPCIDevice.h>
#include <kern/thread_call.h>
#include <i386/machine_routines.h>
#include <sys/sysctl.h>
#include "ASUSCsbSemWaitFix.hpp"
#include "ASUSHwpPolicy.hpp"

extern "C" void mp_rendezvous_no_intrs(void (*fn)(void *), void *arg);
extern "C" int cpu_number(void);

static inline uint64_t xpRdmsr(uint32_t m) { uint32_t lo, hi; asm volatile("rdmsr" : "=a"(lo), "=d"(hi) : "c"(m)); return ((uint64_t)hi << 32) | lo; }
static inline void xpWrmsr(uint32_t m, uint64_t v) { asm volatile("wrmsr" : : "c"(m), "a"((uint32_t)v), "d"((uint32_t)(v >> 32))); }

static bool gXpOn = false;
static int gXpHwp = 0, gXpEpp = -1;                 // sysctl debug.xepm.hwp / .epp (root)
static int gXpHwpAuto = 1;                          // sysctl debug.xepm.hwp_auto (1 = all-core autonomous HWP Desired=0)
static uint32_t gXpHwpSyncs = 0;                    // all-core mp_rendezvous HWP sync count
static int gXpEet = 0, gXpCst = 0, gXpD3 = 0, gXpRoute = 0;   // status
static mach_vm_address_t gXpOrgSetMult = 0, gXpCstPtr = 0;
static thread_call_t gXpWakeTc = nullptr;
static bool gXpCstWant = true;   // ngreenpmcst=0 keeps XCPM's idle table (coil whine from deep C-state transitions)
static bool gXpD3Want = false;   // K3502ZA: default off so TDM0/TDM1/PME do not trigger GPE 0x6d/0x70 instant wake; opt-in with ngreenpmd3=1

// ─── 1/2: XCPM HWP request ───────────────────────────────────────────────────────────────────────────────────────
// IA32_PM_ENABLE (0x770) bit 0 is write-once sticky until reset, and IA32_HWP_CAPABILITIES (0x771)
// low 32 bits (Highest [7:0], Lowest [31:24]) are static per logical CPU. Caching both avoids
// serializing rdmsrs on every XCPM request.
static uint32_t gXpPmEnabledCached = 0;
static uint32_t gXpCpuCap[32] = {};

static inline bool xpPmEnabled() {
	if (__atomic_load_n(&gXpPmEnabledCached, __ATOMIC_RELAXED)) return true;
	if (xpRdmsr(0x770) & 1ULL) {
		__atomic_store_n(&gXpPmEnabledCached, 1u, __ATOMIC_RELAXED);
		return true;
	}
	return false;
}

static inline uint32_t xpReadCapCached(int c) {
	if (c >= 0 && c < 32) {
		uint32_t cap = __atomic_load_n(&gXpCpuCap[c], __ATOMIC_RELAXED);
		if (!cap) {
			cap = static_cast<uint32_t>(xpRdmsr(0x771) & 0xffffffffULL);
			if (cap) __atomic_store_n(&gXpCpuCap[c], cap, __ATOMIC_RELAXED);
		}
		return cap;
	}
	return static_cast<uint32_t>(xpRdmsr(0x771) & 0xffffffffULL);
}

static void xpHwpSyncOne(void *) {
	if (!(xpRdmsr(0x770) & 1ULL)) return;
	const int c = cpu_number();
	const uint32_t cap = xpReadCapCached(c);
	const uint64_t v = xpRdmsr(0x774);
	const int epp = __atomic_load_n(&gXpEpp, __ATOMIC_RELAXED);
	const uint64_t nv = ASUSHwpPolicy::computeRequest(v, cap, epp, true);
	if (nv != v) xpWrmsr(0x774, nv);
}

static void xpSyncAllHwp() {
	if (!__atomic_load_n(&gXpHwp, __ATOMIC_RELAXED) || !__atomic_load_n(&gXpHwpAuto, __ATOMIC_RELAXED)) return;
	if (!xpPmEnabled()) return;
	mp_rendezvous_no_intrs(xpHwpSyncOne, nullptr);
	__atomic_add_fetch(&gXpHwpSyncs, 1u, __ATOMIC_RELAXED);
}

static uint64_t xpSetMult(uint64_t mult, uint64_t a1, uint64_t a2, uint64_t a3) {   // only edi is used by Apple
	mach_vm_address_t org = __atomic_load_n(&gXpOrgSetMult, __ATOMIC_ACQUIRE);
	if (!org) {
		for (int spin = 0; spin < 1000 && !org; ++spin) {
			__asm__ volatile("pause" ::: "memory");
			org = __atomic_load_n(&gXpOrgSetMult, __ATOMIC_ACQUIRE);
		}
		if (!org) return 0;
	}
	const uint64_t r = FunctionCast(xpSetMult, org)(mult, a1, a2, a3);
	// XCPM calls this before it enables HWP; the HWP MSRs #GP until IA32_PM_ENABLE bit 0 is set.
	if (__atomic_load_n(&gXpHwp, __ATOMIC_RELAXED) && xpPmEnabled()) {
		// Disable local interrupts (prevents preemption/migration) using KPI-exported ml_set_interrupts_enabled.
		const boolean_t prevInt = ml_set_interrupts_enabled(false);
		const uint64_t v = xpRdmsr(0x774);
		if (!(v & ASUSHwpPolicy::kPackageControlBit)) {   // package control: leave it alone
			const uint32_t cap = xpReadCapCached(cpu_number());
			const int epp = __atomic_load_n(&gXpEpp, __ATOMIC_RELAXED);
			const bool autoOn = __atomic_load_n(&gXpHwpAuto, __ATOMIC_RELAXED) != 0;
			const uint64_t nv = ASUSHwpPolicy::computeRequest(v, cap, epp, autoOn);
			if (nv != v) xpWrmsr(0x774, nv);
		}
		ml_set_interrupts_enabled(prevInt);
	}
	return r;
}

// ─── 3: energy-efficient turbo ───────────────────────────────────────────────────────────────────────────────────
static void xpEetOne(void *) {
	const uint64_t v = xpRdmsr(0x1FC);
	if (!(v & (1ULL << 19))) xpWrmsr(0x1FC, v | (1ULL << 19));
}

// ─── 4: XCPM idle table ──────────────────────────────────────────────────────────────────────────────────────────
// on = C8/C10 enabled, C3 disabled; !on = XCPM's own table back. Returns 1 (fix on), 0 (stock), 2-4 errors.
static int xpCstSet(bool on) {
	uint8_t *tab = gXpCstPtr ? *reinterpret_cast<uint8_t **>(gXpCstPtr) : nullptr;
	if (!tab) return 2;
	auto hint = [&](int i) { return *reinterpret_cast<volatile uint32_t *>(tab + i * 24 + 4); };
	auto en = [&](int i) { return reinterpret_cast<volatile uint32_t *>(tab + i * 24 + 8); };
	if (hint(0) != 0x60 || hint(2) != 0x40 || hint(6) != 0x10) return 3;
	const uint32_t want = on ? 1 : 0;
	if (*en(0) == want && *en(2) == want && *en(6) == !want) return on ? 1 : 0;
	if (MachInfo::setKernelWriting(true, KernelPatcher::kernelWriteLock) != KERN_SUCCESS) return 4;
	*en(0) = want; *en(2) = want; *en(6) = !want;
	MachInfo::setKernelWriting(false, KernelPatcher::kernelWriteLock);
	return on ? 1 : 0;
}
static int xpCstFix() { return xpCstSet(gXpCstWant); }

// ─── 5: D3hot for driverless functions ───────────────────────────────────────────────────────────────────────────
static int xpD3() {
	static const uint16_t ids[] = {
		0xa75d, 0x465d, 0x9a19,           // IPU6 camera (RPL-P, ADL-P, TGL)
		0xa74f, 0x464f, 0x9a11,           // GNA
		0x51fc, 0x54fc, 0xa0fc,           // ISH (ADP-P, ADP-N, TGP-LP)
		0xa71d, 0x461d, 0x9a03,           // DPTF processor participant
		0xa73e, 0xa76d, 0x463e, 0x466d, 0x9a1b, 0x9a1d,   // Thunderbolt 4 / USB4 DMA (macOS has no host driver here)
	};
	int n = 0;
	OSIterator *it = IOService::getMatchingServices(IOService::serviceMatching("IOPCIDevice"));
	if (!it) return 0;
	while (auto *o = it->getNextObject()) {
		auto *d = OSDynamicCast(IOPCIDevice, o);
		if (!d) continue;
		if (IOService *cl = d->getClient())   // e.g. a USBToolBox instance on the TBT DMA that never matched
			if (cl->getState() & (kIOServiceMatchedState | kIOServiceRegisteredState)) continue;
		const uint32_t id = d->configRead32(0);
		if ((id & 0xffff) != 0x8086) continue;
		bool want = false;
		for (uint16_t w : ids) if (w == (id >> 16)) want = true;
		uint8_t pm = 0;
		if (!want || !d->findPCICapability(kIOPCIPowerManagementCapability, &pm) || !pm) continue;
		const uint16_t cs = d->configRead16(pm + 4);
		if ((cs & 3) != 3) { d->configWrite16(pm + 4, (uint16_t)(cs | 3)); n++; }
	}
	it->release();
	return n;
}

// ─── 6: MCHBAR PL1 ───────────────────────────────────────────────────────────────────────────────────────────────
static int gXpPl1 = 0, gXpPl1Set = 0;   // requested watts, written value (1/8 W units) read back
static void xpPl1() {
	if (gXpPl1 <= 0) return;
	uint64_t mch = 0;
	OSIterator *it = IOService::getMatchingServices(IOService::serviceMatching("IOPCIDevice"));
	if (!it) return;
	while (auto *o = it->getNextObject()) {
		auto *d = OSDynamicCast(IOPCIDevice, o);
		if (d && !d->getBusNumber() && !d->getDeviceNumber() && !d->getFunctionNumber()) {
			const uint64_t v = ((uint64_t)d->configRead32(0x4C) << 32) | d->configRead32(0x48);
			if (v & 1) mch = v & 0x7FFFFE0000ULL;
			break;
		}
	}
	it->release();
	if (!mch) return;
	const uint32_t unit = (uint32_t)(xpRdmsr(0x606) & 0xF);   // power unit 1/2^n W (3 -> 1/8 W)
	IOMemoryDescriptor *md = IOMemoryDescriptor::withPhysicalAddress(mch + 0x5000, 0x1000, kIODirectionInOut);
	if (!md) return;
	if (IOMemoryMap *mm = md->createMappingInTask(kernel_task, 0, kIOMapAnywhere | kIOMapInhibitCache)) {
		auto *lo = reinterpret_cast<volatile uint32_t *>(mm->getVirtualAddress() + 0x9A0);
		auto *hi = reinterpret_cast<volatile uint32_t *>(mm->getVirtualAddress() + 0x9A4);
		if (!(*hi & 0x80000000U)) {   // lock bit 63
			const uint32_t want = (uint32_t)gXpPl1 << unit;
			if (want && want <= 0x7FFF && (*lo & 0x7FFF) != want) *lo = (*lo & ~0x7FFFU) | want | 0x8000U;   // + enable
			gXpPl1Set = (int)(*lo & 0x7FFF);
		} else gXpPl1Set = -1;
		mm->release();
	}
	md->release();
}

static void xpApply(thread_call_param_t, thread_call_param_t) {
	xpPl1();
	gXpCst = xpCstFix();
	if (gXpD3Want) gXpD3 += xpD3();
	if (!gXpEet) { mp_rendezvous_no_intrs(xpEetOne, nullptr); gXpEet = (int)((xpRdmsr(0x1FC) >> 19) & 1); }
	static bool hwpInitDone = false;
	if (!hwpInitDone && gXpOrgSetMult) {
		hwpInitDone = true;
		__atomic_store_n(&gXpHwp, 1, __ATOMIC_RELAXED);   // takes effect at XCPM's next request on each CPU
	}
	xpSyncAllHwp();
	IOLog("XeNG PM: profile on: HWP rescale %d (route %d, auto %d, syncs %u), EPP %d, EE turbo off %d, C8/C10 %d, D3 %d (want %d), PL1 %d W (0x%x)\n",
	      gXpHwp, gXpRoute, gXpHwpAuto, gXpHwpSyncs, gXpEpp, gXpEet, gXpCst, gXpD3, (int)gXpD3Want, gXpPl1, gXpPl1Set);
}

static void xpWakeApply(thread_call_param_t, thread_call_param_t) {
	if (!gXpOn) return;
	xpPl1();
	mp_rendezvous_no_intrs(xpEetOne, nullptr);
	gXpEet = (int)((xpRdmsr(0x1FC) >> 19) & 1);
	xpSyncAllHwp();
	IOLog("XeNG PM: wake resync: auto %d, syncs %u, EPP %d, EE turbo off %d, PL1 %d W (0x%x)\n",
	      gXpHwpAuto, gXpHwpSyncs, gXpEpp, gXpEet, gXpPl1, gXpPl1Set);
}

void xePmOnWake() {
	if (!gXpOn) return;
	thread_call_t tc = __atomic_load_n(&gXpWakeTc, __ATOMIC_ACQUIRE);
	if (!tc) return;
	uint64_t dl = 0;
	clock_interval_to_deadline(1, kSecondScale, &dl);
	thread_call_enter_delayed(tc, dl);
}

// ─── sensors (always registered, read only): debug.xepm.sensors ──────────────────────────────────────────────────
// The stack has no working CPU temperature source (SMCProcessor finds no instances), so the menu-bar tool reads this:
// struct { u32 version 1, ncpu, tjmax, pkg_temp_c; u8 core_temp_c[32]; u8 core_type[32] (0x40 P, 0x20 E);
//          u32 energy_unit_bits; u32 pad; u64 pkg_energy (0x611), ia_energy (0x639), gt_energy (0x641) }.
// Temperatures are TjMax minus the digital readout of IA32_THERM_STATUS / IA32_PACKAGE_THERM_STATUS.
struct XpSensors { uint32_t ver, ncpu, tjmax, pkg; uint8_t core[32], type[32]; uint32_t eunit, pad; uint64_t epkg, eia, egt; };
static XpSensors gXpSens;
static IOLock *gXpSensLock = nullptr;
static uint64_t gXpSensLastNs = 0;
static void xpSensOne(void *) {
	const int c = cpu_number();
	if (c < 0 || c >= 32) return;
	const uint64_t therm = xpRdmsr(0x19C);
	if (therm & (1ULL << 31)) { // Reading Valid bit
		const uint32_t tj = (uint32_t)(xpRdmsr(0x1A2) >> 16) & 0xff, dro = (uint32_t)(therm >> 16) & 0x7f;
		gXpSens.core[c] = (uint8_t)(tj > dro ? tj - dro : 0);
	}
	uint32_t r[4];
	asm volatile("cpuid" : "=a"(r[0]), "=b"(r[1]), "=c"(r[2]), "=d"(r[3]) : "a"(0x1A), "c"(0));
	gXpSens.type[c] = (uint8_t)(r[0] >> 24);
	__sync_fetch_and_add(&gXpSens.ncpu, 1);
}
static int xpSensors SYSCTL_HANDLER_ARGS {
	if (!gXpSensLock) return ENOMEM;
	IOLockLock(gXpSensLock);
	uint64_t nowNs = 0;
	absolutetime_to_nanoseconds(mach_absolute_time(), &nowNs);
	if (gXpSens.ver == 0 || nowNs < gXpSensLastNs || (nowNs - gXpSensLastNs) >= 50000000ULL) {
		bzero(&gXpSens, sizeof(gXpSens));
		gXpSens.ver = 1;
		mp_rendezvous_no_intrs(xpSensOne, nullptr);
		gXpSens.tjmax = (uint32_t)(xpRdmsr(0x1A2) >> 16) & 0xff;
		const uint64_t ptherm = xpRdmsr(0x1B1);
		if (ptherm & (1ULL << 31)) {
			const uint32_t pd = (uint32_t)(ptherm >> 16) & 0x7f;
			gXpSens.pkg = gXpSens.tjmax > pd ? gXpSens.tjmax - pd : 0;
		}
		gXpSens.eunit = (uint32_t)(xpRdmsr(0x606) >> 8) & 0x1f;
		gXpSens.epkg = xpRdmsr(0x611) & 0xffffffffULL;
		gXpSens.eia = xpRdmsr(0x639) & 0xffffffffULL;
		gXpSens.egt = xpRdmsr(0x641) & 0xffffffffULL;
		gXpSensLastNs = nowNs;
	}
	XpSensors snap = gXpSens;
	IOLockUnlock(gXpSensLock);
	return SYSCTL_OUT(req, &snap, sizeof(snap));
}

// ─── per-CPU HWP MSR snapshot (read-only): debug.xepm.hwp_dump ───────────────────────────────────────────────────
struct XpHwpDump { uint32_t ver, ncpu; uint8_t type[32], apic[32]; uint64_t cap[32], req[32]; };
static XpHwpDump gXpHwpDump;
static IOLock *gXpHwpDumpLock = nullptr;
static uint64_t gXpHwpDumpLastNs = 0;
static void xpHwpDumpOne(void *) {
	const int c = cpu_number();
	if (c < 0 || c >= 32) return;
	uint32_t r[4];
	asm volatile("cpuid" : "=a"(r[0]), "=b"(r[1]), "=c"(r[2]), "=d"(r[3]) : "a"(0x1A), "c"(0));
	gXpHwpDump.type[c] = (uint8_t)(r[0] >> 24);
	asm volatile("cpuid" : "=a"(r[0]), "=b"(r[1]), "=c"(r[2]), "=d"(r[3]) : "a"(0x01), "c"(0));
	gXpHwpDump.apic[c] = (uint8_t)(r[1] >> 24);
	if (xpRdmsr(0x770) & 1ULL) {
		gXpHwpDump.cap[c] = xpRdmsr(0x771);
		gXpHwpDump.req[c] = xpRdmsr(0x774);
	}
	__sync_fetch_and_add(&gXpHwpDump.ncpu, 1);
}
static int xpHwpDumpCtl SYSCTL_HANDLER_ARGS {
	if (!gXpHwpDumpLock) return ENOMEM;
	IOLockLock(gXpHwpDumpLock);
	uint64_t nowNs = 0;
	absolutetime_to_nanoseconds(mach_absolute_time(), &nowNs);
	if (gXpHwpDump.ver == 0 || nowNs < gXpHwpDumpLastNs || (nowNs - gXpHwpDumpLastNs) >= 50000000ULL) {
		bzero(&gXpHwpDump, sizeof(gXpHwpDump));
		gXpHwpDump.ver = 1;
		mp_rendezvous_no_intrs(xpHwpDumpOne, nullptr);
		gXpHwpDumpLastNs = nowNs;
	}
	XpHwpDump snap = gXpHwpDump;
	IOLockUnlock(gXpHwpDumpLock);
	return SYSCTL_OUT(req, &snap, sizeof(snap));
}

SYSCTL_NODE(_debug, OID_AUTO, xepm, CTLFLAG_RW, 0, "NootedGreen XE-PM");
SYSCTL_PROC(_debug_xepm, OID_AUTO, sensors, CTLTYPE_OPAQUE | CTLFLAG_RD | CTLFLAG_ANYBODY, nullptr, 0, xpSensors, "S", "temperatures and RAPL energy");
SYSCTL_PROC(_debug_xepm, OID_AUTO, hwp_dump, CTLTYPE_OPAQUE | CTLFLAG_RD | CTLFLAG_ANYBODY, nullptr, 0, xpHwpDumpCtl, "S", "per-CPU IA32_HWP_CAPABILITIES and IA32_HWP_REQUEST");
SYSCTL_INT(_debug_xepm, OID_AUTO, hwp, CTLFLAG_RW, &gXpHwp, 0, "HWP rescale on hybrid P-cores");
static int xpHwpAutoCtl SYSCTL_HANDLER_ARGS {
	int v = __atomic_load_n(&gXpHwpAuto, __ATOMIC_RELAXED);
	int err = SYSCTL_OUT(req, &v, sizeof(v));
	if (err || !req->newptr) return err;
	if ((err = SYSCTL_IN(req, &v, sizeof(v)))) return err;
	v = v ? 1 : 0;
	__atomic_store_n(&gXpHwpAuto, v, __ATOMIC_RELAXED);
	if (v) xpSyncAllHwp();
	return 0;
}
SYSCTL_PROC(_debug_xepm, OID_AUTO, hwp_auto, CTLTYPE_INT | CTLFLAG_RW, nullptr, 0, xpHwpAutoCtl, "I", "1 = all-core autonomous HWP (Desired=0), 0 = legacy XCPM");
SYSCTL_UINT(_debug_xepm, OID_AUTO, hwp_syncs, CTLFLAG_RD, &gXpHwpSyncs, 0, "all-core HWP sync rendezvous count");
static int xpEppCtl SYSCTL_HANDLER_ARGS {
	int v = __atomic_load_n(&gXpEpp, __ATOMIC_RELAXED);
	int err = SYSCTL_OUT(req, &v, sizeof(v));
	if (err || !req->newptr) return err;
	if ((err = SYSCTL_IN(req, &v, sizeof(v)))) return err;
	if (v < -1) v = -1;
	if (v > 255) v = 255;
	__atomic_store_n(&gXpEpp, v, __ATOMIC_RELAXED);
	xpSyncAllHwp();
	return 0;
}
SYSCTL_PROC(_debug_xepm, OID_AUTO, epp, CTLTYPE_INT | CTLFLAG_RW, nullptr, 0, xpEppCtl, "I", "EPP override -1..255, -1 = XCPM's");
SYSCTL_INT(_debug_xepm, OID_AUTO, eet_off, CTLFLAG_RD, &gXpEet, 0, "");
static int xpCstCtl SYSCTL_HANDLER_ARGS {   // sudo sysctl -w debug.xepm.cst=0|1 (live)
	int v = gXpCst;
	int err = SYSCTL_OUT(req, &v, sizeof(v));
	if (err || !req->newptr) return err;
	if ((err = SYSCTL_IN(req, &v, sizeof(v)))) return err;
	gXpCstWant = v != 0;
	gXpCst = xpCstSet(gXpCstWant);
	return gXpCst >= 2 ? EIO : 0;
}
SYSCTL_PROC(_debug_xepm, OID_AUTO, cst, CTLTYPE_INT | CTLFLAG_RW, nullptr, 0, xpCstCtl, "I", "1 = C8/C10 on (write 0/1, root)");
SYSCTL_INT(_debug_xepm, OID_AUTO, d3, CTLFLAG_RD, &gXpD3, 0, "");
SYSCTL_INT(_debug_xepm, OID_AUTO, route, CTLFLAG_RD, &gXpRoute, 0, "1 = HWP route installed");
SYSCTL_INT(_debug_xepm, OID_AUTO, pl1_w, CTLFLAG_RD, &gXpPl1, 0, "requested PL1 (ngreenpmpl1)");
extern int gXeAsyncIdle;
extern int gXeAsyncCcs;
extern int gXeAsyncMedia;
extern int gXeSingleEl;
extern int gXeSubmitDiag;
extern int gXeBcsIdle;
extern int gXeRcsSingleEl;
extern int gXePriBoost;
extern int gXeHighPriCredits;
extern uint32_t gXeAsyncDeferN;
extern uint32_t gXeAsyncCcsDeferN;
extern uint32_t gXeAsyncMediaDeferN;
extern uint32_t gXeAsyncHwWaitN;
extern uint32_t gXeSingleElBlocks;
extern uint32_t gXeBcsIdlwN;
extern uint32_t gXeCcsIdlwN;
extern uint32_t gXeRcsSingleElBlocks;
extern uint32_t gXeRcsEl1Seen;
extern uint32_t gXeWaitPriWins;
extern int gXeCsbHeadFix;
extern ASUSCsbSemWaitFix::State gXeCsbSemFixState;
extern int gXeFwGraceMs;
extern uint32_t gXeFwGraceHits;
extern uint32_t gXeFwGraceMisses;
extern uint32_t gXeFwGraceReleases;
extern uint32_t gXeFwGraceFlushes;
extern uint32_t gRec801Seen;
extern uint32_t gRecWa22011802037Applied;
extern int gXeGtAdaptive;
extern int gXeGtMinMhz;
extern uint32_t gXeGtCurFloorMhz;
extern uint32_t gXeGtLastBusyPct;
SYSCTL_INT(_debug_xepm, OID_AUTO, pl1_set, CTLFLAG_RD, &gXpPl1Set, 0, "MCHBAR PL1 field after the write, -1 = locked");
SYSCTL_INT(_debug_xepm, OID_AUTO, async_idle, CTLFLAG_RW, &gXeAsyncIdle, 0, "1 = non-blocking 4-slot RCS/BCS defer + hw-drain guard (v9j)");
SYSCTL_INT(_debug_xepm, OID_AUTO, async_ccs, CTLFLAG_RW, &gXeAsyncCcs, 0, "1 = non-blocking 4-slot CCS0 defer + single-EL + hw-drain guard (v9al)");
SYSCTL_INT(_debug_xepm, OID_AUTO, async_media, CTLFLAG_RW, &gXeAsyncMedia, 0, "1 = non-blocking 4-slot VCS/VECS defer + media fw/hw-drain guard (v9j)");
SYSCTL_INT(_debug_xepm, OID_AUTO, single_el, CTLFLAG_RW, &gXeSingleEl, 0, "1 = strictly single-element EL0-only submission (v9k)");
SYSCTL_INT(_debug_xepm, OID_AUTO, submit_diag, CTLFLAG_RW, &gXeSubmitDiag, 0, "1 = enable per-submit ELSQ MMIO diagnostic reads (v9j)");
SYSCTL_INT(_debug_xepm, OID_AUTO, bcs_idle, CTLFLAG_RW, &gXeBcsIdle, 0, "1 = BCS0 (0x22000) EXECLIST_STATUS idle settle + delay guard (v9o)");
SYSCTL_UINT(_debug_xepm, OID_AUTO, async_defers, CTLFLAG_RD, &gXeAsyncDeferN, 0, "RCS/BCS dequeueExecList async defer count (v9j)");
SYSCTL_UINT(_debug_xepm, OID_AUTO, async_ccs_defers, CTLFLAG_RD, &gXeAsyncCcsDeferN, 0, "CCS0 dequeueExecList async defer count (v9al)");
SYSCTL_UINT(_debug_xepm, OID_AUTO, async_media_defers, CTLFLAG_RD, &gXeAsyncMediaDeferN, 0, "VCS/VECS dequeueExecList async defer count (v9j)");
SYSCTL_UINT(_debug_xepm, OID_AUTO, async_hw_waits, CTLFLAG_RD, &gXeAsyncHwWaitN, 0, "xePrepSubmit async hw-drain safety wait count (v9j)");
SYSCTL_UINT(_debug_xepm, OID_AUTO, single_el_blocks, CTLFLAG_RD, &gXeSingleElBlocks, 0, "EL1 packing blocks by single-element guard (v9k)");
SYSCTL_UINT(_debug_xepm, OID_AUTO, bcs_idlw, CTLFLAG_RD, &gXeBcsIdlwN, 0, "BCS0 EXECLIST_STATUS idle settle waits (v9o)");
SYSCTL_UINT(_debug_xepm, OID_AUTO, ccs_idlw, CTLFLAG_RD, &gXeCcsIdlwN, 0, "CCS0 EXECLIST_STATUS idle settle waits (v9al)");
SYSCTL_INT(_debug_xepm, OID_AUTO, rcs_single_el, CTLFLAG_RW, &gXeRcsSingleEl, 0, "1 = RCS subclass evalWorkQueues single-EL + priority guard (v9ag)");
SYSCTL_INT(_debug_xepm, OID_AUTO, pri_boost, CTLFLAG_RW, &gXePriBoost, 0, "1 = priority-aware evalWaitQueue selection (v9ag)");
SYSCTL_INT(_debug_xepm, OID_AUTO, high_pri_credits, CTLFLAG_RW, &gXeHighPriCredits, 0, "RCS High-priority (WindowServer) max credits 1..64 (v9ag, default 16)");
SYSCTL_UINT(_debug_xepm, OID_AUTO, rcs_single_el_blocks, CTLFLAG_RD, &gXeRcsSingleElBlocks, 0, "RCS evalWorkQueues EL1 packing blocks (v9ag)");
SYSCTL_UINT(_debug_xepm, OID_AUTO, rcs_el1_seen, CTLFLAG_RD, &gXeRcsEl1Seen, 0, "RCS EL1 populated sanity counter (v9ag, expect 0)");
SYSCTL_UINT(_debug_xepm, OID_AUTO, wait_pri_wins, CTLFLAG_RD, &gXeWaitPriWins, 0, "evalWaitQueue high-priority promotions over round-robin (v9ag)");
SYSCTL_INT(_debug_xepm, OID_AUTO, csb_head_fix, CTLFLAG_RW, &gXeCsbHeadFix, 0, "1 = recover missing WAIT_ON_SEMAPHORE when LRC HEAD != TAIL on A2I (v9ai/v9al)");
SYSCTL_UINT(_debug_xepm, OID_AUTO, csb_sem_fix_n, CTLFLAG_RD, &gXeCsbSemFixState.stats.fixCount, 0, "CSB A2I missing WAIT_ON_SEMAPHORE recoveries (v9ai/v9al)");
SYSCTL_UINT(_debug_xepm, OID_AUTO, csb_sem_fix_bcs, CTLFLAG_RD, &gXeCsbSemFixState.stats.bcsFixCount, 0, "BCS CSB A2I missing WAIT_ON_SEMAPHORE recoveries (v9ai/v9al)");
SYSCTL_UINT(_debug_xepm, OID_AUTO, csb_head_settled, CTLFLAG_RD, &gXeCsbSemFixState.stats.settledCount, 0, "CSB A2I LRC HEAD settled within 10us (v9ai/v9al)");
SYSCTL_UINT(_debug_xepm, OID_AUTO, csb_stale_hws, CTLFLAG_RD, &gXeCsbSemFixState.stats.staleHwsCount, 0, "CSB A2I HWS entry became reason=4 after delay (v9ai/v9al)");
SYSCTL_UINT(_debug_xepm, OID_AUTO, csb_sem_fix_abort, CTLFLAG_RD, &gXeCsbSemFixState.stats.abortCount, 0, "CSB A2I recovery loop-breaker aborts (v9ai/v9al)");
SYSCTL_UINT(_debug_xepm, OID_AUTO, csb_sem_fix_invalid, CTLFLAG_RD, &gXeCsbSemFixState.stats.invalidWaitSlotCount, 0, "CSB A2I rejected invalid/zero HWS wait slots (v9al)");
SYSCTL_UINT(_debug_xepm, OID_AUTO, csb_sem_fix_last_eng, CTLFLAG_RD, &gXeCsbSemFixState.stats.lastEngine, 0, "CSB A2I last recovered engine id (v9al)");
SYSCTL_UINT(_debug_xepm, OID_AUTO, csb_sem_fix_last_head, CTLFLAG_RD, &gXeCsbSemFixState.stats.lastHead, 0, "CSB A2I last recovered RING_HEAD (v9al)");
SYSCTL_UINT(_debug_xepm, OID_AUTO, csb_sem_fix_last_tail, CTLFLAG_RD, &gXeCsbSemFixState.stats.lastTail, 0, "CSB A2I last recovered RING_TAIL (v9al)");
SYSCTL_UINT(_debug_xepm, OID_AUTO, csb_sem_fix_last_widx, CTLFLAG_RD, &gXeCsbSemFixState.stats.lastWaitIdx, 0, "CSB A2I last recovered wait channel index (v9al)");
SYSCTL_UINT(_debug_xepm, OID_AUTO, csb_sem_fix_last_wstamp, CTLFLAG_RD, &gXeCsbSemFixState.stats.lastWaitStamp, 0, "CSB A2I last recovered wait stamp (v9al)");
static int xpFwGraceCtl SYSCTL_HANDLER_ARGS {
	int v = __atomic_load_n(&gXeFwGraceMs, __ATOMIC_RELAXED);
	int err = SYSCTL_OUT(req, &v, sizeof(v));
	if (err || !req->newptr) return err;
	if ((err = SYSCTL_IN(req, &v, sizeof(v)))) return err;
	if (v < 0) v = 0;
	if (v > 100) v = 100;
	__atomic_store_n(&gXeFwGraceMs, v, __ATOMIC_RELAXED);
	return 0;
}
SYSCTL_PROC(_debug_xepm, OID_AUTO, fw_grace_ms, CTLTYPE_INT | CTLFLAG_RW, nullptr, 0, xpFwGraceCtl, "I", "ForceWake ctx=3 grace window ms 0..100 (v9ay)");
SYSCTL_UINT(_debug_xepm, OID_AUTO, fw_grace_hits, CTLFLAG_RD, &gXeFwGraceHits, 0, "ForceWake ctx=3 grace cache hits (v9ay)");
SYSCTL_UINT(_debug_xepm, OID_AUTO, fw_grace_misses, CTLFLAG_RD, &gXeFwGraceMisses, 0, "ForceWake ctx=3 grace cache misses (v9ay)");
SYSCTL_UINT(_debug_xepm, OID_AUTO, fw_grace_releases, CTLFLAG_RD, &gXeFwGraceReleases, 0, "ForceWake ctx=3 grace timer/immediate releases (v9ay)");
SYSCTL_UINT(_debug_xepm, OID_AUTO, fw_grace_flushes, CTLFLAG_RD, &gXeFwGraceFlushes, 0, "ForceWake ctx=3 grace forced flushes on sleep/reset (v9ay)");
SYSCTL_UINT(_debug_xepm, OID_AUTO, rec_801_seen, CTLFLAG_RD, &gRec801Seen, 0, "Detected RCS Signature 801 states on reset (v9ay)");
SYSCTL_UINT(_debug_xepm, OID_AUTO, wa22011802037_n, CTLFLAG_RD, &gRecWa22011802037Applied, 0, "Applied Wa_22011802037 pre-reset CS halts (v9ay)");
SYSCTL_INT(_debug_xepm, OID_AUTO, gt_adaptive, CTLFLAG_RW, &gXeGtAdaptive, 0, "1 = load-adaptive GT min frequency floor (v9bf)");
static int xpGtMinMhzCtl SYSCTL_HANDLER_ARGS {
	int v = __atomic_load_n(&gXeGtMinMhz, __ATOMIC_RELAXED);
	int err = SYSCTL_OUT(req, &v, sizeof(v));
	if (err || !req->newptr) return err;
	if ((err = SYSCTL_IN(req, &v, sizeof(v)))) return err;
	if (v < 0) v = 0;
	if (v > 1500) v = 1500;
	__atomic_store_n(&gXeGtMinMhz, v, __ATOMIC_RELAXED);
	return 0;
}
SYSCTL_PROC(_debug_xepm, OID_AUTO, gt_min_mhz, CTLTYPE_INT | CTLFLAG_RW, nullptr, 0, xpGtMinMhzCtl, "I", "Adaptive GT min floor MHz 0..1500 (v9bf)");
SYSCTL_UINT(_debug_xepm, OID_AUTO, gt_cur_floor_mhz, CTLFLAG_RD, &gXeGtCurFloorMhz, 0, "Current GT min frequency floor MHz (v9bf)");
SYSCTL_UINT(_debug_xepm, OID_AUTO, gt_busy_pct, CTLFLAG_RD, &gXeGtLastBusyPct, 0, "Recent GT active busy percent 0..100 (v9bf2)");

void xePmInstall(KernelPatcher &patcher) {
	const int asyncOn = checkKernelArgument("-ngreenasyncidle") ? 1 : 0;
	gXeAsyncIdle = asyncOn;
	gXeAsyncCcs = (asyncOn && !checkKernelArgument("-ngreennoasyncccs")) ? 1 : 0;
	gXeAsyncMedia = asyncOn;
	gXeSingleEl = asyncOn;
	gXeBcsIdle = checkKernelArgument("-ngreennobcsidle") ? 0 : 1;
	gXeCsbHeadFix = checkKernelArgument("-ngreennocsbheadfix") ? 0 : 1;
	const bool noRcsPri = checkKernelArgument("-ngreennorcspri");
	gXeRcsSingleEl = (asyncOn && !noRcsPri) ? 1 : 0;
	gXePriBoost = noRcsPri ? 0 : 1;
	int hpc = noRcsPri ? 4 : 16;
	PE_parse_boot_argn("ngreenhighpricredits", &hpc, sizeof(hpc));
	if (hpc < 1) hpc = 1;
	if (hpc > 64) hpc = 64;
	gXeHighPriCredits = hpc;
	int gr = 10;
	if (PE_parse_boot_argn("ngreenfwgrace", &gr, sizeof(gr))) {
		if (gr < 0) gr = 0;
		if (gr > 100) gr = 100;
		gXeFwGraceMs = gr;
	}
	int pmw = 0;   // ngreenpm=W: the profile plus PL1 = W watts (one boot-arg; -ngreenpm alone leaves PL1 alone)
	const bool pmVal = PE_parse_boot_argn("ngreenpm", &pmw, sizeof(pmw));
	if (!gXpSensLock) gXpSensLock = IOLockAlloc();
	if (!gXpHwpDumpLock) gXpHwpDumpLock = IOLockAlloc();
	sysctl_register_oid(&sysctl__debug_xepm);           // the sensors are always there (menu-bar temperature tool)
	sysctl_register_oid(&sysctl__debug_xepm_sensors);
	sysctl_register_oid(&sysctl__debug_xepm_hwp_dump);
	sysctl_register_oid(&sysctl__debug_xepm_async_idle);
	sysctl_register_oid(&sysctl__debug_xepm_async_ccs);
	sysctl_register_oid(&sysctl__debug_xepm_async_media);
	sysctl_register_oid(&sysctl__debug_xepm_single_el);
	sysctl_register_oid(&sysctl__debug_xepm_submit_diag);
	sysctl_register_oid(&sysctl__debug_xepm_bcs_idle);
	sysctl_register_oid(&sysctl__debug_xepm_async_defers);
	sysctl_register_oid(&sysctl__debug_xepm_async_ccs_defers);
	sysctl_register_oid(&sysctl__debug_xepm_async_media_defers);
	sysctl_register_oid(&sysctl__debug_xepm_async_hw_waits);
	sysctl_register_oid(&sysctl__debug_xepm_single_el_blocks);
	sysctl_register_oid(&sysctl__debug_xepm_bcs_idlw);
	sysctl_register_oid(&sysctl__debug_xepm_ccs_idlw);
	sysctl_register_oid(&sysctl__debug_xepm_rcs_single_el);
	sysctl_register_oid(&sysctl__debug_xepm_pri_boost);
	sysctl_register_oid(&sysctl__debug_xepm_high_pri_credits);
	sysctl_register_oid(&sysctl__debug_xepm_rcs_single_el_blocks);
	sysctl_register_oid(&sysctl__debug_xepm_rcs_el1_seen);
	sysctl_register_oid(&sysctl__debug_xepm_wait_pri_wins);
	sysctl_register_oid(&sysctl__debug_xepm_csb_head_fix);
	sysctl_register_oid(&sysctl__debug_xepm_csb_sem_fix_n);
	sysctl_register_oid(&sysctl__debug_xepm_csb_sem_fix_bcs);
	sysctl_register_oid(&sysctl__debug_xepm_csb_head_settled);
	sysctl_register_oid(&sysctl__debug_xepm_csb_stale_hws);
	sysctl_register_oid(&sysctl__debug_xepm_csb_sem_fix_abort);
	sysctl_register_oid(&sysctl__debug_xepm_csb_sem_fix_invalid);
	sysctl_register_oid(&sysctl__debug_xepm_csb_sem_fix_last_eng);
	sysctl_register_oid(&sysctl__debug_xepm_csb_sem_fix_last_head);
	sysctl_register_oid(&sysctl__debug_xepm_csb_sem_fix_last_tail);
	sysctl_register_oid(&sysctl__debug_xepm_csb_sem_fix_last_widx);
	sysctl_register_oid(&sysctl__debug_xepm_csb_sem_fix_last_wstamp);
	sysctl_register_oid(&sysctl__debug_xepm_fw_grace_ms);
	sysctl_register_oid(&sysctl__debug_xepm_fw_grace_hits);
	sysctl_register_oid(&sysctl__debug_xepm_fw_grace_misses);
	sysctl_register_oid(&sysctl__debug_xepm_fw_grace_releases);
	sysctl_register_oid(&sysctl__debug_xepm_fw_grace_flushes);
	sysctl_register_oid(&sysctl__debug_xepm_rec_801_seen);
	sysctl_register_oid(&sysctl__debug_xepm_wa22011802037_n);
	sysctl_register_oid(&sysctl__debug_xepm_gt_adaptive);
	sysctl_register_oid(&sysctl__debug_xepm_gt_min_mhz);
	sysctl_register_oid(&sysctl__debug_xepm_gt_cur_floor_mhz);
	sysctl_register_oid(&sysctl__debug_xepm_gt_busy_pct);
	if (!checkKernelArgument("-ngreenpm") && !pmVal) return;
	gXpOn = true;
	gXpHwpAuto = checkKernelArgument("-ngreennohwpauto") ? 0 : 1;
	int e = 0;
	gXpEpp = (PE_parse_boot_argn("ngreenpmepp", &e, sizeof(e)) && e >= 0 && e <= 255) ? e : 0;
	int cw = 1;
	if (PE_parse_boot_argn("ngreenpmcst", &cw, sizeof(cw))) gXpCstWant = cw != 0;
	int d3w = 0;
	if (PE_parse_boot_argn("ngreenpmd3", &d3w, sizeof(d3w))) gXpD3Want = d3w != 0;
	int w = 0;
	if (PE_parse_boot_argn("ngreenpmpl1", &w, sizeof(w)) && w >= 5 && w <= 64) gXpPl1 = w;
	else if (pmVal && pmw >= 5 && pmw <= 64) gXpPl1 = pmw;
	gXpCstPtr = patcher.solveSymbol(KernelPatcher::KernelID, "_xcpm_cstate_table");
	patcher.clearError();
	const mach_vm_address_t base = patcher.solveSymbol(KernelPatcher::KernelID, "_xcpm_enable_pstate_ctrs");
	patcher.clearError();
	if (base) {
		const mach_vm_address_t fn = base + 0x1190;
		static const uint8_t pro[] = {0x55, 0x48, 0x89, 0xE5, 0x53, 0x50, 0x89, 0xFB};   // push rbp; mov rbp,rsp; push rbx; push rax; mov ebx,edi
		static const uint8_t wr[] = {0x89, 0xF8, 0xC1, 0xEA, 0x18, 0xB9, 0x74, 0x07, 0x00, 0x00, 0x0F, 0x30};   // +0x168: ...; mov ecx,0x774; wrmsr
		const size_t need = 0x168 + sizeof(wr);
		bool inBounds = false;
		const mach_vm_address_t kHdr = patcher.solveSymbol(KernelPatcher::KernelID, "__mh_execute_header");
		patcher.clearError();
		if (kHdr) {
			auto *mh = reinterpret_cast<const struct mach_header_64 *>(kHdr);
			if (mh->magic == MH_MAGIC_64 && mh->sizeofcmds <= (16u << 20)) {
				const uint8_t *cur = reinterpret_cast<const uint8_t *>(mh + 1);
				const uint8_t *end = cur + mh->sizeofcmds;
				bool haveSlide = false;
				uint64_t textVmAddr = 0;
				for (uint32_t i = 0; i < mh->ncmds && cur + sizeof(struct load_command) <= end; ++i) {
					auto *lc = reinterpret_cast<const struct load_command *>(cur);
					if (lc->cmdsize < sizeof(struct load_command) || cur + lc->cmdsize > end) break;
					if (lc->cmd == LC_SEGMENT_64 && lc->cmdsize >= sizeof(struct segment_command_64)) {
						auto *seg = reinterpret_cast<const struct segment_command_64 *>(lc);
						if (!haveSlide && strcmp(seg->segname, SEG_TEXT) == 0 && seg->vmsize > 0) {
							haveSlide = true;
							textVmAddr = seg->vmaddr;
							if (fn >= kHdr && (fn - kHdr) <= seg->vmsize &&
							    (seg->vmsize - (fn - kHdr)) >= need) {
								inBounds = true;
								break;
							}
						} else if (haveSlide && strcmp(seg->segname, "__TEXT_EXEC") == 0 && seg->vmsize > 0) {
							const mach_vm_address_t segStart = kHdr + (seg->vmaddr - textVmAddr);
							if (fn >= segStart && (fn - segStart) <= seg->vmsize &&
							    (seg->vmsize - (fn - segStart)) >= need) {
								inBounds = true;
								break;
							}
						}
					}
					cur += lc->cmdsize;
				}
			}
		}
		bool ok = inBounds;
		if (inBounds) {
			auto *p = reinterpret_cast<const uint8_t *>(fn);
			for (size_t i = 0; i < sizeof(pro); i++) if (p[i] != pro[i]) ok = false;
			for (size_t i = 0; i < sizeof(wr); i++) if (p[0x168 + i] != wr[i]) ok = false;
		}
		if (ok) {
			const mach_vm_address_t tr = patcher.routeFunction(fn, reinterpret_cast<mach_vm_address_t>(xpSetMult), true);
			if (patcher.getError() != KernelPatcher::Error::NoError) {
				__atomic_store_n(&gXpOrgSetMult, 0, __ATOMIC_RELEASE);
				patcher.clearError();
			} else {
				__atomic_store_n(&gXpOrgSetMult, tr, __ATOMIC_RELEASE);
			}
		}
		gXpRoute = __atomic_load_n(&gXpOrgSetMult, __ATOMIC_ACQUIRE) ? 1 : (ok ? 5 : 3);
	} else gXpRoute = 2;
	sysctl_register_oid(&sysctl__debug_xepm_hwp);
	sysctl_register_oid(&sysctl__debug_xepm_hwp_auto);
	sysctl_register_oid(&sysctl__debug_xepm_hwp_syncs);
	sysctl_register_oid(&sysctl__debug_xepm_epp);
	sysctl_register_oid(&sysctl__debug_xepm_eet_off);
	sysctl_register_oid(&sysctl__debug_xepm_cst);
	sysctl_register_oid(&sysctl__debug_xepm_d3);
	sysctl_register_oid(&sysctl__debug_xepm_route);
	sysctl_register_oid(&sysctl__debug_xepm_pl1_w);
	sysctl_register_oid(&sysctl__debug_xepm_pl1_set);
	__atomic_store_n(&gXpWakeTc, thread_call_allocate(xpWakeApply, nullptr), __ATOMIC_RELEASE);
	uint64_t dl;
	thread_call_t t20 = thread_call_allocate(xpApply, nullptr), t60 = thread_call_allocate(xpApply, nullptr);
	clock_interval_to_deadline(20, kSecondScale, &dl);
	if (t20) thread_call_enter_delayed(t20, dl);
	clock_interval_to_deadline(60, kSecondScale, &dl);
	if (t60) thread_call_enter_delayed(t60, dl);
	IOLog("XeNG PM: -ngreenpm, HWP route %d, auto %d, idle table %s; profile in 20 s\n", gXpRoute, gXpHwpAuto, gXpCstPtr ? "found" : "missing");
}

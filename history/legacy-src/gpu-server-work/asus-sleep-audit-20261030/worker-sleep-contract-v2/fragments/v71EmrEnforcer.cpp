
// V74: Permanent EMR + GGTT enforcer — fires every 50ms for the lifetime of the GPU.
//
// WHY: On RPL/ADL spoofed as TGL, Apple's AppleIntelTGLGraphics continuously re-writes
// RING_EMR (Error Mask Register) for RCS and BCS back to a non-full-mask value, and also
// re-maps GGTT[0] to the stolen-memory base. Both are fatal:
//   - Un-masked EMR causes the GPU error interrupt to fire on every submitted command,
//     preventing the display pipe from ever activating (all-black screen).
//   - GGTT[0] → stolen mem causes a package-wide MCE if any GPU VA-0 access occurs.
//
// HOW: Apple writes EMR via direct GT MMIO (not through the hookable WriteRegister32
// vtable), so we cannot intercept it. Instead we poll every 50ms and correct any
// deviation. The timer re-arms itself indefinitely; it stops only if MMIO becomes
// invalid (GPU teardown). Each timer instance holds a retain on the IOService and
// transfers it to the next allocation to avoid UAF.
//
// WHAT it does each tick:
//   1. Force RING_EMR(RCS) and RING_EMR(BCS) to 0xFFFFFFFF (all errors masked).
//   2. Clear ERROR_GEN6 if non-zero.
//   3. Re-enforce GGTT[0] → safe wired dummy page (V116, see below).
void Gen11::v71EmrEnforcer(thread_call_param_t param0, thread_call_param_t param1) {
	static int v71Count = 0;
	v71Count++;

	// V74 EMR-mask portion REMOVED (was: every 50ms force RING_EMR(RCS) and RING_EMR(BCS)
	// to 0xFFFFFFFF, clear ERROR_GEN6). Pair-mate to V72R/V72W/V72F. With those three
	// passthrough on the write paths but V74 still polling and rewriting EMR back to
	// all-ones from a thread, the "no blanket EMR mask" experiment was incomplete.
	// Now reads-only: log what Apple's actual EMR/ERROR values look like so we can
	// see WHICH bits Apple unmasks and WHICH errors actually fire (instead of hiding
	// them under a blanket 0xFFFFFFFF). The V116 GGTT[0] re-enforcer below is left
	// intact — that prevents real MCE on stolen-mem GVA-0 access, not a hack.
	uint32_t emrRcs = NGreen::callback->readReg32(RING_EMR(RENDER_RING_BASE));
	uint32_t emrBcs = NGreen::callback->readReg32(RING_EMR(BLT_RING_BASE));
	uint32_t err    = NGreen::callback->readReg32(ERROR_GEN6);
	// 19/10: o pânico "spinlock timeout, owner=current_thread" parou dentro deste SYSLOG; com xefix ele não é mais emitido
	static int v74Quiet = -1;
	if (v74Quiet < 0) v74Quiet = checkKernelArgument("-ngreenxefix") ? 1 : 0;
	if (!v74Quiet && (v71Count <= 3 || (err != 0 && v71Count <= 50) ||
	    ((emrRcs != 0xFFFFFFFF || emrBcs != 0xFFFFFFFF) && v71Count <= 50))) {
		SYSLOG("ngreen", "V74Ep[%d]: EMR_RCS=0x%x EMR_BCS=0x%x ERR=0x%x (V74 EMR mask removed)",
		       v71Count, emrRcs, emrBcs, err);
	}

	// V80 legacy ownership mode: one-shot plane linearization at early boot.
	// Runs only during the first 3 ticks (≤150ms after start) — this produces the
	// brief display flash that was present before the start hook was active.
	// After tick 3 WS has composited its first frame and owns those registers;
	// continuing to write them causes WS crash-loop → watchdog KP at T+120s.
	// -ngreenv80l overrides to run continuously (for isolated plane-write testing only).
	/*if (!NGreen::callback->isRealTGL && isV60MonitorEnabled() &&
	    (v71Count <= 3 || isV80LEnforcerEnabled())) {
		uint32_t planCtl = NGreen::callback->readReg32(0x70180); // PLANE_CTL
		bool planeEnabled = !!(planCtl & 0x80000000u);
		if (planeEnabled) {
			uint32_t planStrd = NGreen::callback->readReg32(0x70188); // PLANE_STRIDE
			uint32_t planSurf = NGreen::callback->readReg32(0x7019C); // PLANE_SURF
			uint32_t tiling = (planCtl >> 10) & 0x7; // bits[12:10]
			if (planSurf != 0 && tiling != 0) {
				uint32_t newCtl = planCtl & ~(0x7u << 10); // clear tiling -> linear
				uint32_t newStrd = planStrd;
				if (tiling == 1) {
					newStrd = planStrd * 8;
				} else if (tiling == 4) {
					newStrd = planStrd * 16;
				}
				NGreen::callback->writeReg32(0x70180, newCtl);
				NGreen::callback->writeReg32(0x70188, newStrd);
				NGreen::callback->writeReg32(0x7019C, planSurf);
				if (v71Count <= 20 || (v71Count % 20) == 0) {
					SYSLOG("ngreen", "V80L[%d]: tiling %u->linear CTL 0x%x->0x%x STRIDE 0x%x->0x%x SURF=0x%x",
						   v71Count, tiling, planCtl, newCtl, planStrd, newStrd, planSurf);
				}
			} else if (planSurf != 0) {
				NGreen::callback->writeReg32(0x7019C, planSurf);
				if (v71Count <= 20 || (v71Count % 20) == 0) {
					SYSLOG("ngreen", "V80L[%d]: already linear, SURF re-arm=0x%x", v71Count, planSurf);
				}
			}
		}
	}*/

	// V116: Re-enforce GGTT[0] → safe wired dummy page every 50ms.
	// Apple's TGL framebuffer driver re-writes GGTT[0] to the stolen-memory physical base
	// during its internal GTT setup. Any GPU command that dereferences VA 0x0 then hits
	// stolen memory, triggering an uncorrectable MCE (machine check exception) that kills
	// the whole package. We restore GGTT[0] to a wired zero-page (allocated at start) on
	// every enforcer tick so the stolen-mem mapping can never persist.
	// PTE flags: bits[11:0]=0x9 → present | global (TGL/ICL GTT format, no cache attrs).
	if (v116DummyPhys) {
		uint32_t wantLo = (uint32_t)(v116DummyPhys & 0xFFFFF000ULL) | 0x9;
		uint32_t cur0Lo = NGreen::callback->readReg32(GGTT_PTE_LO(0));
		if (cur0Lo != wantLo) {
			uint32_t wantHi = (uint32_t)(v116DummyPhys >> 32);
			NGreen::callback->writeReg32(GGTT_PTE_LO(0), wantLo);
			NGreen::callback->writeReg32(GGTT_PTE_HI(0), wantHi);
			NGreen::callback->writeReg32(0x101008, 0x1);  // GGTT TLB flush
			if (v71Count <= 10)
				SYSLOG("ngreen", "V116E[%d]: GGTT[0] restored (was 0x%x → 0x%x)",
					   v71Count, cur0Lo, wantLo);
		}
	}

	// V74: Re-arm FOREVER — never stop. 50ms interval.
	// Each timer holds a retain on the IOService (param0). Pass the retain to the
	// next timer so the IOService stays alive. If MMIO is gone (GPU tore down),
	// stop re-arming and release the last retain to avoid UAF.
	auto *emrSvc = static_cast<IOService *>(param0);
	if (!NGreen::callback->mmioValid()) {
		// GPU torn down — stop timer loop and release the retain we hold.
		SYSLOG("ngreen", "V74E[%d]: MMIO gone, stopping EMR enforcer", v71Count);
		emrSvc->release();
		return;
	}
	auto nextTimer = thread_call_allocate(v71EmrEnforcer, param0);
	if (nextTimer) {
		uint64_t deadline;
		clock_interval_to_deadline(50, kMillisecondScale, &deadline);
		thread_call_enter_delayed(nextTimer, deadline);
		// retain is transferred to the next timer — do NOT release here
	} else {
		// alloc failed — stop loop and release our retain
		emrSvc->release();
	}
}


// V54: IRQ watchdog — re-enables Master IRQ if the driver disables it during init.
// Fires every 2s, up to 5 times (10s total), then stops.
void Gen11::v54IrqWatchdog(thread_call_param_t param0, thread_call_param_t) {
	static int v54WatchdogCount = 0;
	v54WatchdogCount++;
	
	uint32_t mstrIrq = NGreen::callback->readReg32(GEN11_GFX_MSTR_IRQ);
	bool enabled = !!(mstrIrq & GEN11_MASTER_IRQ);
	
	if (!enabled) {
		// Re-enable Master IRQ
		NGreen::callback->writeReg32(GEN11_GFX_MSTR_IRQ, GEN11_MASTER_IRQ);
		IODelay(100);
		uint32_t after = NGreen::callback->readReg32(GEN11_GFX_MSTR_IRQ);
		SYSLOG("ngreen", "V54W[%d]: Master IRQ was DISABLED (0x%x) — re-enabled → 0x%x",
			v54WatchdogCount, mstrIrq, after);
	} else {
		SYSLOG("ngreen", "V54W[%d]: Master IRQ OK (0x%x)", v54WatchdogCount, mstrIrq);
	}
	
	// V65: Continuously enforce RCS0 tier-1 interrupt enable during ring init window.
	// V64 proved Apple's code leaves RCS0 DISABLED in RENDER_COPY_INTR_ENABLE.
	// The ring activates between V54W[4]-V54W[5] (T+8-10s) — we must have this set BEFORE.
	{
		uint32_t rcIntrEn = NGreen::callback->readReg32(GEN11_RENDER_COPY_INTR_ENABLE);
		uint32_t wantBits = getV65Tier1WantBits(NGreen::callback->isRealTGL);
		bool rcsOk = !!(rcIntrEn & (1 << GEN11_RCS0));
		if (!rcsOk) {
			uint32_t newEn = rcIntrEn | wantBits;
			NGreen::callback->writeReg32(GEN11_RENDER_COPY_INTR_ENABLE, newEn);
			SYSLOG("ngreen", "V65W[%d]: RCS0 tier-1 DISABLED (0x%x) — enabled → 0x%x",
				v54WatchdogCount, rcIntrEn,
				NGreen::callback->readReg32(GEN11_RENDER_COPY_INTR_ENABLE));
		} else {
			SYSLOG("ngreen", "V65W[%d]: RCS0 tier-1 OK (0x%x)", v54WatchdogCount, rcIntrEn);
		}
		// Also enforce tier-2 unmask
		uint32_t rcsMask = NGreen::callback->readReg32(GEN11_RCS0_RSVD_INTR_MASK);
		uint32_t wantUnmasked = GT_CONTEXT_SWITCH_INTERRUPT | GT_RENDER_USER_INTERRUPT;
		if (rcsMask & wantUnmasked) {
			uint32_t newMask = rcsMask & ~wantUnmasked;
			NGreen::callback->writeReg32(GEN11_RCS0_RSVD_INTR_MASK, newMask);
			SYSLOG("ngreen", "V65W[%d]: RCS mask fix 0x%x->0x%x", v54WatchdogCount, rcsMask, newMask);
		}
		// V65: Proactively clear ERROR_GEN6 to prevent error handler from killing engine
		uint32_t errNow = NGreen::callback->readReg32(ERROR_GEN6);
		if (errNow) {
			NGreen::callback->writeReg32(ERROR_GEN6, 0x0);
			SYSLOG("ngreen", "V65W[%d]: cleared ERROR_GEN6=0x%x", v54WatchdogCount, errNow);
		}
	}
	
	// Also dump quick GPU state for diagnostics
	SYSLOG("ngreen", "V54W[%d]: RCS CTL=0x%x HEAD=0x%x TAIL=0x%x ERROR_GEN6=0x%x",
		v54WatchdogCount,
		NGreen::callback->readReg32(RING_CTL(RENDER_RING_BASE)),
		NGreen::callback->readReg32(RING_HEAD(RENDER_RING_BASE)),
		NGreen::callback->readReg32(RING_TAIL(RENDER_RING_BASE)),
		NGreen::callback->readReg32(ERROR_GEN6));
	
	// Re-arm for up to 5 iterations
	if (v54WatchdogCount < 5) {
		// Allocate a fresh timer call for the next iteration
		auto nextTimer = thread_call_allocate(v54IrqWatchdog, nullptr);
		if (nextTimer) {
			uint64_t deadline;
			clock_interval_to_deadline(2, kSecondScale, &deadline);
			thread_call_enter_delayed(nextTimer, deadline);
		}
	} else {
		SYSLOG("ngreen", "V54W: watchdog complete after %d iterations", v54WatchdogCount);
	}
}


static void xeFwIdleWorker(thread_call_param_t, thread_call_param_t) {
	static uint32_t lastSeq = 0, lastSub = 0, quietMs = 0, pubTick = 0;
	const uint32_t tick = 100;
	void *acc = gFwAccel;
	if (acc && NGreen::callback) {
		auto *a = static_cast<uint8_t *>(acc);
		auto *cnt = reinterpret_cast<volatile int32_t *>(a + 0x1290);
		uint32_t seq = gFwActSeq, sub = gCs5SubmitN;
		if (seq != lastSeq || sub != lastSub) { quietMs = 0; lastSeq = seq; lastSub = sub; }
		else if (quietMs < 0x40000000) quietMs += tick;
		// held = Apple still counts a holder, or our FWREF count for ctx 1 is set while Apple's is not (desync, e.g. after
		// IntelAccelerator::systemDidWake zeroes Apple's counts but not ours -> the next get/put pair would leave it held)
		bool held = false;
		for (unsigned i = 0; i < 3; i++) if (cnt[i] > 0 || gFwRef[i][1] > 0) held = true;
		if (gRc6FwDrop && held && quietMs >= gRc6IdleMs) {
			// 0x1c4000 (VCS1) is fused off on this SKU; VCS2 0x1d0000 reads 0 when unused
			bool idle = xeEngIdle(0x2000) && xeEngIdle(0x22000) && xeEngIdle(0x1c0000) &&
			            xeEngIdle(0x1c8000) && xeEngIdle(0x1d0000);
			IOSimpleLock *lk = idle ? xeAppleFwLock(a) : nullptr;
			if (lk) {
				IOSimpleLockLock(lk);
				if (gFwActSeq == seq && gCs5SubmitN == sub) {  // nobody took/released forcewake meanwhile
					uint32_t drop = 0;
					int32_t c0 = cnt[0], c1 = cnt[1], c2 = cnt[2];
					for (unsigned i = 0; i < 3; i++) {
						if (cnt[i] > 0 || gFwRef[i][1] > 0) {
							drop |= 1u << i;
							if (cnt[i] > 0) gFwLeakCaller = gFwLastGetCaller[i];
							cnt[i] = 0;
							// make forceWake's FWREF do exactly one 1->0 transition (it ignores a put at 0)
							if (gFwLock) gFwRef[i][1] = 1;
						}
					}
					if (drop) {
						Gen11::xeForceWakePub(acc, false, drop, 1);
						gFwLeakDrops++; gFwLeakDom |= drop;
						xeEv('FWLK', drop, (uint32_t)gFwLeakCaller, (uint32_t)((c0 & 0xff) | ((c1 & 0xff) << 8) | ((c2 & 0xff) << 16)));
					}
				}
				IOSimpleLockUnlock(lk);
			}
			quietMs = 0;
		}
		if (++pubTick >= 10) {  // 1 s: publish diagnostics (thread context, outside any lock)
			pubTick = 0;
			auto *svc = static_cast<IOService *>(acc);
			svc->setProperty("xe-fw-leakdrops", gFwLeakDrops, 32);
			svc->setProperty("xe-fw-leakdom", gFwLeakDom, 32);
			svc->setProperty("xe-fw-leakcaller", (unsigned long long)gFwLeakCaller, 64);
			svc->setProperty("xe-fw-underflow", gFwUnderflow, 32);
			svc->setProperty("xe-fw-underflowcaller", (unsigned long long)gFwUnderflowCaller, 64);
			svc->setProperty("xe-fw-count", (unsigned long long)(((uint64_t)(uint32_t)cnt[0]) | ((uint64_t)(uint16_t)cnt[1] << 32) | ((uint64_t)(uint16_t)cnt[2] << 48)), 64);
		}
	}
	if (gFwIdleTc) {
		uint64_t deadline = 0;
		clock_interval_to_deadline(tick, kMillisecondScale, &deadline);
		thread_call_enter_delayed(gFwIdleTc, deadline);
	}
}

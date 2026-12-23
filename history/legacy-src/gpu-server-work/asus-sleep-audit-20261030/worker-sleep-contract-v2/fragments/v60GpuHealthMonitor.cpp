
// V60: GPU health monitor — 2s interval with V57-proven R/W ERROR_GEN6 clear.
// V59 ReadRegister32 intercept caused regression (0 children). Back to timer-based.
// Also applies EMR mask-all every cycle to prevent Apple from unmasking errors.
void Gen11::v60GpuHealthMonitor(thread_call_param_t param0, thread_call_param_t param1) {
	if (!isV60MonitorEnabled())
		return;

	static int v60Count = 0;
	static uint32_t v60LastHead = 0xDEAD;
	static uint32_t v60LastTail = 0xDEAD;
	v60Count++;
	
	auto *svc = static_cast<IOService *>(param0);
	if (!svc) {
		SYSLOG("ngreen", "v60[%d]: null IOService, stopping health monitor", v60Count);
		return;
	}

	const bool v60Aggressive = isV60AggressiveMonitorEnabled();

	// Guard: bail if MMIO mapping has been released (GPU torn down before timer fired).
	// Release the retain we hold — stop the timer loop.
	if (!NGreen::callback->mmioValid()) {
		SYSLOG("ngreen", "v60[%d]: MMIO not ready, stopping health monitor", v60Count);
		svc->release();
		return;
	}

	// 1. Read GPU state via direct MMIO
	uint32_t realErr = NGreen::callback->readReg32(ERROR_GEN6);
	uint32_t rcsHead = NGreen::callback->readReg32(RING_HEAD(RENDER_RING_BASE));
	uint32_t rcsTail = NGreen::callback->readReg32(RING_TAIL(RENDER_RING_BASE));
	uint32_t rcsCtl  = NGreen::callback->readReg32(RING_CTL(RENDER_RING_BASE));
	uint32_t emr     = NGreen::callback->readReg32(RING_EMR(RENDER_RING_BASE));
	
	// 2. ExecList state
	uint32_t execStatus = NGreen::callback->readReg32(RING_EXECLIST_STATUS(RENDER_RING_BASE));
	uint32_t csbPtr = NGreen::callback->readReg32(RING_CONTEXT_STATUS_PTR(RENDER_RING_BASE));
	
	// V63: Additional scheduler/context diagnostics
	uint32_t acthd    = NGreen::callback->readReg32(RING_ACTHD(RENDER_RING_BASE));
	uint32_t ccid     = NGreen::callback->readReg32(RING_CCID(RENDER_RING_BASE));
	uint32_t ringFault = NGreen::callback->readReg32(GEN12_RING_FAULT_REG);
	
	// 3. Track ring HEAD/TAIL movement
	bool headChanged = (rcsHead != v60LastHead);
	bool tailChanged = (rcsTail != v60LastTail);
	
	// 4. Count children + find IGAccelDevice state
	int childCount = 0;
	uint64_t accelDevState = 0xDEAD;
	/*if (v60Aggressive) {
		OSIterator *iter = svc->getClientIterator();
		if (iter) {
			OSObject *obj;
			while ((obj = iter->getNextObject())) {
				auto *child = OSDynamicCast(IOService, obj);
				if (child) {
					const char *cn = child->getName();
					if (cn && strcmp(cn, "IGAccelDevice") == 0) {
						accelDevState = child->getState();
					}
					childCount++;
				}
			}
			iter->release();
		}
	}*/
	
	// V70: Track child transitions — dump all children when count or accelDev state changes
	/*if (v60Aggressive) {
		static int lastChildCount = -1;
		static uint64_t lastAccelDevState = 0xBEEF;
		if (childCount != lastChildCount || accelDevState != lastAccelDevState) {
			SYSLOG("ngreen", "V70: TRANSITION ch %d->%d dev 0x%llx->0x%llx [iter %d]",
				   lastChildCount, childCount,
				   (unsigned long long)lastAccelDevState, (unsigned long long)accelDevState,
				   v60Count);
			// Dump ALL children at the transition point
			OSIterator *iter2 = svc->getClientIterator();
			if (iter2) {
				int idx = 0;
				OSObject *obj2;
				while ((obj2 = iter2->getNextObject())) {
					auto *child2 = OSDynamicCast(IOService, obj2);
					if (child2) {
						SYSLOG("ngreen", "V70: ch[%d]: %s cls=%s st=0x%llx",
							   idx, child2->getName(),
							   child2->getMetaClass()->getClassName(),
							   (unsigned long long)child2->getState());
						idx++;
					}
				}
				iter2->release();
			}
			// If IGAccelDevice just disappeared, dump GPU error state at that moment
			if (accelDevState == 0xDEAD && lastAccelDevState != 0xDEAD && lastAccelDevState != 0xBEEF) {
				SYSLOG("ngreen", "V70: *** IGAccelDevice LOST! Was dev=0x%llx ***",
					   (unsigned long long)lastAccelDevState);
				uint32_t errAtLoss = NGreen::callback->readReg32(ERROR_GEN6);
				uint32_t tlb0Loss  = NGreen::callback->readReg32(GEN8_FAULT_TLB_DATA0);
				uint32_t tlb1Loss  = NGreen::callback->readReg32(GEN8_FAULT_TLB_DATA1);
				uint32_t faultLoss = NGreen::callback->readReg32(GEN12_RING_FAULT_REG);
				SYSLOG("ngreen", "V70: at loss: ERR=0x%x TLB0=0x%x TLB1=0x%x FAULT=0x%x",
					   errAtLoss, tlb0Loss, tlb1Loss, faultLoss);
				// Dump GGTT PTEs 0-3 to check general GGTT health at this moment
				for (int pg = 0; pg < 4; pg++) {
					uint32_t pteLo = NGreen::callback->readReg32(GGTT_PTE_LO(pg));
					uint32_t pteHi = NGreen::callback->readReg32(GGTT_PTE_HI(pg));
					SYSLOG("ngreen", "V70: loss GGTT[%d]=0x%08x:%08x %s",
						   pg, pteHi, pteLo, (pteLo & 1) ? "V" : "INV");
				}
			}
			lastChildCount = childCount;
			lastAccelDevState = accelDevState;
		}
	}*/
	
	// V78/V77: DisplayPipe terminator — DISABLED.
	// V115+V116 now prevent the Blit3D MCE that caused GPU rendering failure.
	// Killing IOAccelDisplayPipeUserClient2 every 2s blocks WindowServer's main
	// thread mid-IOKit-call → userspace watchdog fires at T+40s and T+80s.
	// Re-enable only if GPU rendering is still broken after V115/V116 testing.
	/*
	{
		const int v77KillDelay = getV77KillDelayIterations();
		if (v77KillDelay > 0 && v60Count <= v77KillDelay) {
			SYSLOG("ngreen", "V77: kill delayed at iter %d (ngreenV77DelayKill=%d)",
			       v60Count, v77KillDelay);
		} else {
		OSIterator *dpIter = svc->getClientIterator();
		if (dpIter) {
			OSObject *dpObj;
			int dpKilled = 0;
			while ((dpObj = dpIter->getNextObject())) {
				auto *dpChild = OSDynamicCast(IOService, dpObj);
				if (dpChild) {
					const char *dpCn = dpChild->getMetaClass()->getClassName();
					if (dpCn && strstr(dpCn, "DisplayPipe")) {
						SYSLOG("ngreen", "V77: TERMINATING %s (st=0x%llx) to prevent WS GPU compositing crash",
							   dpCn, (unsigned long long)dpChild->getState());
						dpChild->terminate(kIOServiceRequired);
						dpKilled++;
					}
				}
			}
			dpIter->release();
			if (dpKilled > 0) {
				SYSLOG("ngreen", "V77: Killed %d display pipe client(s) at iter %d", dpKilled, v60Count);
			}
		}
		}
	}
	*/

	// 5. V60: error suppression path. Default is read-only for stability.
	// Use -ngreenv60rw to enable active register writes during monitor ticks.
	/*if (v60Aggressive) {
		if (realErr) {
			NGreen::callback->writeReg32(ERROR_GEN6, 0x0);
		}
		// Re-mask EMR every cycle — Apple may unmask during error recovery attempts
		if (emr != 0xFFFFFFFF) {
			NGreen::callback->writeReg32(RING_EMR(RENDER_RING_BASE), 0xFFFFFFFF);
		}
		
		// ── V79: Plane linearization (brief Apple logo flash) — aggressive mode only ──
		// Boot log shows SURF=0x0 for iters 1–6; SURF becomes non-zero (tiled) at iter 7 (~14s).
		// Old cadence (<=5, 10, 20, 30) skipped iter 7/8/9 — the first 6s window where the plane
		// is tiled. Writing at iter 10 (~20s) is too late: the login screen is already up and the
		// Apple logo phase has ended. Fix: fire every tick from 1–12 so we catch iter 7 immediately
		// (first time SURF is mapped and tiling != 0) while the Apple logo may still be on screen.
		if (v60Count <= 5 || v60Count == 10 || v60Count == 20 || v60Count == 30) {
			uint32_t planCtl  = NGreen::callback->readReg32(0x70180); // PLANE_CTL
			uint32_t planStrd = NGreen::callback->readReg32(0x70188); // PLANE_STRIDE
			uint32_t tiling = (planCtl >> 10) & 0x7; // bits[12:10]
			if (tiling != 0) {
				uint32_t newCtl = planCtl & ~(0x7u << 10); // clear tiling -> linear
				uint32_t newStrd = planStrd;
				if (tiling == 1) {
					newStrd = planStrd * 8;
				} else if (tiling == 4) {
					newStrd = planStrd * 16;
				}
				NGreen::callback->writeReg32(0x70180, newCtl);
				NGreen::callback->writeReg32(0x70188, newStrd);
				uint32_t planSurf = NGreen::callback->readReg32(0x7019C);
				NGreen::callback->writeReg32(0x7019C, planSurf);
				SYSLOG("ngreen", "V79[%d]: tiling %d->linear CTL 0x%x->0x%x STRIDE 0x%x->0x%x SURF=0x%x",
					   v60Count, tiling, planCtl, newCtl, planStrd, newStrd, planSurf);
			} else {
				SYSLOG("ngreen", "V79[%d]: already linear CTL=0x%x STRIDE=0x%x", v60Count, planCtl, planStrd);
			}
		}
	}*/

	// 5. V60: ACTIVE error suppression (V57 proven approach)
	//    Keep this write path strictly opt-in via -ngreenv60rw.
	/*if (v60Aggressive) {
		if (realErr) {
			NGreen::callback->writeReg32(ERROR_GEN6, 0x0);
		}
		// Re-mask EMR every cycle — Apple may unmask during error recovery attempts
		if (emr != 0xFFFFFFFF) {
			NGreen::callback->writeReg32(RING_EMR(RENDER_RING_BASE), 0xFFFFFFFF);
		}
	}*/
	
	// 6. Log with ring + CSB focus
	uint32_t postErr = NGreen::callback->readReg32(ERROR_GEN6);
	uint32_t gtDw0   = NGreen::callback->readReg32(GEN11_GT_INTR_DW0);
	uint32_t rcIntr  = NGreen::callback->readReg32(GEN11_RENDER_COPY_INTR_ENABLE);
	SYSLOG("ngreen", "V60M[%d]: ERR=0x%x->0x%x HEAD=0x%x TAIL=0x%x CTL=0x%x EMR=0x%x EXEC=0x%x CSB=0x%x ch=%d dev=0x%llx%s%s",
		   v60Count, realErr, postErr, rcsHead, rcsTail, rcsCtl, emr,
		   execStatus, csbPtr, childCount, (unsigned long long)accelDevState,
		   headChanged ? " HEAD_MOVED!" : "",
		   tailChanged ? " TAIL_MOVED!" : "");
	SYSLOG("ngreen", "V66M[%d]: ACTHD=0x%x CCID=0x%x FAULT=0x%x GT_DW0=0x%x RC_EN=0x%x",
		   v60Count, acthd, ccid, ringFault, gtDw0, rcIntr);
	// V68: Log TLB fault data when ERROR_GEN6 fires — shows faulting address
	if (realErr) {
		uint32_t tlb0 = NGreen::callback->readReg32(GEN8_FAULT_TLB_DATA0);
		uint32_t tlb1 = NGreen::callback->readReg32(GEN8_FAULT_TLB_DATA1);
		SYSLOG("ngreen", "V68F[%d]: ERR=0x%x TLB0=0x%x TLB1=0x%x", v60Count, realErr, tlb0, tlb1);
	}
	
	// ── V64: CSB buffer dump + interrupt mask diagnostics + CSB read pointer advance ──
	if (v60Count == 1) {
		// Dump all 6 CSB entries (context status buffer) — GPU writes these during context switches
		for (int i = 0; i < 6; i++) {
			uint32_t csbHi = NGreen::callback->readReg32(RING_CONTEXT_STATUS_BUF_HI(RENDER_RING_BASE, i));
			uint32_t csbLo = NGreen::callback->readReg32(RING_CONTEXT_STATUS_BUF(RENDER_RING_BASE, i));
			SYSLOG("ngreen", "V64: CSB[%d] = 0x%x:0x%x", i, csbHi, csbLo);
		}
		// Dump interrupt enable + mask registers for RCS
		uint32_t rcIntrEn   = NGreen::callback->readReg32(GEN11_RENDER_COPY_INTR_ENABLE);
		uint32_t rcsIntrMask = NGreen::callback->readReg32(GEN11_RCS0_RSVD_INTR_MASK);
		uint32_t gtIntrDw0  = NGreen::callback->readReg32(GEN11_GT_INTR_DW0);
		uint32_t mstrIrq    = NGreen::callback->readReg32(GEN11_GFX_MSTR_IRQ);
		SYSLOG("ngreen", "V64: RC_INTR_EN=0x%x RCS_INTR_MASK=0x%x GT_DW0=0x%x MSTR=0x%x",
			   rcIntrEn, rcsIntrMask, gtIntrDw0, mstrIrq);
		// Dump identity registers
		uint32_t ident0 = NGreen::callback->readReg32(GEN11_INTR_IDENTITY_REG0);
		uint32_t ident1 = NGreen::callback->readReg32(GEN11_INTR_IDENTITY_REG1);
		SYSLOG("ngreen", "V64: INTR_IDENT0=0x%x INTR_IDENT1=0x%x", ident0, ident1);
		
		// ── V67: Enhanced scheduler + workloop + event source diagnostics ──
		// ── V68: + fault TLB data, e08obj class, early sched clear ──
		{
			// V68: Read fault detail registers (TLB data gives faulting address)
			uint32_t tlbData0 = NGreen::callback->readReg32(GEN8_FAULT_TLB_DATA0);
			uint32_t tlbData1 = NGreen::callback->readReg32(GEN8_FAULT_TLB_DATA1);
			uint32_t gucStatus = NGreen::callback->readReg32(0xC000); // GUC_STATUS
			uint32_t rcsEir = NGreen::callback->readReg32(RENDER_RING_BASE + 0xB0); // RING_EIR
			SYSLOG("ngreen", "V68: TLB_DATA0=0x%x TLB_DATA1=0x%x GUC=0x%x EIR=0x%x",
				tlbData0, tlbData1, gucStatus, rcsEir);

			uint64_t schedPtr = getMember<uint64_t>(svc, 0xe00);
			if (schedPtr) {
				SYSLOG("ngreen", "V67: scheduler ptr=0x%llx", (unsigned long long)schedPtr);
				auto *schedBase = reinterpret_cast<uint8_t *>(schedPtr);
				// V67: Expanded dump — 0x000-0x400 (128 QWORDs)
				for (int i = 0; i < 128; i++) {
					uint64_t val = *reinterpret_cast<uint64_t *>(schedBase + i * 8);
					if (val != 0) {  // Only log non-zero to reduce noise
						SYSLOG("ngreen", "V67: sched[0x%03x]=0x%016llx", i * 8, (unsigned long long)val);
					}
				}
				
				// V68: Clear sched error EARLY (don't wait for iteration 5).
				// Clearing an error flag is safe regardless of V60 mode — the scheduler
				// error 0x7b blocks all GPU submissions and must be cleared on boot.
				uint32_t schedErr = *reinterpret_cast<uint32_t *>(schedBase + 0x0C);
				if (schedErr) {
					*reinterpret_cast<uint32_t *>(schedBase + 0x0C) = 0;
					*reinterpret_cast<uint32_t *>(schedBase + 0x00) = 0;
					SYSLOG("ngreen", "V68: early sched clear err=0x%x->0x%x flag=0x0",
						schedErr, *reinterpret_cast<uint32_t *>(schedBase + 0x0C));
				}
			} else {
				SYSLOG("ngreen", "V67: scheduler ptr is NULL!");
			}
			
			// V67: Dump object at accel[0xe08] — may be the actual scheduler C++ object
			uint64_t schedObj = getMember<uint64_t>(svc, 0xe08);
			if (schedObj) {
				auto *objBase = reinterpret_cast<uint8_t *>(schedObj);
				// First 8 bytes should be vtable pointer for a C++ object
				uint64_t vtable = *reinterpret_cast<uint64_t *>(objBase);
				// V68: Identify class via getMetaClass()
				auto *e08Obj = reinterpret_cast<OSObject *>(schedObj);
				const char *e08Class = "?";
				if (e08Obj->getMetaClass()) {
					e08Class = e08Obj->getMetaClass()->getClassName();
				}
				SYSLOG("ngreen", "V68: accel[0xe08] obj=0x%llx vtable=0x%llx class=%s",
					(unsigned long long)schedObj, (unsigned long long)vtable, e08Class);
				// Dump first 256 bytes, non-zero only
				for (int i = 0; i < 32; i++) {
					uint64_t val = *reinterpret_cast<uint64_t *>(objBase + i * 8);
					if (val != 0) {
						SYSLOG("ngreen", "V68: e08obj[0x%03x]=0x%016llx", i * 8, (unsigned long long)val);
					}
				}
			}
			
			// V67: Dump objects at accel[0xe10..0xe38] — identify by vtable class
			for (int idx = 0; idx < 6; idx++) {
				uint64_t objPtr = getMember<uint64_t>(svc, 0xe10 + idx * 8);
				if (objPtr) {
					auto *obj = reinterpret_cast<OSObject *>(objPtr);
					const char *clsName = obj->getMetaClass() ? obj->getMetaClass()->getClassName() : "?";
					SYSLOG("ngreen", "V67: accel[0x%03x]=0x%llx class=%s",
						0xe10 + idx * 8, (unsigned long long)objPtr, clsName);
				}
			}
			
			// V67: Workloop event source chain enumeration
			auto *wl = svc->getWorkLoop();
			SYSLOG("ngreen", "V67: workLoop=%s", wl ? "EXISTS" : "NULL");
			if (wl) {
				SYSLOG("ngreen", "V67: workLoop class=%s ptr=0x%llx",
					wl->getMetaClass()->getClassName(), (unsigned long long)wl);
				// Dump workloop object — first 128 bytes to find event source chain
				auto *wlBase = reinterpret_cast<uint8_t *>(wl);
				for (int i = 0; i < 16; i++) {
					uint64_t val = *reinterpret_cast<uint64_t *>(wlBase + i * 8);
					SYSLOG("ngreen", "V67: wl[0x%02x]=0x%016llx", i * 8, (unsigned long long)val);
				}
				
				// V67: Walk event source chain from workloop dump.
				// IOWorkLoop layout: [0x00]=vtable [0x08-0x10]=OSObject fields
				// [0x18]=gateLock [0x20]=eventChain [0x28]=controlG [0x30]=workToDo etc.
				// Read eventChain pointer (offset ~0x20 or thereabouts in the dump above)
				// and follow the chain manually.
				uint64_t eventChain = *reinterpret_cast<uint64_t *>(wlBase + 0x20);
				SYSLOG("ngreen", "V67: wl eventChain=0x%016llx", (unsigned long long)eventChain);
				int esIdx = 0;
				uint64_t esPtr = eventChain;
				while (esPtr && esIdx < 16) {
					auto *esObj = reinterpret_cast<OSObject *>(esPtr);
					const char *esClass = "?";
					if (esObj->getMetaClass()) {
						esClass = esObj->getMetaClass()->getClassName();
					}
					SYSLOG("ngreen", "V67: eventSource[%d]: class=%s ptr=0x%016llx",
						esIdx, esClass, (unsigned long long)esPtr);
					// IOEventSource::eventChainNext is typically at offset 0x10
					auto *esBase = reinterpret_cast<uint8_t *>(esPtr);
					esPtr = *reinterpret_cast<uint64_t *>(esBase + 0x10);
					esIdx++;
				}
				SYSLOG("ngreen", "V67: workLoop has %d event sources in chain", esIdx);
			}
			
			// V67: Key accelerator fields
			for (int i = 0; i < 8; i++) {
				uint64_t val = getMember<uint64_t>(svc, 0xe00 + i * 8);
				SYSLOG("ngreen", "V67: accel[0x%03x]=0x%016llx", 0xe00 + i * 8, (unsigned long long)val);
			}
			
			// V70: Read ACTUAL GGTT PTEs from correct base (0x800000, not the 0x100000
			// fence registers that V68 used). Each PTE is 8 bytes (64-bit).
			// PTE format: phys_addr[47:12] | flags[11:0], bit 0 = VALID/PRESENT.
			SYSLOG("ngreen", "V70: GGTT PTE dump (base=0x%x):", GEN8_GGTT_PTE_BASE);
			for (int pg = 0; pg < 16; pg++) {
				uint32_t pteLo = NGreen::callback->readReg32(GGTT_PTE_LO(pg));
				uint32_t pteHi = NGreen::callback->readReg32(GGTT_PTE_HI(pg));
				SYSLOG("ngreen", "V70: GGTT[%2d] = 0x%08x:%08x %s",
					   pg, pteHi, pteLo, (pteLo & 1) ? "VALID" : "INVALID");
			}
			// Check pages around stolen memory boundary (128MB = 0x8000 pages)
			for (int i = 0; i < 4; i++) {
				int pg = 0x7FFE + i;
				uint32_t pteLo = NGreen::callback->readReg32(GGTT_PTE_LO(pg));
				uint32_t pteHi = NGreen::callback->readReg32(GGTT_PTE_HI(pg));
				SYSLOG("ngreen", "V70: GGTT[0x%x] = 0x%08x:%08x %s",
					   pg, pteHi, pteLo, (pteLo & 1) ? "VALID" : "INVALID");
			}
			// MMIO BAR length — tells us if GGTT PTE access is direct or indirect
			SYSLOG("ngreen", "V70: rmmio length=0x%llx (GGTT direct=%s)",
				   (unsigned long long)NGreen::callback->rmmio->getLength(),
				   (GEN8_GGTT_PTE_BASE + 16*8 <= NGreen::callback->rmmio->getLength()) ? "yes" : "no(indirect)");
		}
	}
	
	// V64: On iteration 3, advance CSB read pointer to match write pointer
	// CSB ptr format: bits[10:8]=write ptr (GPU), bits[2:0]=read ptr (software)
	// If write > read, scheduler is stuck waiting for CSB processing
	if (v60Count == 3) {
		uint32_t csbPtrNow = NGreen::callback->readReg32(RING_CONTEXT_STATUS_PTR(RENDER_RING_BASE));
		uint32_t writeIdx = (csbPtrNow >> 8) & 0x7;
		uint32_t readIdx  = csbPtrNow & 0x7;
		SYSLOG("ngreen", "V64: CSB ptr=0x%x write=%d read=%d", csbPtrNow, writeIdx, readIdx);
		if (writeIdx != readIdx && v60Aggressive) {
			// Advance read pointer to match write pointer
			uint32_t newPtr = (csbPtrNow & ~0x7) | (writeIdx & 0x7);
			NGreen::callback->writeReg32(RING_CONTEXT_STATUS_PTR(RENDER_RING_BASE), newPtr);
			uint32_t verify = NGreen::callback->readReg32(RING_CONTEXT_STATUS_PTR(RENDER_RING_BASE));
			SYSLOG("ngreen", "V64: CSB read ptr advanced %d->%d (wrote 0x%x, readback 0x%x)",
				   readIdx, writeIdx, newPtr, verify);
		} else if (writeIdx != readIdx) {
			SYSLOG("ngreen", "V64: read-only mode (use -ngreenv60rw to advance CSB read ptr)");
		} else {
			SYSLOG("ngreen", "V64: CSB ptrs already matched (write=read=%d)", writeIdx);
		}
	}
	
	// V65: Enforce RCS0 interrupt enable on EVERY iteration (moved from V64 iteration 5).
	// V64 proved the fix at T+10s was too late — scheduler already gave up.
	// Now combined with V65 pre-start + V65W watchdog fixes for full coverage.
	/*if (v60Aggressive) {
		uint32_t rcIntrEn = NGreen::callback->readReg32(GEN11_RENDER_COPY_INTR_ENABLE);
		uint32_t rcsMask  = NGreen::callback->readReg32(GEN11_RCS0_RSVD_INTR_MASK);
		
		// Tier-1 IRQ policy: RCS only on spoofed non-TGL by default.
		uint32_t wantBits = getV65Tier1WantBits(NGreen::callback->isRealTGL);
		if ((rcIntrEn & wantBits) != wantBits) {
			uint32_t newEn = rcIntrEn | wantBits;
			NGreen::callback->writeReg32(GEN11_RENDER_COPY_INTR_ENABLE, newEn);
			if (v60Count <= 3) {
				SYSLOG("ngreen", "V65M[%d]: tier-1 fix 0x%x->0x%x", v60Count, rcIntrEn,
					NGreen::callback->readReg32(GEN11_RENDER_COPY_INTR_ENABLE));
			}
		}
		// Unmask context-switch + user interrupt for RCS (0 = unmasked, 1 = masked)
		uint32_t wantUnmasked = GT_CONTEXT_SWITCH_INTERRUPT | GT_RENDER_USER_INTERRUPT;
		if (rcsMask & wantUnmasked) {
			uint32_t newMask = rcsMask & ~wantUnmasked;
			NGreen::callback->writeReg32(GEN11_RCS0_RSVD_INTR_MASK, newMask);
			if (v60Count <= 3) {
				SYSLOG("ngreen", "V65M[%d]: tier-2 fix mask 0x%x->0x%x", v60Count, rcsMask, newMask);
			}
		}
	}*/

	// V65: Enforce RCS0 interrupt enable on EVERY iteration (moved from V64 iteration 5).
	// V64 proved the fix at T+10s was too late — scheduler already gave up.
	// Now combined with V65 pre-start + V65W watchdog fixes for full coverage.
	/*if (v60Aggressive) {
		uint32_t rcIntrEn = NGreen::callback->readReg32(GEN11_RENDER_COPY_INTR_ENABLE);
		uint32_t rcsMask  = NGreen::callback->readReg32(GEN11_RCS0_RSVD_INTR_MASK);
		
		// Tier-1 IRQ policy follows V65 helper (RCS-only on spoof path unless V142 orig/BCS requested).
		uint32_t wantBits = getV65Tier1WantBits(NGreen::callback->isRealTGL);
		if ((rcIntrEn & wantBits) != wantBits) {
			uint32_t newEn = rcIntrEn | wantBits;
			NGreen::callback->writeReg32(GEN11_RENDER_COPY_INTR_ENABLE, newEn);
			if (v60Count <= 3) {
				SYSLOG("ngreen", "V65M[%d]: tier-1 fix 0x%x->0x%x", v60Count, rcIntrEn,
					NGreen::callback->readReg32(GEN11_RENDER_COPY_INTR_ENABLE));
			}
		}
		// Unmask context-switch + user interrupt for RCS (0 = unmasked, 1 = masked)
		uint32_t wantUnmasked = GT_CONTEXT_SWITCH_INTERRUPT | GT_RENDER_USER_INTERRUPT;
		if (rcsMask & wantUnmasked) {
			uint32_t newMask = rcsMask & ~wantUnmasked;
			NGreen::callback->writeReg32(GEN11_RCS0_RSVD_INTR_MASK, newMask);
			if (v60Count <= 3) {
				SYSLOG("ngreen", "V65M[%d]: tier-2 fix mask 0x%x->0x%x", v60Count, rcsMask, newMask);
			}
		}
	}*/
	
	// ── V79: Plane monitor (strictly read-only) ──
	// Any plane-format writes here have caused either WS crash loops or WS hangs.
	// Keep this path logging-only; never modify PLANE_CTL/STRIDE/SURF in V60.
	/*{
		uint32_t planCtl  = NGreen::callback->readReg32(0x70180); // PLANE_CTL
		uint32_t planStrd = NGreen::callback->readReg32(0x70188); // PLANE_STRIDE
		uint32_t planSurf = NGreen::callback->readReg32(0x7019C); // PLANE_SURF
		uint32_t planSize = NGreen::callback->readReg32(0x70190); // PLANE_SIZE
		uint32_t planPos  = NGreen::callback->readReg32(0x7018C); // PLANE_POS
		uint32_t pipeConf = NGreen::callback->readReg32(0x70008); // PIPE_CONF_A
		uint32_t tiling = (planCtl >> 10) & 0x7; // bits[12:10]

		// Always log plane state for diagnostics
		SYSLOG("ngreen", "V79[%d]: PIPE=0x%x CTL=0x%x STRIDE=0x%x SURF=0x%x SIZE=0x%x POS=0x%x tiling=%d",
			   v60Count, pipeConf, planCtl, planStrd, planSurf, planSize, planPos, tiling);
	}*/

	// ── V79: Plane monitor / experimental linearization ──
	// The old copy only reached brief first-light when the experimental path forced
	// the scanout plane to linear and re-armed PLANE_SURF. Keep the default path
	// read-only; restore the old behavior only with -ngreenexp.
	/*if (isExperimentalMonitorEnabled() && v60Aggressive ) {
		if (v60Count <= 5 || v60Count == 10 || v60Count == 20 || v60Count == 30) {
			uint32_t planCtl  = NGreen::callback->readReg32(0x70180); // PLANE_CTL
			uint32_t planStrd = NGreen::callback->readReg32(0x70188); // PLANE_STRIDE
			uint32_t planSurf = NGreen::callback->readReg32(0x7019C);
			uint32_t tiling = (planCtl >> 10) & 0x7; // bits[12:10]
			// V99S already ensures STRIDE=0xa0 and CTL=Y-tiled before every SURF arm.
			// Do NOT re-convert tiling or recalculate stride (those are now correct).
			// Just enforce correct values and re-arm SURF to keep the display engine live.
			// Skip if SURF=0 (plane disabled — arming a null surface causes garbage).
			if (planSurf != 0) {
				uint32_t neededStrd = 0xa0;
				uint32_t neededCtl  = (planCtl & ~(0x7u << 10)) | (0x4u << 10); // Y-tiled
				bool strdWrong  = (planStrd != neededStrd);
				bool tilingWrong = (tiling != 4);
				if (strdWrong)   NGreen::callback->writeReg32(0x70188, neededStrd);
				if (tilingWrong) NGreen::callback->writeReg32(0x70180, neededCtl);
				NGreen::callback->writeReg32(0x7019C, planSurf); // re-arm
				SYSLOG("ngreen", "V79RW[%d]: CTL=0x%x->0x%x STRIDE=0x%x->0x%x SURF=0x%x",
					   v60Count,
					   planCtl,  (tilingWrong ? neededCtl  : planCtl),
					   planStrd, (strdWrong   ? neededStrd : planStrd),
					   planSurf);
			} else {
				SYSLOG("ngreen", "V79RW[%d]: SURF=0 skip. CTL=0x%x STRIDE=0x%x tiling=%d",
					   v60Count, planCtl, planStrd, tiling);
			}
		}
	} else {
		uint32_t planCtl  = NGreen::callback->readReg32(0x70180); // PLANE_CTL
		uint32_t planStrd = NGreen::callback->readReg32(0x70188); // PLANE_STRIDE
		uint32_t planSurf = NGreen::callback->readReg32(0x7019C); // PLANE_SURF
		uint32_t planSize = NGreen::callback->readReg32(0x70190); // PLANE_SIZE
		uint32_t planPos  = NGreen::callback->readReg32(0x7018C); // PLANE_POS
		uint32_t pipeConf = NGreen::callback->readReg32(0x70008); // PIPE_CONF_A
		uint32_t tiling = (planCtl >> 10) & 0x7; // bits[12:10]
		SYSLOG("ngreen", "V79[%d]: PIPE=0x%x CTL=0x%x STRIDE=0x%x SURF=0x%x SIZE=0x%x POS=0x%x tiling=%d",
			   v60Count, pipeConf, planCtl, planStrd, planSurf, planSize, planPos, tiling);

		// V105B: same blanking-pedestal check as V105, applied here after V79 reads SURF.
		if (planSurf != 0) {
			NGreen::callback->writeReg32(0x4A400, 0);    // index 0
			uint32_t g0b  = NGreen::callback->readReg32(0x4A404);
			NGreen::callback->writeReg32(0x4A400, 128);
			uint32_t g128 = NGreen::callback->readReg32(0x4A404);
			if (g0b == g128 || g128 == 0) {
				static int v105bCount = 0;
				if (v105bCount < 10) {
					v105bCount++;
					SYSLOG("ngreen", "V105B[%d]: Gamma bad (iter %d, SURF=0x%x g0=0x%x g128=0x%x) — linear LUT",
					       v105bCount, v60Count, planSurf, g0b, g128);
				}
				NGreen::callback->writeReg32(0x4A400, 0x8000);
				for (int i = 0; i < 256; i++) {
					uint32_t v10 = (uint32_t)i * 4;
					NGreen::callback->writeReg32(0x4A404, (v10 << 20) | (v10 << 10) | v10);
				}
			}
		}
	}*/

	// ── V75: Display pipeline register dump — diagnose black screen ──
	// System stays alive but display is black. Read pipe/plane/transcoder/backlight
	// registers to understand what state the display hardware is in.
	if (v60Count == 3 || v60Count == 30) {
		// Pipe A config
		uint32_t pipeConf  = NGreen::callback->readReg32(0x70008); // PIPE_CONF_A
		uint32_t pipeSrc   = NGreen::callback->readReg32(0x6001C); // PIPE_SRCSZ_A
		// Plane 1 on Pipe A
		uint32_t planCtl   = NGreen::callback->readReg32(0x70180); // PLANE_CTL
		uint32_t planStrd  = NGreen::callback->readReg32(0x70188); // PLANE_STRIDE
		uint32_t planSurf  = NGreen::callback->readReg32(0x7019C); // PLANE_SURF
		uint32_t planSize  = NGreen::callback->readReg32(0x70190); // PLANE_SIZE
		uint32_t planPos   = NGreen::callback->readReg32(0x7018C); // PLANE_POS
		uint32_t planOff   = NGreen::callback->readReg32(0x70194); // PLANE_OFFSET
		// Transcoder A
		uint32_t transConf = NGreen::callback->readReg32(0x60008); // TRANS_CONF_A (or PIPE_CONF for ICL+)
		uint32_t transH    = NGreen::callback->readReg32(0x60000); // HTOTAL_A
		uint32_t transV    = NGreen::callback->readReg32(0x6000C); // VTOTAL_A
		// DDI / port
		uint32_t ddiFuncA  = NGreen::callback->readReg32(0x60400); // DDI_FUNC_CTL_A (trans EDP on TGL)
		uint32_t ddiFunc1  = NGreen::callback->readReg32(0x60100); // DDI_FUNC_CTL_1 (trans A)
		// Backlight
		uint32_t blcPwm    = NGreen::callback->readReg32(0xC8250); // BLC_PWM_CTL2
		uint32_t blcDuty   = NGreen::callback->readReg32(0xC8254); // BLC_PWM_DATA / duty cycle
		uint32_t sblcPwm   = NGreen::callback->readReg32(0xC8254); // South BLC_PWM_CTL
		// Power wells
		uint32_t pwrWell   = NGreen::callback->readReg32(0x45400); // PWR_WELL_CTL2 (ICL+)
		uint32_t dcState   = NGreen::callback->readReg32(0x45504); // DC_STATE_EN

		SYSLOG("ngreen", "V75[%d]: PIPE_CONF=0x%x PIPE_SRC=0x%x", v60Count, pipeConf, pipeSrc);
		SYSLOG("ngreen", "V75[%d]: PLANE_CTL=0x%x STRIDE=0x%x SURF=0x%x SIZE=0x%x POS=0x%x OFF=0x%x",
			   v60Count, planCtl, planStrd, planSurf, planSize, planPos, planOff);
		SYSLOG("ngreen", "V75[%d]: TRANS_CONF=0x%x HTOTAL=0x%x VTOTAL=0x%x",
			   v60Count, transConf, transH, transV);
		SYSLOG("ngreen", "V75[%d]: DDI_FUNC_EDP=0x%x DDI_FUNC_A=0x%x",
			   v60Count, ddiFuncA, ddiFunc1);
		SYSLOG("ngreen", "V75[%d]: BLC_PWM=0x%x BLC_DUTY=0x%x SBLC=0x%x",
			   v60Count, blcPwm, blcDuty, sblcPwm);
		SYSLOG("ngreen", "V75[%d]: PWR_WELL=0x%x DC_STATE=0x%x",
			   v60Count, pwrWell, dcState);

		// V103P removed (was: every V60 tick, force DC_STATE_EN back to 0 when ADL-P
		// DMC is active — third belt of the V103 trio). Now read-only: log the value
		// when non-zero so we can see when Apple's DMC actually wants to enter a DC
		// state. With V103 raWriteRegister32-side and V103F FastWrite-side also off,
		// this is the full "no DC_STATE_EN block" experiment.
		if (NGreen::callback->dmcIsAdlp && dcState != 0)
			NGreen::callback->adlpDcExit("V60");
		// V105: Pipe-A gamma LUT enforcement — write linear pass-through when LUT is bad.
		// The Apple driver enables precision gamma mode before WindowServer writes the actual
		// LUT.  Two bad states are observed:
		//   zero LUT (g[128]=0): all pixels map to black
		//   blanking pedestal (g[128]=0x8020080, R=G=B=128/1023): uniform dim grey —
		//   the Apple IGFB power-management code sets this during display blanking and
		//   does not clear it before WindowServer takes over.  Both states cause the
		//   display to appear black/dark regardless of framebuffer content.
		// Detect: sample entries 0 and 128; if they are equal (constant LUT = blanking)
		// or both are zero, write a linear 8→10-bit pass-through until WS initialises.
		// PAL_PREC_DATA (0x4A404) format: bits[29:20]=red, [19:10]=green, [9:0]=blue.
		{
			uint32_t planSurf = NGreen::callback->readReg32(0x7019C); // PLANE_SURF_A
			if (planSurf != 0) {
				NGreen::callback->writeReg32(0x4A400, 0);    // PAL_PREC_INDEX = 0
				uint32_t g0   = NGreen::callback->readReg32(0x4A404);
				NGreen::callback->writeReg32(0x4A400, 128);  // PAL_PREC_INDEX = 128
				uint32_t g128 = NGreen::callback->readReg32(0x4A404);
				// Constant LUT (all entries equal) = blanking or zero = bad state
				if (g0 == g128 || g128 == 0) {
					static int v105Count = 0;
					if (v105Count < 10) {
						v105Count++;
						SYSLOG("ngreen", "V105[%d]: Gamma bad at iter %d (g0=0x%x g128=0x%x) — linear pass-through",
						       v105Count, v60Count, g0, g128);
					}
					// Write linear LUT: set index=0 + AUTO_INCREMENT (bit 15 = 0x8000)
					NGreen::callback->writeReg32(0x4A400, 0x8000);
					for (int i = 0; i < 256; i++) {
						uint32_t v10 = (uint32_t)i * 4;
						NGreen::callback->writeReg32(0x4A404, (v10 << 20) | (v10 << 10) | v10);
					}
				}
			}
		}

		// V104P removed (was: V60-tick log "V195 miss?" if CTL1 != uefiCtl1 | 0x401).
		// V195 is gone (passthrough), so the "miss" framing is meaningless. The V60 V75
		// SYSLOG above already prints PWR_WELL=0x%x every tick, so CTL1 drift is observable
		// without this duplicate log line.
	}

	// ── V76: Deep display diagnostic + framebuffer physical write test ──
	// V75 proved: ALL display regs are correctly configured (pipe, plane, DDI, backlight ON).
	// Black screen must be because SURF=0x412ad000 points to unwritten (zeroed) memory.
	// Verify GGTT mapping, check WM/PSR, and write a white test pattern directly
	// to the framebuffer surface physical memory to prove the display pipeline works.
	if (v60Count == 5) {
		// 1. Read PLANE_SURF to get current surface GGTT address
		uint32_t surfAddr = NGreen::callback->readReg32(0x7019C); // PLANE_SURF
		uint32_t surfPage = surfAddr >> 12;  // GGTT page number

		// 2. Read GGTT PTE for this page — verify mapping is valid
		uint32_t pteLo = NGreen::callback->readReg32(GGTT_PTE_LO(surfPage));
		uint32_t pteHi = NGreen::callback->readReg32(GGTT_PTE_HI(surfPage));
		uint64_t pte = ((uint64_t)pteHi << 32) | pteLo;
		uint64_t physAddr = pte & 0x0000FFFFFFFFF000ULL;
		bool pteValid = (pteLo & 0x1) != 0;
		SYSLOG("ngreen", "V76[%d]: SURF=0x%x page=0x%x PTE=0x%x:%08x phys=0x%llx valid=%d",
			   v60Count, surfAddr, surfPage, pteHi, pteLo,
			   (unsigned long long)physAddr, pteValid);

		// Also check a few neighboring GGTT pages for the surface
		for (int i = 1; i <= 3; i++) {
			uint32_t nLo = NGreen::callback->readReg32(GGTT_PTE_LO(surfPage + i));
			uint32_t nHi = NGreen::callback->readReg32(GGTT_PTE_HI(surfPage + i));
			uint64_t nPhys = (((uint64_t)nHi << 32) | nLo) & 0x0000FFFFFFFFF000ULL;
			SYSLOG("ngreen", "V76[%d]: SURF+%d PTE=0x%x:%08x phys=0x%llx v=%d",
				   v60Count, i, nHi, nLo, (unsigned long long)nPhys, nLo & 1);
		}

		// 3. Watermark registers — if wrong, the plane gets no FIFO bandwidth → blank
		uint32_t wm0 = NGreen::callback->readReg32(0x70240); // CUR_WM_A_0 (WM level 0)
		uint32_t wm1 = NGreen::callback->readReg32(0x70244); // CUR_WM_A_1
		uint32_t planWm0 = NGreen::callback->readReg32(0x70268); // PLANE_WM_A_0 (plane 1 WM level 0)
		uint32_t planWm1 = NGreen::callback->readReg32(0x7026C); // PLANE_WM_A_1
		uint32_t planWmT = NGreen::callback->readReg32(0x70278); // PLANE_WM_TRANS (transition WM)
		SYSLOG("ngreen", "V76[%d]: WM cur0=0x%x cur1=0x%x plan0=0x%x plan1=0x%x planT=0x%x",
			   v60Count, wm0, wm1, planWm0, planWm1, planWmT);

		// 4. PSR—Panel Self-Refresh: if active and confused, panel may show stale/black
		uint32_t psrCtl  = NGreen::callback->readReg32(0x64800); // EDP_PSR_CTL
		uint32_t psrSts  = NGreen::callback->readReg32(0x64840); // EDP_PSR_STATUS
		uint32_t psrCtl2 = NGreen::callback->readReg32(0x60900); // EDP_PSR2_CTL
		SYSLOG("ngreen", "V76[%d]: PSR_CTL=0x%x PSR_STATUS=0x%x PSR2_CTL=0x%x",
			   v60Count, psrCtl, psrSts, psrCtl2);

		// 5. Gamma LUT sample — if gamma table is zeroed, all output = black.
		// In read-only mode keep current index untouched and only sample current entry.
		uint32_t gammaIdx = NGreen::callback->readReg32(0x4A400); // PREC_PAL_INDEX_A
		uint32_t gamma0 = 0;
		uint32_t gamma128 = 0;
		uint32_t gamma255 = 0;
		if (v60Aggressive) {
			NGreen::callback->writeReg32(0x4A400, 0);                 // Set index to 0
			gamma0 = NGreen::callback->readReg32(0x4A404);            // PREC_PAL_DATA_A
			NGreen::callback->writeReg32(0x4A400, 128);               // Mid-range index
			gamma128 = NGreen::callback->readReg32(0x4A404);
			NGreen::callback->writeReg32(0x4A400, 255);               // Near max index
			gamma255 = NGreen::callback->readReg32(0x4A404);
			NGreen::callback->writeReg32(0x4A400, gammaIdx);          // Restore original index
		} else {
			gamma0 = NGreen::callback->readReg32(0x4A404);
			gamma128 = gamma0;
			gamma255 = gamma0;
		}
		SYSLOG("ngreen", "V76[%d]: GAMMA idx_was=0x%x g[0]=0x%x g[128]=0x%x g[255]=0x%x",
			   v60Count, gammaIdx, gamma0, gamma128, gamma255);

		// (V105 now runs every tick in the periodic section above)

		// 6. Framebuffer physical read test — read pixels from the display surface
		// to check current content. V83 handles filling; V76 only reads now.
		if (pteValid && physAddr != 0) {
			auto *desc = IOMemoryDescriptor::withPhysicalAddress(
				(IOPhysicalAddress)physAddr, 4096, kIODirectionIn);
			if (desc) {
				auto *map = desc->createMappingInTask(kernel_task, 0,
					kIOMapAnywhere | kIOMapInhibitCache, 0, 4096);
				if (map) {
					volatile uint32_t *fb = (volatile uint32_t *)map->getVirtualAddress();
					SYSLOG("ngreen", "V76[%d]: READ px[0]=0x%x px[512]=0x%x px[1023]=0x%x phys=0x%llx",
						   v60Count, fb[0], fb[512], fb[1023],
						   (unsigned long long)physAddr);
					map->release();
				}
				desc->release();
			}
		} else {
			SYSLOG("ngreen", "V76[%d]: SURF PTE invalid — cannot read framebuffer", v60Count);
		}
	}

	// ── V84: Page-by-page framebuffer fill — persistent, no GGTT modification ──
	// V82 proved: display engine reads from PLANE_SURF via GGTT (magenta visible).
	// V83 bug: SURF redirect to GGTT page 0 → MCE at phys 0x3e800000 (stolen mem base).
	// MC Bank 11 (GPU) uncorrected error on all 20 CPUs. NEVER touch stolen base.
	// V88: Color band diagnostic + GGTT TLB flush + plane toggle + transcoder probe
	// V87 PROVED: SURF==SURFLIVE always MATCH. Only Plane 1 active. PipeB OFF.
	// 4000 pages filled, magenta persists. Display still shows bars.
	// PARADOX: buffer is correct, plane reads it, yet bars appear.
	// V88: Fill 4 color bands (RED/GREEN/BLUE/WHITE) to test if display reads our
	// data at all. Flush GGTT TLB. Toggle plane off/on. Probe transcoders.

	// V88 scanout fill is intentionally opt-in: it paints debug bars/colors and can
	// override normal Apple UI composition. Enable only for diagnostics with -ngreenv88.
	// In dp0 mode V88 is harmful: readReg32(PLANE_SURF) returns the hardware echo of
	// setupScanoutMemory's 0x412be000 write (before V99S redirects it), causing V88[5]'s
	// plane toggle to arm with the wrong SURF and fill non-aperture pages with color bands.
	if (isExperimentalMonitorEnabled() && isV88ScanoutFillEnabled() && v60Count >= 1 && v60Count <= 30) {
		uint32_t surfAddr = NGreen::callback->readReg32(0x7019C);
		uint32_t surfPage = surfAddr >> 12;

		// 1. Iteration 1-3: Deep transcoder & pipe diagnostic
		if (v60Count <= 3) {
			// Check ALL transcoder configs (A, B, C, D, EDP)
			uint32_t transAconf  = NGreen::callback->readReg32(0x60008);
			uint32_t transBconf  = NGreen::callback->readReg32(0x61008);
			uint32_t transEDPconf = NGreen::callback->readReg32(0x6F008);
			SYSLOG("ngreen", "V88[%d]: TransA=0x%x TransB=0x%x TransEDP=0x%x",
				   v60Count, transAconf, transBconf, transEDPconf);

			// DDI function control for each transcoder
			uint32_t transA_ddi = NGreen::callback->readReg32(0x60400);  // TRANS_DDI_FUNC_CTL_A
			uint32_t transEDP_ddi = NGreen::callback->readReg32(0x6F400); // TRANS_DDI_FUNC_CTL_EDP
			SYSLOG("ngreen", "V88[%d]: TransA_DDI=0x%x TransEDP_DDI=0x%x",
				   v60Count, transA_ddi, transEDP_ddi);

			// Pipe status — check for underruns
			uint32_t pipeStatA = NGreen::callback->readReg32(0x70024);  // PIPE_STATUS_A (or PIPEASTAT)
			// DSB control
			uint32_t dsbCtl = NGreen::callback->readReg32(0x70840);  // DSB_CTRL pipe A
			// PLANE_COLOR_CTL
			uint32_t planeColorCtl = NGreen::callback->readReg32(0x701CC);
			SYSLOG("ngreen", "V88[%d]: PIPE_STAT=0x%x DSB_CTL=0x%x COLOR_CTL=0x%x",
				   v60Count, pipeStatA, dsbCtl, planeColorCtl);

			// Plane 1 KEY registers
			uint32_t plKeyVal = NGreen::callback->readReg32(0x70194);   // PLANE_KEYVAL
			uint32_t plKeyMax = NGreen::callback->readReg32(0x70198);   // PLANE_KEYMSK (or MAX)
			uint32_t plOffset = NGreen::callback->readReg32(0x701A4);   // PLANE_OFFSET
			uint32_t plAuxSurf = NGreen::callback->readReg32(0x701A0);  // PLANE_AUX_SURF
			SYSLOG("ngreen", "V88[%d]: KEYVAL=0x%x KEYMSK=0x%x OFFSET=0x%x AUX=0x%x",
				   v60Count, plKeyVal, plKeyMax, plOffset, plAuxSurf);
		}

		// 2. Flush GGTT TLB (GFX_FLSH_CNTL_GEN6 = 0x101008)
		NGreen::callback->writeReg32(0x101008, 0x1);
		// Wait for flush to complete (bit 0 clears when done)
		for (int i = 0; i < 100; i++) {
			if (!(NGreen::callback->readReg32(0x101008) & 1)) break;
		}

		// 3. Fill with 4 COLOR BANDS (different color per screen quarter)
		//    2560x1600 @ 4BPP, stride=10240B, 1600 lines total
		//    Each page = 4096B. Lines/page = 4096/10240 ≈ 0.4
		//    Pages per quarter = 4000/4 = 1000
		int filled = 0, failed = 0, skipped = 0;
		uint32_t firstPx = 0;
		uint64_t firstPhys = 0;

		for (int p = 0; p < 4000; p++) {
			uint32_t lo = NGreen::callback->readReg32(GGTT_PTE_LO(surfPage + p));
			uint32_t hi = NGreen::callback->readReg32(GGTT_PTE_HI(surfPage + p));
			uint64_t phys = (((uint64_t)hi << 32) | lo) & 0x0000FFFFFFFFF000ULL;
			if (!(lo & 1) || phys == 0) { failed++; continue; }
			if (phys < 0x40000000ULL) { skipped++; continue; }

			// Choose color by screen quarter
			uint32_t color;
			if (p < 1000)      color = 0xFFFF0000;  // RED    (top)
			else if (p < 2000) color = 0xFF00FF00;  // GREEN  (2nd)
			else if (p < 3000) color = 0xFF0000FF;  // BLUE   (3rd)
			else               color = 0xFFFFFFFF;  // WHITE  (bottom)

			auto *desc = IOMemoryDescriptor::withPhysicalAddress(
				(IOPhysicalAddress)phys, 4096, kIODirectionInOut);
			if (!desc) { failed++; continue; }
			auto *map = desc->createMappingInTask(kernel_task, 0,
				kIOMapAnywhere | kIOMapInhibitCache, 0, 4096);
			if (map) {
				volatile uint32_t *fb = (volatile uint32_t *)map->getVirtualAddress();
				if (p == 0) {
					firstPx = fb[0];
					firstPhys = phys;
					if (!v85PersistMap && v60Count >= 3) {
						v85PersistMap = desc->createMappingInTask(kernel_task, 0,
							kIOMapAnywhere | kIOMapInhibitCache, 0, 4096);
						v85SurfAddr = surfAddr;
					}
				}
				for (int px = 0; px < 1024; px++)
					fb[px] = color;
				filled++;
				map->release();
			} else { failed++; }
			desc->release();
		}

		// 4. Re-arm PLANE_SURF (guard: zero -> GGTT[0] -> stolen mem -> MCE)
		if (filled > 0 && surfAddr != 0)
			NGreen::callback->writeReg32(0x7019C, surfAddr);

		// 5. On iteration 5: toggle plane OFF then ON (force re-init)
		if (v60Count == 5 && filled > 0 && surfAddr != 0) {
			uint32_t planCtl = NGreen::callback->readReg32(0x70180);
			// Disable plane (clear bit 31)
			NGreen::callback->writeReg32(0x70180, planCtl & ~0x80000000u);
			NGreen::callback->writeReg32(0x7019C, surfAddr); // commit disable
			// Small delay — ~1000 register reads as delay
			for (volatile int d = 0; d < 1000; d++)
				NGreen::callback->readReg32(0x70180);
			// Re-enable plane with same settings
			NGreen::callback->writeReg32(0x70180, planCtl);
			NGreen::callback->writeReg32(0x7019C, surfAddr); // commit enable
			SYSLOG("ngreen", "V88[%d]: plane toggle OFF->ON CTL=0x%x", v60Count, planCtl);
		}

		if (v60Count <= 5 || v60Count == 10 || v60Count == 20) {
			SYSLOG("ngreen", "V88[%d]: SURF=0x%x filled=%d fail=%d skip=%d px0=0x%x phys=0x%llx",
				   v60Count, surfAddr, filled, failed, skipped, firstPx,
				   (unsigned long long)firstPhys);
		}
	}

	// ── V68: Iteration 5 — deep probe e08obj + GGTT PTE check ──
	// V67 proved: sched error clear sticks, but hardware ERROR_GEN6=0x7b recurs
	// every ~10s independently. Need to find WHAT generates the error.
	if (v60Count == 5) {
		uint64_t schedObj = getMember<uint64_t>(svc, 0xe08);
		if (schedObj) {
			auto *objBase = reinterpret_cast<uint8_t *>(schedObj);
			// V68: Dump e08obj bytes 0x100-0x200 — look for engine dead/reset flags
			for (int i = 0; i < 32; i++) {
				uint64_t val = *reinterpret_cast<uint64_t *>(objBase + 0x100 + i * 8);
				if (val != 0) {
					SYSLOG("ngreen", "V68: e08deep[0x%03x]=0x%016llx", 0x100 + i * 8, (unsigned long long)val);
				}
			}
			// V68: Check e08obj+0x200-0x300 — possible per-engine state arrays
			for (int i = 0; i < 32; i++) {
				uint64_t val = *reinterpret_cast<uint64_t *>(objBase + 0x200 + i * 8);
				if (val != 0) {
					SYSLOG("ngreen", "V68: e08deep[0x%03x]=0x%016llx", 0x200 + i * 8, (unsigned long long)val);
				}
			}
		}
		// V68: Re-check scheduler error after V68 early clear at iter 1
		uint64_t schedPtr = getMember<uint64_t>(svc, 0xe00);
		if (schedPtr) {
			auto *schedBase = reinterpret_cast<uint8_t *>(schedPtr);
			uint32_t schedFlag = *reinterpret_cast<uint32_t *>(schedBase + 0x00);
			uint32_t schedErr = *reinterpret_cast<uint32_t *>(schedBase + 0x0C);
			SYSLOG("ngreen", "V68: iter5 sched[0x00]=0x%x sched[0x0C]=0x%x (cleared at iter1)",
				schedFlag, schedErr);
		}
		// V68: Read GGTT PTE for ring buffer page (ring base = acthd area)
		// GGTT is accessed via aperture at BAR offset or via registers
		// Read the first few GGTT PTEs to check format
		uint32_t ringBase44k = 0x98 >> 12; // ring HEAD offset → page 0
		// Read fence regs to check for GGTT format clues
		uint32_t fence0 = NGreen::callback->readReg32(0x100000); // First GGTT PTE
		uint32_t fence1 = NGreen::callback->readReg32(0x100004);
		uint32_t fence2 = NGreen::callback->readReg32(0x100008);
		uint32_t fence3 = NGreen::callback->readReg32(0x10000C);
		SYSLOG("ngreen", "V68: GGTT[0]=0x%x:%x GGTT[1]=0x%x:%x", fence1, fence0, fence3, fence2);
		// Read TLB data again
		uint32_t tlb0 = NGreen::callback->readReg32(GEN8_FAULT_TLB_DATA0);
		uint32_t tlb1 = NGreen::callback->readReg32(GEN8_FAULT_TLB_DATA1);
		uint32_t faultReg = NGreen::callback->readReg32(GEN12_RING_FAULT_REG);
		SYSLOG("ngreen", "V68: FAULT=0x%x TLB0=0x%x TLB1=0x%x", faultReg, tlb0, tlb1);
		// Check encodeFailureStack
		uint32_t failCount = getMember<uint32_t>(svc, 0x1c50);
		SYSLOG("ngreen", "V68: encodeFailureStack count=%u", failCount);
	}
	
	// V68: Iteration 10 — re-check e08obj + scheduler after error suppression
	if (v60Count == 10) {
		uint64_t schedObj = getMember<uint64_t>(svc, 0xe08);
		if (schedObj) {
			auto *objBase = reinterpret_cast<uint8_t *>(schedObj);
			// Re-dump first 256 bytes to see if any state shifted
			for (int i = 0; i < 32; i++) {
				uint64_t val = *reinterpret_cast<uint64_t *>(objBase + i * 8);
				if (val != 0) {
					SYSLOG("ngreen", "V68B: e08obj[0x%03x]=0x%016llx", i * 8, (unsigned long long)val);
				}
			}
		}
		uint64_t schedPtr = getMember<uint64_t>(svc, 0xe00);
		if (schedPtr) {
			auto *schedBase = reinterpret_cast<uint8_t *>(schedPtr);
			// Dump non-zero fields in 0x000-0x400
			for (int i = 0; i < 128; i++) {
				uint64_t val = *reinterpret_cast<uint64_t *>(schedBase + i * 8);
				if (val != 0) {
					SYSLOG("ngreen", "V68B: sched[0x%03x]=0x%016llx", i * 8, (unsigned long long)val);
				}
			}
		}
	}
	
	v60LastHead = rcsHead;
	v60LastTail = rcsTail;
	
	// Re-arm: 60 iterations x 2s = 120s
	// Each timer holds a retain on the IOService (param0 = svc).
	auto *monSvc = static_cast<IOService *>(param0);
	if (v60Count < 60) {
		auto nextTimer = thread_call_allocate(v60GpuHealthMonitor, param0);
		if (nextTimer) {
			uint64_t deadline;
			clock_interval_to_deadline(2, kSecondScale, &deadline);
			thread_call_enter_delayed(nextTimer, deadline);
			// retain is transferred to the next timer — do NOT release here
		} else {
			// alloc failed — release the retain we hold
			monSvc->release();
		}
	} else {
		SYSLOG("ngreen", "V60M: complete — %d iterations, final HEAD=0x%x EXEC=0x%x ch=%d",
			   v60Count, rcsHead, execStatus, childCount);
		monSvc->release(); // last iteration — release the retain
	}
}

struct AsusCtxPhase {
    uint64_t calls, elapsedNs, flushNs, repairs, invalid;
    void record(uint64_t start, uint64_t flushed, uint64_t end, bool repaired, bool bad) {
        uint64_t elapsed=0,flush=0;
        absolutetime_to_nanoseconds(end-start,&elapsed);
        absolutetime_to_nanoseconds(flushed-start,&flush);
        __atomic_fetch_add(&elapsedNs,elapsed,__ATOMIC_RELAXED);
        __atomic_fetch_add(&flushNs,flush,__ATOMIC_RELAXED);
        if (repaired) __atomic_fetch_add(&repairs,1ULL,__ATOMIC_RELAXED);
        if (bad) __atomic_fetch_add(&invalid,1ULL,__ATOMIC_RELAXED);
        __atomic_fetch_add(&calls,1ULL,__ATOMIC_RELAXED);
    }
};
static AsusCtxPhase asusInitCtx={},asusSlotCtx={};

void oldInit(Dev*cb){uint32_t lrcaGpuVa=0x40000;int v508Count=4;
	if (!lrcaGpuVa) {
		SYSLOG("ngreen", "V509: LRCA GPU VA zero, skipping repair");
		return;
	}
	uint32_t page1Idx = (lrcaGpuVa >> 12) + 1;

	// Flush CPU caches so aperture (UC) sees true DRAM content written by initWithOptions.
	++cb->flush;
	cb->setApertureIfNecessary();
	uint32_t p1Lo = cb->readReg32(GGTT_PTE_LO(page1Idx));
	uint32_t p1Hi = cb->readReg32(GGTT_PTE_HI(page1Idx));
	if (!(p1Lo & 1) || !cb->aperturePtr || cb->apertureLen < 0x1000) {
		SYSLOG("ngreen", "V509: LRCA page1 PTE not present (idx=%u lo=%08x), skipping", page1Idx, p1Lo);
		return;
	}

	volatile uint32_t *ap = cb->aperturePtr;
	uint32_t saveLo = cb->readReg32(GGTT_PTE_LO(0));
	uint32_t saveHi = cb->readReg32(GGTT_PTE_HI(0));
	cb->writeReg32(GGTT_PTE_LO(0), p1Lo);
	cb->writeReg32(GGTT_PTE_HI(0), p1Hi);
	cb->writeReg32(0x101008, 0x1);

	IOLog("XeNG V509 init lrca=%x DW0..3=%08x %08x %08x %08x DW80=%08x %s\n", lrcaGpuVa, (uint32_t)ap[0], (uint32_t)ap[1],
		  (uint32_t)ap[2], (uint32_t)ap[3], (uint32_t)ap[80], ap[1] == 0x00ffffff ? "REPARA" : "ok");
	if (ap[1] != 0x00ffffff) {
		// Already has a valid LRI header — restoreFromSafeImage gave us a good image.
		SYSLOG("ngreen", "V509: DW1=%08x (valid), no repair needed", (uint32_t)ap[1]);
	} else {
		// Read ring setup from live MMIO — Apple's ring-setup code runs before context creation.
		uint32_t rcsStart = cb->readReg32(0x2038);   // RCS RING_START
		uint32_t rcsCtl   = cb->readReg32(0x2040);   // RCS RING_CTL (bit0=0 when stopped)
		if (!rcsStart) rcsStart = 0x402eb000;         // fallback from HANGCHECK

		SYSLOG("ngreen", "V509: repairing LRCA page1 lrcaGpuVa=%08x RING_START=%08x RING_CTL=%08x",
		       lrcaGpuVa, rcsStart, rcsCtl);

		// Zero DW0-DW79 (replaces 0x00ffffff GEM-fill with MI_NOOPs).
		for (int i = 0; i < 80; i++) ap[i] = 0;

		// LRI block 0 (DW0-DW7): CTX_CTRL | RING_HEAD | RING_TAIL  — 3 pairs, force-posted.
		// Gen12 MI_LRI_FORCE_POSTED = bit 12 (confirmed from else-branch header 0x11001003).
		ap[1]  = 0x11001005;   // MI_LRI(3) | FORCE_POSTED
		ap[2]  = 0x00002090;   // RING_CONTEXT_CONTROL addr (RCS)
		ap[3]  = 0xffff0001;   // CTX_CTRL: inhibit sync ctx switch (from initWithOptions decompile)
		ap[4]  = 0x00002034;   // RING_HEAD addr
		ap[5]  = 0x00000000;   // RING_HEAD = 0
		ap[6]  = 0x00002030;   // RING_TAIL addr
		ap[7]  = 0x00000000;   // RING_TAIL = 0

		// LRI block 1 (DW8-DW12): RING_START | RING_CTL  — 2 pairs, force-posted.
		ap[8]  = 0x11001003;   // MI_LRI(2) | FORCE_POSTED
		ap[9]  = 0x00002038;   // RING_START addr
		ap[10] = rcsStart;     // RING_START value (from live MMIO)
		ap[11] = 0x00002040;   // RING_CTL addr
		ap[12] = rcsCtl | 1;   // RING_CTL | RING_VALID

		// Apple context-image valid marker at DW80 (from initWithOptions decompile:
		// *(pSVar10 + 0x1140) = 0x5000001, where 0x1140 - 0x1000 = 0x140 = 80*4).
		ap[80] = 0x05000001;

		++cb->fence;
		SYSLOG("ngreen", "V509: repair done DW1=%08x DW10(RING_START)=%08x DW12(CTL)=%08x",
		       (uint32_t)ap[1], rcsStart, rcsCtl | 1);
	}

	cb->writeReg32(GGTT_PTE_LO(0), saveLo);
	cb->writeReg32(GGTT_PTE_HI(0), saveHi);
	cb->writeReg32(0x101008, 0x1);
	return;
}
void oldSlot(Dev*cb){uint32_t lrcaGpuVa=0x40000;int v508Count=4;
	if (!lrcaGpuVa) { SYSLOG("ngreen", "V509: LRCA GPU VA zero"); return; }
	uint32_t ctxPage1Idx = (lrcaGpuVa >> 12) + 1;

	cb->setApertureIfNecessary();
	if (!cb->aperturePtr || cb->apertureLen < 0x1000) return;

	uint32_t slotLo = cb->readReg32(GGTT_PTE_LO(0x19));
	uint32_t slotHi = cb->readReg32(GGTT_PTE_HI(0x19));
	uint32_t ctxLo  = cb->readReg32(GGTT_PTE_LO(ctxPage1Idx));
	uint32_t ctxHi  = cb->readReg32(GGTT_PTE_HI(ctxPage1Idx));
	if (!(slotLo & 1) || !(ctxLo & 1)) return;

	++cb->flush;

	volatile uint32_t *ap = cb->aperturePtr;
	uint32_t saveLo = cb->readReg32(GGTT_PTE_LO(0));
	uint32_t saveHi = cb->readReg32(GGTT_PTE_HI(0));

	// Pass 1: read DW[0..95] from actual context buffer page1 into stack buffer.
	uint32_t buf[96];
	cb->writeReg32(GGTT_PTE_LO(0), ctxLo);
	cb->writeReg32(GGTT_PTE_HI(0), ctxHi);
	cb->writeReg32(0x101008, 0x1);
	for (int i = 0; i < 96; i++) buf[i] = ap[i];

	if (v508Count <= 4) {
		SYSLOG("ngreen", "V508: ctx  pg1 DW0..7: %08x %08x %08x %08x  %08x %08x %08x %08x",
		       buf[0], buf[1], buf[2], buf[3], buf[4], buf[5], buf[6], buf[7]);
	}

	// Pass 2: map submission slot, check validity, copy if needed.
	cb->writeReg32(GGTT_PTE_LO(0), slotLo);
	cb->writeReg32(GGTT_PTE_HI(0), slotHi);
	cb->writeReg32(0x101008, 0x1);

	if (v508Count <= 4) {
		SYSLOG("ngreen", "V508: slot pg1 DW0..7: %08x %08x %08x %08x  %08x %08x %08x %08x",
		       ap[0], ap[1], ap[2], ap[3], ap[4], ap[5], ap[6], ap[7]);
	}

	IOLog("XeNG V509 withOptions lrca=%x slot19 DW1=%08x ctx DW1=%08x %s\n", lrcaGpuVa, (uint32_t)ap[1], buf[1],
		  ((ap[1] & 0x1F801000) != 0x11001000 && (buf[1] & 0x1F801000) == 0x11001000) ? "COPIA->slot19" : "-");
	if ((ap[1] & 0x1F801000) != 0x11001000) {
		if ((buf[1] & 0x1F801000) == 0x11001000) {
			for (int i = 0; i < 96; i++) ap[i] = buf[i];
			++cb->fence;
			SYSLOG("ngreen", "V509: ctx→slot copy done  DW1=%08x DW10=%08x DW12=%08x",
			       buf[1], buf[10], buf[12]);
		} else {
			SYSLOG("ngreen", "V509: both invalid  slot=%08x ctx=%08x — skipping",
			       (uint32_t)ap[1], buf[1]);
		}
	} else if (v508Count <= 4) {
		SYSLOG("ngreen", "V509: slot DW1=%08x already valid — no repair", (uint32_t)ap[1]);
	}

	cb->writeReg32(GGTT_PTE_LO(0), saveLo);
	cb->writeReg32(GGTT_PTE_HI(0), saveHi);
	cb->writeReg32(0x101008, 0x1);
	return;
}
void newInit(Dev*cb){uint32_t lrcaGpuVa=0x40000;int v508Count=4;
	if (!lrcaGpuVa) {
		SYSLOG("ngreen", "V509: LRCA GPU VA zero, skipping repair");
		return;
	}
	uint32_t page1Idx = (lrcaGpuVa >> 12) + 1;

	// Flush CPU caches so aperture (UC) sees true DRAM content written by initWithOptions.
	const uint64_t started=mach_absolute_time();
	++cb->flush;
	const uint64_t flushed=mach_absolute_time();
	cb->setApertureIfNecessary();
	uint32_t p1Lo = cb->readReg32(GGTT_PTE_LO(page1Idx));
	uint32_t p1Hi = cb->readReg32(GGTT_PTE_HI(page1Idx));
	if (!(p1Lo & 1) || !cb->aperturePtr || cb->apertureLen < 0x1000) {
		SYSLOG("ngreen", "V509: LRCA page1 PTE not present (idx=%u lo=%08x), skipping", page1Idx, p1Lo);
		return;
	}

	volatile uint32_t *ap = cb->aperturePtr;
	uint32_t saveLo = cb->readReg32(GGTT_PTE_LO(0));
	uint32_t saveHi = cb->readReg32(GGTT_PTE_HI(0));
	cb->writeReg32(GGTT_PTE_LO(0), p1Lo);
	cb->writeReg32(GGTT_PTE_HI(0), p1Hi);
	cb->writeReg32(0x101008, 0x1);

    const bool repair = ap[1] == 0x00ffffff;
    bool invalid = false;
    if (repair) {
		// Read ring setup from live MMIO — Apple's ring-setup code runs before context creation.
		uint32_t rcsStart = cb->readReg32(0x2038);   // RCS RING_START
		uint32_t rcsCtl   = cb->readReg32(0x2040);   // RCS RING_CTL (bit0=0 when stopped)
		if (!rcsStart) rcsStart = 0x402eb000;         // fallback from HANGCHECK


		// Zero DW0-DW79 (replaces 0x00ffffff GEM-fill with MI_NOOPs).
		for (int i = 0; i < 80; i++) ap[i] = 0;

		// LRI block 0 (DW0-DW7): CTX_CTRL | RING_HEAD | RING_TAIL  — 3 pairs, force-posted.
		// Gen12 MI_LRI_FORCE_POSTED = bit 12 (confirmed from else-branch header 0x11001003).
		ap[1]  = 0x11001005;   // MI_LRI(3) | FORCE_POSTED
		ap[2]  = 0x00002090;   // RING_CONTEXT_CONTROL addr (RCS)
		ap[3]  = 0xffff0001;   // CTX_CTRL: inhibit sync ctx switch (from initWithOptions decompile)
		ap[4]  = 0x00002034;   // RING_HEAD addr
		ap[5]  = 0x00000000;   // RING_HEAD = 0
		ap[6]  = 0x00002030;   // RING_TAIL addr
		ap[7]  = 0x00000000;   // RING_TAIL = 0

		// LRI block 1 (DW8-DW12): RING_START | RING_CTL  — 2 pairs, force-posted.
		ap[8]  = 0x11001003;   // MI_LRI(2) | FORCE_POSTED
		ap[9]  = 0x00002038;   // RING_START addr
		ap[10] = rcsStart;     // RING_START value (from live MMIO)
		ap[11] = 0x00002040;   // RING_CTL addr
		ap[12] = rcsCtl | 1;   // RING_CTL | RING_VALID

		// Apple context-image valid marker at DW80 (from initWithOptions decompile:
		// *(pSVar10 + 0x1140) = 0x5000001, where 0x1140 - 0x1000 = 0x140 = 80*4).
		ap[80] = 0x05000001;

		++cb->fence;
		invalid = ap[1] != 0x11001005; // preserve post-fence readback
	}

	cb->writeReg32(GGTT_PTE_LO(0), saveLo);
	cb->writeReg32(GGTT_PTE_HI(0), saveHi);
	cb->writeReg32(0x101008, 0x1);
    asusInitCtx.record(started,flushed,mach_absolute_time(),repair,invalid);
    if (invalid) SYSLOG("ngreen", "CTX1: context repair readback mismatch");
    return;
}
void newSlot(Dev*cb){uint32_t lrcaGpuVa=0x40000;int v508Count=4;
	if (!lrcaGpuVa) { SYSLOG("ngreen", "V509: LRCA GPU VA zero"); return; }
	uint32_t ctxPage1Idx = (lrcaGpuVa >> 12) + 1;

	cb->setApertureIfNecessary();
	if (!cb->aperturePtr || cb->apertureLen < 0x1000) return;

	uint32_t slotLo = cb->readReg32(GGTT_PTE_LO(0x19));
	uint32_t slotHi = cb->readReg32(GGTT_PTE_HI(0x19));
	uint32_t ctxLo  = cb->readReg32(GGTT_PTE_LO(ctxPage1Idx));
	uint32_t ctxHi  = cb->readReg32(GGTT_PTE_HI(ctxPage1Idx));
	if (!(slotLo & 1) || !(ctxLo & 1)) return;

	const uint64_t started=mach_absolute_time();
	++cb->flush;
	const uint64_t flushed=mach_absolute_time();

	volatile uint32_t *ap = cb->aperturePtr;
	uint32_t saveLo = cb->readReg32(GGTT_PTE_LO(0));
	uint32_t saveHi = cb->readReg32(GGTT_PTE_HI(0));

	// Pass 1: read DW[0..95] from actual context buffer page1 into stack buffer.
	uint32_t buf[96];
	cb->writeReg32(GGTT_PTE_LO(0), ctxLo);
	cb->writeReg32(GGTT_PTE_HI(0), ctxHi);
	cb->writeReg32(0x101008, 0x1);
	for (int i = 0; i < 96; i++) buf[i] = ap[i];

	// Pass 2: map submission slot, check validity, copy if needed.
	cb->writeReg32(GGTT_PTE_LO(0), slotLo);
	cb->writeReg32(GGTT_PTE_HI(0), slotHi);
	cb->writeReg32(0x101008, 0x1);

    const bool needsCopy=(ap[1] & 0x1F801000) != 0x11001000;
    const bool validSource=(buf[1] & 0x1F801000) == 0x11001000;
    if (needsCopy && validSource) {
        for (int i = 0; i < 96; i++) ap[i] = buf[i];
        ++cb->fence;
    }

	cb->writeReg32(GGTT_PTE_LO(0), saveLo);
	cb->writeReg32(GGTT_PTE_HI(0), saveHi);
	cb->writeReg32(0x101008, 0x1);
    asusSlotCtx.record(started,flushed,mach_absolute_time(),needsCopy && validSource,needsCopy && !validSource);
    if (needsCopy && !validSource) SYSLOG("ngreen", "CTX1: invalid slot and source, skipped");
    return;
}

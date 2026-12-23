static void xeAuxBlApply(thread_call_param_t, thread_call_param_t) {
	void *port = gXeAuxBlPort;
	if (!port || !gXeAuxBlWr || !gXeAuxBlRd) return;
	auto wr = [&](uint32_t a, void *b, uint32_t n) { return reinterpret_cast<XeAuxFn>(gXeAuxBlWr)(port, a, b, n); };
	auto rd = [&](uint32_t a, void *b, uint32_t n) { return reinterpret_cast<XeAuxFn>(gXeAuxBlRd)(port, a, b, n); };
	const uint32_t lvl = gXeAuxBlLevel;
	uint32_t ret, rb = 0, done;
	if (xeAuxBlHdr()) {
		static int maxNits = 0;
		if (!maxNits && (!PE_parse_boot_argn("ngreenauxnits", &maxNits, sizeof(maxNits)) || maxNits < 10 || maxNits > 2000)) maxNits = 400;
		uint32_t nits = lvl ? (uint32_t)(((uint64_t)lvl * (uint32_t)maxNits + 0x7FFF) / 0xFFFF) : 0;
		if (lvl && nits < 2) nits = 2;
		uint8_t c = 0;
		ret = rd(0x344, &c, 1);
		if (!ret && !(c & 0x10)) { c |= 0x10; ret = wr(0x344, &c, 1); }   // brightness AUX enable
		uint8_t pkt[4] = {(uint8_t)nits, (uint8_t)(nits >> 8), 0, 0};
		if (!ret) ret = wr(0x354, pkt, 4);
		uint8_t c2 = 0;
		rd(0x354, &rb, 4);
		rd(0x344, &c2, 1);
		rb = (rb & 0xFFFF) | ((uint32_t)c2 << 24);
		done = nits;
	} else {
		const bool wide = (gXeDpcd700[0] >> 16) & 0x4;   // 0x702 bit 2: 16-bit level
		uint8_t v[2] = {(uint8_t)(lvl >> 8), (uint8_t)lvl};
		ret = wr(0x722, v, wide ? 2 : 1);
		uint8_t m = 0, c = 0;
		if (!ret && !(ret = rd(0x721, &m, 1)) && (m & 3) != 2) { m = (uint8_t)((m & ~3U) | 2); ret = wr(0x721, &m, 1); }   // DPCD mode
		if (!ret && !(ret = rd(0x720, &c, 1)) && !(c & 1)) { c |= 1; ret = wr(0x720, &c, 1); }                             // backlight enable
		rd(0x720, &rb, 4);
		done = lvl;
	}
	gXeAuxBlRet = ret; gXeAuxBlRb = rb; gXeAuxBlDone = done;
	if (OSIncrementAtomic(&gXeAuxBlN) < 8) IOLog("XeNG AUXBL: mode %d level 0x%x ret 0x%x rb 0x%08x\n", xeAuxBlMode(), done, ret, rb);
	xeTopoPublish(nullptr, nullptr);
}

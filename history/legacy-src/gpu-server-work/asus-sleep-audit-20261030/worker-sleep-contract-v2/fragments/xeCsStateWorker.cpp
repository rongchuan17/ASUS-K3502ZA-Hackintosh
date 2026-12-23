static void xeCsStateWorker(thread_call_param_t, thread_call_param_t) {
	static uint32_t tick = 0;
	tick++;
	// 19/10: a impressão contínua (milhares de linhas/s) apagava o dmesg (log do itlwm sumia) e gastava CPU.
	// Com a GPU estável, só imprime com -ngreenevlog (os eventos continuam sendo gravados no anel).
	static int evLog = -1;
	if (evLog < 0) evLog = checkKernelArgument("-ngreenevlog") ? 1 : 0;
	if (evLog == 1) {
		xeCsbFlush();  // CSB primeiro
		xeEvFlush();
	}
	// 20/10: quando o guard do CSB descarta um evento, imprime os ~120 eventos anteriores (até 6 vezes por boot),
	// para achar por que o hardware e o escalonador discordam da execlist (raiz do "EL[0] was invalidated").
	{
		static uint32_t lastSkip = 0;
		static int dumps = 0;
		uint32_t sk = gCsbSkipN;
		if (sk != lastSkip && dumps < 6) { lastSkip = sk; dumps++; xeEvDumpRecent(120, dumps); }
	}
	if (tick % 8 == 0) for (int i = 0; i < 4; i++) {
		uint8_t *c = gCs5Obj[i];
		if (!c) continue;
		uint32_t cur = *reinterpret_cast<volatile uint32_t *>(c + 0x50);
		IOLog("XeNG CS t=%u cs%d cur=%u p0=%d/%d p1=%d/%d f1c00=%u f1c38=%u f1c3c=%u\n", tick, i, cur,
			  *reinterpret_cast<void *volatile *>(c + 0x30) != nullptr, *reinterpret_cast<void *volatile *>(c + 0x38) != nullptr,
			  *reinterpret_cast<void *volatile *>(c + 0x40) != nullptr, *reinterpret_cast<void *volatile *>(c + 0x48) != nullptr,
			  c[0x1c00], *reinterpret_cast<volatile uint32_t *>(c + 0x1c38), c[0x1c3c]);
	}
	if (gAccelObj && tick % 8 == 0)
		IOLog("XeNG CS t=%u dpsm1458=0x%x cfg1190=0x%x (push %u exec %u) thrt=%u thrtSim=%u csbx=%u csbr=%u idlw=%u/%llums max=%uus to=%u pgoff=%u pgon=%u pgfix=%u stail=%u resfix=%u orf=%u dpms=%u fbdpms=%u gtf=%u/0x%x bl hw=%u apple=%u fw=%u duty=%u max=%u out=%u rc1474=%u\n", tick, *reinterpret_cast<volatile uint32_t *>(gAccelObj + 0x1458),
			  *reinterpret_cast<volatile uint32_t *>(gAccelObj + 0x1190), gS5PushN, gCs5SubmitN, gThrtN, gThrtSimN, gCsbSkipN, gCsbResyncN, gIdlwN, (unsigned long long)(gIdlwUs / 1000), gIdlwMax, gIdlwTimeout, gPageoffN, gPageonN, gPageonFix, gSameTailForced, gXeResFreeFix, gXeOrphanMiss, gXeDpmsBlocked, gXeFbDpmsN, gXeGtFreqN, gXeGtFreqApple, gBlHwFreq, gBlAppleFreq, gBlFreqWrites, gBlLastDuty, gBlMaxDuty, gBlLastOut,
			  (unsigned)*reinterpret_cast<volatile uint8_t *>(gAccelObj + 0x1474));
	if (tick < 2400 && gCsStateTc) {  // a cada 250 ms por ~10 min
		uint64_t deadline;
		clock_interval_to_deadline(250, kMillisecondScale, &deadline);
		thread_call_enter_delayed(gCsStateTc, deadline);
	}
}


static void xpApply(thread_call_param_t, thread_call_param_t) {
	xpPl1();
	gXpCst = xpCstFix();
	gXpD3 += xpD3();
	if (!gXpEet) { mp_rendezvous_no_intrs(xpEetOne, nullptr); gXpEet = (int)((xpRdmsr(0x1FC) >> 19) & 1); }
	if (gXpOrgSetMult) gXpHwp = 1;   // takes effect at XCPM's next request on each CPU
	IOLog("XeNG PM: profile on: HWP rescale %d (route %d), EPP %d, EE turbo off %d, C8/C10 %d, D3 %d, PL1 %d W (0x%x)\n",
	      gXpHwp, gXpRoute, gXpEpp, gXpEet, gXpCst, gXpD3, gXpPl1, gXpPl1Set);
}

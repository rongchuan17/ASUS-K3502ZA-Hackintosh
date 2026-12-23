static void xeTopoPublish(thread_call_param_t, thread_call_param_t) {
	auto *svc = OSDynamicCast(IOService, reinterpret_cast<OSObject *>(gTopoAcc));
	if (svc) svc->setProperty("xe-topo", (gTopoSs * 8) << 8 | gTopoL3, 32);
	if (svc && gXeDpcd700Ret != 0xFFFFFFFFU) {
		char k[20];
		for (int i = 0; i < 4; i++) { snprintf(k, sizeof(k), "xe-dpcd700-%d", i); svc->setProperty(k, gXeDpcd700[i], 32); }
		svc->setProperty("xe-dpcd700-ret", gXeDpcd700Ret, 32);
		svc->setProperty("xe-dpcd340", gXeDpcd340, 32);
		svc->setProperty("xe-dpcd340-ret", gXeDpcd340Ret, 32);
	}
	if (svc && gXeAuxBlN) {
		svc->setProperty("xe-auxbl-n", gXeAuxBlN, 32);
		svc->setProperty("xe-auxbl-ret", gXeAuxBlRet, 32);
		svc->setProperty("xe-auxbl-lvl", gXeAuxBlDone, 32);
		svc->setProperty("xe-auxbl-rb", gXeAuxBlRb, 32);
	}
	if (svc && gRc2N) {
		svc->setProperty("xe-rowchk-pre", gRc2Pre, 32);
		svc->setProperty("xe-rowchk-post", gRc2Post, 32);
		svc->setProperty("xe-rowchk-n", gRc2N, 32);
	}
}

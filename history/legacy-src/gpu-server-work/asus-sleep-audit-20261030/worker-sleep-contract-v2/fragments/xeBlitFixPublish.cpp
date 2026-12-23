
static void xeBlitFixPublish(thread_call_param_t, thread_call_param_t) {
	auto *svc = OSDynamicCast(IOService, reinterpret_cast<OSObject *>(gBfAcc));
	if (!svc) return;
	svc->setProperty("xe-blitfix-pitch", gBfPitch, 32);   // large copies sent to XY_SRC_COPY because of the pitch (new)
	svc->setProperty("xe-blitfix-base", gBfBase, 32);     // same, because of the base address (BLITALIGN v2 rule)
	svc->setProperty("xe-blitfix-3d", gBf3D, 32);         // large non-fast copies still left on Blit3D (64-aligned)
	svc->setProperty("xe-blitfix-last", gBfLast, 32);     // last pitch diversion: srcPitch<<16 | dstPitch (low 16 bits)
}

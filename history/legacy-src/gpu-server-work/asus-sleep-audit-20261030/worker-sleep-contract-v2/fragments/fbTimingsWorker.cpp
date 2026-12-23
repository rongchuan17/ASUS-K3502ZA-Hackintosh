
static void fbTimingsWorker(thread_call_param_t, thread_call_param_t) {
	gFbtTries++;
	bool done = false;
	if (gHwCrtcToTimingAddr) {
		if (auto *match = IOService::serviceMatching("AppleIntelFramebufferDiags")) {
			if (auto *it = IOService::getMatchingServices(match)) {
				while (auto *obj = it->getNextObject()) {
					auto *fb = OSDynamicCast(IOService, obj);
					if (!fb || getMember<uint32_t>(fb, 0x1dc) != 0) continue;
					gFbtSeen = 1;
					if (getMember<uint8_t>(fb, 0x1e0) == 0) continue;
					gFbtOnline = 1;
					if (getMember<void *>(fb, 0x4260) != nullptr) {
						if (!asusPanelEnabled() || asusHasUsableBootMode(fb)) {
							gFbtAlready = 1; done = true; break;
						}
						// Never replace a table owned by the native driver while it initializes.
						continue;
					}
					// xe (19/10): hwCRTCToIODetailedTimingInformation divide por p->0x164, com
					// p = *(fb + (fb->0x3fd8 != -1 ? 0x4a08 : 0x49f0)). Cedo no boot isso ainda vale 0 -> KERNEL PANIC
					// "divide error" (boot 23:56). Só chama quando o divisor já existe; senão tenta de novo em 50 ms.
					{
						auto *pp = getMember<uint8_t *>(fb, getMember<int32_t>(fb, 0x3fd8) != -1 ? 0x4a08 : 0x49f0);
						if (!pp || *reinterpret_cast<volatile uint32_t *>(pp + 0x164) == 0) continue;
					}
					IODetailedTimingInformationV2 t;
					bzero(&t, sizeof(t));
					auto ctrl = getMember<void *>(fb, 0x1d0);
					typedef uint32_t (*crtc_fn)(void *, void *, void *);
					gFbtRet = ((crtc_fn)gHwCrtcToTimingAddr)(ctrl, fb, &t);
					gFbtH = t.horizontalActive; gFbtV = t.verticalActive;
					if (asusPanelEnabled() && ASUSPanelPolicy::recoverPixelClock(t)) {
						SYSLOG("ngreen", "ASUS-PANEL: recovered EDID clockHz=%llu vblank=%u",
						       (unsigned long long)t.pixelClock, t.verticalBlanking);
					}
					if (t.horizontalActive == 0 || t.verticalActive == 0 || t.pixelClock < 1000000ULL ||
					    (asusPanelEnabled() && !ASUSPanelPolicy::usable(t, true))) {
						static unsigned int badTimingLogs = 0;
						if (++badTimingLogs <= 8)
							SYSLOG("ngreen", "ASUS-PANEL: defer boot timing %ux%u pclkHz=%llu refreshMilliHz=%llu",
							       t.horizontalActive, t.verticalActive,
							       (unsigned long long)t.pixelClock,
							       (unsigned long long)ASUSPanelPolicy::refreshMilliHz(t));
						continue;
						}
					// O primeiro dword da entrada é o ID do modo: getCurrentDisplayMode faz fCurrentMode = *(uint32_t *)entrada ao casar
					// com o CRTC, e validateDisplayMode exige ID >= 0x10000 (indice = ID & 0x3ff). 0x80001000 = indice 0.
					*reinterpret_cast<uint32_t *>(&t) = 0x80001000u;
					auto *arr = OSArray::withCapacity(1);
					auto *dat = OSData::withBytes(&t, sizeof(t));
					if (arr && dat && arr->setObject(dat) && fb->setProperty("IOFBDetailedTimings", arr)) {
						getMember<OSArray *>(fb, 0x4260) = arr;
						gFbtBuilt = 1;
						done = true;
						SYSLOG("ngreen", "fixbootmode: IOFBDetailedTimings injected early: %ux%u pclk=%llu", gFbtH, gFbtV,
							   (unsigned long long)t.pixelClock);
					}
					if (dat) dat->release();
					if (arr) arr->release(); // a propriedade mantém a referência
					break;
				}
				it->release();
			}
			match->release();
		}
	}
	if (done) { gFbtDone = 1; return; }
	if (gFbtTries < 6000 && gFbtTc) { // 50 ms x 6000 = 5 min
		uint64_t deadline;
		clock_interval_to_deadline(50, kMillisecondScale, &deadline);
		thread_call_enter_delayed(gFbtTc, deadline);
	}
}

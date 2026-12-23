
// V45: Delayed child check callback — runs on a kernel thread after a configurable delay.
// Logs the IOService state and child count at the specified time after start().
static void v45DelayedChildCheck(thread_call_param_t p0, thread_call_param_t p1) {
	if (!isV60MonitorEnabled())
		return;

	auto *svc = static_cast<IOService *>(p0);
	unsigned delayMs = (unsigned)(uintptr_t)p1;
	
	uint64_t state = svc->getState();
	OSIterator *iter = svc->getClientIterator();
	int count = 0;
	if (iter) {
		OSObject *obj;
		while ((obj = iter->getNextObject())) {
			auto *child = OSDynamicCast(IOService, obj);
			if (child) {
				uint64_t childState = child->getState();
				SYSLOG("ngreen", "V45: T+%ums child[%d]: %s class=%s state=0x%llx",
					   delayMs, count, child->getName(),
					   child->getMetaClass()->getClassName(),
					   (unsigned long long)childState);
				
				// V55: Enhanced IGAccelDevice diagnostics + force-start
				if (delayMs >= 3000) {
					const char *childName = child->getName();
					if (childName && (strcmp(childName, "IGAccelDevice") == 0 ||
									  strcmp(childName, "IGAccelSharedUserClient") == 0 ||
									  strcmp(childName, "IOAccelDisplayPipeUserClient2") == 0 ||
									  strcmp(childName, "IGAccelCommandQueue") == 0)) {
						// Dump child's provider and property state
						auto *childProvider = child->getProvider();
						SYSLOG("ngreen", "V55: %s state=0x%llx provider=%s isOpen=%d",
							   childName, (unsigned long long)childState,
							   childProvider ? childProvider->getName() : "NULL",
							   child->isOpen());
						
						// Check if the accelerator (our parent) is open
						SYSLOG("ngreen", "V55: accelerator isOpen=%d", svc->isOpen());
						
						if (childState == 0) {
							if (strcmp(childName, "IOAccelDisplayPipeUserClient2") == 0) {
								// Never call registerService on IOAccelDisplayPipeUserClient2.
								// Starting it triggers stamp-9 timeouts every ~5.4s:
								// AccessComplete is stubbed → stamp never advances →
								// GPURestartSignaled → WS compositor interrupted per cycle.
								// This applies in all modes, not just dp0.
								SYSLOG("ngreen", "V55: %s at state=0x0 — skip registerService (prevent stamp-9 timeout loop)", childName);
							} else {
								SYSLOG("ngreen", "V55: %s at state=0x0 — calling registerService()", childName);
								child->registerService(kIOServiceAsynchronous);
								IODelay(500);
								uint64_t newState = child->getState();
								SYSLOG("ngreen", "V55: %s after registerService → state=0x%llx",
									   childName, (unsigned long long)newState);
							}
						}
					}
				}
				count++;
			}
		}
		iter->release();
	}
	
	// Also check if the service is open (someone called IOServiceOpen on it)
	bool isOpen = svc->isOpen();
	
	SYSLOG("ngreen", "V45: T+%ums: %d children, state=0x%llx (reg=%d match=%d pub=%d fmatch=%d inact=%d), isOpen=%d",
		   delayMs, count,
		   (unsigned long long)state,
		   !!(state & 0x02), !!(state & 0x04), !!(state & 0x08), !!(state & 0x10), !!(state & 0x01),
		   isOpen);
	
	// Check provider's children too (siblings in IOAccelerator match category)
	auto *provider = svc->getProvider();
	if (provider) {
		OSIterator *sibs = provider->getClientIterator();
		if (sibs) {
			int sibIdx = 0;
			OSObject *s;
			while ((s = sibs->getNextObject())) {
				auto *sibSvc = OSDynamicCast(IOService, s);
				if (sibSvc) {
					SYSLOG("ngreen", "V45: T+%ums provider child[%d]: %s class=%s",
						   delayMs, sibIdx, sibSvc->getName(),
						   sibSvc->getMetaClass()->getClassName());
					sibIdx++;
				}
			}
			sibs->release();
		}
	}
}

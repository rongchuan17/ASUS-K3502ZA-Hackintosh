
static void v44DelayedBundleLog(thread_call_param_t p0, thread_call_param_t p1) {
    auto *svc = static_cast<IOService *>(p0);
    unsigned delayMs = (unsigned)(uintptr_t)p1;

    auto *metalProp = OSDynamicCast(OSString, svc->getProperty("MetalPluginName"));
    auto *glProp    = OSDynamicCast(OSString, svc->getProperty("IOGLBundleName"));
    auto *dvdProp   = OSDynamicCast(OSString, svc->getProperty("IODVDBundleName"));
    auto *accelBid  = OSDynamicCast(OSString, svc->getProperty("AcceleratorBundleIdentifier"));
    auto *fbBid     = OSDynamicCast(OSString, svc->getProperty("FramebufferBundleIdentifier"));
    auto *vaRIDProp = OSDynamicCast(OSNumber, svc->getProperty("IOVARendererID"));

    SYSLOG("ngreen", "V44: T+%ums MetalPlugin=%s GL=%s DVD=%s VARendID=0x%x",
           delayMs,
           v44SafeCString(metalProp),
           v44SafeCString(glProp),
           v44SafeCString(dvdProp),
           vaRIDProp ? (uint32_t)vaRIDProp->unsigned32BitValue() : 0);
    SYSLOG("ngreen", "V44: T+%ums AcceleratorBundleIdentifier=%s FramebufferBundleIdentifier=%s",
           delayMs,
           v44SafeCString(accelBid),
           v44SafeCString(fbBid));

    // Release retain acquired by scheduler helper.
    svc->release();
}

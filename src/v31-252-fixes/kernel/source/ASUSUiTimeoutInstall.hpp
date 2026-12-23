
namespace ASUSUiTimeoutDiag {
static void install(KernelPatcher &patcher,size_t index,mach_vm_address_t address,size_t size) {
    if (!asusPanelEnabled() || !K3502ZADefaults::AsusDiag ||
        !checkKernelArgument("-ngreenasusuitrace") || !gAsusBcsNofaultCopy) return;
    static const uint8_t guardTimeout[] = {0x55,0x48,0x89,0xe5,0x41,0x57,0x41,0x56,0x41,0x55,0x41,0x54,0x53,0x48,0x83,0xec,0x18,0x41,0x89,0xf5,0x49,0x89,0xfe,0x48};
    auto fTimeout=patcher.solveSymbol(index,"__ZN19IGAccelEventMachine12eventTimeoutEi",address,size); patcher.clearError();
    static const uint8_t guardActive[] = {0x55,0x48,0x89,0xe5,0x89,0xf0,0x48,0x8b,0xbc,0xc7,0xa0,0xc,0x0,0x0,0x48,0x89,0xd6,0x48,0x89,0xca,0x4c,0x89,0xc1,0x5d};
    auto fActive=patcher.solveSymbol(index,"__ZN12IGScheduler517getActiveContextsE10IGHwCsTypePP17IGHardwareContextPyS3_",address,size); patcher.clearError();
    static const uint8_t guardProgress[] = {0x55,0x48,0x89,0xe5,0x41,0x57,0x41,0x56,0x41,0x55,0x41,0x54,0x53,0x50,0x4c,0x8b,0x6f,0x10,0x41,0xf6,0x85,0x90,0x11,0x0};
    auto fProgress=patcher.solveSymbol(index,"__ZN12IGScheduler516checkForProgressE10IGHwCsType",address,size); patcher.clearError();

    auto vt=patcher.solveSymbol(index,"__ZTV12IGScheduler5",address,size); patcher.clearError();
    auto valid=[&](mach_vm_address_t p,size_t n) {
        return p>=address && n<=size && p-address<=size-n;
    };
    if (!valid(fTimeout,sizeof(guardTimeout)) || !valid(fActive,sizeof(guardActive)) ||
        !valid(fProgress,sizeof(guardProgress)) ||
        !valid(vt,0x1b0) || memcmp(reinterpret_cast<void *>(fTimeout),guardTimeout,sizeof(guardTimeout)) ||
        memcmp(reinterpret_cast<void *>(fActive),guardActive,sizeof(guardActive)) ||
        memcmp(reinterpret_cast<void *>(fProgress),guardProgress,sizeof(guardProgress))) return;
    schedulerVtable=vt+16;
    auto *root=IORegistryEntry::getRegistryRoot();
    auto *data=root?OSData::withBytesNoCopy(&buffer,sizeof(buffer)):nullptr;
    if (!data) return;
    bool published=root->setProperty("asus-ui-timeout-v1",data); data->release();
    if (!published) return;
    if (auto *odata=OSData::withBytesNoCopy(&orphanState,sizeof(orphanState))) {
        root->setProperty("asus-ccs-orphan-state",odata);
        odata->release();
    }
    if (auto *cross=OSData::withBytesNoCopy(&ASUSCrossWait::buffer,sizeof(ASUSCrossWait::buffer))) {
        ASUSCrossWait::enabled=root->setProperty("asus-cross-wait-v1",cross);
        cross->release();
    }
    if (auto *sdata=OSData::withBytesNoCopy(&strandedDiag,sizeof(strandedDiag))) {
        root->setProperty("asus-timeout-stranded-diag-v1",sdata);
        sdata->release();
    }
    RouteRequestPlus routes[]={
        {"__ZN19IGAccelEventMachine12eventTimeoutEi",timeout,originalTimeout},
        {"__ZN12IGScheduler517getActiveContextsE10IGHwCsTypePP17IGHardwareContextPyS3_",active,originalActive},
        {"__ZN12IGScheduler516checkForProgressE10IGHwCsType",progress,originalProgress},
    };
    bool installed=RouteRequestPlus::routeAll(patcher,index,routes,address,size) && originalTimeout && originalActive && originalProgress;
    if (!installed) {
        patcher.clearError();
        orphanState.enabled=0;
    }
    root->setProperty("asus-ui-timeout-installed",installed);
    root->setProperty("asus-ui-timeout-build","ui-timeout-v9bf3-ccs6");
    root->setProperty("asus-ccs-orphan-enabled",false);
    root->setProperty("asus-ccs-orphan-retire-enabled",false);
    root->setProperty("asus-ccs-completion-policy","native-stamp-only");
    root->setProperty("asus-bcs-orphan-retire-enabled",false);
    root->setProperty("asus-bcs-completion-policy","native-stamp-only");
    if (installed && ASUSCrossWait::enabled && checkKernelArgument("-ngreenasustasklink")) {
        if (auto *data=OSData::withBytesNoCopy(&ASUSTaskLink::buffer,sizeof(ASUSTaskLink::buffer))) {
            const bool activeLink=root->setProperty("asus-task-link-v1",data);
            data->release();
            __atomic_store_n(&ASUSTaskLink::enabled,activeLink,__ATOMIC_RELEASE);
        }
    }
    __atomic_store_n(&ready,installed,__ATOMIC_RELEASE);
}
}

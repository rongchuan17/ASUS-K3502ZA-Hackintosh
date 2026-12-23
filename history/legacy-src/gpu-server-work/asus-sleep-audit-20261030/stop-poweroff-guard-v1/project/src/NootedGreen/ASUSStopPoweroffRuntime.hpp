#pragma once
#include "ASUSStopPoweroffPlan.hpp"
#include <sys/sysctl.h>

namespace ASUSStopPoweroffRuntime {
static uintptr_t pendingReturn,enabledReturn;
static uint32_t requested,errorCode;
static uint64_t entries,poweroffEntries,poweroffExits,skippedRestores;
struct Status {
    uint32_t version,bytes,requested,validated,enabled,error,reserved0,reserved1;
    uint64_t entries,poweroff_entries,poweroff_exits,skipped_restores;
};
static_assert(sizeof(Status)==64,"fixed read-only status ABI");
static Status current(){
    return {1,sizeof(Status),__atomic_load_n(&requested,__ATOMIC_ACQUIRE),
        __atomic_load_n(&pendingReturn,__ATOMIC_ACQUIRE)!=0,
        __atomic_load_n(&enabledReturn,__ATOMIC_ACQUIRE)!=0,
        __atomic_load_n(&errorCode,__ATOMIC_ACQUIRE),0,0,
        __atomic_load_n(&entries,__ATOMIC_RELAXED),__atomic_load_n(&poweroffEntries,__ATOMIC_RELAXED),
        __atomic_load_n(&poweroffExits,__ATOMIC_RELAXED),__atomic_load_n(&skippedRestores,__ATOMIC_RELAXED)};
}
static int handler SYSCTL_HANDLER_ARGS {auto s=current();return SYSCTL_OUT(req,&s,sizeof(s));}
}
SYSCTL_PROC(_debug,OID_AUTO,ngreen_asus_stop_poweroff,CTLTYPE_OPAQUE|CTLFLAG_RD|CTLFLAG_LOCKED,nullptr,0,ASUSStopPoweroffRuntime::handler,"S","Read-only exact caller RCS stop guard status");

namespace ASUSStopPoweroffRuntime {
static void prepare(mach_vm_address_t address,size_t size){
    if(!asusPanelEnabled() || !checkKernelArgument("-ngreenasusstopoff"))return;
    static bool attempted=false;if(attempted)return;attempted=true;
    const uintptr_t pc=ASUSStopPoweroff::admittedReturn(reinterpret_cast<const uint8_t *>(address),size,address);
    __atomic_store_n(&pendingReturn,pc,__ATOMIC_RELEASE);
    if(!pc)__atomic_store_n(&errorCode,1,__ATOMIC_RELEASE);
    __atomic_store_n(&requested,1,__ATOMIC_RELEASE);
    sysctl_register_oid(&sysctl__debug_ngreen_asus_stop_poweroff);
    auto *root=IORegistryEntry::getRegistryRoot();
    if(root){root->setProperty("asus-stop-poweroff-state",pc?"validated-caller":"rejected");root->setProperty("asus-stop-poweroff-build","stop-poweroff-guard-v1");}
    SYSLOG("ngreen","ASUS-STOPOFF1: %s; exact state-0 caller only",pc?"validated-caller":"rejected");
}
// Admission occurs only after the original routeAll has succeeded. No new hook.
static void enableAfterRoutes(){
    __atomic_store_n(&enabledReturn,__atomic_load_n(&pendingReturn,__ATOMIC_ACQUIRE),__ATOMIC_RELEASE);
}
static bool enter(uintptr_t caller){
    if(!__atomic_load_n(&requested,__ATOMIC_ACQUIRE))return false;
    __atomic_fetch_add(&entries,1,__ATOMIC_RELAXED);
    const bool poweroff=ASUSStopPoweroff::isPoweroff(__atomic_load_n(&enabledReturn,__ATOMIC_ACQUIRE),caller);
    if(poweroff)__atomic_fetch_add(&poweroffEntries,1,__ATOMIC_RELAXED);
    return poweroff;
}
static void returned(bool poweroff){if(poweroff)__atomic_fetch_add(&poweroffExits,1,__ATOMIC_RELAXED);}
static void skippedRestore(){__atomic_fetch_add(&skippedRestores,1,__ATOMIC_RELAXED);}
}

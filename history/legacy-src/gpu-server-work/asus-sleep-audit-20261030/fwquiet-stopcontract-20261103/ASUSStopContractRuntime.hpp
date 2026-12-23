#pragma once
#include "ASUSStopContractPlan.hpp"
#include <sys/sysctl.h>

// Classification/counters only. No new hook, hardware access, waits or PM ack.
namespace ASUSStopContractRuntime {
static uintptr_t pendingBase,enabledBase;
static uint32_t requested,errorCode;
static uint64_t entries,poweroffEntries,serviceStopEntries,legacyEntries;
static uint64_t poweroffExits,serviceStopExits,nativeCalls,lastNativeResultLow8;
struct Status {
    uint32_t version,bytes,requested,validated,enabled,error,reserved0,reserved1;
    uint64_t entries,poweroff_entries,service_stop_entries,legacy_entries;
    uint64_t poweroff_exits,service_stop_exits,native_calls,last_native_result_low8;
};
static_assert(sizeof(Status)==96,"fixed read-only stop contract status ABI");
static Status current(){
    return {1,sizeof(Status),__atomic_load_n(&requested,__ATOMIC_ACQUIRE),
        __atomic_load_n(&pendingBase,__ATOMIC_ACQUIRE)!=0,
        __atomic_load_n(&enabledBase,__ATOMIC_ACQUIRE)!=0,
        __atomic_load_n(&errorCode,__ATOMIC_ACQUIRE),0,0,
        __atomic_load_n(&entries,__ATOMIC_RELAXED),__atomic_load_n(&poweroffEntries,__ATOMIC_RELAXED),
        __atomic_load_n(&serviceStopEntries,__ATOMIC_RELAXED),__atomic_load_n(&legacyEntries,__ATOMIC_RELAXED),
        __atomic_load_n(&poweroffExits,__ATOMIC_RELAXED),__atomic_load_n(&serviceStopExits,__ATOMIC_RELAXED),
        __atomic_load_n(&nativeCalls,__ATOMIC_RELAXED),__atomic_load_n(&lastNativeResultLow8,__ATOMIC_RELAXED)};
}
static int handler SYSCTL_HANDLER_ARGS {auto s=current();return SYSCTL_OUT(req,&s,sizeof(s));}
}
SYSCTL_PROC(_debug,OID_AUTO,ngreen_asus_stop_contract,CTLTYPE_OPAQUE|CTLFLAG_RD|CTLFLAG_LOCKED,
    nullptr,0,ASUSStopContractRuntime::handler,"S","Read-only exact native stop caller contract status");

namespace ASUSStopContractRuntime {
static void prepare(mach_vm_address_t address,size_t size){
    if(!asusPanelEnabled() || !checkKernelArgument("-ngreenasusstopcontract"))return;
    static bool attempted=false;if(attempted)return;attempted=true;
    const uintptr_t base=ASUSStopContract::admittedBase(reinterpret_cast<const uint8_t *>(address),size,address);
    __atomic_store_n(&pendingBase,base,__ATOMIC_RELEASE);
    if(!base)__atomic_store_n(&errorCode,1,__ATOMIC_RELEASE);
    __atomic_store_n(&requested,1,__ATOMIC_RELEASE);
    sysctl_register_oid(&sysctl__debug_ngreen_asus_stop_contract);
    auto *root=IORegistryEntry::getRegistryRoot();
    if(root){root->setProperty("asus-stop-contract-state",base?"validated-callers":"rejected");root->setProperty("asus-stop-contract-build","native-stop-contract-v1");}
    SYSLOG("ngreen","ASUS-STOPCONTRACT1: %s",base?"validated exact power0/service-stop callers":"rejected");
}
// The existing routeAll has already returned. A non-null trampoline alone is
// insufficient: Lilu may allocate it before a later route error.
static void enableAfterRoutes(bool accepted){
    if(!__atomic_load_n(&requested,__ATOMIC_ACQUIRE))return;
    const auto pending=__atomic_load_n(&pendingBase,__ATOMIC_ACQUIRE);
    __atomic_store_n(&enabledBase,accepted?pending:0,__ATOMIC_RELEASE);
    if(!accepted)__atomic_store_n(&errorCode,2,__ATOMIC_RELEASE);
}
static ASUSStopContract::Reason enter(uintptr_t caller){
    if(!__atomic_load_n(&requested,__ATOMIC_ACQUIRE))return ASUSStopContract::Legacy;
    __atomic_fetch_add(&entries,1,__ATOMIC_RELAXED);
    const auto reason=ASUSStopContract::classify(__atomic_load_n(&enabledBase,__ATOMIC_ACQUIRE),caller);
    if(reason==ASUSStopContract::Poweroff)__atomic_fetch_add(&poweroffEntries,1,__ATOMIC_RELAXED);
    else if(reason==ASUSStopContract::ServiceStop)__atomic_fetch_add(&serviceStopEntries,1,__ATOMIC_RELAXED);
    else __atomic_fetch_add(&legacyEntries,1,__ATOMIC_RELAXED);
    return reason;
}
static void called(){__atomic_fetch_add(&nativeCalls,1,__ATOMIC_RELAXED);}
static void returned(ASUSStopContract::Reason reason,unsigned long result){
    // Native return is bool in AL. The wrapper still forwards the entire
    // original machine result unchanged; telemetry exposes only that byte.
    __atomic_store_n(&lastNativeResultLow8,result&0xffU,__ATOMIC_RELAXED);
    if(reason==ASUSStopContract::Poweroff)__atomic_fetch_add(&poweroffExits,1,__ATOMIC_RELAXED);
    else if(reason==ASUSStopContract::ServiceStop)__atomic_fetch_add(&serviceStopExits,1,__ATOMIC_RELAXED);
}
}

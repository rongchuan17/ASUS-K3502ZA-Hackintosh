#pragma once
#include "ASUSFullSleepPlan.hpp"
#include <sys/sysctl.h>

namespace ASUSFullSleepRuntime {
static const uint8_t *image=nullptr;
static size_t imageSize=0;
static uint32_t requested=0,admittedValue=0,originalOK=0,error=0;
struct Status {uint32_t version,bytes,requested,admitted,live_uuid,live_calls,original_ok,error;};
static_assert(sizeof(Status)==32,"full-sleep status ABI");
static bool admitted(){return __atomic_load_n(&admittedValue,__ATOMIC_ACQUIRE)!=0;}
static Status current(){
    return {1,sizeof(Status),requested,uint32_t(admitted()),
        uint32_t(image && ASUSFbtDivide::identity(image,imageSize)),
        uint32_t(image && ASUSFullSleep::nativeCalls(image,imageSize)),originalOK,error};
}
static int handler SYSCTL_HANDLER_ARGS {
    if(req->newptr)return EPERM;
    const auto s=current();return SYSCTL_OUT(req,&s,sizeof(s));
}
}
SYSCTL_PROC(_debug,OID_AUTO,ngreen_asus_fullsleep,CTLTYPE_OPAQUE|CTLFLAG_RD|CTLFLAG_LOCKED,
    nullptr,0,ASUSFullSleepRuntime::handler,"S","Read-only Sleep0 native-forward qualification");

namespace ASUSFullSleepRuntime {
static void configure(mach_vm_address_t address,size_t size,bool production,mach_vm_address_t original){
    if(!asusPanelEnabled() || !checkKernelArgument("-ngreenasusfullsleep"))return;
    static bool attempted=false;if(attempted)return;attempted=true;
    requested=1;image=reinterpret_cast<const uint8_t *>(address);imageSize=size;originalOK=original!=0;
    if(production || !ASUSFbtDivide::identity(image,size))error=1;
    else if(!ASUSFullSleep::nativeCalls(image,size))error=2;
    else if(!originalOK)error=3;
    else __atomic_store_n(&admittedValue,1,__ATOMIC_RELEASE);
    sysctl_register_oid(&sysctl__debug_ngreen_asus_fullsleep);
    auto *root=IORegistryEntry::getRegistryRoot();
    if(root){root->setProperty("asus-fullsleep-state",admitted()?"native-sleep0-admitted":"rejected");
             root->setProperty("asus-fullsleep-build","full-sleep-zero-v1");}
}
}

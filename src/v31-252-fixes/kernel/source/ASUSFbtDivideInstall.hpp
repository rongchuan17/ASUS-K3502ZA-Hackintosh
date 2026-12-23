#pragma once
#include "ASUSFbtDividePlan.hpp"
#include <sys/sysctl.h>

namespace ASUSFbtDivideRuntime {
static const uint8_t *image;
static size_t imageSize;
static uint32_t installed,errorCode;
struct Status {uint32_t version,bytes,installed,live_bytes_ok,uuid_ok,unwind_ok,error,reserved;};
static Status current(){
    Status s={1,sizeof(Status),__atomic_load_n(&installed,__ATOMIC_ACQUIRE),0,0,0,__atomic_load_n(&errorCode,__ATOMIC_ACQUIRE),0};
    if(!s.installed)return s;
    s.uuid_ok=ASUSFbtDivide::identity(image,imageSize);
    s.unwind_ok=ASUSFbtDivide::unwindValid(image,imageSize);
    s.live_bytes_ok=ASUSFbtDivide::equal(image+ASUSFbtDivide::Site,ASUSFbtDivide::Replacement,sizeof(ASUSFbtDivide::Replacement));
    return s;
}
static int handler SYSCTL_HANDLER_ARGS {auto s=current();return SYSCTL_OUT(req,&s,sizeof(s));}
}
SYSCTL_PROC(_debug,OID_AUTO,ngreen_asus_timing_guard,CTLTYPE_OPAQUE|CTLFLAG_RD|CTLFLAG_LOCKED,nullptr,0,ASUSFbtDivideRuntime::handler,"S","Read-only native framebuffer divide guard status");

namespace ASUSFbtDivideRuntime {
static void install(mach_vm_address_t address,size_t size,bool production){
    if(!asusPanelEnabled() || !K3502ZADefaults::FramebufferTimingDivideGuard)return;
    static bool attempted=false;if(attempted)return;attempted=true;
    auto *target=reinterpret_cast<uint8_t *>(address);const char *state="rejected";
    if(production || !ASUSFbtDivide::preflight(target,size))errorCode=1;
    else if(MachInfo::setKernelWriting(true,KernelPatcher::kernelWriteLock)!=KERN_SUCCESS)errorCode=2;
    else {
        const bool applied=ASUSFbtDivide::commit(target,size);
        const auto closed=MachInfo::setKernelWriting(false,KernelPatcher::kernelWriteLock);
        PANIC_COND(closed!=KERN_SUCCESS,"ngreen","FBTDIV1: cannot restore write protection");
        if(applied){image=target;imageSize=size;__atomic_store_n(&installed,1,__ATOMIC_RELEASE);state="applied";}
        else errorCode=3;
    }
    sysctl_register_oid(&sysctl__debug_ngreen_asus_timing_guard);
    auto *root=IORegistryEntry::getRegistryRoot();
    if(root){root->setProperty("asus-fbtiming-divguard-state",state);root->setProperty("asus-fbtiming-divguard-build","fbtiming-divguard-v1");}
    SYSLOG("ngreen","FBTDIV1: %s; zero output plus native unlock on zero divisor",state);
}
}

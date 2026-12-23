/* Read-only code inspector. No routing, RTC access, PM hooks or power requests. */
#include <Headers/kern_api.hpp>
#include <Headers/plugin_start.hpp>
#include <IOKit/pwr_mgt/IOPM.h>
#include <libkern/c++/OSString.h>
#include <sys/sysctl.h>
#include "Case.h"

static_assert(sizeof(KernelPatcher::KextInfo)==40 && offsetof(KernelPatcher::KextInfo,loadIndex)==32,"actual Lilu ABI");
static uint32_t kernelOK,rtcReady,errorCode,started;
static uintptr_t rtcBase,rtcFunction,rtcRecord;static size_t rtcSize;
static const uint8_t kernelUUID[16]={0x12,0x91,0xd4,0x4a,0xc0,0xcd,0x3a,0xc7,0xa9,0xe4,0xca,0x27,0x49,0xb3,0x39,0x59};
static const uint8_t rtcUUID[16]={0x07,0x74,0x14,0x1d,0x5c,0x4d,0x33,0x58,0x96,0x64,0xe5,0x97,0xf8,0x82,0x14,0x7a};
static const uint8_t originalBytes[]={0xe8,0x3b,0xd6,0xff,0xff};
static const uint8_t patchedBytes[]={0x90,0x90,0x90,0x90,0x90};
static uint32_t u32(uintptr_t p){uint32_t n;memcpy(&n,(void*)p,4);return n;}
static void error(uint32_t n){uint32_t zero=0;__atomic_compare_exchange_n(&errorCode,&zero,n,false,__ATOMIC_RELEASE,__ATOMIC_RELAXED);}
static bool inside(uintptr_t p,size_t n,uintptr_t b,size_t z){return p>=b && n<=z && p-b<=z-n;}
static bool uuidMatches(uintptr_t base,size_t limit,const uint8_t id[16]){
    if(!base || limit<32 || u32(base)!=0xfeedfacf)return false;
    uint32_t count=u32(base+16),bytes=u32(base+20);if(count>512 || bytes>32768 || bytes>limit-32)return false;
    uintptr_t pos=base+32,end=pos+bytes;uint32_t found=0;
    for(uint32_t i=0;i<count;i++){
        if(pos>end || end-pos<8)return false;uint32_t kind=u32(pos),n=u32(pos+4);if(n<8 || n>end-pos)return false;
        if(kind==0x1b){if(n!=24 || memcmp((void*)(pos+8),id,16))return false;found++;}pos+=n;
    }return found==1 && pos==end;
}
static uintptr_t solve(KernelPatcher&p,size_t id,const char*name){auto a=p.solveSymbol(id,name);p.clearError();return a;}
static const char *path="/System/Library/Extensions/AppleRTC.kext/Contents/MacOS/AppleRTC";
static KernelPatcher::KextInfo info[]={ {"com.apple.driver.AppleRTC",&path,1,{true},{},KernelPatcher::KextInfo::Unloaded} };
static void kernelLoaded(void*,KernelPatcher&p){
    auto base=solve(p,0,"__mh_execute_header");if(!uuidMatches(base,65536,kernelUUID)){error(1);return;}
    __atomic_store_n(&kernelOK,1,__ATOMIC_RELEASE);
}
static void rtcLoaded(void*,KernelPatcher&p,size_t index,mach_vm_address_t base,size_t size){
    if(index!=info[0].loadIndex)return;
    if(!uuidMatches(base,size,rtcUUID)){error(2);return;}
    auto f=solve(p,index,"__ZN8AppleRTC14setAlarmEnableEj");auto r=solve(p,index,"__ZN8AppleRTC19rtcRecordTracePointEjjj");
    if(f!=base+0x3736 || r!=base+0xeaa || !inside(f,0x244,base,size) || !inside(base+0x113a,32,base,size)){error(3);return;}
    rtcBase=base;rtcSize=size;rtcFunction=f;rtcRecord=r;__atomic_store_n(&rtcReady,1,__ATOMIC_RELEASE);
}
struct Status{uint32_t version,bytes,kernel_uuid_ok,rtc_uuid_ok,patch_kind,checksum_mask,error,reserved;};
static Status current(){
    Status s={1,sizeof(Status),__atomic_load_n(&kernelOK,__ATOMIC_ACQUIRE),__atomic_load_n(&rtcReady,__ATOMIC_ACQUIRE),0,0,__atomic_load_n(&errorCode,__ATOMIC_ACQUIRE),0};
    if(!s.rtc_uuid_ok)return s;
    static const uint8_t before[]={0x31,0xf6,0x31,0xd2,0xb9,0x1f,0,0,0};
    static const uint8_t originalAlarmBranch[]={0x80,0xbb,0xb3,0,0,0,1,0x0f,0x85,0xca,0,0,0};
    static const uint8_t epilogue[]={0x5b,0x41,0x5e,0x5d,0xc3};
    if(memcmp((void*)(rtcFunction+0x12b),before,sizeof(before)) || memcmp((void*)(rtcFunction+0x210),epilogue,sizeof(epilogue))
       || memcmp((void*)(rtcFunction+0x139),originalAlarmBranch,sizeof(originalAlarmBranch))
       || rtcFunction+0x139+(int64_t)(int32_t)u32((uintptr_t)originalBytes+1)!=rtcRecord){s.error=4;return s;}
    if(!memcmp((void*)(rtcFunction+0x134),patchedBytes,sizeof(patchedBytes)))s.patch_kind=1;
    else if(!memcmp((void*)(rtcFunction+0x134),originalBytes,sizeof(originalBytes)))s.patch_kind=0;
    else{s.patch_kind=2;s.error=5;}
    static const uint32_t offsets[]={0xe40,0xe51,0x113a,0x114b};static const uint8_t protectedWrite[]={0xbe,0xff,0xff,0,0};
    for(unsigned i=0;i<4;i++)if(inside(rtcBase+offsets[i],5,rtcBase,rtcSize) && !memcmp((void*)(rtcBase+offsets[i]),protectedWrite,5))s.checksum_mask|=1u<<i;
    if(s.checksum_mask!=15 && !s.error)s.error=6;
    return s;
}
static int statusCTL SYSCTL_HANDLER_ARGS {auto s=current();return SYSCTL_OUT(req,&s,sizeof(s));}
SYSCTL_PROC(_debug,OID_AUTO,asus_rtc_trace_status,CTLTYPE_OPAQUE|CTLFLAG_RD|CTLFLAG_LOCKED,nullptr,0,statusCTL,"S","Read-only RTC code/UUID/checksum protection verification");
class ASUSRTCTraceCheck:public IOService{OSDeclareDefaultStructors(ASUSRTCTraceCheck)public:bool start(IOService*)override;};
OSDefineMetaClassAndStructors(ASUSRTCTraceCheck,IOService)
bool ASUSRTCTraceCheck::start(IOService*provider){
    if(!ADDPR(startSuccess)||!checkKernelArgument("-asusrtctracecheck"))return false;
    uint32_t zero=0;if(!__atomic_compare_exchange_n(&started,&zero,1,false,__ATOMIC_ACQ_REL,__ATOMIC_RELAXED)||!IOService::start(provider))return false;
    auto *object=provider?provider->copyProperty(kIOPMBootSessionUUIDKey):nullptr;auto *boot=OSDynamicCast(OSString,object);
    if(!boot){if(object)object->release();return false;}
    bool ok=setProperty("Build","rtc-trace-control-readonly-v1") && setProperty("CaseUUID",ASUS_CASE_UUID) && setProperty("BootUUID",boot)
        && setProperty("ObserverOnly",true) && setProperty("NoAutomaticPowerActions",true) && setProperty("NoRTCIO",true);
    object->release();if(!ok)return false;sysctl_register_oid(&sysctl__debug_asus_rtc_trace_status);registerService();return true;
}
static void init(){if(!checkKernelArgument("-asusrtctracecheck"))return;
    if(lilu.onPatcherLoad(kernelLoaded)!=LiluAPI::Error::NoError || lilu.onKextLoad(info,1,rtcLoaded)!=LiluAPI::Error::NoError)error(100);
}
PluginConfiguration ADDPR(config){xStringify(PRODUCT_NAME),parseModuleVersion(xStringify(MODULE_VERSION)),LiluAPI::AllowNormal,
    nullptr,0,nullptr,0,nullptr,0,KernelVersion::Tahoe,KernelVersion::Tahoe,init};

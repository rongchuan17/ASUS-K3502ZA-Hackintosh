/* Independent diagnostic. Every native call forwarded exactly once. No power requests. */
#ifndef ASUS_STAGE_HOST_TEST
#include <Headers/kern_api.hpp>
#include <Headers/plugin_start.hpp>
#include <IOKit/IOBufferMemoryDescriptor.h>
#include <IOKit/pwr_mgt/IOPM.h>
#include <libkern/c++/OSString.h>
#include <sys/sysctl.h>
#include <sys/random.h>
#include <sys/errno.h>
#else
#include <stdint.h>
struct IOBufferMemoryDescriptor;
struct kmod_info;
typedef struct kmod_info kmod_info_t;
static uint32_t hostCPU;
static uint64_t hostFlags,hostCaller;
#endif
#include "JournalAPI.h"
#include "KernelCase.h"
#include "NativeContracts.hpp"
#ifndef ASUS_STAGE_HOST_TEST
static_assert(sizeof(KernelPatcher::RouteRequest)==32 && offsetof(KernelPatcher::RouteRequest,from)==8
    && offsetof(KernelPatcher::RouteRequest,to)==16 && offsetof(KernelPatcher::RouteRequest,org)==24,"actual Lilu RouteRequest ABI");
static_assert(sizeof(KernelPatcher::KextInfo)==40 && offsetof(KernelPatcher::KextInfo,sys)==24
    && offsetof(KernelPatcher::KextInfo,loadIndex)==32,"actual Lilu KextInfo ABI");
#endif
extern "C" void jr_export_input(void*,const JRWriter*,uint64_t,uint32_t);
static JRWriter journal;
static IOBufferMemoryDescriptor *volatile ownedPage;
static kmod_info_t *moduleInfo;
static uint32_t hooks,hookError,pageReady,mappingReady,mappingError,mode,used,attempted,ownerCPU,state=JR_UNKNOWN,cbSeen,branchKind;
enum { IDLE,ARMED,ACTIVE,DONE,CANCELLED,FAULT,ARMING,VALIDATING };
static uint32_t lineSize;
static uint64_t pagePhysical,rawLength,kernelSlide,acpiSlide,kernelHeader,idleSymbol,pmapStore;
static uint64_t original[8],native[8],images[3],imageSizes[3],pm1aCaller,pm1bCaller,extCaller;
static uint64_t (*virtualToPhysical)(uint64_t);
static uint32_t imagesSeen;
static const uint8_t caseBytes[16]=ASUS_STAGE_CASE_BYTES;
static const uint8_t kernelUUID[16]={0x12,0x91,0xd4,0x4a,0xc0,0xcd,0x3a,0xc7,0xa9,0xe4,0xca,0x27,0x49,0xb3,0x39,0x59};
static const uint8_t acpiUUID[16]={0x34,0x26,0xda,0xf3,0x5d,0xef,0x39,0x8b,0xa8,0x3c,0x6c,0xa9,0x2d,0x3e,0x16,0x89};
static const uint8_t rtcUUID[16]={0x07,0x74,0x14,0x1d,0x5c,0x4d,0x33,0x58,0x96,0x64,0xe5,0x97,0xf8,0x82,0x14,0x7a};
#ifdef ASUS_STAGE_HOST_TEST
static inline uint32_t cpu(){return hostCPU;}
static inline uint64_t flags(){return hostFlags;}
#define STAGE_CALLER hostCaller
#else
static inline uint32_t cpu() {uint32_t n;__asm__ volatile("movl %%gs:0x20,%0":"=r"(n));return n;}
static inline uint64_t flags() {uint64_t n;__asm__ volatile("pushfq;popq %0":"=r"(n));return n;}
#define STAGE_CALLER ((uintptr_t)__builtin_return_address(0))
#endif
static inline bool active() {return __atomic_load_n(&mode,__ATOMIC_ACQUIRE)==ACTIVE && cpu()==ownerCPU;}
static __attribute__((noinline)) void event(uint32_t e,uint32_t s,uint64_t aux=0) {
    if(!jr_append(&journal,e,s,aux))__atomic_store_n(&mode,FAULT,__ATOMIC_RELEASE);
}
static __attribute__((noinline)) void flushOwned(void*,void *address,size_t bytes) {
    uintptr_t begin=(uintptr_t)address&~(uintptr_t)(lineSize-1),end=(uintptr_t)address+bytes;
    __asm__ volatile("mfence":::"memory");
    for(uintptr_t p=begin;p<end;p+=lineSize)__asm__ volatile("clflush (%0)"::"r"(p):"memory");
    __asm__ volatile("mfence":::"memory");
}
static bool begin(uint32_t e) {
    if(!__atomic_load_n(&pageReady,__ATOMIC_ACQUIRE) || !__atomic_load_n(&mappingReady,__ATOMIC_ACQUIRE))return false;
    uint32_t expected=ARMED;
    if(!__atomic_compare_exchange_n(&mode,&expected,ACTIVE,false,__ATOMIC_ACQ_REL,__ATOMIC_ACQUIRE))return false;
    ownerCPU=cpu();state=JR_UNKNOWN;cbSeen=branchKind=0;
    /* Native entry contract requires interrupts disabled; no attempt to change IF. */
    if(flags()&0x200){event(JR_FAULT,JR_UNKNOWN,3);__atomic_store_n(&mode,FAULT,__ATOMIC_RELEASE);return false;}
    event(e,JR_UNKNOWN);return active();
}
static void end(bool capture,uint32_t e) {
    if(capture && active())event(e,state);
    if(capture && __atomic_load_n(&mode,__ATOMIC_ACQUIRE)==ACTIVE)__atomic_store_n(&mode,DONE,__ATOMIC_RELEASE);
    if(capture)cbSeen=branchKind=0;
}
using CPUCallback=void(*)(void*);
static __attribute__((noinline)) void wrapSleep(CPUCallback callback,void *arg) {
    bool capture=begin(JR_SLEEP_ENTRY);reinterpret_cast<void(*)(CPUCallback,void*)>(original[0])(callback,arg);
    end(capture,JR_SLEEP_RETURN);
}
static __attribute__((noinline)) void wrapIdle(CPUCallback callback,void *arg) {
    bool capture=begin(JR_IDLE_ENTRY);reinterpret_cast<void(*)(CPUCallback,void*)>(original[1])(callback,arg);
    end(capture,JR_IDLE_RETURN);
}
static __attribute__((noinline)) void wrapCallback(void *that,void *arg) {
    bool capture=active();if(capture){state=(uint32_t)(uintptr_t)arg;cbSeen=1;event(JR_CALLBACK_ENTRY,state,(uintptr_t)arg);}
    reinterpret_cast<void(*)(void*,void*)>(original[2])(that,arg);
    if(capture && active()){event(JR_CALLBACK_RETURN,state);cbSeen=0;}
}
static __attribute__((noinline)) void wrapRTC(void *that,uint32_t a,uint32_t b,uint32_t phase) {
    bool capture=active() && cbSeen && phase==31;
    if(capture)event(JR_RTC_ENTRY,state,phase);
    reinterpret_cast<void(*)(void*,uint32_t,uint32_t,uint32_t)>(original[3])(that,a,b,phase);
    if(capture && active())event(JR_RTC_RETURN,state,phase);
}
static __attribute__((noinline)) uint32_t wrapLegacy(uint8_t sleepState) {
    bool capture=active() && cbSeen;if(capture){branchKind=1;event(JR_LEGACY_ENTRY,state,sleepState);}
    uint32_t result=reinterpret_cast<uint32_t(*)(uint8_t)>(original[4])(sleepState);
    if(capture && active()){event(JR_LEGACY_RETURN,state,result);branchKind=0;}return result;
}
static __attribute__((noinline)) uint32_t wrapExtended(uint8_t sleepState) {
    bool capture=active() && cbSeen;if(capture){branchKind=2;event(JR_EXTENDED_ENTRY,state,sleepState);}
    uint32_t result=reinterpret_cast<uint32_t(*)(uint8_t)>(original[5])(sleepState);
    if(capture && active()){event(JR_EXTENDED_RETURN,state,result);branchKind=0;}return result;
}
static __attribute__((noinline)) uint32_t wrapHWWrite(uint32_t value,void *reg) {
    auto caller=STAGE_CALLER;
    uint32_t e=caller==pm1aCaller?JR_PM1A_ENTRY:(caller==pm1bCaller?JR_PM1B_ENTRY:0);
    bool capture=e && active() && cbSeen && branchKind==1;if(capture)event(e,state,value);
    uint32_t result=reinterpret_cast<uint32_t(*)(uint32_t,void*)>(original[6])(value,reg);
    if(capture && active())event(e+1,state,result);return result;
}
static __attribute__((noinline)) uint32_t wrapWrite(uint64_t value,void *reg) {
    bool capture=STAGE_CALLER==extCaller && active() && cbSeen && branchKind==2;
    if(capture)event(JR_EXTWRITE_ENTRY,state,value);
    uint32_t result=reinterpret_cast<uint32_t(*)(uint64_t,void*)>(original[7])(value,reg);
    if(capture && active())event(JR_EXTWRITE_RETURN,state,result);return result;
}
static const uintptr_t wrappers[]={ (uintptr_t)wrapSleep,(uintptr_t)wrapIdle,(uintptr_t)wrapCallback,(uintptr_t)wrapRTC,
    (uintptr_t)wrapLegacy,(uintptr_t)wrapExtended,(uintptr_t)wrapHWWrite,(uintptr_t)wrapWrite };

/* All functions below run only during ordinary load/start/preflight/sysctl context. */
#ifndef ASUS_STAGE_HOST_TEST
static uint32_t u32(uintptr_t p){uint32_t v;memcpy(&v,(void*)p,4);return v;}
static uint64_t u64(uintptr_t p){uint64_t v;memcpy(&v,(void*)p,8);return v;}
static bool inside(uintptr_t p,size_t n,uintptr_t base,size_t size){return p>=base && n<=size && p-base<=size-n;}
static bool imageUUID(uintptr_t base,size_t limit,const uint8_t expected[16]) {
    if(!base || limit<32 || u32(base)!=0xfeedfacf)return false;
    uint32_t count=u32(base+16),bytes=u32(base+20);if(count>512 || bytes>32768 || bytes>limit-32)return false;
    uintptr_t off=base+32,end=off+bytes;unsigned found=0;
    for(unsigned i=0;i<count;i++) {
        if(off>end || end-off<8)return false;uint32_t kind=u32(off),n=u32(off+4);
        if(n<8 || n>end-off)return false;
        if(kind==0x1b){if(n!=24 || memcmp((void*)(off+8),expected,16))return false;found++;}off+=n;
    }return found==1 && off==end;
}
static uint64_t solve(KernelPatcher &p,size_t id,const char *symbol) {
    uint64_t a=p.solveSymbol(id,symbol);p.clearError();return a;
}
static bool jumpBack(uintptr_t at,uintptr_t target) {
    const auto *b=(const uint8_t*)at;
    if(b[0]==0xe9)return at+5+(uint64_t)(int64_t)(int32_t)u32(at+1)==target;
    return b[0]==0xff && b[1]==0x25 && !u32(at+2) && u64(at+6)==target;
}
static uint32_t verifyTrampoline(unsigned i) {
    const auto &c=contracts[i];if(!original[i])return 0;
    for(unsigned j=0;j<c.count;j++) {
        unsigned n=c.lengths[j];
        if(!memcmp((void*)original[i],c.prefix,n) && jumpBack(original[i]+n,native[i]+n))return n;
    }return 0;
}
static bool entryTargets(unsigned i,unsigned image) {
    const auto *p=(const uint8_t*)native[i];
    if(p[0]==0xe9)return native[i]+5+(uint64_t)(int64_t)(int32_t)u32(native[i]+1)==wrappers[i];
    if(p[0]!=0xff || p[1]!=0x25)return false;
    auto slot=native[i]+6+(uint64_t)(int64_t)(int32_t)u32(native[i]+2);
    if(!inside(slot,8,images[image],imageSizes[image]))return false;
    return u64(slot)==wrappers[i];
}
static const char *acpiPath="/System/Library/Extensions/AppleACPIPlatform.kext/Contents/MacOS/AppleACPIPlatform";
static const char *rtcPath="/System/Library/Extensions/AppleRTC.kext/Contents/MacOS/AppleRTC";
static KernelPatcher::KextInfo infos[]={
    {"com.apple.driver.AppleACPIPlatform",&acpiPath,1,{true},{},KernelPatcher::KextInfo::Unloaded},
    {"com.apple.driver.AppleRTC",&rtcPath,1,{true},{},KernelPatcher::KextInfo::Unloaded}};
static bool installAttempted;
static bool callSite(uintptr_t caller,uintptr_t target) {
    return inside(caller-5,5,images[1],imageSizes[1]) && *(const uint8_t*)(caller-5)==0xe8
        && caller+(uint64_t)(int64_t)(int32_t)u32(caller-4)==target;
}
static void installAll(KernelPatcher &p) {
    if(imagesSeen!=7 || installAttempted || hookError)return;installAttempted=true;
    size_t ids[]={KernelPatcher::KernelID,KernelPatcher::KernelID,infos[0].loadIndex,infos[1].loadIndex,
                  infos[0].loadIndex,infos[0].loadIndex,infos[0].loadIndex,infos[0].loadIndex};
    unsigned image[]={0,0,1,2,1,1,1,1};
    for(unsigned i=0;i<8;i++) {
        native[i]=solve(p,ids[i],contracts[i].symbol);
        uint64_t slide=image[i]==0?kernelSlide:(image[i]==1?acpiSlide:images[2]-0xffffff8001c20000ULL);
        if(native[i]!=contracts[i].unslid+slide || !inside(native[i],64,images[image[i]],imageSizes[image[i]])
           || memcmp((void*)native[i],contracts[i].prefix,contracts[i].bytes)){hookError=10+i;return;}
    }
    if(!callSite(pm1aCaller,native[6]) || !callSite(pm1bCaller,native[6]) || !callSite(extCaller,native[7])) {hookError=20;return;}
    /* Plain copies include no relative instructions even if Lilu falls back to 14-byte jumps. */
    for(unsigned i=0;i<8;i++) {
        KernelPatcher::RouteRequest req[]{ {contracts[i].symbol,reinterpret_cast<void*>(wrappers[i]),original[i]} };
        if(!p.routeMultiple(ids[i],req,1) || !verifyTrampoline(i) || !entryTargets(i,image[i])) {p.clearError();hookError=30+i;return;}
        p.clearError();hooks|=1u<<i;
    }
    __atomic_store_n(&hooks,255,__ATOMIC_RELEASE);
}
static void kernelLoaded(void*,KernelPatcher &p) {
    kernelHeader=solve(p,0,"__mh_execute_header");if(!imageUUID(kernelHeader,65536,kernelUUID)){hookError=1;return;}
    kernelSlide=kernelHeader-0xffffff80002e8000ULL;images[0]=kernelHeader;imageSizes[0]=0x1400000;
    uint64_t vt=solve(p,0,"_kvtophys"),sleep=solve(p,0,"_acpi_sleep_kernel");
    if(vt!=0xffffff80004d3010ULL+kernelSlide || sleep!=0xffffff80004e3390ULL+kernelSlide
       || memcmp((void*)vt,kvtophysPrefix,sizeof(kvtophysPrefix))
       || memcmp((void*)(sleep+0x158),sleepContextPrefix,sizeof(sleepContextPrefix))){hookError=2;return;}
    /* Resolve data through verified live RIP references, not standalone-kernel data symbol rebasing. */
    idleSymbol=sleep+0x158+7+(uint64_t)(int64_t)(int32_t)u32(sleep+0x158+3);
    pmapStore=vt+16+(uint64_t)(int64_t)(int32_t)u32(vt+12);
    if(idleSymbol!=0xffffff8001344bf8ULL+kernelSlide || pmapStore!=0xffffff8001223d40ULL+kernelSlide){hookError=2;return;}
    virtualToPhysical=reinterpret_cast<uint64_t(*)(uint64_t)>(vt);imagesSeen|=1;installAll(p);
}
static void kextLoaded(void*,KernelPatcher &p,size_t index,mach_vm_address_t base,size_t size) {
    unsigned image=index==infos[0].loadIndex?1:(index==infos[1].loadIndex?2:0);if(!image)return;
    if(!imageUUID(base,size,image==1?acpiUUID:rtcUUID)){hookError=3+image;return;}
    images[image]=base;imageSizes[image]=size;imagesSeen|=1u<<image;
    if(image==1) {acpiSlide=base-0xffffff8001471000ULL;
        pm1aCaller=0xffffff80014b56f4ULL+acpiSlide;pm1bCaller=0xffffff80014b5734ULL+acpiSlide;extCaller=0xffffff80014b462dULL+acpiSlide;}
    installAll(p);
}
static bool mapped(uintptr_t start,size_t n) {
    if(!n || n>0x4000000 || start>UINT64_MAX-n)return false;
    for(uintptr_t p=start&~4095ULL;p<start+n;p+=4096)if(!virtualToPhysical(p))return false;return true;
}
static bool moduleMapped() {
    if(!moduleInfo || !moduleInfo->address || moduleInfo->size>0x1000000 || moduleInfo->size<4096)return false;
    uintptr_t base=moduleInfo->address;size_t size=moduleInfo->size;
    if(!mapped(base,4096) || u32(base)!=0xfeedfacf)return false;
    uint32_t count=u32(base+16),bytes=u32(base+20);if(count>512 || bytes>32768 || bytes>size-32 || !mapped(base,32+bytes))return false;
    uintptr_t off=base+32,end=off+bytes;unsigned executable=0,writable=0;uint64_t textVA=0;bool textFound=false;
    for(unsigned i=0;i<count;i++) {
        if(off>end || end-off<8)return false;uint32_t kind=u32(off),n=u32(off+4);if(n<8 || n>end-off)return false;
        if(kind==0x19 && n>=72 && !memcmp((void*)(off+8),"__TEXT\0",7)) {if(textFound)return false;textVA=u64(off+24);textFound=true;}
        off+=n;
    }
    if(!textFound || off!=end)return false;uint64_t slide=base-textVA;off=base+32;
    for(unsigned i=0;i<count;i++) {
        if(off>end || end-off<8)return false;uint32_t kind=u32(off),n=u32(off+4);if(n<8 || n>end-off)return false;
        if(kind==0x19) {
            if(n<72)return false;uint64_t va=u64(off+24)+slide,len=u64(off+32);uint32_t prot=u32(off+60);
            if(prot && len) {if(!inside(va,len,base,size) || !mapped(va,len))return false;
                if(prot&4)executable++;if(prot&2)writable++;}
        }off+=n;
    }return off==end && executable && writable;
}
static bool mappingCheck() {
    mappingError=1;if(!pageReady || hooks!=255 || hookError || !virtualToPhysical)return false;
    uint64_t idle=u64(idleSymbol);
    mappingError=2;
    if((idle&0xffffffff00000000ULL)!=0xffffff8000000000ULL || (idle&4095) || !(uint32_t)idle
       || u64(pmapStore+0x50)!=idle || u64(pmapStore+0x58)!=idle || u64(pmapStore+0x40)!=(uint32_t)idle
       || u64(pmapStore+0x48)!=(uint32_t)idle)return false;
    mappingError=3;if(virtualToPhysical(idle)!=(uint32_t)idle || !(u64(idle+510*8)&1) || !(u64(idle+511*8)&1))return false;
    mappingError=4;if(virtualToPhysical((uintptr_t)journal.page)!=pagePhysical || virtualToPhysical((uintptr_t)journal.page+4095)!=pagePhysical+4095)return false;
    mappingError=5;if(!moduleMapped())return false;
    mappingError=6;
    for(unsigned i=0;i<8;i++)if(!mapped(original[i],96) || !mapped(native[i],64) || !verifyTrampoline(i)
        || !entryTargets(i,i<2?0:(i==3?2:1)))return false;
    if(!callSite(pm1aCaller,native[6]) || !callSite(pm1bCaller,native[6]) || !callSite(extCaller,native[7]))return false;
    mappingError=7;uintptr_t rsp;__asm__ volatile("movq %%rsp,%0":"=r"(rsp));if(((rsp>>39)&511)!=511 || !mapped(rsp&~4095ULL,4096))return false;
    mappingError=0;return true;
}
static bool preflight() {
    uint32_t expected=IDLE;
    if(!__atomic_compare_exchange_n(&mode,&expected,VALIDATING,false,__ATOMIC_ACQ_REL,__ATOMIC_ACQUIRE))return false;
    bool ok=mappingCheck();__atomic_store_n(&mappingReady,ok?1u:0u,__ATOMIC_RELEASE);
    __atomic_store_n(&mode,IDLE,__ATOMIC_RELEASE);return ok;
}
struct StageStatus {uint32_t version,bytes,hooks,error,page_ready,mapping_ready,mode,used,records,dropped,writer_fault,mapping_error;};
static StageStatus statusValue() {
    return {3,sizeof(StageStatus),__atomic_load_n(&hooks,__ATOMIC_ACQUIRE),hookError,pageReady,mappingReady,
            __atomic_load_n(&mode,__ATOMIC_ACQUIRE),used,journal.next?journal.next-1:0,journal.dropped,journal.fault,mappingError};
}
static int statusCTL SYSCTL_HANDLER_ARGS {auto value=statusValue();return SYSCTL_OUT(req,&value,sizeof(value));}
static int preflightCTL SYSCTL_HANDLER_ARGS {int value=preflight()?1:0;return SYSCTL_OUT(req,&value,sizeof(value));}
static int journalCTL SYSCTL_HANDLER_ARGS {
    uint32_t m=__atomic_load_n(&mode,__ATOMIC_ACQUIRE);if(!pageReady || m==ARMED || m==ACTIVE || m==ARMING || __atomic_load_n(&journal.busy,__ATOMIC_ACQUIRE))return EBUSY;
    return SYSCTL_OUT(req,journal.page,4096);
}
static int armCTL SYSCTL_HANDLER_ARGS {
    int value=__atomic_load_n(&mode,__ATOMIC_ACQUIRE)==ARMED;int err=SYSCTL_OUT(req,&value,sizeof(value));if(err || !req->newptr)return err;
    if((err=SYSCTL_IN(req,&value,sizeof(value))))return err;if(value!=0 && value!=1)return EINVAL;
    uint32_t expected=value?IDLE:ARMED;
    if(value && (used || !preflight()))return EPERM;
    if(!__atomic_compare_exchange_n(&mode,&expected,ARMING,false,__ATOMIC_ACQ_REL,__ATOMIC_ACQUIRE))return EBUSY;
    if(!pageReady || !jr_append(&journal,value?JR_ARMED:JR_CANCELLED,JR_UNKNOWN,0)){__atomic_store_n(&mode,FAULT,__ATOMIC_RELEASE);return EIO;}
    used=1;__atomic_store_n(&mode,value?ARMED:CANCELLED,__ATOMIC_RELEASE);return 0;
}
SYSCTL_PROC(_debug,OID_AUTO,asus_stage_status,CTLTYPE_OPAQUE|CTLFLAG_RD|CTLFLAG_LOCKED,nullptr,0,statusCTL,"S,ASUSStageStatus","Passive stage status");
SYSCTL_PROC(_debug,OID_AUTO,asus_stage_preflight,CTLTYPE_INT|CTLFLAG_RD|CTLFLAG_LOCKED,nullptr,0,preflightCTL,"I","Ordinary-context mapping gate, never arms");
SYSCTL_PROC(_debug,OID_AUTO,asus_stage_journal,CTLTYPE_OPAQUE|CTLFLAG_RD|CTLFLAG_LOCKED,nullptr,0,journalCTL,"S","Unarmed/completed owned page snapshot");
SYSCTL_PROC(_debug,OID_AUTO,asus_stage_arm,CTLTYPE_INT|CTLFLAG_RW|CTLFLAG_LOCKED,nullptr,0,armCTL,"I","Explicit one-shot capture arm; does not request sleep");
class ASUSStageJournal : public IOService {
    OSDeclareDefaultStructors(ASUSStageJournal)
public: bool start(IOService*) override;void stop(IOService*) override;
};
OSDefineMetaClassAndStructors(ASUSStageJournal,IOService)
bool ASUSStageJournal::start(IOService *provider) {
    if(!ADDPR(startSuccess) || !checkKernelArgument("-asusstagejournal"))return false;
    uint32_t once=0;if(!__atomic_compare_exchange_n(&attempted,&once,1,false,__ATOMIC_ACQ_REL,__ATOMIC_ACQUIRE) || !IOService::start(provider))return false;
    auto *object=provider?provider->copyProperty(kIOPMBootSessionUUIDKey):nullptr;auto *boot=OSDynamicCast(OSString,object);uint8_t bootID[16],gen[16];
    if(!boot || !jr_uuid(boot->getCStringNoCopy(),boot->getLength(),bootID)){if(object)object->release();return false;}
    uint32_t a=1,b,c,d;__asm__ volatile("cpuid":"+a"(a),"=b"(b),"=c"(c),"=d"(d));lineSize=((b>>8)&255)*8;
    if(!(d&(1u<<19)) || lineSize<16 || lineSize>256 || (lineSize&(lineSize-1))){object->release();return false;}
    auto *buf=IOBufferMemoryDescriptor::inTaskWithPhysicalMask(kernel_task,kIOMemoryPhysicallyContiguous|kIODirectionInOut|kIOMemoryMapperNone,4096,0x00000000FFFFF000ULL);
    if(!buf){object->release();return false;}if(buf->prepare()!=kIOReturnSuccess){buf->release();object->release();return false;}
    auto *bytes=buf->getBytesNoCopy();IOByteCount first=0,lastLength=0;pagePhysical=buf->getPhysicalSegment(0,&first,kIOMemoryMapperNone);
    uint64_t tail=buf->getPhysicalSegment(4095,&lastLength,kIOMemoryMapperNone);rawLength=first;
    bool range=pagePhysical>=0x1000000 && pagePhysical<=0x100000000ULL-4096 && !(pagePhysical&4095) && first>=4096
        && tail==pagePhysical+4095 && lastLength>=1 && buf->getCapacity()==4096 && bytes && !((uintptr_t)bytes&4095) && (((uintptr_t)bytes>>39)&511)==511;
    read_random(gen,16);gen[6]=(gen[6]&15)|0x40;gen[8]=(gen[8]&63)|0x80;
    if(!range || !jr_init(&journal,bytes,caseBytes,bootID,gen,flushOwned,nullptr)){buf->complete();buf->release();object->release();return false;}
    uint8_t input[144];jr_export_input(input,&journal,pagePhysical,lineSize);
    bool props=setProperty("Build","stage-journal-v3") && setProperty("CaseUUID",ASUS_STAGE_CASE) && setProperty("BootUUID",boot)
        && setProperty("Input",input,sizeof(input)) && setProperty("PhysicalAddress",pagePhysical,64) && setProperty("RawSegmentLength",rawLength,64)
        && setProperty("ModuleHeader",(uint64_t)(moduleInfo?moduleInfo->address:0),64) && setProperty("ModuleSize",(uint64_t)(moduleInfo?moduleInfo->size:0),64)
        && setProperty("NoAutomaticPowerActions",true) && setProperty("OwnerLifetime","resident module until reset") && setProperty("PageReady",true);
    object->release();if(!props){buf->complete();buf->release();return false;}ownedPage=buf;__atomic_store_n(&pageReady,1,__ATOMIC_RELEASE);
    sysctl_register_oid(&sysctl__debug_asus_stage_status);sysctl_register_oid(&sysctl__debug_asus_stage_preflight);
    sysctl_register_oid(&sysctl__debug_asus_stage_journal);sysctl_register_oid(&sysctl__debug_asus_stage_arm);registerService();return true;
}
void ASUSStageJournal::stop(IOService *provider) {__atomic_store_n(&pageReady,0,__ATOMIC_RELEASE);setProperty("PageReady",false);IOService::stop(provider);}
extern "C" void asus_stage_module_info(kmod_info_t *info){moduleInfo=info;}
static void init() {
    if(!checkKernelArgument("-asusstagejournal"))return;
    if(lilu.onPatcherLoad(kernelLoaded)!=LiluAPI::Error::NoError || lilu.onKextLoad(infos,2,kextLoaded)!=LiluAPI::Error::NoError)hookError=100;
}
PluginConfiguration ADDPR(config){xStringify(PRODUCT_NAME),parseModuleVersion(xStringify(MODULE_VERSION)),LiluAPI::AllowNormal,
    nullptr,0,nullptr,0,nullptr,0,KernelVersion::Tahoe,KernelVersion::Tahoe,init};
#endif

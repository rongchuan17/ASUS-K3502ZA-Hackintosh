/* Startup-only proof. Owns one wired kernel page; no PM hooks, timers, MMIO or RTC access. */
#include <IOKit/IOService.h>
#include <IOKit/IOBufferMemoryDescriptor.h>
#include <IOKit/IOLib.h>
#include <IOKit/pwr_mgt/IOPM.h>
#include <libkern/c++/OSString.h>
#include <pexpert/pexpert.h>
#include <mach/mach_types.h>
#include "ProofAPI.h"
#include "KernelCase.h"

static IOBufferMemoryDescriptor *volatile moduleOwnedPage=nullptr;
static volatile uint32_t attempted=0;

static uint32_t cacheLine() {
    uint32_t a=1,b,c,d;
    __asm__ volatile("cpuid":"+a"(a),"=b"(b),"=c"(c),"=d"(d));
    uint32_t line=((b>>8)&255)*8;
    return (d&(1u<<19)) && line>=16 && line<=256 && !(line&(line-1))?line:0;
}
static void flushOwned(void *page,uint32_t line) {
    __asm__ volatile("mfence":::"memory");
    for(unsigned i=0;i<4096;i+=line)
        __asm__ volatile("clflush (%0)"::"r"((uint8_t*)page+i):"memory");
    __asm__ volatile("mfence":::"memory");
}

class ASUSJournalWrite : public IOService {
    OSDeclareDefaultStructors(ASUSJournalWrite)
public:
    bool start(IOService *provider) override;
    void stop(IOService *provider) override;
};
OSDefineMetaClassAndStructors(ASUSJournalWrite,IOService)

bool ASUSJournalWrite::start(IOService *provider) {
    if(!PE_parse_boot_argn("-asusjournalqual",nullptr,0))return false;
    uint32_t expected=0;
    if(!__atomic_compare_exchange_n(&attempted,&expected,1,false,__ATOMIC_ACQ_REL,__ATOMIC_ACQUIRE))return false;
    if(!IOService::start(provider))return false;
    auto *object=provider?provider->copyProperty(kIOPMBootSessionUUIDKey):nullptr;
    auto *boot=OSDynamicCast(OSString,object);
    uint8_t uuid[16];
    if(!boot || !asus_proof_uuid(boot->getCStringNoCopy(),boot->getLength(),uuid)) {
        if(object)object->release();IOLog("ASUSJournalWrite: STOP invalid BootSessionUUID\n");return false;
    }
    uint32_t line=cacheLine();
    if(!line) {object->release();return false;}
    auto *buffer=IOBufferMemoryDescriptor::inTaskWithPhysicalMask(kernel_task,
        kIOMemoryPhysicallyContiguous|kIODirectionInOut|kIOMemoryMapperNone,4096,0x00000000FFFFF000ULL);
    if(!buffer) {object->release();IOLog("ASUSJournalWrite: STOP allocation failed\n");return false;}
    if(buffer->prepare()!=kIOReturnSuccess) {buffer->release();object->release();return false;}
    auto *bytes=buffer->getBytesNoCopy();
    IOByteCount firstLength=0,lastLength=0;
    uint64_t physical=buffer->getPhysicalSegment(0,&firstLength,kIOMemoryMapperNone);
    uint64_t last=buffer->getPhysicalSegment(4095,&lastLength,kIOMemoryMapperNone);
    if(!asus_proof_range(physical,firstLength,last,lastLength,(uintptr_t)bytes,buffer->getCapacity())) {
        buffer->complete();buffer->release();object->release();
        IOLog("ASUSJournalWrite: STOP raw segment/range/mapping gate\n");return false;
    }
    asus_proof_fill(bytes);flushOwned(bytes,line);
    uint8_t descriptor[64];asus_proof_descriptor(descriptor,physical,line);
    bool properties=setProperty("Build","kernel-owned-startup-v1")
        && setProperty("CaseUUID",ASUS_KJ_CASE_STRING)
        && setProperty("BootUUID",boot)
        && setProperty("Descriptor",descriptor,sizeof(descriptor))
        && setProperty("PhysicalAddress",physical,64)
        && setProperty("RawSegmentLength",firstLength,64)
        && setProperty("CacheLine",line,32)
        && setProperty("PMHooksInstalled",false)
        && setProperty("OwnerLifetime","resident module until reset");
    object->release();
    if(!properties) {buffer->complete();buffer->release();return false;}
    /* Transfer the retained reference to the resident module before publishing Ready. */
    moduleOwnedPage=buffer;
    if(!setProperty("Ready",true)) {
        moduleOwnedPage=nullptr;buffer->complete();buffer->release();return false;
    }
    registerService();
    IOLog("ASUSJournalWrite: startup proof ready; no PM hooks\n");
    return true;
}
void ASUSJournalWrite::stop(IOService *provider) {
    setProperty("Ready",false);
    /* The module retains the page even if the service stops. It cannot be hot-unloaded. */
    IOService::stop(provider);
}
extern "C" kern_return_t ASUSJournalWrite_kern_start(kmod_info_t *,void *) {return KERN_SUCCESS;}
extern "C" kern_return_t ASUSJournalWrite_kern_stop(kmod_info_t *,void *) {return KERN_FAILURE;}

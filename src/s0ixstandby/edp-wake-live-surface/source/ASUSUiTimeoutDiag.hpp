#ifndef ASUS_UI_TIMEOUT_DIAG_HPP
#define ASUS_UI_TIMEOUT_DIAG_HPP

// Opt-in, first eight synchronous timeout calls only. No MMIO, payload reads,
// allocation, logging, locks, delays, native getters, or completion writes here.
// Nofault is fault containment, not a lifetime guarantee. Only the current
// method receiver and the native paused getActiveContexts outputs are followed.
namespace ASUSUiTimeoutDiag {
struct Stamp {
    uint64_t time, flags, machine, accelerator, scheduler, schedulerVtable;
    uint32_t valid, count, displayMin, displayMax, submitted, returned, cached;
    uint32_t reserved;
};
struct Context {
    uint64_t object, channel, ring;
    uint32_t valid, id, channelIndex, ringIndex;
};
struct Active {
    uint64_t scheduler, streamer, descriptor, elapsed, slots[4], progress;
    uint32_t valid, engine, current, descriptorEngine;
    Context first, second;
};
struct Record {
    uint32_t begin, index;
    Stamp before, after;
    Active active;
    uint64_t result;
    uint32_t activeCalls, end;
};
struct Buffer {
    uint32_t magic=0x31474955, version=1, capacity=8, next=0;
    uint32_t recordBytes=sizeof(Record), busy=0, reserved[2]={};
    Record records[8]={};
};
static_assert(sizeof(Stamp)==80 && sizeof(Context)==40 && sizeof(Active)==168 &&
              sizeof(Record)==352 && sizeof(Buffer)==2848,"UI timeout diagnostic ABI");
static Buffer buffer;
static mach_vm_address_t originalTimeout=0, originalActive=0, originalProgress=0, schedulerVtable=0;
static uint64_t owner=0;
static Record *scope=nullptr;
static bool ready=false;

template<class T> static bool read(uint64_t p, uint64_t offset, T &v) {
    if (p>UINT64_MAX-offset) return false;
    return ASUSBcsBatchTrace::read(
        reinterpret_cast<ASUSBcsBatchTrace::Copy>(gAsusBcsNofaultCopy),p+offset,&v,sizeof(v));
}
static uint64_t now() {
    uint64_t ns=0; absolutetime_to_nanoseconds(mach_absolute_time(),&ns); return ns;
}
static void stamp(Stamp &s,void *machine,uint32_t index) {
    s.time=now(); s.machine=reinterpret_cast<uint64_t>(machine);
    if (!read(s.machine,0x10,s.accelerator) || !read(s.machine,0x30,s.count)) return;
    s.valid|=1;
    if (read(s.accelerator,0x1190,s.flags) && read(s.accelerator,0x1250,s.scheduler) &&
        read(s.scheduler,0,s.schedulerVtable) && read(s.accelerator,0x11a0,s.displayMin) &&
        read(s.accelerator,0x11a4,s.displayMax)) s.valid|=2;
    uint64_t array=0,p=0;
    if (index>=s.count || index>=64) return;
    if (read(s.machine,0x104+index*24,s.submitted) &&
        read(s.machine,0x100+index*24,s.cached)) s.valid|=4;
    if (read(s.machine,0x28,array) && read(array,index*8,p) && read(p,0,s.returned)) s.valid|=8;
}
static void context(Context &c,uint64_t object) {
    c.object=object;
    if (!object) return;
    // Called only inside the paused eventTimeout -> native getActiveContexts
    // chain, before the native caller resumes or prepares a reset. Never batch.
    if (read(object,0x7c,c.id) && read(object,0xb8,c.channel)) c.valid|=1;
    if (read(c.channel,0x20,c.channelIndex) && read(c.channel,0x130,c.ring)) c.valid|=2;
    if (read(c.ring,0x38,c.ringIndex)) c.valid|=4;
}
static void active(void *scheduler,uint32_t engine,void **first,uint64_t *elapsed,void **second) {
    reinterpret_cast<void (*)(void *,uint32_t,void **,uint64_t *,void **)>(originalActive)
        (scheduler,engine,first,elapsed,second);
    if (__atomic_load_n(&owner,__ATOMIC_ACQUIRE)!=reinterpret_cast<uint64_t>(current_thread())) return;
    Record *r=scope;
    if (!r || r->activeCalls++) return;
    Active &a=r->active; a.scheduler=reinterpret_cast<uint64_t>(scheduler); a.engine=engine;
    if (!(r->before.valid&2) || a.scheduler!=r->before.scheduler ||
        r->before.schedulerVtable!=schedulerVtable || ((r->before.flags>>23)&7)!=5) return;
    // The native function has just written these outputs; the caller remains
    // paused. Do not re-invoke getActiveContexts or retain an output pointer.
    uint64_t f=0,s=0,vt=0;
    if (read(reinterpret_cast<uint64_t>(first),0,f) &&
        read(reinterpret_cast<uint64_t>(second),0,s) &&
        read(reinterpret_cast<uint64_t>(elapsed),0,a.elapsed)) a.valid|=1;
    if (engine>=6 || !read(a.scheduler,0,vt) || vt!=schedulerVtable ||
        !read(a.scheduler,0xca0+engine*8,a.streamer)) return;
    uint8_t descriptorEngine=0xff; // native descriptor is packed, type is one byte
    if (read(a.streamer,0x28,a.descriptor) && read(a.descriptor,0,descriptorEngine) &&
        (a.descriptorEngine=descriptorEngine)==engine && read(a.streamer,0x50,a.current) &&
        read(a.streamer,0x30,a.slots) && read(a.streamer,0x1c40,a.progress)) a.valid|=2;
    if (a.valid&1) { context(a.first,f); context(a.second,s); }
}
static bool progress(void *scheduler,uint32_t engine) {
    bool result=reinterpret_cast<bool (*)(void *,uint32_t)>(originalProgress)(scheduler,engine);
    if (__atomic_load_n(&owner,__ATOMIC_ACQUIRE)==reinterpret_cast<uint64_t>(current_thread()) &&
        scope && scope->before.scheduler==reinterpret_cast<uint64_t>(scheduler)) {
        // Reuse the ABI's two reserved words: call count and 1=false / 2=true.
        if (!scope->before.reserved++) scope->after.reserved=result?2:1;
    }
    return result;
}
static void *timeout(void *machine,int32_t index) {
    auto original=reinterpret_cast<void *(*)(void *,int32_t)>(originalTimeout);
    if (!__atomic_load_n(&ready,__ATOMIC_ACQUIRE) || index<0 || index>=64 ||
        __atomic_load_n(&buffer.next,__ATOMIC_RELAXED)>=8) return original(machine,index);
    uint64_t expected=0,thread=reinterpret_cast<uint64_t>(current_thread());
    if (!__atomic_compare_exchange_n(&owner,&expected,thread,false,__ATOMIC_ACQ_REL,__ATOMIC_RELAXED)) {
        __atomic_fetch_add(&buffer.busy,1,__ATOMIC_RELAXED); return original(machine,index);
    }
    uint32_t slot=__atomic_fetch_add(&buffer.next,1,__ATOMIC_RELAXED);
    if (slot>=8) { __atomic_store_n(&owner,0,__ATOMIC_RELEASE); return original(machine,index); }
    Record &r=buffer.records[slot]; r.begin=slot+1; r.index=static_cast<uint32_t>(index);
    stamp(r.before,machine,r.index); scope=&r;
    void *result=original(machine,index); // exactly once, same arguments/result
    scope=nullptr; r.result=reinterpret_cast<uint64_t>(result); // identity only
    stamp(r.after,machine,r.index);
    __atomic_store_n(&r.end,r.begin,__ATOMIC_RELEASE);
    __atomic_store_n(&owner,0,__ATOMIC_RELEASE);
    return result;
}

// Exact native bytes inserted by prepare-candidate.py after disk UUID matching.
static void install(KernelPatcher &patcher,size_t index,mach_vm_address_t address,size_t size);
}
#endif

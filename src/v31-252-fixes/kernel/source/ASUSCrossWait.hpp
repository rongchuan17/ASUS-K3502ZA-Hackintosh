#pragma once
#include <stdint.h>
// Called only from the existing serialized UI timeout owner, never on submit.
// Retain four early windows plus 12 rolling windows across later wake epochs.
// No pointers are exported. A descriptor alone is not an active dependency.
namespace ASUSCrossWait {
enum Valid : uint32_t { StampOK=1, QueueOK=2, DescriptorOK=4, TargetOK=8 };
struct Lane {
    uint32_t valid, sent, done, waitMember, workMember;
    uint32_t target, needed, targetDone;
};
struct Snapshot { uint64_t stampTime; Lane lanes[2]; };
struct Record {
    uint32_t published, channel, epoch, timeoutSeq;
    Snapshot before, after;
    uint32_t endEpoch, nativeNonNull, end, reserved;
};
struct Buffer {
    uint32_t magic=0x31574358,version=1,size=sizeof(Record),next=0;
    Record records[16]{};
};
static_assert(sizeof(Lane)==32 && sizeof(Record)==176 && sizeof(Buffer)==2832,"cross-wait v1 ABI");
static Buffer buffer;
static bool enabled=false;
static inline Record *begin(uint32_t ch,uint32_t epoch,uint32_t seq) {
    if (!enabled || (ch!=28 && ch!=32)) return nullptr;
    const auto n=buffer.next;
    if (n==UINT32_MAX) return nullptr;
    auto &r=buffer.records[n<4?n:4+(n-4)%12];
    __atomic_store_n(&r.published,0u,__ATOMIC_RELEASE);
    __atomic_store_n(&r.end,0u,__ATOMIC_RELEASE);
    r.channel=ch; r.epoch=epoch; r.timeoutSeq=seq;
    r.before={}; r.after={};
    return &r;
}
static inline void finish(Record &r,uint32_t epoch,bool result) {
    r.endEpoch=epoch; r.nativeNonNull=result?1u:0u;
    const uint32_t n=buffer.next+1u;
    __atomic_store_n(&r.end,n,__ATOMIC_RELEASE);
    __atomic_store_n(&r.published,n,__ATOMIC_RELEASE);
    __atomic_store_n(&buffer.next,n,__ATOMIC_RELEASE);
}
template<class Stamp,class Read>
static inline void observe(Snapshot &s,const Stamp &v,uint64_t vt,Read &read) {
    s.stampTime=v.time;
    if ((v.valid&3u)!=3u || !v.machine || !v.scheduler || !v.accelerator ||
        !vt || v.schedulerVtable!=vt || ((v.flags>>23)&7u)!=5u || v.count<=32) return;
    uint64_t task=0,buf=0,base=0,array=0;
    if (!read(v.machine,0x28,array) || !array) return;
    const bool hws=read(v.accelerator,0x150,task) && task && read(task,0x288,buf) && buf &&
        read(buf,0x38,base) && base && !(base&3u) && base<=UINT64_MAX-8192u;
    for (uint32_t i=0;i<2;i++) {
        auto &l=s.lanes[i]; const uint32_t idx=i?32u:28u,eng=i+1u;
        uint64_t own=0,streamer=0,desc=0,wait=0,work=0;
        uint8_t kind=0;
        if (read(array,idx*8u,own) && own && read(v.machine,0x104u+idx*24u,l.sent) &&
            read(own,0,l.done)) l.valid|=StampOK;
        if (read(v.scheduler,0xca0u+eng*8u,streamer) && streamer &&
            read(streamer,0x28,desc) && desc && read(desc,0,kind) && kind==eng &&
            read(streamer,0x3c0,wait) && read(streamer,0x240,work)) {
            l.waitMember=uint32_t((wait>>idx)&1u);
            l.workMember=uint32_t((work>>idx)&1u);
            l.valid|=QueueOK;
        }
        // Require both views of the status page to agree. Never assume that
        // an old wait slot is in use. Preserve validity bits separately.
        if (!hws || !(l.valid&StampOK) || own!=base+idx*64u) continue;
        const uint64_t off=(64u+idx)*64u;
        uint64_t d=0,again=0,peer=0;
        if (!read(base,off,d)) continue;
        const uint32_t target=uint32_t((d>>32)&0xffffu),needed=uint32_t(d);
        if (!needed || target==idx || target>=64 || target>=v.count) continue;
        uint32_t done=0;
        const bool ok=read(array,target*8u,peer) && peer==base+target*64u && read(peer,0,done);
        if (!read(base,off,again) || again!=d) continue;
        l.target=target; l.needed=needed; l.valid|=DescriptorOK;
        if (ok) { l.targetDone=done; l.valid|=TargetOK; }
    }
}
}

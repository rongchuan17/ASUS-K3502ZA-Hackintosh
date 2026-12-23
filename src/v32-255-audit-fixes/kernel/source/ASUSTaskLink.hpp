#pragma once
#include <stdint.h>
// Two independent, bounded CPU journals. No hardware access and no blocking.
// No ring pointers in the public record. Generation detects a changed ring
// object but cannot detect destruction and reallocation at the same address.
namespace ASUSTaskLink {
enum Kind : uint32_t { Wait=1, Stamp=2, Submit=3 };
struct Row {
    uint32_t seq,kind;
    uint64_t beginNs,endNs;
    uint32_t epoch,generation,peer,value,missed,end;
};
struct Lane {
    uint32_t gate,next,missed,generation;
    Row rows[128];
};
struct Buffer {
    uint32_t magic=0x334b4c54,version=1,bytes=sizeof(Row),frozen=0;
    uint64_t cutoff=0;
    uint32_t epoch=0,seq=0;
    Lane lanes[2]{};
};
static_assert(sizeof(Row)==48 && sizeof(Buffer)==12352,"task-link ABI");
static Buffer buffer;
static uintptr_t privateRing[2]={};
static bool enabled=false;
inline void release(Lane *lane) {
    __atomic_fetch_and(&lane->gate,~1u,__ATOMIC_RELEASE);
}
template<class Clock, class Epoch>
inline Lane *begin(int ch,uintptr_t ring,Kind kind,uint32_t peer,uint32_t value,Clock clock,Epoch epoch) {
    if ((ch!=28 && ch!=32) || !ring || !__atomic_load_n(&enabled,__ATOMIC_ACQUIRE)
        || __atomic_load_n(&buffer.frozen,__ATOMIC_ACQUIRE)) return nullptr;
    unsigned i=ch==32;
    Lane *l=&buffer.lanes[i];
    uint32_t free=0;
    if (!__atomic_compare_exchange_n(&l->gate,&free,1u,false,__ATOMIC_ACQ_REL,__ATOMIC_ACQUIRE)) {
        if (free==1u) __atomic_fetch_add(&l->missed,1u,__ATOMIC_RELAXED);
        return nullptr;
    }
    if (__atomic_load_n(&buffer.frozen,__ATOMIC_ACQUIRE) || l->next==UINT32_MAX) {
        release(l); return nullptr;
    }
    if (privateRing[i]!=ring) { privateRing[i]=ring; ++l->generation; }
    Row &r=l->rows[l->next%128];
    __atomic_store_n(&r.seq,0u,__ATOMIC_RELEASE);
    r.end=0; r.kind=kind; r.peer=peer; r.value=value;
    r.generation=l->generation; r.missed=__atomic_load_n(&l->missed,__ATOMIC_ACQUIRE);
    r.epoch=epoch(); r.beginNs=clock(); r.endNs=0;
    return l;
}
template<class Clock> inline void finish(Lane *l,Clock clock) {
    if (!l) return;
    Row &r=l->rows[l->next%128];
    r.endNs=clock();
    uint32_t n=l->next+1;
    __atomic_store_n(&r.end,n,__ATOMIC_RELEASE);
    __atomic_store_n(&r.seq,n,__ATOMIC_RELEASE);
    __atomic_store_n(&l->next,n,__ATOMIC_RELEASE);
    release(l);
}
// The first CCS28 timeout seals both lanes, even on the busy timeout path.
// Publication is accepted only after both gate values are exactly 2.
// Exclude in-flight calls that return beyond the timeout timestamp.
inline void freeze(unsigned ch,uint64_t time,uint32_t epoch,uint32_t seq) {
    if (ch!=28 || !__atomic_load_n(&enabled,__ATOMIC_ACQUIRE)) return;
    uint32_t zero=0;
    if (!__atomic_compare_exchange_n(&buffer.frozen,&zero,2u,false,__ATOMIC_ACQ_REL,__ATOMIC_ACQUIRE)) return;
    buffer.cutoff=time; buffer.epoch=epoch; buffer.seq=seq;
    for (auto &l:buffer.lanes) __atomic_fetch_or(&l.gate,2u,__ATOMIC_ACQ_REL);
    __atomic_store_n(&buffer.frozen,1u,__ATOMIC_RELEASE);
}
}

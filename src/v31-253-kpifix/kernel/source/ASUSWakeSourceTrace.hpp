#pragma once
#include <stdint.h>
#include <stddef.h>
#include "ASUSBcsBatchTrace.hpp"

// Observe-only rolling RAM copy of ALREADY collected BCS events.
// No MMIO, locks, timers, allocations or GPU state changes in this buffer.
namespace ASUSWakeSourceTrace {
struct Event {
    uint32_t begin, event;
    uint64_t uptimeNs;
    uint32_t engine, a, b, c, d, end;
};
static_assert(sizeof(Event) == 40, "wake source event ABI");
template<unsigned Capacity> struct Buffer {
    uint32_t magic=0x31535742u, version=1, capacity=Capacity, next=0;
    uint32_t recordBytes=sizeof(Event), frozen=0, faultIndex=0xffffffffu, reserved=0;
    Event events[Capacity]={};

    void store(uint32_t event, uint64_t now, uint32_t engine,
               uint32_t a, uint32_t b, uint32_t c, uint32_t d) {
        const uint32_t seq=__atomic_add_fetch(&next,1u,__ATOMIC_RELAXED);
        auto &r=events[(seq-1u)%Capacity];
        __atomic_store_n(&r.begin,0u,__ATOMIC_RELEASE);
        __atomic_store_n(&r.end,0u,__ATOMIC_RELEASE);
        r.event=event; r.uptimeNs=now; r.engine=engine;
        r.a=a; r.b=b; r.c=c; r.d=d;
        __atomic_store_n(&r.end,seq,__ATOMIC_RELEASE);
        __atomic_store_n(&r.begin,seq,__ATOMIC_RELEASE);
    }
    void append(uint32_t event, uint64_t now, uint32_t engine,
                uint32_t a=0, uint32_t b=0, uint32_t c=0, uint32_t d=0) {
        if (__atomic_load_n(&frozen,__ATOMIC_ACQUIRE)) return;
        store(event,now,engine,a,b,c,d);
    }
    void freeze(uint64_t now, uint32_t index, uint32_t submitted, uint32_t returned) {
        if (index>=64) return;
        uint32_t expected=0;
        if (!__atomic_compare_exchange_n(&frozen,&expected,2u,false,
                                         __ATOMIC_ACQ_REL,__ATOMIC_RELAXED)) return;
        const uint32_t engine = index<24 ? 0u : index<32 ? 1u : index<36 ? 2u : 0xffu;
        store(9000,now,engine,index,submitted,returned,0);
        __atomic_store_n(&faultIndex,index,__ATOMIC_RELEASE);
        __atomic_store_n(&frozen,1u,__ATOMIC_RELEASE);
    }
};
static_assert(offsetof(Buffer<4096>,events)==32, "wake source header ABI");
static_assert(sizeof(Buffer<4096>)==163872, "wake source buffer ABI");
static Buffer<4096> buffer;
static bool published=false;

// Separate BCS-only rolling history so unrelated engine traffic cannot overwrite it.
static Buffer<1024> bcsRecent;
static ASUSBcsBatchTrace::RecentBuffer bcsRecentBatches;
static bool bcsRecentPublished=false;

inline void freezeBcsRecent(uint64_t now, uint32_t index, uint32_t submitted, uint32_t returned) {
    if (index<32 || index>=36 || !__atomic_load_n(&bcsRecentPublished,__ATOMIC_ACQUIRE)) return;
    bcsRecentBatches.freeze(index,submitted);
    bcsRecent.freeze(now,index,submitted,returned);
}
}

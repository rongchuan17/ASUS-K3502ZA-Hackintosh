#pragma once
#include <stdint.h>

namespace RTCObserve {
struct Record {
    uint32_t state=0, offset=0, value=0, reserved=0;
    uint64_t receiver=0;
};
struct Buffer {
    uint32_t magic=0x314f5241, version=1, bytes=256, capacity=8;
    uint32_t hookState=0, copiedRead=0, copiedStart=0, startCalls=0;
    uint32_t claimed=0, completed=0, result=0, reserved=0;
    uint64_t activeReceiver=0, reserved64=0;
    Record records[8];
    bool begin(uint64_t receiver) {
        if (__atomic_load_n(&hookState,__ATOMIC_ACQUIRE)!=3) return false;
        __atomic_fetch_add(&startCalls,1,__ATOMIC_RELAXED);
        uint32_t expected=0;
        if (!receiver || !__atomic_compare_exchange_n(&claimed,&expected,1,false,
                __ATOMIC_ACQ_REL,__ATOMIC_ACQUIRE)) return false;
        __atomic_store_n(&activeReceiver,receiver,__ATOMIC_RELEASE);
        return true;
    }
    void observe(uint64_t receiver,uint32_t offset,uint8_t value) {
        if (offset<0xb0 || offset>0xb7 || !receiver ||
            __atomic_load_n(&activeReceiver,__ATOMIC_ACQUIRE)!=receiver) return;
        auto &r=records[offset-0xb0];
        uint32_t expected=0;
        if (!__atomic_compare_exchange_n(&r.state,&expected,1,false,
                __ATOMIC_ACQ_REL,__ATOMIC_ACQUIRE)) return;
        r.offset=offset;r.value=value;r.receiver=receiver;
        __atomic_store_n(&r.state,2,__ATOMIC_RELEASE);
    }
    void end(bool success) {
        __atomic_store_n(&activeReceiver,0,__ATOMIC_RELEASE);
        result=success?1:0;
        __atomic_store_n(&completed,1,__ATOMIC_RELEASE);
    }
};
static_assert(sizeof(Record)==24 && sizeof(Buffer)==256,"RTC observer ABI");

// These lengths are complete instructions from the separately audited prefixes.
inline bool jumpBack(uintptr_t at,uintptr_t target) {
    const auto *p=reinterpret_cast<const uint8_t *>(at);
    if (p[0]==0xe9) {
        int32_t d=0;__builtin_memcpy(&d,p+1,4);
        return static_cast<int64_t>(at+5)+d==static_cast<int64_t>(target);
    }
    if (p[0]==0xff && p[1]==0x25 && !p[2] && !p[3] && !p[4] && !p[5]) {
        uint64_t t=0;__builtin_memcpy(&t,p+6,8);return t==target;
    }
    return false;
}
inline uint32_t verify(uintptr_t wrapper,uintptr_t native,const uint8_t *prefix,
                       const uint8_t *lengths,unsigned count) {
    if (!wrapper) return 0;
    for (unsigned j=0;j<count;j++) {
        unsigned n=lengths[j];bool same=true;
        for (unsigned i=0;i<n;i++) if (reinterpret_cast<const uint8_t *>(wrapper)[i]!=prefix[i]) {same=false;break;}
        if (same && jumpBack(wrapper+n,native+n)) return n;
    }
    return 0;
}
}

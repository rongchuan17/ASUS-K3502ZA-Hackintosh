#pragma once
#include <stdint.h>

// Only the synchronous CCS reset can borrow the existing scheduler route.
// Do not resubmit a ring or alter a context here. The caller retains both
// native processGPUReset calls. A verified preparation replaces one late
// register-list write, never the sibling replay.
namespace ASUSSharedResetOrder {
enum Stage : uint32_t {
    Legacy=0, Armed=1, Rejected=2, NoLoss=3, Writing=4, Verified=5,
    ReadbackFailed=6, ChangedAfterReplay=7
};
struct Window {
    uint64_t acc, mmio, scheduler, ctx, list, ccs, rcs, ccsItem, rcsItem;
    uint32_t ccsBank, rcsBank, ccsHws, exDid, image[32];
    Stage stage;
};
struct Gate {
    uint64_t owner;
    Window window;
    bool enter(uint64_t thread) {
        uint64_t zero=0;
        return thread && __atomic_compare_exchange_n(&owner,&zero,thread,false,
            __ATOMIC_ACQ_REL,__ATOMIC_ACQUIRE);
    }
    Window *current(uint64_t thread) {
        return thread && __atomic_load_n(&owner,__ATOMIC_ACQUIRE)==thread ? &window : nullptr;
    }
    Stage leave(uint64_t thread) {
        if (!current(thread)) return Legacy;
        Stage result=window.stage;
        window={};
        __atomic_store_n(&owner,0ULL,__ATOMIC_RELEASE);
        return result;
    }
};
inline bool wrote(Stage s) { return s==Verified || s==ReadbackFailed || s==ChangedAfterReplay; }
inline bool page(uint32_t hws) {return hws && !(hws & 4095u);}
template<class Stream>
inline bool active(const Stream &s) {
    if (s.valid!=1 || !s.streamer || s.flag1c3c!=1 || s.currentBank>1) return false;
    for (unsigned i=0;i<4;i++)
        if (bool(s.slots[i]) != (i==s.currentBank*2u)) return false;
    return true;
}
template<class Stream>
inline bool unchanged(const Stream &s,uint64_t cs,uint32_t bank,uint64_t item) {
    return active(s) && s.streamer==cs && s.currentBank==bank && s.slots[bank*2u]==item;
}
// Exact unrelocated RCS reset table for BA3AA1C0, not user-supplied offsets.
template<class Reg,class Mask>
inline bool layout(uint64_t count, Reg reg, Mask masked) {
    constexpr uint32_t regs[32]={
        0x2080,0x2134,0x20c0,0x7000,0x7004,0x20a8,0x209c,0x2090,
        0x4090,0x229c,0x20a0,0x20e4,0x9430,0x7010,0xd08,0xe194,
        0xb004,0x20ec,0x2580,0x2058,0x20e0,0x20d4,0x24d0,0x24d4,
        0x24d8,0x24dc,0x24e0,0x24ec,0x24f0,0x24f4,0x24f8,0x24fc};
    constexpr uint32_t masks=0x0036aadcU;
    if (count!=32) return false;
    for (unsigned i=0;i<32;i++)
        if (reg(i)!=regs[i] || masked(i)!=((masks>>i)&1u)) return false;
    return true;
}
template<class Stream>
inline bool prepare(Window &w, const Stream &a,const Stream &b,
                    uint32_t ownHws,const uint32_t *src) {
    if (!src || !w.acc || !w.mmio || !w.ctx || !w.scheduler || !w.list ||
        !active(a) || !active(b) || a.streamer==b.streamer ||
        !page(ownHws) || !page(src[0]) || ownHws==src[0] ||
        (src[6]&0x100u) || !(src[9]&0x8000u)) return false;
    for (unsigned i=0;i<32;i++) if (src[i]==UINT32_MAX) return false;
    for (unsigned i=0;i<32;i++) w.image[i]=src[i];
    w.ccsHws=ownHws;
    w.ccs=a.streamer; w.ccsBank=a.currentBank; w.ccsItem=a.slots[2*w.ccsBank];
    w.rcs=b.streamer; w.rcsBank=b.currentBank; w.rcsItem=b.slots[2*w.rcsBank];
    w.stage=Armed;
    return true;
}
template<class Check,class Read,class Restore>
inline void beforeReplay(Window &w,uint32_t type,uint64_t sched,uint64_t ctx,
                         Check check, Read rd, Restore restore) {
    if (w.stage!=Armed) return;
    w.stage=Rejected;
    if (type!=1 || sched!=w.scheduler || ctx!=w.ctx || !check()) return;
    // The native +0x190 call follows GDRST polling and the owner's list.
    if ((rd(0x941cu)&2u) || rd(0x1a080u)!=w.ccsHws) return;
    if (rd(0x2080u)!=0 || rd(0x2080u)!=0) { w.stage=NoLoss; return; }
    w.stage=Writing;
    const auto h=restore();
    const uint32_t mode=rd(0x229cu);
    w.stage=(h.target==w.image[0] && h.value==h.target &&
             mode!=UINT32_MAX && (mode&0x8000u)) ? Verified : ReadbackFailed;
}
// The outer reset keeps the pre-write loss evidence even if a posting read
// succeeds. If HWS is still zero, take the original late path. Never select
// a different nonzero page or infer any completion from register readback.
inline bool restored(Stage s,uint32_t before,uint32_t after) {
    return wrote(s) && page(before) && after==before;
}
inline bool hwsLostBeforeEarlyWrite(Stage s,uint32_t before,uint32_t after) {
    return wrote(s) && page(before) && after==before;
}
inline bool earlyListVerified(Stage s,uint32_t before,uint32_t after) {
    return s==Verified && page(before) && after==before;
}
inline bool modeBitVerified(Stage s) {
    return s==Verified;
}
inline Stage finish(Stage s,uint32_t before,uint32_t after) {
    return s==Verified && before!=after ? ChangedAfterReplay : s;
}
}

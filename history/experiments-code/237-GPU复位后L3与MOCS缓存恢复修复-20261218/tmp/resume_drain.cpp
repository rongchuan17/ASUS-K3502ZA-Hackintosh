// Exhaustive unit & fault-injection test for CCS5's actual ASUSUiTimeoutDiag::armSiblingResume,
// siblingNeedsNotify, and afterResume extracted directly from source/ASUSUiTimeoutDiag.hpp.
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <initializer_list>
#include "ASUSCcsRecovery.hpp"

namespace ASUSWakeEpochTrace {
static uint32_t epoch = 1;
static uint32_t currentEpochValue() { return epoch; }
}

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

static uint64_t schedulerVtable = 0x1234;
static bool ready = true;
static Record *scope = nullptr;
static uint64_t ns = 1000000;
static uint64_t now() { return ns; }

struct alignas(16) Model {
    alignas(16) uint8_t machine[0x800], acc[0x1400], sched[0xe00];
    alignas(16) uint8_t cs[2][0x1d00], desc[2][8], hws[2][0x120];
    alignas(16) uint8_t q[32][0x4080];
    uint64_t stamps[64];
    uint32_t done[64];
} m;

template <class T> static void put(uint8_t *base, size_t off, T v) {
    memcpy(base + off, &v, sizeof v);
}

static unsigned gReads = 0, gFailAt = 0;
template <class T> static bool read(uint64_t p, uint64_t off, T &v) {
    if (++gReads == gFailAt || !p || p > UINT64_MAX - off) return false;
    const uint64_t a = p + off;
    if (a < uint64_t(&m) || a + sizeof(T) > uint64_t(&m) + sizeof(m)) return false;
    memcpy(&v, reinterpret_cast<const void *>(a), sizeof v);
    return true;
}

static unsigned gNotifies[2] = {};
static bool gNotifyReturn = true;
static bool notify(uint64_t s, uint32_t eng) {
    assert(s == uint64_t(m.sched) && eng < 2u);
    if (!gNotifyReturn) return false;
    ++gNotifies[eng];
    return true;
}
static bool (*notifyEngineFn)(uint64_t, uint32_t) = notify;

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

namespace Recovery = ASUSCcsRecovery;
static Recovery::Proof proofs[8]{};
static uint64_t resetTicket=0, resumeTicket=0, resetScheduler=0;
static uint32_t resetEpoch=0, duplicateCount=0, resumeNotifyCount=0;
static uint64_t sibResumeTicket=0, sibResumeScheduler=0;
static uint32_t sibResumeEpoch=0, sibResumeMask=0, rcsSibResumeNotifyCount=0;
static inline void invalidateRecovery() {
    __atomic_store_n(&resetTicket,0ULL,__ATOMIC_RELEASE);
    __atomic_store_n(&resumeTicket,0ULL,__ATOMIC_RELEASE);
    __atomic_store_n(&sibResumeTicket,0ULL,__ATOMIC_RELEASE);
    __atomic_store_n(&sibResumeMask,0u,__ATOMIC_RELEASE);
}
static inline void armRecovery(uint64_t scheduler) {
    if (!__atomic_load_n(&ready,__ATOMIC_ACQUIRE)) return;
    const uint64_t t=now();
    __atomic_store_n(&resetScheduler,scheduler,__ATOMIC_RELAXED);
    __atomic_store_n(&resetEpoch,ASUSWakeEpochTrace::currentEpochValue(),__ATOMIC_RELAXED);
    __atomic_store_n(&resetTicket,t,__ATOMIC_RELEASE);
    __atomic_store_n(&resumeTicket,t,__ATOMIC_RELEASE);
}
static inline void armSiblingResume(uint64_t scheduler,uint32_t sib) {
    if (!scheduler || sib>1u) return;
    const uint64_t t=now();
    __atomic_store_n(&sibResumeScheduler,scheduler,__ATOMIC_RELAXED);
    __atomic_store_n(&sibResumeEpoch,ASUSWakeEpochTrace::currentEpochValue(),__ATOMIC_RELAXED);
    __atomic_fetch_or(&sibResumeMask,1u<<sib,__ATOMIC_RELEASE);
    __atomic_store_n(&sibResumeTicket,t,__ATOMIC_RELEASE);
}
static uint64_t ticket(uint64_t scheduler) {
    const auto t=__atomic_load_n(&resetTicket,__ATOMIC_ACQUIRE);
    return t && scheduler==__atomic_load_n(&resetScheduler,__ATOMIC_RELAXED) &&
        ASUSWakeEpochTrace::currentEpochValue()==__atomic_load_n(&resetEpoch,__ATOMIC_RELAXED)
        ? t : 0;
}
static bool snapshot(const Stamp &s,uint32_t i,Recovery::Sample &sample) {
    return Recovery::sample(s,i,schedulerVtable,
        [](uint64_t p,uint64_t off,auto &v){return read(p,off,v);},sample);
}
static bool unchanged(void *machine,const Recovery::Sample &s,uint64_t t) {
    Stamp fresh{};
    stamp(fresh,machine,s.index);
    Recovery::Sample b{};
    return snapshot(fresh,s.index,b) && Recovery::same(s,b) && ticket(fresh.scheduler)==t;
}
static inline bool siblingNeedsNotify(uint64_t scheduler,uint32_t eng) {
    if (!scheduler || eng>1u) return false;
    uint64_t acc=0,engines=0,cs=0,back=0,desc=0,hws=0,slots[4]={};
    uint32_t csbHead=0,csbWritePtr=0;
    uint8_t kind=0xffu,paused=1u,flag=0u;
    if (!read(scheduler,0x10u,acc) || !acc ||
        !read(acc,0x1300u,engines) || !((engines>>eng)&1ULL) ||
        !read(scheduler,0xca0u+static_cast<uint64_t>(eng)*8u,cs) || !cs ||
        !read(cs,0x10u,back) || back!=acc ||
        !read(cs,0x20u,back) || back!=scheduler ||
        !read(cs,0x28u,desc) || !desc || !read(desc,0u,kind) || kind!=static_cast<uint8_t>(eng) ||
        !read(cs,0x1c00u,paused) || paused!=0u ||
        !read(cs,0x1c3cu,flag) || !read(cs,0x30u,slots)) return false;
    if (read(cs,0x1c04u,csbHead) && read(cs,0x68u,hws) && hws &&
        read(hws,0xbcu,csbWritePtr) && csbWritePtr<=5u && csbHead!=csbWritePtr) return true;
    if (slots[0] || slots[1] || slots[2] || slots[3] || flag==0u) return true;
    uint64_t workMask=0,waitMask=0;
    if (!read(cs,0x240u,workMask) || !read(cs,0x3c0u,waitMask)) return false;
    const uint32_t minIdx=(eng==0u) ? 0u : 24u;
    const uint32_t maxIdx=(eng==0u) ? 24u : 32u;
    const uint64_t readyMask=workMask & ~waitMask;
    for (uint32_t ch=minIdx;ch<maxIdx;++ch) {
        if (!((readyMask>>ch)&1ULL)) continue;
        uint32_t bindings=0;
        uint64_t q=0,head=0,tail=0;
        if (read(cs,0x280u+static_cast<uint64_t>(ch)*4u,bindings) && bindings!=0u &&
            read(scheduler,0xaa0u+static_cast<uint64_t>(ch)*8u,q) && q &&
            read(q,0x4040u,head) && head<512u &&
            read(q,0x4048u,tail) && tail<512u && head!=tail) return true;
    }
    return false;
}
// 3906c -> 3ad82 only clears pause. Both CSB interrupts (3aa7a) and pushes
// while paused can lose their notification. Drain armed sibling engines and
// runnable CCS queues once after resume.
static inline void afterResume(uint64_t scheduler) {
    auto notify=__atomic_load_n(&notifyEngineFn,__ATOMIC_ACQUIRE);
    bool notifiedCcs=false;
    auto st=__atomic_load_n(&sibResumeTicket,__ATOMIC_ACQUIRE);
    if (st && notify &&
        scheduler==__atomic_load_n(&sibResumeScheduler,__ATOMIC_RELAXED) &&
        ASUSWakeEpochTrace::currentEpochValue()==__atomic_load_n(&sibResumeEpoch,__ATOMIC_RELAXED) &&
        Recovery::recent(now(),st) &&
        __atomic_compare_exchange_n(&sibResumeTicket,&st,0ULL,false,__ATOMIC_ACQ_REL,__ATOMIC_RELAXED)) {
        const uint32_t mask=__atomic_exchange_n(&sibResumeMask,0u,__ATOMIC_ACQ_REL);
        for (uint32_t eng=0u;eng<2u;++eng) {
            if (!(mask & (1u<<eng))) continue;
            if (siblingNeedsNotify(scheduler,eng) && notify(scheduler,eng)) {
                if (eng==1u) {
                    notifiedCcs=true;
                    __atomic_fetch_add(&resumeNotifyCount,1u,__ATOMIC_RELAXED);
                } else {
                    __atomic_fetch_add(&rcsSibResumeNotifyCount,1u,__ATOMIC_RELAXED);
                }
            }
        }
    }
    auto t=__atomic_load_n(&resumeTicket,__ATOMIC_ACQUIRE);
    if (!t || ticket(scheduler)!=t || !Recovery::recent(now(),t) ||
        !__atomic_compare_exchange_n(&resumeTicket,&t,0ULL,false,__ATOMIC_ACQ_REL,__ATOMIC_RELAXED)) return;
    if (notifiedCcs) return;
    uint64_t acc=0,machine=0;
    if (!notify || !read(scheduler,0x10,acc) || !read(acc,0x380,machine) || !machine) return;
    for (uint32_t i=24;i<32;++i) {
        Stamp s{};
        auto *m=reinterpret_cast<void *>(machine);
        stamp(s,m,i);
        Recovery::Sample a{};
        if (s.scheduler==scheduler && snapshot(s,i,a) && Recovery::runnable(a) && unchanged(m,a,t)) {
            if (notify(scheduler,1)) __atomic_fetch_add(&resumeNotifyCount,1u,__ATOMIC_RELAXED);
            break;
        }
    }
}
// IOAF 14b77cfb sets type 4 on a finish timeout. Only type 2
// takes the periodic check at 14b77dd3. A stronger queued request
// (14b781b8) or an unreadable entry must take the native path too.
static bool periodicRequest(uint64_t machine,uint32_t i) {
    uint32_t active[2]={},queued=0;
    uint64_t requests=0;
    return read(machine,0x90,active) && active[0]==i && active[1]==2 &&
        read(machine,0x98,requests) && requests && read(requests,4*i,queued) && queued==2;
}
static void *resolveTimeout(void *machine,Record &r,void *(*original)(void *,int32_t),bool &reused) {
    const uint32_t i=r.index;
    const uint64_t t=(i>=24 && i<32) ? ticket(r.before.scheduler) : 0;
    Recovery::Sample a{};
    bool eligible=t && snapshot(r.before,i,a) && periodicRequest(r.before.machine,i);
    // Reuse only an empty queue's NULL result. Pending work, waiters
    // and any occupied slot always get the full poll and P0-2 rescue.
    // IOAF still reports skipped, clears restart state and rearms its timer.
    if (eligible && a.head==a.tail &&
        Recovery::duplicate(proofs[i-24],t,r.before.time,a,[&]() {
            // Use the final sample as the exit record. An inconclusive
            // recheck also invalidates the proof across native fallback.
            Stamp finalStamp{};
            Recovery::Sample last{};
            eligible=unchanged(machine,a,t);
            if (eligible) {
                stamp(finalStamp,machine,i);
                eligible=snapshot(finalStamp,i,last) && Recovery::same(a,last) &&
                    ticket(last.scheduler)==t && periodicRequest(finalStamp.machine,i);
            }
            if (eligible) r.after=finalStamp;
            return eligible;
        })) {
        reused=true;
        __atomic_fetch_add(&duplicateCount,1u,__ATOMIC_RELAXED);
        return nullptr;
    }
    scope=&r;
    void *result=original(machine,static_cast<int32_t>(i));
    scope=nullptr;
    r.result=reinterpret_cast<uint64_t>(result);
    stamp(r.after,machine,i);
    if (i>=24 && i<32) {
        Recovery::Sample b{};
        const bool verified=eligible && Recovery::emptyNative(r,a) &&
            snapshot(r.after,i,b) && Recovery::same(a,b) && ticket(b.scheduler)==t &&
            periodicRequest(r.after.machine,i);
        Recovery::observe(proofs[i-24],t,r.before.time,r.after.time,a,verified);
    }
    return result;
}



static void init() {
    (void)&resolveTimeout;
    m = {};
    ns = 1000000;
    gReads = gFailAt = 0;
    gNotifies[0] = gNotifies[1] = 0;
    gNotifyReturn = true;
    ASUSWakeEpochTrace::epoch = 1;
    invalidateRecovery();
    duplicateCount = resumeNotifyCount = rcsSibResumeNotifyCount = 0;
    for (auto &p : proofs) p = {};

    put(m.machine, 0x10, uint64_t(m.acc));
    put(m.machine, 0x28, uint64_t(m.stamps));
    put(m.machine, 0x30, 64u);
    put(m.acc, 0x1190, 0x1c2468c4f01ULL);
    put(m.acc, 0x1250, uint64_t(m.sched));
    put(m.acc, 0x380, uint64_t(m.machine));
    put(m.acc, 0x1300, 7ULL); // RCS(0), CCS(1), BCS(2) enabled
    put(m.acc, 0x11a0, 60u);
    put(m.acc, 0x11a4, 63u);

    put(m.sched, 0, schedulerVtable);
    put(m.sched, 0x10, uint64_t(m.acc));
    for (uint32_t e = 0; e < 2; ++e) {
        put(m.sched, 0xca0 + e * 8, uint64_t(m.cs[e]));
        put(m.cs[e], 0x10, uint64_t(m.acc));
        put(m.cs[e], 0x20, uint64_t(m.sched));
        put(m.cs[e], 0x28, uint64_t(m.desc[e]));
        m.desc[e][0] = uint8_t(e);
        put(m.cs[e], 0x68, uint64_t(m.hws[e]));
        put(m.cs[e], 0x1c04, 7u);
        put(m.hws[e], 0xbc, 7u);
        m.cs[e][0x1c00] = 0; // resumed (not paused)
        m.cs[e][0x1c3c] = 1;
    }
    for (uint32_t ch = 0; ch < 32; ++ch) {
        put(m.sched, 0xaa0 + ch * 8, uint64_t(m.q[ch]));
        m.stamps[ch] = uint64_t(m.done + ch);
        m.done[ch] = 100u;
        put(m.machine, 0x104 + 24 * ch, 105u);
        put(m.machine, 0x100 + 24 * ch, 100u);
    }
}

int main() {
    // 1. Truly idle sibling -> NO notify for either RCS or CCS.
    for (uint32_t eng : {0u, 1u}) {
        init();
        armSiblingResume(uint64_t(m.sched), eng);
        afterResume(uint64_t(m.sched));
        assert(gNotifies[0] == 0 && gNotifies[1] == 0);
        assert(resumeNotifyCount == 0 && rcsSibResumeNotifyCount == 0);
    }

    // 2. Dropped CSB while paused: hws->0xbc in 0..5 with csbHead == 7 (or != hws->0xbc).
    for (uint32_t eng : {0u, 1u}) {
        for (uint32_t wp = 0; wp <= 5; ++wp) {
            init();
            put(m.hws[eng], 0xbc, wp);
            armSiblingResume(uint64_t(m.sched), eng);
            afterResume(uint64_t(m.sched));
            // Second call must be one-shot (no duplicate notify).
            afterResume(uint64_t(m.sched));
            assert(gNotifies[eng] == 1 && gNotifies[1 - eng] == 0);
            if (eng == 1) assert(resumeNotifyCount == 1 && rcsSibResumeNotifyCount == 0);
            else assert(rcsSibResumeNotifyCount == 1 && resumeNotifyCount == 0);
        }
        // Invalid write pointer (>5, e.g. 6 or 7) or equal csbHead == csbWritePtr -> no notify.
        for (uint32_t wp : {6u, 7u, 255u}) {
            init();
            put(m.hws[eng], 0xbc, wp);
            armSiblingResume(uint64_t(m.sched), eng);
            afterResume(uint64_t(m.sched));
            assert(gNotifies[eng] == 0);
        }
        init();
        put(m.cs[eng], 0x1c04, 3u);
        put(m.hws[eng], 0xbc, 3u);
        armSiblingResume(uint64_t(m.sched), eng);
        afterResume(uint64_t(m.sched));
        assert(gNotifies[eng] == 0);
    }

    // 3. Occupied EL slots [0..3] or flag1c3c == 0 -> notifies once!
    for (uint32_t eng : {0u, 1u}) {
        for (uint32_t s = 0; s < 4; ++s) {
            init();
            put(m.cs[eng], 0x30 + s * 8, 0x12345ULL);
            armSiblingResume(uint64_t(m.sched), eng);
            afterResume(uint64_t(m.sched));
            assert(gNotifies[eng] == 1);
        }
        init();
        m.cs[eng][0x1c3c] = 0;
        armSiblingResume(uint64_t(m.sched), eng);
        afterResume(uint64_t(m.sched));
        assert(gNotifies[eng] == 1);
    }

    // 4. Unconsumed work item in channel range (RCS 0..23, CCS 24..31), respecting waitMask & bindings!
    for (uint32_t ch = 0; ch < 32; ++ch) {
        const uint32_t eng = (ch < 24) ? 0u : 1u;
        init();
        put(m.cs[eng], 0x240, 1ULL << ch);
        put(m.cs[eng], 0x280 + 4 * ch, 1u);
        put(m.q[ch], 0x4040, 10ULL);
        put(m.q[ch], 0x4048, 11ULL);
        armSiblingResume(uint64_t(m.sched), eng);
        afterResume(uint64_t(m.sched));
        assert(gNotifies[eng] == 1 && gNotifies[1 - eng] == 0);

        // Blocked by waitMask -> no notify.
        init();
        put(m.cs[eng], 0x240, 1ULL << ch);
        put(m.cs[eng], 0x3c0, 1ULL << ch);
        put(m.cs[eng], 0x280 + 4 * ch, 1u);
        put(m.q[ch], 0x4040, 10ULL);
        put(m.q[ch], 0x4048, 11ULL);
        armSiblingResume(uint64_t(m.sched), eng);
        afterResume(uint64_t(m.sched));
        assert(gNotifies[eng] == 0);

        // Zero bindings -> no notify.
        init();
        put(m.cs[eng], 0x240, 1ULL << ch);
        put(m.q[ch], 0x4040, 10ULL);
        put(m.q[ch], 0x4048, 11ULL);
        armSiblingResume(uint64_t(m.sched), eng);
        afterResume(uint64_t(m.sched));
        assert(gNotifies[eng] == 0);
    }

    // 5. Deduplication: when BOTH armSiblingResume(sched, 1) AND armRecovery(sched) are armed
    //    with runnable CCS work, afterResume notifies CCS exactly ONCE (not twice!).
    init();
    put(m.cs[1], 0x240, 1ULL << 31);
    put(m.cs[1], 0x280 + 4 * 31, 1u);
    put(m.q[31], 0x4040, 5ULL);
    put(m.q[31], 0x4048, 6ULL);
    armSiblingResume(uint64_t(m.sched), 1u);
    armRecovery(uint64_t(m.sched));
    afterResume(uint64_t(m.sched));
    assert(gNotifies[1] == 1 && resumeNotifyCount == 1);

    // 6. Simultaneous RCS + CCS sibling bitmask (0x3) drains both engines once.
    init();
    put(m.hws[0], 0xbc, 1u);
    put(m.hws[1], 0xbc, 2u);
    armSiblingResume(uint64_t(m.sched), 0u);
    armSiblingResume(uint64_t(m.sched), 1u);
    afterResume(uint64_t(m.sched));
    assert(gNotifies[0] == 1 && gNotifies[1] == 1);
    assert(rcsSibResumeNotifyCount == 1 && resumeNotifyCount == 1);

    // 7. All exclusions (paused, wrong scheduler, wake epoch changed, window expired,
    //    invalidated, engine disabled in acc+0x1300, bad desc engine, bad back-pointer, bad sib arg).
    for (int k = 0; k < 10; ++k) {
        init();
        put(m.hws[1], 0xbc, 1u);
        armSiblingResume(uint64_t(m.sched), k == 9 ? 2u : 1u);
        if (k == 0) m.cs[1][0x1c00] = 1;
        if (k == 1) afterResume(uint64_t(m.sched) + 8);
        if (k == 2) ++ASUSWakeEpochTrace::epoch;
        if (k == 3) ns += Recovery::Window + 1;
        if (k == 4) invalidateRecovery();
        if (k == 5) put(m.acc, 0x1300, 1ULL); // CCS bit cleared
        if (k == 6) m.desc[1][0] = 0;         // wrong desc engine
        if (k == 7) put(m.cs[1], 0x10, uint64_t(m.acc) + 8);
        if (k == 8) gNotifyReturn = false;
        if (k != 1) afterResume(uint64_t(m.sched));
        assert(gNotifies[1] == 0 && resumeNotifyCount == 0);
    }

    // 8. Every single read-fault point inside siblingNeedsNotify (unconsumed-work path exercises all reads).
    init();
    put(m.cs[1], 0x240, 1ULL << 31);
    put(m.cs[1], 0x280 + 4 * 31, 1u);
    put(m.q[31], 0x4040, 5ULL);
    put(m.q[31], 0x4048, 6ULL);
    gReads = 0;
    assert(siblingNeedsNotify(uint64_t(m.sched), 1u));
    const unsigned totalReads = gReads;
    assert(totalReads >= 15u);
    unsigned rejected = 0;
    for (unsigned f = 1; f <= totalReads; ++f) {
        gReads = 0;
        gFailAt = f;
        // Reads 10..12 are the optional CSB check (if CSB check fails to read, it safely falls through
        // to the slots/workqueue check). All mandatory identity/workqueue reads must reject!
        if (!siblingNeedsNotify(uint64_t(m.sched), 1u)) ++rejected;
    }
    gFailAt = 0;
    assert(rejected >= totalReads - 3u);

    // 9. Read-faults on CSB-only path (slots empty, work empty, hws->0xbc == 1): EVERY read fault rejects!
    init();
    put(m.hws[1], 0xbc, 1u);
    gReads = 0;
    assert(siblingNeedsNotify(uint64_t(m.sched), 1u));
    const unsigned csbReads = gReads;
    for (unsigned f = 1; f <= csbReads; ++f) {
        gReads = 0;
        gFailAt = f;
        assert(!siblingNeedsNotify(uint64_t(m.sched), 1u));
    }
    gFailAt = 0;

    printf("PASS CCS5 resume drain: CSB(0..5)+slots+flag+32ch work/wait/bind, dedup, dual-engine, 10 exclusions, csb_faults=%u work_faults=%u/%u\n",
           csbReads, rejected, totalReads);
    return 0;
}

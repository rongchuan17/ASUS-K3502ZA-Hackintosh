#ifndef ASUS_UI_TIMEOUT_DIAG_HPP
#define ASUS_UI_TIMEOUT_DIAG_HPP
#include "ASUSWakeEpochTrace.hpp"
#include "ASUSCcsTimeoutObservation.hpp"
#include "ASUSStrandedChannelDiag.hpp"
#include "ASUSCcsRecovery.hpp"

// First eight synchronous timeout calls retain the original diagnostic ABI.
// v9w: BCS and CCS completion stays native-only. Inactive slots and elapsed
// timeout intervals cannot prove that a copy/compute batch actually executed.
// Confirmed duplicate empty CCS timeouts may reuse NULL. Never write a stamp.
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
struct OrphanSlot {
    uint64_t lastTimeNs;
    uint32_t lastReturned;
    uint32_t lastSubmitted;
    uint32_t streak;
    uint32_t retiredCount;
};
struct OrphanState {
    uint32_t magic=0x5343434Fu, version=2, enabled=0, retiredTotal=0;
    uint32_t lastIndex=0, lastBeforeReturned=0, lastRetiredStamp=0, reserved=0;
    uint64_t lastRetireTimeNs=0;
    OrphanSlot slots[12]={};
};
static_assert(sizeof(Stamp)==80 && sizeof(Context)==40 && sizeof(Active)==168 &&
              sizeof(Record)==352 && sizeof(Buffer)==2848,"UI timeout diagnostic ABI");
static_assert(sizeof(OrphanSlot)==24 && sizeof(OrphanState)==328,"CCS/BCS orphan state ABI");
static Buffer buffer;
static OrphanState orphanState;
static ASUSCcsTimeoutObservation::State ccsObservation;
static ASUSStrandedChannelDiag::State strandedDiag;
static uint32_t rescueBusy=0, rescueChanged=0, rescueNoMask=0, rescueAdvanced=0, rescueNoNotify=0;
static bool (*notifyEngineFn)(uint64_t, uint32_t) = nullptr;
static mach_vm_address_t originalTimeout=0, originalActive=0, originalProgress=0, schedulerVtable=0;
static uint64_t owner=0;
static Record *scope=nullptr;
static bool ready=false;
static uint32_t bcsSyntheticRetireBlocked=0, ccsSyntheticRetireBlocked=0;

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
static void observeEngineTimeout(const Record &r) {
    if (r.index<24 || r.index>35) return;
    auto *counter=(r.index>=32)?&bcsSyntheticRetireBlocked:&ccsSyntheticRetireBlocked;
    // Counts timeout observations entering native-only policy, not completed work.
    __atomic_fetch_add(counter,1u,__ATOMIC_RELAXED);
    OrphanSlot &st=orphanState.slots[r.index-24];
    st.streak=0;
    st.lastReturned=r.after.returned;
    st.lastSubmitted=r.after.submitted;
    st.lastTimeNs=r.after.time;
}

struct PendingBcsScan {
    bool found = false;
    uint32_t mask = 0u; // bit 0..3 -> channels 32..35
    uint32_t firstIdx = 0xffffffffu;
    Stamp firstStamp{};
    uint32_t maxLagIdx = 0xffffffffu;
    Stamp maxLagStamp{};
    int32_t maxLag = 0;
    uint32_t primaryIdx = 0xffffffffu;
    Stamp primaryStamp{};
};

static void scanPendingBcs(void *machine, uint32_t preferredIdx, PendingBcsScan &out) {
    out = {};
    bool havePreferred = false;
    for (uint32_t ch = 32u; ch < 36u; ++ch) {
        Stamp s{};
        stamp(s, machine, ch);
        if ((s.valid & 12u) == 12u) {
            const int32_t lag = static_cast<int32_t>(s.submitted - s.returned);
            if (lag > 0) {
                out.mask |= (1u << (ch - 32u));
                if (!out.found) {
                    out.found = true;
                    out.firstIdx = ch;
                    out.firstStamp = s;
                }
                if (lag > out.maxLag) {
                    out.maxLag = lag;
                    out.maxLagIdx = ch;
                    out.maxLagStamp = s;
                }
                if (ch == preferredIdx) {
                    havePreferred = true;
                    out.primaryIdx = ch;
                    out.primaryStamp = s;
                }
            }
        }
    }
    if (!havePreferred && out.found) {
        out.primaryIdx = out.firstIdx;
        out.primaryStamp = out.firstStamp;
    }
}

static bool findPendingBcs(void *machine, uint32_t &outIdx, Stamp &outStamp) {
    PendingBcsScan scan{};
    scanPendingBcs(machine, 0xffffffffu, scan);
    if (!scan.found) return false;
    outIdx = scan.firstIdx;
    outStamp = scan.firstStamp;
    return true;
}

static ASUSWakeEpochTrace::TimeoutEntrySnapshot freezeAndRecordTimeoutEntry(
    void *machine, uint32_t idx, const Stamp &entryStamp, bool busyPath) {
    const uint64_t entryNs = (entryStamp.time != 0u) ? entryStamp.time : now();
    const auto snap = ASUSWakeEpochTrace::captureTimeoutEntry(entryNs);
    ASUSTaskLink::freeze(idx,entryNs,snap.entryEpoch,snap.seq);
    PendingBcsScan scan{};
    scanPendingBcs(machine, idx, scan);
    if (scan.found) {
        ASUSWakeSourceTrace::freezeBcsRecent(
            scan.primaryStamp.time, scan.primaryIdx,
            scan.primaryStamp.submitted, scan.primaryStamp.returned);
    }
    const bool validEntry = (entryStamp.valid & 12u) == 12u;
    ASUSWakeEpochTrace::onTimeoutEntry(
        snap, idx,
        validEntry ? entryStamp.submitted : 0u,
        validEntry ? entryStamp.returned : 0u,
        validEntry ? entryStamp.cached : 0u,
        scan.found ? scan.primaryIdx : 0xffffffffu,
        scan.mask,
        scan.found ? scan.primaryStamp.submitted : 0u,
        scan.found ? scan.primaryStamp.returned : 0u,
        scan.found ? scan.primaryStamp.cached : 0u,
        busyPath);
    return snap;
}

// A new render-domain reset invalidates the previous ticket immediately.
// Publish only after confirmed RCS reset, lost CCS HWS, verified restoration
// and native sibling replay. No saved pointer is used to issue a call.
namespace Recovery = ASUSCcsRecovery;
static Recovery::Proof proofs[8]{};
static uint64_t resetTicket=0, resumeTicket=0, resetScheduler=0;
static uint32_t resetEpoch=0, resetSeq=0, duplicateCount=0, resumeNotifyCount=0;
static uint64_t sibResumeTicket=0, sibResumeScheduler=0;
static uint32_t sibResumeEpoch=0, sibResumeMask=0, sibResumeSeq=0, rcsSibResumeNotifyCount=0;
static inline void invalidateRecovery() {
    __atomic_fetch_add(&resetSeq,1u,__ATOMIC_ACQ_REL);
    __atomic_store_n(&resetTicket,0ULL,__ATOMIC_RELEASE);
    __atomic_store_n(&resumeTicket,0ULL,__ATOMIC_RELEASE);
    __atomic_fetch_add(&resetSeq,1u,__ATOMIC_RELEASE);
    __atomic_fetch_add(&sibResumeSeq,1u,__ATOMIC_ACQ_REL);
    __atomic_store_n(&sibResumeTicket,0ULL,__ATOMIC_RELEASE);
    __atomic_store_n(&sibResumeMask,0u,__ATOMIC_RELEASE);
    __atomic_fetch_add(&sibResumeSeq,1u,__ATOMIC_RELEASE);
}
static inline void armRecovery(uint64_t scheduler) {
    if (!__atomic_load_n(&ready,__ATOMIC_ACQUIRE)) return;
    const uint64_t t=now();
    __atomic_fetch_add(&resetSeq,1u,__ATOMIC_ACQ_REL);
    __atomic_store_n(&resetScheduler,scheduler,__ATOMIC_RELAXED);
    __atomic_store_n(&resetEpoch,ASUSWakeEpochTrace::currentEpochValue(),__ATOMIC_RELAXED);
    __atomic_store_n(&resetTicket,t,__ATOMIC_RELEASE);
    __atomic_store_n(&resumeTicket,t,__ATOMIC_RELEASE);
    __atomic_fetch_add(&resetSeq,1u,__ATOMIC_RELEASE);
}
static inline void armSiblingResume(uint64_t scheduler,uint32_t sib) {
    if (!scheduler || sib>1u) return;
    const uint64_t t=now();
    const uint32_t bit=1u<<sib;
    __atomic_fetch_add(&sibResumeSeq,1u,__ATOMIC_ACQ_REL);
    const uint64_t curSched=__atomic_load_n(&sibResumeScheduler,__ATOMIC_RELAXED);
    const uint32_t curEp=__atomic_load_n(&sibResumeEpoch,__ATOMIC_RELAXED);
    const uint32_t ep=ASUSWakeEpochTrace::currentEpochValue();
    if (curSched!=scheduler || curEp!=ep) {
        __atomic_store_n(&sibResumeMask,bit,__ATOMIC_RELEASE);
    } else {
        __atomic_fetch_or(&sibResumeMask,bit,__ATOMIC_RELEASE);
    }
    __atomic_store_n(&sibResumeScheduler,scheduler,__ATOMIC_RELAXED);
    __atomic_store_n(&sibResumeEpoch,ep,__ATOMIC_RELAXED);
    __atomic_store_n(&sibResumeTicket,t,__ATOMIC_RELEASE);
    __atomic_fetch_add(&sibResumeSeq,1u,__ATOMIC_RELEASE);
}
static uint64_t ticket(uint64_t scheduler) {
    for (int i=0;i<3;++i) {
        const uint32_t s1=__atomic_load_n(&resetSeq,__ATOMIC_ACQUIRE);
        if (s1&1u) continue;
        const auto t=__atomic_load_n(&resetTicket,__ATOMIC_ACQUIRE);
        const auto sc=__atomic_load_n(&resetScheduler,__ATOMIC_RELAXED);
        const auto ep=__atomic_load_n(&resetEpoch,__ATOMIC_RELAXED);
        const uint32_t s2=__atomic_load_n(&resetSeq,__ATOMIC_ACQUIRE);
        if (s1==s2) {
            return t && scheduler==sc && ASUSWakeEpochTrace::currentEpochValue()==ep ? t : 0;
        }
    }
    return 0;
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
    uint64_t st=0, stSched=0;
    uint32_t stEpoch=0, mask=0;
    for (int i=0;i<3;++i) {
        const uint32_t s1=__atomic_load_n(&sibResumeSeq,__ATOMIC_ACQUIRE);
        if (s1&1u) continue;
        st=__atomic_load_n(&sibResumeTicket,__ATOMIC_ACQUIRE);
        stSched=__atomic_load_n(&sibResumeScheduler,__ATOMIC_RELAXED);
        stEpoch=__atomic_load_n(&sibResumeEpoch,__ATOMIC_RELAXED);
        mask=__atomic_load_n(&sibResumeMask,__ATOMIC_RELAXED);
        const uint32_t s2=__atomic_load_n(&sibResumeSeq,__ATOMIC_ACQUIRE);
        if (s1==s2) break;
        st=0; mask=0;
    }
    if (st && mask && notify &&
        scheduler==stSched &&
        ASUSWakeEpochTrace::currentEpochValue()==stEpoch &&
        Recovery::recent(now(),st) &&
        __atomic_compare_exchange_n(&sibResumeTicket,&st,0ULL,false,__ATOMIC_ACQ_REL,__ATOMIC_RELAXED)) {
        // Only consume bits matching our snapshotted mask; preserve any newly armed bits from a concurrent writer.
        const uint32_t cleared=__atomic_fetch_and(&sibResumeMask,~mask,__ATOMIC_ACQ_REL) & mask;
        for (uint32_t eng=0u;eng<2u;++eng) {
            if (!(cleared & (1u<<eng))) continue;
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

// Single writer (owner). No retained object pointers and no completion writes.
static void rescueAfterNative(void *machine, uint32_t idx, const Stamp &before,
                              const Stamp &after, void *result, bool reused = false) {
    using namespace ASUSStrandedChannelDiag;
    if (result || idx >= 64u) return;
    const uint64_t logTs = after.time ? after.time : now();
    const bool inStrandedRange = (idx >= 24u && idx < 36u && (after.valid & 12u) == 12u &&
                                  static_cast<int32_t>(after.submitted - after.returned) > 0);
    if (reused || !inStrandedRange) {
        if (shouldLogNullTimeout(idx, logTs)) {
            uint64_t ring = 0u, head = 0u, tail = 0u;
            uint32_t hasRing = 0u;
            if ((after.valid & 2u) && after.scheduler && after.schedulerVtable == schedulerVtable &&
                read(after.scheduler, 0xaa0u + static_cast<uint64_t>(idx) * 8u, ring) && ring &&
                read(ring, 0x4040u, head) && read(ring, 0x4048u, tail)) {
                hasRing = 1u;
            }
            IOLog("XeNG IDX-TIMEOUT-OBS ch=%u sub=%u ret=%u cch=%u valid=0x%x reused=%u ringOk=%u head=%u tail=%u\n",
                  idx, after.submitted, after.returned, after.cached, after.valid,
                  reused ? 1u : 0u, hasRing,
                  static_cast<unsigned>(head & 0x1ffu), static_cast<unsigned>(tail & 0x1ffu));
        }
        return;
    }
    auto reader=[](uint64_t p,uint64_t off,auto &v){return read(p,off,v);};
    uint64_t ring=0, item=0;
    auto obs=inspect(after,idx,schedulerVtable,reader,&ring,&item);
    if ((obs.valid & 1u) && !obs.inWaitQueue && !obs.inWorkQueue)
        __atomic_fetch_add(&rescueNoMask,1u,__ATOMIC_RELAXED);
    uint64_t obsCs=0u, obsWaitItem=0u, obsWaitMask=0u;
    bool orphanWait=false;
    if ((obs.valid & 1u) && after.scheduler && obs.engine < 6u &&
        read(after.scheduler, 0xca0u + static_cast<uint64_t>(obs.engine) * 8u, obsCs) && obsCs) {
        (void)read(obsCs, 0x3c0u, obsWaitMask);
        orphanWait = detectOrphanWaitItem(obs, obsCs, reader, &obsWaitItem);
        if (orphanWait) __atomic_fetch_add(&gOrphanWaitItemCount, 1u, __ATOMIC_RELAXED);
    }
    if (shouldLogNullTimeout(idx, logTs)) {
        IOLog("XeNG IDX-TIMEOUT ch=%u eng=%u sub=%u ret=%u bank=%u f1c3c=%u empty=%u pend=%u waitQ=%u workQ=%u waitItem=%d orphanW=%d wMaskBit=%u wTgt=%u wStamp=%u wDone=%u wSat=%u head=%u tail=%u valid=0x%x\n",
              idx, obs.engine, obs.submitted, obs.returned, obs.curBank, obs.flag1c3c,
              obs.slotsEmpty, obs.pendSlotNonNull, obs.inWaitQueue, obs.inWorkQueue,
              obsWaitItem ? 1 : 0, orphanWait ? 1 : 0,
              static_cast<unsigned>((obsWaitMask >> idx) & 1ULL),
              obs.waitTarget, obs.waitStamp, obs.waitTargetReturned, obs.waitSatisfied,
              obs.chanHead, obs.chanTail, obs.valid);
    }
    recordAndMaybeWake(strandedDiag,obs,after.scheduler,[&](uint64_t schedPtr,uint32_t eng) {
        Stamp fresh{};
        stamp(fresh,machine,idx);
        uint64_t nextRing=0,nextItem=0;
        auto check=inspect(fresh,idx,schedulerVtable,reader,&nextRing,&nextItem);
        if (!sameOutstanding(before,after) || !sameOutstanding(after,fresh) ||
            !ring || ring!=nextRing || item!=nextItem || (obs.inWaitQueue && !item) ||
            !sameQueue(obs,check) || !decideWakeKind(check,strandedDiag)) {
            __atomic_fetch_add(&rescueChanged,1u,__ATOMIC_RELAXED);
            return false;
        }
        auto notify=__atomic_load_n(&notifyEngineFn,__ATOMIC_ACQUIRE);
        if (!notify || !notify(schedPtr,eng)) {
            __atomic_fetch_add(&rescueNoNotify,1u,__ATOMIC_RELAXED);
            return false;
        }
        Stamp next{};
        stamp(next,machine,idx);
        uint64_t ringAfter=0;
        if ((next.valid & 15u)==15u && next.scheduler==schedPtr &&
            read(schedPtr,0xaa0u+idx*8u,ringAfter) && ringAfter==ring &&
            next.submitted==fresh.submitted && stampSatisfied(next.returned,fresh.submitted))
            __atomic_fetch_add(&rescueAdvanced,1u,__ATOMIC_RELAXED);
        return true;
    });
}

static void *timeout(void *machine,int32_t index) {
    auto original=reinterpret_cast<void *(*)(void *,int32_t)>(originalTimeout);
    if (!__atomic_load_n(&ready,__ATOMIC_ACQUIRE) || index<0 || index>=64) return original(machine,index);
    uint64_t expected=0,thread=reinterpret_cast<uint64_t>(current_thread());
    if (!__atomic_compare_exchange_n(&owner,&expected,thread,false,__ATOMIC_ACQ_REL,__ATOMIC_RELAXED)) {
        __atomic_fetch_add(&buffer.busy,1,__ATOMIC_RELAXED);
        // Scenario E fix: even when owner is held by another timeout (e.g. ch 32),
        // scan all BCS channels (32..35), preserve sibling pending masks, freeze BCS rings,
        // and capture the entry epoch + CSB before native timeout runs.
        const uint32_t idx = static_cast<uint32_t>(index);
        Stamp minStamp{};
        stamp(minStamp, machine, idx);
        const auto busySnap = freezeAndRecordTimeoutEntry(machine, idx, minStamp, true);
        void *busyResult = original(machine,index);
        Stamp afterMin{};
        stamp(afterMin, machine, idx);
        const bool haveAfter = (afterMin.valid & 12u) == 12u;
        ASUSWakeEpochTrace::onTimeoutComplete(
            busySnap, idx,
            haveAfter ? afterMin.submitted : minStamp.submitted,
            haveAfter ? afterMin.returned : minStamp.returned,
            haveAfter ? afterMin.cached : minStamp.cached,
            afterMin.time ? afterMin.time : now(),
            haveAfter);
        // Do not recurse into notify or overwrite another owner's buffer.
        if (!busyResult && idx < 64u) {
            if (idx>=24u && idx<36u && haveAfter &&
                static_cast<int32_t>(afterMin.submitted-afterMin.returned)>0) {
                uint64_t freeOwner=0;
                if (__atomic_compare_exchange_n(&owner,&freeOwner,thread,false,__ATOMIC_ACQ_REL,__ATOMIC_RELAXED)) {
                    rescueAfterNative(machine,idx,minStamp,afterMin,busyResult,false);
                    __atomic_store_n(&owner,0,__ATOMIC_RELEASE);
                } else {
                    __atomic_fetch_add(&rescueBusy,1u,__ATOMIC_RELAXED);
                    if (ASUSStrandedChannelDiag::shouldLogNullTimeout(idx, afterMin.time ? afterMin.time : now())) {
                        IOLog("XeNG IDX-TIMEOUT-BUSY ch=%u sub=%u ret=%u cch=%u valid=0x%x busyOwner=1\n",
                              idx, afterMin.submitted, afterMin.returned, afterMin.cached, afterMin.valid);
                    }
                }
            } else if (ASUSStrandedChannelDiag::shouldLogNullTimeout(idx, afterMin.time ? afterMin.time : now())) {
                IOLog("XeNG IDX-TIMEOUT-BUSY ch=%u sub=%u ret=%u cch=%u valid=0x%x busyOwner=0\n",
                      idx, afterMin.submitted, afterMin.returned, afterMin.cached, afterMin.valid);
            }
        }
        return busyResult;
    }
    Record localRecord{};
    Record *rec=&localRecord;
    uint32_t slot=8;
    if (__atomic_load_n(&buffer.next,__ATOMIC_RELAXED)<8) {
        uint32_t s=__atomic_fetch_add(&buffer.next,1,__ATOMIC_RELAXED);
        if (s<8) { slot=s; rec=&buffer.records[s]; }
    }
    rec->begin=(slot<8)?(slot+1):0;
    rec->index=static_cast<uint32_t>(index);
    stamp(rec->before,machine,rec->index);

    // Scenarios A, B, C, D, F, G fix: capture entry epoch, pre-timeout CSB, and all-channel
    // pending BCS mask strictly BEFORE native eventTimeout/recovery executes.
    const auto entrySnap = freezeAndRecordTimeoutEntry(machine, rec->index, rec->before, false);
    if (__atomic_load_n(&ASUSWakeSourceTrace::published,__ATOMIC_ACQUIRE))
        ASUSWakeSourceTrace::buffer.freeze(rec->before.time,rec->index,
                                           rec->before.submitted,rec->before.returned);
    // Only the timeout owner records this window. Busy-path calls stay native.
    auto *cross = ASUSCrossWait::begin(rec->index,entrySnap.entryEpoch,entrySnap.seq);
    auto reader = [](uint64_t ptr,uint64_t off,auto &v){return read(ptr,off,v);};
    if (cross) ASUSCrossWait::observe(cross->before,rec->before,schedulerVtable,reader);
    bool reused=false;
    void *result=resolveTimeout(machine,*rec,original,reused);
    const bool haveAfter = (rec->after.valid & 12u) == 12u;
    ASUSWakeEpochTrace::onTimeoutComplete(
        entrySnap, rec->index,
        haveAfter ? rec->after.submitted : rec->before.submitted,
        haveAfter ? rec->after.returned : rec->before.returned,
        haveAfter ? rec->after.cached : rec->before.cached,
        rec->after.time ? rec->after.time : now(),
        haveAfter);
    if (slot<8) __atomic_store_n(&rec->end,rec->begin,__ATOMIC_RELEASE);
    if (cross) {
        ASUSCrossWait::observe(cross->after,rec->after,schedulerVtable,reader);
        ASUSCrossWait::finish(*cross,ASUSWakeEpochTrace::currentEpochValue(),result!=nullptr);
    }
    ASUSCcsTimeoutObservation::observe(ccsObservation,*rec);
    rescueAfterNative(machine,rec->index,rec->before,rec->after,result,reused);
    observeEngineTimeout(*rec);
    __atomic_store_n(&owner,0,__ATOMIC_RELEASE);
    return result;
}

// Exact native bytes verified before installing routes.
static void install(KernelPatcher &patcher,size_t index,mach_vm_address_t address,size_t size);
}
#endif

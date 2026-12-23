#ifndef ASUS_BCS_BATCH_TRACE_HPP
#define ASUS_BCS_BATCH_TRACE_HPP
#include <stdint.h>
#include <stddef.h>
namespace ASUSBcsBatchTrace {
constexpr uint32_t maxWords=64;
using Copy=uint64_t (*)(uint64_t,uint64_t,uint64_t);
enum Status : uint32_t { Complete=0, ObjectReadFailed=1, WrongContext=2,
    BadHistory=3, NotTarget=4, BadPayloadRange=5, PartialCopy=6,
    MetadataChanged=7, MetadataReadFailed=8, TruncatedPrefix=9 };
struct NativeEntry {
    uint32_t stamp,reserved0;
    uint64_t gpu,cpu;
    uint32_t words,reserved1;
};
static_assert(sizeof(NativeEntry)==32,"native ring history stride");
struct Record {
    uint32_t begin,status;
    uint64_t startNs;
    uint32_t stamp,index,contextId,slot;
    uint64_t gpu;
    uint32_t declaredWords,copiedBytes,tailBefore,tailAfter;
    uint32_t nextBefore,nextAfter,notify,metadataStable;
    uint64_t endNs;
    uint32_t end,reserved;
    uint32_t payload[maxWords];
};
static_assert(offsetof(Record,payload)==88,"batch trace metadata ABI");
static_assert(sizeof(Record)==344,"batch trace record ABI");
struct Buffer {
    uint32_t magic=0x38424342,version=1,capacity=1,next=0;
    uint32_t recordBytes=sizeof(Record),words=maxWords,reserved[2]={};
    Record records[1]={};
    Record *reserve() {
        if (__atomic_load_n(&next,__ATOMIC_RELAXED)>=1) return nullptr;
        uint32_t slot=__atomic_fetch_add(&next,1,__ATOMIC_RELAXED);
        if (slot>=1) return nullptr;
        records[slot].begin=slot+1;
        return &records[slot];
    }
    static void commit(Record &r) {__atomic_store_n(&r.end,r.begin,__ATOMIC_RELEASE);}
};
static_assert(sizeof(Buffer)==376,"batch trace buffer ABI");

// Versioned separately from the one-shot boot record. A bounded single-writer
// rolling ring avoids blocking the submit path under concurrent capture and
// distinguishes Complete vs TruncatedPrefix vs writer-busy drops.
struct RecentBuffer {
    static constexpr uint32_t capacityValue=64;
    uint32_t magic=0x39424342, version=2, capacity=capacityValue, next=0;
    uint32_t recordBytes=sizeof(Record), frozen=0, faultIndex=UINT32_MAX, faultStamp=0;
    uint32_t writer=0, dropped=0, truncatedCount=0, reserved=0;
    Record records[capacityValue]={};

    bool beginWrite() {
        if (__atomic_load_n(&frozen,__ATOMIC_ACQUIRE)) return false;
        uint32_t expected=0;
        if (!__atomic_compare_exchange_n(&writer,&expected,1u,false,__ATOMIC_ACQUIRE,__ATOMIC_RELAXED)) {
            __atomic_fetch_add(&dropped,1u,__ATOMIC_RELAXED);
            return false;
        }
        if (!__atomic_load_n(&frozen,__ATOMIC_ACQUIRE)) return true;
        endWrite();
        return false;
    }

    // Bit 0 owns the current append. Bit 1 transfers finalization to that
    // writer. No timeout thread waits for a preempted submitter.
    void endWrite() {
        uint32_t owned=1u;
        if (!__atomic_compare_exchange_n(&writer,&owned,0u,false,__ATOMIC_ACQ_REL,__ATOMIC_ACQUIRE)
            && owned==3u) finishFreeze();
    }

    void append(const Record &record) {
        if (__atomic_load_n(&frozen,__ATOMIC_ACQUIRE)) return;
        uint32_t sequence=__atomic_load_n(&next,__ATOMIC_RELAXED)+1u;
        if (!sequence) sequence=1u;
        auto &slot=records[(sequence-1u)%capacityValue];
        __atomic_store_n(&slot.begin,0u,__ATOMIC_RELEASE);
        __atomic_store_n(&slot.end,0u,__ATOMIC_RELEASE);
        Record data=record;
        data.begin=data.end=0;
        slot=data;
        if (data.status==TruncatedPrefix) {
            __atomic_fetch_add(&truncatedCount,1u,__ATOMIC_RELAXED);
        }
        __atomic_store_n(&slot.end,sequence,__ATOMIC_RELEASE);
        __atomic_store_n(&slot.begin,sequence,__ATOMIC_RELEASE);
        __atomic_store_n(&next,sequence,__ATOMIC_RELEASE);
    }

    // v9au (#09): record whether the frozen fault target (index, stamp) was
    // present in the 64-entry rolling ring in reserved bits:
    //   0 = not frozen, 1 = target found (hit), 2 = target absent (missed).
    void freeze(uint32_t index,uint32_t stamp) {
        uint32_t expected=0;
        if (!__atomic_compare_exchange_n(&frozen,&expected,2u,false,__ATOMIC_ACQ_REL,__ATOMIC_RELAXED)) return;
        __atomic_store_n(&faultIndex,index,__ATOMIC_RELAXED);
        __atomic_store_n(&faultStamp,stamp,__ATOMIC_RELAXED);
        if (__atomic_fetch_or(&writer,2u,__ATOMIC_ACQ_REL)==0u) finishFreeze();
    }
private:
    void finishFreeze() {
        const uint32_t index=__atomic_load_n(&faultIndex,__ATOMIC_RELAXED);
        const uint32_t stamp=__atomic_load_n(&faultStamp,__ATOMIC_RELAXED);
        const uint32_t count=__atomic_load_n(&next,__ATOMIC_ACQUIRE);
        const uint32_t limit=count<capacityValue?count:capacityValue;
        bool hit=false;
        for (uint32_t i=0;i<limit;++i) {
            const uint32_t begin=__atomic_load_n(&records[i].begin,__ATOMIC_ACQUIRE);
            const uint32_t end=__atomic_load_n(&records[i].end,__ATOMIC_ACQUIRE);
            if (begin && begin==end && records[i].index==index && records[i].stamp==stamp) {
                hit=true;
                break;
            }
        }
        __atomic_store_n(&reserved,hit?1u:2u,__ATOMIC_RELAXED);
        __atomic_store_n(&writer,0u,__ATOMIC_RELEASE);
        __atomic_store_n(&frozen,1u,__ATOMIC_RELEASE);
    }
};
static_assert(offsetof(RecentBuffer,records)==48,"recent batch header ABI");

static inline bool kernelRange(uint64_t address,uint64_t bytes) {
    return bytes && bytes<=1024 && (address>>47)==0x1ffff &&
        address<=UINT64_MAX-(bytes-1) && ((address+bytes-1)>>47)==0x1ffff;
}
static inline bool read(Copy copy,uint64_t address,void *out,uint64_t bytes) {
    return copy && kernelRange(address,bytes) &&
        copy(address,reinterpret_cast<uint64_t>(out),bytes)==bytes;
}
// Read during synchronous pool submission, before the corresponding native writeStamp.
// Copy uses kernel nofault physical-copy semantics; it does not pin mappings.
static inline Status capture(Record &r,uint64_t ring,Copy copy,uint32_t expectedStamp=3) {
    if (!kernelRange(ring,1) || ring>UINT64_MAX-0x8a4) return ObjectReadFailed;
    uint8_t kind=0,contextKind=0;uint64_t ctx=0;
    if (!read(copy,ring+0x40,&kind,1) || !read(copy,ring+0x38,&r.index,4) ||
        !read(copy,ring+0x20,&ctx,8) || !read(copy,ring+0x64,&r.tailBefore,4)) return ObjectReadFailed;
    if (!kernelRange(ctx,1) || ctx>UINT64_MAX-0x80) return WrongContext;
    if (!read(copy,ctx+0x6c,&contextKind,1) || !read(copy,ctx+0x7c,&r.contextId,4)) return ObjectReadFailed;
    if (kind!=2 || r.index<32u || r.index>=36u || contextKind!=2) return WrongContext;
    if (r.index==32u && r.contextId!=6u) return WrongContext;
    if (!read(copy,ring+0x8a0,&r.nextBefore,4)) return ObjectReadFailed;
    if (r.nextBefore>=64) return BadHistory;
    r.slot=(r.nextBefore-1)&63;
    uint64_t entry=ring+0xa0+static_cast<uint64_t>(r.slot)*32;
    NativeEntry before={},after={};
    if (!read(copy,entry,&before,sizeof(before))) return ObjectReadFailed;
    r.stamp=before.stamp;r.gpu=before.gpu;r.declaredWords=before.words;
    if (before.stamp!=expectedStamp) return NotTarget;
    if (!before.gpu || before.gpu>=0x1000000000000ull || (before.gpu&3) ||
        before.words<2 || before.words>4096 || (before.cpu&3)) return BadPayloadRange;
    const bool truncated = before.words > maxWords;
    uint64_t bytes=static_cast<uint64_t>(truncated ? maxWords : before.words)*4;
    if (!kernelRange(before.cpu,bytes) || !copy) return BadPayloadRange;
    r.copiedBytes=static_cast<uint32_t>(copy(before.cpu,reinterpret_cast<uint64_t>(r.payload),bytes));
    if (!read(copy,entry,&after,sizeof(after)) || !read(copy,ring+0x8a0,&r.nextAfter,4) ||
        !read(copy,ring+0x64,&r.tailAfter,4)) return MetadataReadFailed;
    r.metadataStable=before.stamp==after.stamp && before.gpu==after.gpu && before.cpu==after.cpu &&
        before.words==after.words && r.nextBefore==r.nextAfter && r.tailBefore==r.tailAfter;
    if (!r.metadataStable) return MetadataChanged;
    if (r.copiedBytes!=bytes) return PartialCopy;
    return truncated ? TruncatedPrefix : Complete;
}
}
#endif

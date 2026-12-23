#ifndef ASUS_BCS_BATCH_TRACE_HPP
#define ASUS_BCS_BATCH_TRACE_HPP
#include <stdint.h>
#include <stddef.h>
namespace ASUSBcsBatchTrace {
constexpr uint32_t maxWords=64;
using Copy=uint64_t (*)(uint64_t,uint64_t,uint64_t);
enum Status : uint32_t { Complete=0, ObjectReadFailed=1, WrongContext=2,
    BadHistory=3, NotTarget=4, BadPayloadRange=5, PartialCopy=6,
    MetadataChanged=7, MetadataReadFailed=8 };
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
static inline bool kernelRange(uint64_t address,uint64_t bytes) {
    return bytes && bytes<=1024 && (address>>47)==0x1ffff &&
        address<=UINT64_MAX-(bytes-1) && ((address+bytes-1)>>47)==0x1ffff;
}
static inline bool read(Copy copy,uint64_t address,void *out,uint64_t bytes) {
    return copy && kernelRange(address,bytes) &&
        copy(address,reinterpret_cast<uint64_t>(out),bytes)==bytes;
}
// Called only before native writeStamp(3), during the synchronous pool submit.
// Copy uses kernel nofault physical-copy semantics; it does not pin mappings.
static inline Status capture(Record &r,uint64_t ring,Copy copy) {
    if (!kernelRange(ring,1) || ring>UINT64_MAX-0x8a4) return ObjectReadFailed;
    uint8_t kind=0,contextKind=0;uint64_t ctx=0;
    if (!read(copy,ring+0x40,&kind,1) || !read(copy,ring+0x38,&r.index,4) ||
        !read(copy,ring+0x20,&ctx,8) || !read(copy,ring+0x64,&r.tailBefore,4)) return ObjectReadFailed;
    if (!kernelRange(ctx,1) || ctx>UINT64_MAX-0x80) return WrongContext;
    if (!read(copy,ctx+0x6c,&contextKind,1) || !read(copy,ctx+0x7c,&r.contextId,4)) return ObjectReadFailed;
    if (kind!=2 || r.index!=32 || contextKind!=2 || r.contextId!=6) return WrongContext;
    if (!read(copy,ring+0x8a0,&r.nextBefore,4)) return ObjectReadFailed;
    if (r.nextBefore>=64) return BadHistory;
    r.slot=(r.nextBefore-1)&63;
    uint64_t entry=ring+0xa0+static_cast<uint64_t>(r.slot)*32;
    NativeEntry before={},after={};
    if (!read(copy,entry,&before,sizeof(before))) return ObjectReadFailed;
    r.stamp=before.stamp;r.gpu=before.gpu;r.declaredWords=before.words;
    if (before.stamp!=3) return NotTarget;
    if (!before.gpu || before.gpu>=0x1000000000000ull || (before.gpu&3) ||
        before.words<2 || before.words>4096 || (before.cpu&3)) return BadPayloadRange;
    uint64_t bytes=static_cast<uint64_t>(before.words<maxWords?before.words:maxWords)*4;
    if (!kernelRange(before.cpu,bytes) || !copy) return BadPayloadRange;
    r.copiedBytes=static_cast<uint32_t>(copy(before.cpu,reinterpret_cast<uint64_t>(r.payload),bytes));
    if (!read(copy,entry,&after,sizeof(after)) || !read(copy,ring+0x8a0,&r.nextAfter,4) ||
        !read(copy,ring+0x64,&r.tailAfter,4)) return MetadataReadFailed;
    r.metadataStable=before.stamp==after.stamp && before.gpu==after.gpu && before.cpu==after.cpu &&
        before.words==after.words && r.nextBefore==r.nextAfter && r.tailBefore==r.tailAfter;
    if (!r.metadataStable) return MetadataChanged;
    if (r.copiedBytes!=bytes) return PartialCopy;
    return Complete;
}
}
#endif

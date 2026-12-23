#ifndef ASUS_GPU_RESET_DIAG_HPP
#define ASUS_GPU_RESET_DIAG_HPP

// Pure read-only GPU reset-chain telemetry (unfrozen by first-timeout).
// Captures own/sibling streamer bank/slot/csbHead/progress before orig reset,
// after orig reset, and after sibling processGPUReset replay using nofault copy.
namespace ASUSGpuResetDiag {
struct StreamerSnap {
    uint32_t valid;
    uint32_t currentBank;
    uint32_t csbHead;
    uint32_t flag1c3c;
    uint64_t streamer;
    uint64_t slots[4];
    uint64_t progress;
};
struct Record {
    uint32_t begin;
    uint32_t own;
    uint32_t sib;
    uint32_t flags;      // bit0=ret, bit1=kick, bit2=gdrst, bit3=lost, bit4=sibEmptyCurWithPendBefore, bit5=sibEmptyCurWithPendAfter, bit6=ownPendingResubmitted
    uint32_t did;
    uint32_t exDid;
    uint32_t snapHws;
    uint32_t sibHws;
    uint32_t rcuAfter;
    uint32_t reserved;
    uint64_t timeBeforeNs;
    uint64_t timeAfterNs;
    StreamerSnap ownBefore;
    StreamerSnap sibBefore;
    StreamerSnap ownAfterOrig;
    StreamerSnap sibAfterOrig;
    StreamerSnap sibAfterReplay;
    uint32_t end;
    uint32_t pad;
};
struct Buffer {
    uint32_t magic = 0x31525047u; // 'GPR1'
    uint32_t version = 1;
    uint32_t capacity = 8;
    uint32_t next = 0;
    uint32_t recordBytes = sizeof(Record);
    uint32_t published = 0;
    uint32_t reserved[2] = {};
    Record records[8] = {};
};
static_assert(sizeof(StreamerSnap) == 64, "StreamerSnap ABI");
static_assert(sizeof(Record) == 384, "Reset Record ABI");
static_assert(sizeof(Buffer) == 32 + 8 * 384, "Reset Buffer ABI");

static Buffer buffer;

static inline uint64_t nowNs() {
    uint64_t ns = 0;
    absolutetime_to_nanoseconds(mach_absolute_time(), &ns);
    return ns;
}

static inline void snapStreamer(void *acc, uint32_t engine, StreamerSnap &out) {
    out = {};
    if (!acc || engine >= 6 || !gAsusBcsNofaultCopy) return;
    uint64_t sched = 0, cs = 0;
    if (!ASUSUiTimeoutDiag::read(reinterpret_cast<uint64_t>(acc), 0x1250, sched) || !sched) return;
    if (!ASUSUiTimeoutDiag::read(sched, 0xca0 + static_cast<uint64_t>(engine) * 8, cs) || !cs) return;
    out.streamer = cs;
    uint8_t flag = 0;
    if (ASUSUiTimeoutDiag::read(cs, 0x50, out.currentBank) &&
        ASUSUiTimeoutDiag::read(cs, 0x30, out.slots) &&
        ASUSUiTimeoutDiag::read(cs, 0x1c04, out.csbHead) &&
        ASUSUiTimeoutDiag::read(cs, 0x1c40, out.progress) &&
        ASUSUiTimeoutDiag::read(cs, 0x1c3c, flag)) {
        out.flag1c3c = flag;
        out.valid = 1;
    }
}

static inline bool hasEmptyCurrentWithPending(const StreamerSnap &s) {
    if (!s.valid || s.currentBank > 1) return false;
    uint32_t cur = s.currentBank;
    uint32_t pend = 1u - cur;
    return s.slots[cur * 2] == 0 && (s.slots[pend * 2] != 0 || s.slots[pend * 2 + 1] != 0);
}

static inline void publish() {
    if (__atomic_load_n(&buffer.published, __ATOMIC_ACQUIRE)) return;
    auto *root = IORegistryEntry::getRegistryRoot();
    if (!root) return;
    if (auto *data = OSData::withBytesNoCopy(&buffer, sizeof(buffer))) {
        bool ok = root->setProperty("asus-gpu-reset-v1", data);
        data->release();
        if (ok) __atomic_store_n(&buffer.published, 1u, __ATOMIC_RELEASE);
    }
}
} // namespace ASUSGpuResetDiag
#endif

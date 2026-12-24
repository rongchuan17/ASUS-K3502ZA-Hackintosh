#ifndef ASUS_VBL_DELAY_GUARD_HPP
#define ASUS_VBL_DELAY_GUARD_HPP

#include <stdint.h>
#include <stddef.h>

// Prevents AppleIntelBaseController::TimeCriticalDelayTillVBL (AppleIntelTGLGraphicsFramebuffer)
// from suffering a 32-bit unsigned underflow at 0x7066b (`subl %ecx, %edx`) when PIPE_DSL
// returns an out-of-range scanline (e.g. 0x1fff during S0ix wake / partial modeset), which
// feeds ~4.29e9 * us_per_line * 0.8 us into clock_delay_until() (~57 min sleep while holding
// IGAccelDisplayPipe + AppleIntelFramebuffer locks -> WindowServer userspace_watchdog_timeout).
namespace ASUSVblDelayGuard {

static constexpr size_t kFuncOffset = 0x7048au;
static constexpr size_t kPatchOffset = 0x70666u;
static constexpr size_t kSkipSleepOffset = 0x706b4u;
static constexpr size_t kTailCheck1Offset = 0x7069bu;
static constexpr size_t kTailCheck2Offset = 0x706a9u;
static constexpr size_t kTailCheck3Offset = 0x706b2u;
static constexpr uint32_t kMaxRawWaitUs = 25000u; // 25 ms (60Hz frame ~16.7ms, 120Hz ~8.3ms)
static constexpr uint64_t kSlowCallThresholdNs = 30000000ULL; // 30 ms
static constexpr uint32_t kMaxSlowLogs = 32u;
static constexpr uint32_t kFbRefreshRateOffset = 0x4258u; // signed Hz (idivl at 0x70512)
static constexpr uint32_t kFbVDisplayOffset = 0x432cu;    // unsigned lines (divl at 0x7052e)
static constexpr uint32_t kReturnTimeout = 0xe00002d6u;   // kIOReturnTimeout

static constexpr uint8_t kPrologueBytes[24] = {
    0x55, 0x48, 0x89, 0xe5, 0x41, 0x57, 0x41, 0x56,
    0x41, 0x55, 0x41, 0x54, 0x53, 0x48, 0x83, 0xec,
    0x48, 0x49, 0x89, 0xfc, 0x48, 0xff, 0x05, 0x83,
};

// Exact unique 53-byte sequence at 0x70666..0x7069a in AppleIntelTGLGraphicsFramebuffer (donor UUID).
static constexpr uint8_t kFindBytes[53] = {
    0x77, 0x0c, 0x48, 0xff, 0x06, 0x29, 0xca, 0x41,
    0x0f, 0xaf, 0xd6, 0x48, 0x89, 0xd7, 0x48, 0x85,
    0xff, 0x74, 0x3b, 0x48, 0xff, 0x05, 0xe0, 0x68,
    0x0e, 0x00, 0x48, 0x89, 0xf8, 0x48, 0xb9, 0xcd,
    0xcc, 0xcc, 0xcc, 0xcc, 0xcc, 0xcc, 0xcc, 0x48,
    0xf7, 0xe1, 0x48, 0xc1, 0xea, 0x03, 0x48, 0x29,
    0xd7, 0x48, 0x89, 0x7d, 0xc0,
};

// Preserves 0x70668 (`incq (%rsi)`), redirects >89% active-display to 0x706b4 (skip sleep),
// rejects ecx >= edx (underflow), rejects uint32 multiply overflow, rejects 0 us and >25000 us,
// and computes exact original `raw_us - raw_us / 5` (<= 20000 us) into rdi and [-0x40(%rbp)].
static constexpr uint8_t kReplaceBytes[53] = {
    0x77, 0x4c,                               // 0x00 (70666): ja   +0x4c -> 0x706b4
    0x48, 0xff, 0x06,                         // 0x02 (70668): incq (%rsi)
    0x29, 0xca,                               // 0x05 (7066b): subl %ecx, %edx
    0x76, 0x45,                               // 0x07 (7066d): jbe  +0x45 -> 0x706b4
    0x89, 0xd0,                               // 0x09 (7066f): movl %edx, %eax
    0x41, 0xf7, 0xe6,                         // 0x0b (70671): mull %r14d
    0x85, 0xd2,                               // 0x0e (70674): testl %edx, %edx
    0x75, 0x3c,                               // 0x10 (70676): jne  +0x3c -> 0x706b4
    0x85, 0xc0,                               // 0x12 (70678): testl %eax, %eax
    0x74, 0x38,                               // 0x14 (7067a): je   +0x38 -> 0x706b4
    0x3d, 0xa8, 0x61, 0x00, 0x00,             // 0x16 (7067c): cmpl $25000, %eax
    0x77, 0x31,                               // 0x1b (70681): ja   +0x31 -> 0x706b4
    0x89, 0xc7,                               // 0x1d (70683): movl %eax, %edi
    0x31, 0xd2,                               // 0x1f (70685): xorl %edx, %edx
    0xb9, 0x05, 0x00, 0x00, 0x00,             // 0x21 (70687): movl $5, %ecx
    0xf7, 0xf1,                               // 0x26 (7068c): divl %ecx
    0x29, 0xc7,                               // 0x28 (7068e): subl %eax, %edi
    0x48, 0x89, 0x7d, 0xc0,                   // 0x2a (70690): movq %rdi, -0x40(%rbp)
    0x0f, 0x1f, 0x80, 0x00, 0x00, 0x00, 0x00, // 0x2e (70694): nopl 0(%rax) -> 0x7069b
};

static constexpr uint8_t kTailCheck1Bytes[10] = {
    0xbe, 0xe8, 0x03, 0x00, 0x00, 0x48, 0x8d, 0x55, 0x90, 0xe8,
};
static constexpr uint8_t kTailCheck2Bytes[5] = {
    0x48, 0x8b, 0x7d, 0x90, 0xe8,
};
static constexpr uint8_t kTailCheck3Bytes[8] = {
    0xeb, 0x06, 0x31, 0xc0, 0x48, 0x89, 0x45, 0xc0,
};

struct Policy {
    static inline bool validParams(int32_t refreshHz, uint32_t vdisplay) {
        return refreshHz > 0 && refreshHz <= 1000 && vdisplay > 0u;
    }

    // Software reference matching kReplaceBytes exactly.
    static inline bool computeClampedSleepUs(uint32_t targetLine, uint32_t curDsl,
                                             uint32_t usPerLine, bool activeOver89,
                                             uint32_t *outSleepUs) {
        if (outSleepUs) *outSleepUs = 0u;
        if (activeOver89 || curDsl >= targetLine) return false;
        const uint64_t raw = static_cast<uint64_t>(targetLine - curDsl) * usPerLine;
        if (raw == 0u || raw > 0xffffffffULL || raw > kMaxRawWaitUs) return false;
        const uint32_t r = static_cast<uint32_t>(raw);
        if (outSleepUs) *outSleepUs = r - (r / 5u);
        return true;
    }
};

struct Stats {
    uint32_t inlinePatched = 0u;
    uint32_t wrapped = 0u;
    uint32_t calls = 0u;
    uint32_t badParams = 0u;
    uint32_t slowCalls = 0u;
    uint32_t slowLogs = 0u;
    uint32_t maxUs = 0u;
};

inline Stats gStats{};

#ifdef KERNEL
static mach_vm_address_t gOriginalFn = 0;

static uint32_t wrapTimeCriticalDelayTillVBL(void *ctrl, void *fb) {
    __atomic_fetch_add(&gStats.calls, 1u, __ATOMIC_RELAXED);
    if (!ctrl || !fb) {
        __atomic_fetch_add(&gStats.badParams, 1u, __ATOMIC_RELAXED);
        return kReturnTimeout;
    }
    int32_t refreshHz = 0;
    uint32_t vdisplay = 0;
    const uint64_t fbAddr = reinterpret_cast<uint64_t>(fb);
    if (gAsusBcsNofaultCopy) {
        auto copy = reinterpret_cast<ASUSBcsBatchTrace::Copy>(gAsusBcsNofaultCopy);
        if (!ASUSBcsBatchTrace::read(copy, fbAddr + kFbRefreshRateOffset, &refreshHz, sizeof(refreshHz)) ||
            !ASUSBcsBatchTrace::read(copy, fbAddr + kFbVDisplayOffset, &vdisplay, sizeof(vdisplay))) {
            __atomic_fetch_add(&gStats.badParams, 1u, __ATOMIC_RELAXED);
            return kReturnTimeout;
        }
    } else {
        refreshHz = *reinterpret_cast<const int32_t *>(fbAddr + kFbRefreshRateOffset);
        vdisplay = *reinterpret_cast<const uint32_t *>(fbAddr + kFbVDisplayOffset);
    }
    if (!Policy::validParams(refreshHz, vdisplay)) {
        const uint32_t n = __atomic_fetch_add(&gStats.badParams, 1u, __ATOMIC_RELAXED);
        if (n < kMaxSlowLogs) {
            IOLog("XeNG VBL-BADPARAM refresh=%d vdisplay=%u\n", refreshHz, vdisplay);
        }
        return kReturnTimeout;
    }
    uint64_t t0 = 0, t1 = 0;
    absolutetime_to_nanoseconds(mach_absolute_time(), &t0);
    const uint32_t ret = reinterpret_cast<uint32_t (*)(void *, void *)>(gOriginalFn)(ctrl, fb);
    absolutetime_to_nanoseconds(mach_absolute_time(), &t1);
    if (t1 > t0) {
        const uint64_t elapsedNs = t1 - t0;
        const uint32_t elapsedUs = static_cast<uint32_t>(
            (elapsedNs / 1000ULL) > 0xffffffffULL ? 0xffffffffULL : (elapsedNs / 1000ULL));
        uint32_t prevMax = __atomic_load_n(&gStats.maxUs, __ATOMIC_RELAXED);
        while (elapsedUs > prevMax &&
               !__atomic_compare_exchange_n(&gStats.maxUs, &prevMax, elapsedUs, false,
                                            __ATOMIC_RELAXED, __ATOMIC_RELAXED)) {
        }
        if (elapsedNs >= kSlowCallThresholdNs) {
            __atomic_fetch_add(&gStats.slowCalls, 1u, __ATOMIC_RELAXED);
            const uint32_t ln = __atomic_fetch_add(&gStats.slowLogs, 1u, __ATOMIC_RELAXED);
            if (ln < kMaxSlowLogs) {
                IOLog("XeNG VBL-SLOW elapsed_us=%u refresh=%d vdisplay=%u ret=0x%x\n",
                      elapsedUs, refreshHz, vdisplay, ret);
            }
        }
    }
    return ret;
}

static void install(KernelPatcher &patcher, KernelPatcher::KextInfo *activeKext,
                    size_t index, mach_vm_address_t address, size_t size) {
    const char *status = "disabled-by-arg";
    if (!checkKernelArgument("-ngreennovblguard")) {
        const char *symbol =
            "__ZN24AppleIntelBaseController24TimeCriticalDelayTillVBLEP21AppleIntelFramebuffer";
        const auto *image = reinterpret_cast<const uint8_t *>(address);
        status = "donor-mismatch";
        if (activeKext && image &&
            size >= kTailCheck3Offset + sizeof(kTailCheck3Bytes) &&
            ASUSDisplay13::donorUUID(image, size) &&
            memcmp(image + kFuncOffset, kPrologueBytes, sizeof(kPrologueBytes)) == 0 &&
            memcmp(image + kPatchOffset, kFindBytes, sizeof(kFindBytes)) == 0 &&
            memcmp(image + kTailCheck1Offset, kTailCheck1Bytes, sizeof(kTailCheck1Bytes)) == 0 &&
            memcmp(image + kTailCheck2Offset, kTailCheck2Bytes, sizeof(kTailCheck2Bytes)) == 0 &&
            memcmp(image + kTailCheck3Offset, kTailCheck3Bytes, sizeof(kTailCheck3Bytes)) == 0) {
            status = "symbol-mismatch";
            const auto resolved = patcher.solveSymbol(index, symbol, address, size);
            patcher.clearError();
            if (resolved == address + kFuncOffset) {
                const LookupPatchPlus patch{
                    activeKext, kFindBytes, kReplaceBytes, sizeof(kFindBytes), 1,
                };
                const bool patched = patch.apply(patcher, address, size) &&
                    memcmp(image + kPatchOffset, kReplaceBytes, sizeof(kReplaceBytes)) == 0;
                patcher.clearError();
                if (!patched) {
                    status = "patch-failed";
                } else {
                    __atomic_store_n(&gStats.inlinePatched, 1u, __ATOMIC_RELEASE);
                    RouteRequestPlus route[] = {{symbol, wrapTimeCriticalDelayTillVBL, gOriginalFn}};
                    const bool routed = RouteRequestPlus::routeAll(patcher, index, route, address, size) &&
                        gOriginalFn != 0;
                    patcher.clearError();
                    if (routed) {
                        __atomic_store_n(&gStats.wrapped, 1u, __ATOMIC_RELEASE);
                        status = "armed";
                    } else {
                        status = "inline-only-route-failed";
                    }
                }
            }
        }
    }
    if (auto *root = IORegistryEntry::getRegistryRoot())
        root->setProperty("asus-vbl-delay-guard", status);
    SYSLOG("ngreen", "ASUS VBL delay guard: %s", status);
}
#endif // KERNEL

} // namespace ASUSVblDelayGuard

#endif // ASUS_VBL_DELAY_GUARD_HPP

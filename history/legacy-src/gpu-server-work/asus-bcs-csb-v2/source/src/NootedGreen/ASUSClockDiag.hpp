#ifndef ASUS_CLOCK_DIAG_HPP
#define ASUS_CLOCK_DIAG_HPP

#include <IOKit/IOLocks.h>
#include <kern/thread.h>

// Diagnostic-only context. Each record lives on its owner's kernel stack.
// A short spin lock protects list traversal and removal. Never hold it while
// logging, calling Apple code, or panicking. Match thread AND fb/path identity.
struct ASUSClockFrame {
    ASUSClockFrame *next {};
    thread_t owner {};
    void *fb {};
    void *path {};
    bool active {}, watermarks {}, haveTiming {};
    uint64_t before {}, after {};
    IODetailedTimingInformationV2 timing {};
};

static IOSimpleLock *gASUSClockLock = nullptr;
static ASUSClockFrame *gASUSClockFrames = nullptr;

static bool asusClockDiagEnabled() {
    return asusPanelEnabled() && checkKernelArgument("-ngreenasusdiag");
}

static void asusClockPush(ASUSClockFrame &frame, void *fb, void *path,
                          const IODetailedTimingInformationV2 *timing,
                          bool watermarks) {
    if (!gASUSClockLock || !asusClockDiagEnabled()) return;
    frame.owner = current_thread();
    frame.fb = fb;
    frame.path = path;
    frame.watermarks = watermarks;
    frame.haveTiming = timing != nullptr;
    if (timing) frame.timing = *timing;
    frame.before = path ? getMember<uint64_t>(path, 0x118) : 0;
    frame.after = frame.before;
    auto state = IOSimpleLockLockDisableInterrupt(gASUSClockLock);
    frame.next = gASUSClockFrames;
    gASUSClockFrames = &frame;
    frame.active = true;
    IOSimpleLockUnlockEnableInterrupt(gASUSClockLock, state);
}

static void asusClockAfterRepair(ASUSClockFrame &frame) {
    if (frame.active && frame.path)
        frame.after = getMember<uint64_t>(frame.path, 0x118);
}

static void asusClockPop(ASUSClockFrame &frame) {
    if (!frame.active) return;
    auto state = IOSimpleLockLockDisableInterrupt(gASUSClockLock);
    ASUSClockFrame **entry = &gASUSClockFrames;
    while (*entry && *entry != &frame) entry = &(*entry)->next;
    if (*entry) *entry = frame.next;
    frame.active = false;
    IOSimpleLockUnlockEnableInterrupt(gASUSClockLock, state);
}

struct ASUSClockSnapshot {
    bool inWatermarks {}, haveSetup {}, haveTiming {};
    uint64_t before {}, after {};
    IODetailedTimingInformationV2 timing {};
};

static ASUSClockSnapshot asusClockSnapshot(void *fb, void *path) {
    ASUSClockSnapshot result {};
    if (!gASUSClockLock) return result;
    const auto owner = current_thread();
    auto state = IOSimpleLockLockDisableInterrupt(gASUSClockLock);
    for (auto *entry = gASUSClockFrames; entry; entry = entry->next) {
        if (entry->owner != owner || entry->fb != fb || entry->path != path) continue;
        if (entry->watermarks) result.inWatermarks = true;
        else if (!result.haveSetup) {
            result.haveSetup = true;
            result.haveTiming = entry->haveTiming;
            result.before = entry->before;
            result.after = entry->after;
            if (entry->haveTiming) result.timing = entry->timing;
        }
    }
    IOSimpleLockUnlockEnableInterrupt(gASUSClockLock, state);
    return result;
}

// The matched Watermarks binary does a 64-bit Hz -> MHz conversion followed
// by div ecx, so the actual divisor is the low 32 bits of that conversion.
static uint32_t asusClockDivisor(uint64_t clock) {
    return static_cast<uint32_t>(clock / 1000000ULL);
}

static bool asusClockLogAllowed() {
    if (!gASUSClockLock) return false;
    static unsigned int count = 0;
    auto state = IOSimpleLockLockDisableInterrupt(gASUSClockLock);
    const bool allowed = count < 12;
    if (allowed) ++count;
    IOSimpleLockUnlockEnableInterrupt(gASUSClockLock, state);
    return allowed;
}

#endif

// Host-only policy witness. This is NOT a NootedGreen hook or kernel implementation.
// The exact B96A callers reject only Timeout; other nonzero statuses enter DDC.
#include <array>
#include <cassert>
#include <cstdint>
#include <cstdio>

using Status = std::uint32_t;
// 0xE00002EB is kIOReturnAborted in IOReturn.h. Here native code returns it
// when VDD is already forced or the panel is powered; callers must not release.
constexpr Status Success = 0, Timeout = 0xe00002d6, NativeNoAcquire = 0xe00002eb;
constexpr Status Unsupported = 0xe00002c7, NotReady = 0xe00002d8, NoPower = 0xe00002e3;

struct NativeCallerOutcome { bool entersDDC; bool disablesAfterDDC; };
constexpr NativeCallerOutcome nativeCaller(Status status) {
    return {status != Timeout, status == Success};
}

// Required future adapter facts, not obtainable from mmioValid() alone.
struct QualifiedFacts {
    bool admissionLease;
    bool objectsLive;
    bool powerDomainHeld;
    bool hardwareReady;
    bool preexistingVDDOrPanelOn;
    bool newlyAcquiredAndCleanable;
};
constexpr Status futurePolicy(const QualifiedFacts &f) {
    if (!(f.admissionLease && f.objectsLive && f.powerDomainHeld && f.hardwareReady))
        return Timeout; // exact old callers require normalization to block DDC
    if (f.preexistingVDDOrPanelOn) return NativeNoAcquire;
    if (f.newlyAcquiredAndCleanable) return Success;
    return Timeout;
}

int main() {
    std::size_t checked = 0;
    for (auto s : std::array<Status, 6>{Success, Timeout, NativeNoAcquire, Unsupported, NotReady, NoPower}) {
        auto result = nativeCaller(s);
        assert(result.entersDDC == (s != Timeout));
        assert(result.disablesAfterDDC == (s == Success));
        ++checked;
    }
    assert(nativeCaller(Unsupported).entersDDC); // Unsupported is NOT safe rejection.
    // Every combination of adapter facts: rejection before readiness, paired ownership.
    for (unsigned bits = 0; bits < 64; ++bits) {
        QualifiedFacts f{bool(bits&1), bool(bits&2), bool(bits&4), bool(bits&8), bool(bits&16), bool(bits&32)};
        auto status = futurePolicy(f);
        auto result = nativeCaller(status);
        bool prerequisites = f.admissionLease && f.objectsLive && f.powerDomainHeld && f.hardwareReady;
        assert(!result.entersDDC || prerequisites);
        assert(!result.disablesAfterDDC || (prerequisites && !f.preexistingVDDOrPanelOn && f.newlyAcquiredAndCleanable));
        assert(!f.preexistingVDDOrPanelOn || !result.disablesAfterDDC);
        ++checked;
    }
    std::printf("{\"host_policy_cases\":%zu,\"hardware_accesses\":0,\"kernel_calls\":0,\"installable\":false}\n", checked);
}

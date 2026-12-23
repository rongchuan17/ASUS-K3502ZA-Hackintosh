#pragma once
#include <cstdint>

// Argument policy only. The original native writer performs all hardware work.
// Snapshots must already be safely acquired, validated, and kept valid by the
// caller. This header provides no publication, retirement, mapping, or PM lease.
namespace GGTTZeroArgumentGuard {

using NativeWrite64 = void (*)(void *self, void *base,
                              std::uint64_t offset, std::uint64_t value);

struct ManagerSnapshot {
    bool validated;
    bool enabled;
    void *exactManager;
    void *exactGttBase;
    std::uint64_t dummyPhys;
};

struct HookCaseControllerSnapshot {
    bool validated;
    bool enabled;
    void *exactController;
    void *exactGttBase;
    std::uint64_t dummyPhys;
};

constexpr bool validDummyPhys(std::uint64_t phys) noexcept {
    return phys != 0 && phys < (std::uint64_t{1} << 32) &&
           (phys & std::uint64_t{0xFFF}) == 0;
}

// The two owner kinds intentionally have distinct types and entry points.
// self/base are compared as opaque identities, never dereferenced or added.
// offset retains all 64 bits, even when the original value is not redirected.
// Precondition: original is non-null and has the exact native void ABI.
inline void managerWrite64(NativeWrite64 original, ManagerSnapshot snapshot,
                           void *self, void *base,
                           std::uint64_t offset, std::uint64_t value) {
    const bool target = snapshot.validated && snapshot.enabled &&
        snapshot.exactManager != nullptr && snapshot.exactGttBase != nullptr &&
        self == snapshot.exactManager && base == snapshot.exactGttBase &&
        offset == 0 && validDummyPhys(snapshot.dummyPhys);
    const std::uint64_t forwarded = target ? snapshot.dummyPhys | 0x9ULL : value;
    original(self, base, offset, forwarded);
}

inline void hookCaseControllerWrite64(NativeWrite64 original,
                                      HookCaseControllerSnapshot snapshot,
                                      void *self, void *base,
                                      std::uint64_t offset,
                                      std::uint64_t value) {
    const bool target = snapshot.validated && snapshot.enabled &&
        snapshot.exactController != nullptr && snapshot.exactGttBase != nullptr &&
        self == snapshot.exactController && base == snapshot.exactGttBase &&
        offset == 0 && validDummyPhys(snapshot.dummyPhys);
    const std::uint64_t forwarded = target ? snapshot.dummyPhys | 0x9ULL : value;
    original(self, base, offset, forwarded);
}

} // namespace GGTTZeroArgumentGuard

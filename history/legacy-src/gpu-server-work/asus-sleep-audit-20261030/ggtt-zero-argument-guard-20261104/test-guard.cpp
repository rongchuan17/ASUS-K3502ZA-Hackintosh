#include "GGTTZeroArgumentGuard.hpp"
#include <cinttypes>
#include <cstdio>
#include <cstdlib>
#include <initializer_list>
#include <limits>
#include <type_traits>

namespace Guard = GGTTZeroArgumentGuard;

static_assert(sizeof(std::uintptr_t) == 8, "fixture covers the x86_64 pointer ABI");
static_assert(!std::is_convertible_v<Guard::ManagerSnapshot,
                                    Guard::HookCaseControllerSnapshot>);
static_assert(!std::is_convertible_v<Guard::HookCaseControllerSnapshot,
                                    Guard::ManagerSnapshot>);
static_assert(std::is_same_v<decltype(&Guard::managerWrite64),
    void (*)(Guard::NativeWrite64, Guard::ManagerSnapshot, void *, void *,
             std::uint64_t, std::uint64_t)>);
static_assert(std::is_same_v<decltype(&Guard::hookCaseControllerWrite64),
    void (*)(Guard::NativeWrite64, Guard::HookCaseControllerSnapshot, void *,
             void *, std::uint64_t, std::uint64_t)>);

struct Call {
    void *self = nullptr;
    void *base = nullptr;
    std::uint64_t offset = 0;
    std::uint64_t value = 0;
    unsigned count = 0;
};
static Call call;
static std::uint64_t checks;

// A real compiled original stub records the complete four-argument call.
// It deliberately never dereferences either identity argument.
extern "C" __attribute__((noinline)) void originalWrite64(
    void *self, void *base, std::uint64_t offset, std::uint64_t value) {
    call.self = self;
    call.base = base;
    call.offset = offset;
    call.value = value;
    ++call.count;
}

static void require(bool ok, const char *message) {
    ++checks;
    if (!ok) {
        std::fprintf(stderr, "FAILED: %s\n", message);
        std::abort();
    }
}

static void checkCall(void *self, void *base, std::uint64_t offset,
                      std::uint64_t expectedValue, const char *name) {
    require(call.count == 1, name);
    require(call.self == self, "self must be forwarded unchanged");
    require(call.base == base, "base must be forwarded unchanged");
    require(call.offset == offset, "full 64-bit offset must be unchanged");
    require(call.value == expectedValue, "only the admitted value may change");
}

static void managerCase(Guard::ManagerSnapshot snapshot, void *self, void *base,
                        std::uint64_t offset, std::uint64_t value,
                        std::uint64_t expected, const char *name) {
    call = {};
    Guard::managerWrite64(originalWrite64, snapshot, self, base, offset, value);
    checkCall(self, base, offset, expected, name);
}

static void controllerCase(Guard::HookCaseControllerSnapshot snapshot,
                           void *self, void *base, std::uint64_t offset,
                           std::uint64_t value, std::uint64_t expected,
                           const char *name) {
    call = {};
    Guard::hookCaseControllerWrite64(originalWrite64, snapshot, self, base,
                                    offset, value);
    checkCall(self, base, offset, expected, name);
}

static std::uint64_t randomState = 0xC0D37CA5570B11ULL;
static std::uint64_t random64() {
    randomState ^= randomState >> 12;
    randomState ^= randomState << 25;
    randomState ^= randomState >> 27;
    return randomState * 0x2545F4914F6CDD1DULL;
}

int main() {
    alignas(8) unsigned char manager[8], controller[8], gtt[16], other[8];
    const std::uint64_t original = 0xFEDCBA9876543210ULL;
    const Guard::ManagerSnapshot m{true, true, manager, gtt, 0x12345000ULL};
    const Guard::HookCaseControllerSnapshot c{true, true, controller, gtt,
                                             0xABCDE000ULL};
    std::uint64_t managerCases = 0, controllerCases = 0;
    const auto both = [&](std::uint64_t offset, std::uint64_t value,
                          std::uint64_t managerExpected,
                          std::uint64_t controllerExpected, const char *name) {
        managerCase(m, manager, gtt, offset, value, managerExpected, name);
        controllerCase(c, controller, gtt, offset, value, controllerExpected, name);
        ++managerCases;
        ++controllerCases;
    };
    both(0, original, 0x12345009ULL, 0xABCDE009ULL, "exact admitted write");
    for (auto offset : {4ULL, 8ULL, 0x100000000ULL, 0x100000004ULL,
                        0xFFFFFFFF00000000ULL, 0xFFFFFFFFFFFFFFF8ULL,
                        0xFFFFFFFFFFFFFFFFULL}) {
        both(offset, original, original, original, "nonzero full offset bypass");
    }
    managerCase(m, manager, gtt, 0, 0x12345009ULL, 0x12345009ULL,
                "already exact manager PTE"); ++managerCases;
    controllerCase(c, controller, gtt, 0, 0xABCDE009ULL, 0xABCDE009ULL,
                   "already exact controller PTE"); ++controllerCases;
    managerCase(m, controller, gtt, 0, original, original, "wrong owner kind");
    controllerCase(c, manager, gtt, 0, original, original, "wrong owner kind");
    ++managerCases; ++controllerCases;

    // Target identity equality must not be flattened into base+offset equality.
    managerCase(m, manager, gtt + 8, 0, original, original, "different base");
    controllerCase(c, controller, gtt + 8, 0, original, original, "different base");
    ++managerCases; ++controllerCases;
    managerCase(m, other, gtt, 0, original, original, "different manager");
    controllerCase(c, other, gtt, 0, original, original, "different controller");
    ++managerCases; ++controllerCases;
    managerCase(m, nullptr, gtt, 0, original, original, "null call self");
    controllerCase(c, nullptr, gtt, 0, original, original, "null call self");
    managerCase(m, manager, nullptr, 0, original, original, "null call base");
    controllerCase(c, controller, nullptr, 0, original, original, "null call base");
    managerCases += 2; controllerCases += 2;

    for (unsigned flags = 0; flags < 3; ++flags) {
        auto ms = m; auto cs = c;
        ms.validated = cs.validated = (flags & 1U) != 0;
        ms.enabled = cs.enabled = (flags & 2U) != 0;
        managerCase(ms, manager, gtt, 0, original, original, "not enabled+validated");
        controllerCase(cs, controller, gtt, 0, original, original, "not enabled+validated");
        ++managerCases; ++controllerCases;
    }
    for (auto phys : {0ULL, 1ULL, 0xFFFULL, 0x1001ULL, 0xFFFFF001ULL,
                      0x100000000ULL, 0x100001000ULL,
                      0xFFFFFFFFFFFFF000ULL, 0xFFFFFFFFFFFFFFFFULL}) {
        auto ms = m; auto cs = c; ms.dummyPhys = cs.dummyPhys = phys;
        managerCase(ms, manager, gtt, 0, original, original, "invalid dummy phys");
        controllerCase(cs, controller, gtt, 0, original, original, "invalid dummy phys");
        ++managerCases; ++controllerCases;
    }
    for (auto phys : {0x1000ULL, 0xFFFFF000ULL}) {
        auto ms = m; auto cs = c; ms.dummyPhys = cs.dummyPhys = phys;
        managerCase(ms, manager, gtt, 0, original, phys | 9ULL, "valid physical boundary");
        controllerCase(cs, controller, gtt, 0, original, phys | 9ULL, "valid physical boundary");
        ++managerCases; ++controllerCases;
    }
    for (bool nullOwner : {false, true}) {
        auto ms = m; auto cs = c;
        if (nullOwner) ms.exactManager = cs.exactController = nullptr;
        else ms.exactGttBase = cs.exactGttBase = nullptr;
        managerCase(ms, nullOwner ? nullptr : manager,
                    nullOwner ? static_cast<void *>(gtt) : nullptr,
                    0, original, original, "null target snapshot rejected");
        controllerCase(cs, nullOwner ? nullptr : controller,
                       nullOwner ? static_cast<void *>(gtt) : nullptr,
                       0, original, original, "null target snapshot rejected");
        ++managerCases; ++controllerCases;
    }

    // Boundary pointers are opaque tokens only. No mapping validity is claimed.
    const std::uintptr_t pointerCases[] = {
        1, 7, 8, 0xFFFFFFFFULL, 0x100000000ULL,
        0x7FFFFFFFFFFFFFFFULL, 0x8000000000000000ULL,
        std::numeric_limits<std::uintptr_t>::max() - 7,
        std::numeric_limits<std::uintptr_t>::max()};
    for (auto address : pointerCases) {
        void *token = reinterpret_cast<void *>(address);
        managerCase(m, token, gtt, 0, original, original, "boundary self identity mismatch");
        controllerCase(c, token, gtt, 0, original, original, "boundary self identity mismatch");
        managerCase(m, manager, token, 0, original, original, "boundary base identity mismatch");
        controllerCase(c, controller, token, 0, original, original, "boundary base identity mismatch");
        managerCases += 2; controllerCases += 2;
    }

    // A high-bit-distinct self/base must not alias a target through truncation.
    void *low = reinterpret_cast<void *>(std::uintptr_t{0x1000});
    void *high = reinterpret_cast<void *>(std::uintptr_t{0x100001000ULL});
    Guard::ManagerSnapshot highM{true, true, high, high, 0x1000};
    Guard::HookCaseControllerSnapshot highC{true, true, high, high, 0xFFFFF000};
    managerCase(highM, low, high, 0, original, original, "self high bits retained");
    controllerCase(highC, high, low, 0, original, original, "base high bits retained");
    managerCase(highM, high, high, 0, original, 0x1009, "exact opaque high identities");
    controllerCase(highC, high, high, 0, original, 0xFFFFF009ULL,
                   "exact opaque high identities");
    managerCases += 2; controllerCases += 2;

    // Independent differential oracle: admitted cases use fixed known PTEs;
    // all non-target calls must be bit-for-bit identical to the native input.
    constexpr std::uint64_t iterations = 20000;
    for (std::uint64_t i = 0; i < iterations; ++i) {
        const auto value = random64();
        const auto nonzeroOffset = random64() | 1ULL;
        both(0, value, 0x12345009ULL, 0xABCDE009ULL, "random admitted value");
        both(nonzeroOffset, value, value, value, "random nonzero offset native differential");
        managerCase(m, other, gtt, 0, value, value, "random wrong owner native differential");
        controllerCase(c, controller, other, 0, value, value,
                       "random wrong base native differential");
        ++managerCases; ++controllerCases;
    }
    std::printf("{\"pass\":true,\"checks\":%" PRIu64
                ",\"manager_calls\":%" PRIu64 ",\"controller_calls\":%" PRIu64
                ",\"random_value_iterations\":%" PRIu64
                ",\"original_ABI\":\"void(self,base,uint64_offset,uint64_value)\","
                "\"hardware_io\":false,\"snapshot_publication_tested\":false}\n",
                checks, managerCases, controllerCases, iterations);
}

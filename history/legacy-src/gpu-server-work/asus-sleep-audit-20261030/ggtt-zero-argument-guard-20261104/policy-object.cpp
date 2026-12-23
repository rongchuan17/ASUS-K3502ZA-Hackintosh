#include "GGTTZeroArgumentGuard.hpp"

// Host object for import/disassembly inspection, never loaded into a kernel.
extern "C" void compiledManagerPolicy(
    GGTTZeroArgumentGuard::NativeWrite64 original,
    GGTTZeroArgumentGuard::ManagerSnapshot snapshot,
    void *self, void *base, std::uint64_t offset, std::uint64_t value) {
    GGTTZeroArgumentGuard::managerWrite64(original, snapshot, self, base,
                                         offset, value);
}

extern "C" void compiledHookCaseControllerPolicy(
    GGTTZeroArgumentGuard::NativeWrite64 original,
    GGTTZeroArgumentGuard::HookCaseControllerSnapshot snapshot,
    void *self, void *base, std::uint64_t offset, std::uint64_t value) {
    GGTTZeroArgumentGuard::hookCaseControllerWrite64(original, snapshot, self,
                                                    base, offset, value);
}

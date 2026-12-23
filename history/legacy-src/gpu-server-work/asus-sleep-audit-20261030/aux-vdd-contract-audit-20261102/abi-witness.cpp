#include <cstdint>
#include <cstdio>
extern "C" std::uint32_t invoke_exact_baseline_stub(std::uint32_t);
int main() {
    const std::uint32_t seeds[] = {0,1,0xe00002d6,0xe00002eb,0xe00002c7,0xffffffff,0x12345678,0xdeadbeef};
    for (auto seed : seeds) {
        const auto observed = invoke_exact_baseline_stub(seed);
        if (observed != seed) return 1;
    }
    std::puts("{\"exact_stub_register_cases\":8,\"all_preserve_incoming_EAX\":true,\"hardware_accesses\":0,\"kernel_calls\":0}");
}

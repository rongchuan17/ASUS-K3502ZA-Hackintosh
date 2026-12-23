#include <cassert>
#include <cstdio>
#include <cstdint>
#include "../source/ASUSPciConfigPolicy.hpp"

int main() {
    using ASUSPciConfigPolicy::patchIgpuConfigRead32;

    // 1. Raw ADL-P IGPU (Vendor 0x8086, Device 0x46a6) read at offset 0x00 and unaligned 0x02
    assert(patchIgpuConfigRead32(0x00u, 0x46a68086u, 0x9a49u) == 0x9a498086u);
    assert(patchIgpuConfigRead32(0x02u, 0x46a68086u, 0x9a49u) == 0x9a498086u);

    // 2. Already-spoofed by WhateverGreen (0x9a498086) read at offset 0x00 and 0x02 (exact regression case!)
    assert(patchIgpuConfigRead32(0x00u, 0x9a498086u, 0x9a49u) == 0x9a498086u);
    assert(patchIgpuConfigRead32(0x02u, 0x9a498086u, 0x9a49u) == 0x9a498086u);

    // 3. Upper bits of device-id property ignored (masked to 16 bits)
    assert(patchIgpuConfigRead32(0x02u, 0x46a68086u, 0x12349a49u) == 0x9a498086u);

    // 4. Other TGL device IDs (e.g. 0x9a40)
    assert(patchIgpuConfigRead32(0x02u, 0x46a68086u, 0x9a40u) == 0x9a408086u);

    // 5. Unrelated PCI offsets untouched (Command/Status 0x04, Rev/Class 0x08, Subsys 0x2c, OpRegion 0xfc)
    assert(patchIgpuConfigRead32(0x04u, 0x00100407u, 0x9a49u) == 0x00100407u);
    assert(patchIgpuConfigRead32(0x08u, 0x0300000cu, 0x9a49u) == 0x0300000cu);
    assert(patchIgpuConfigRead32(0x2cu, 0x13221043u, 0x9a49u) == 0x13221043u);
    assert(patchIgpuConfigRead32(0xfcu, 0x77b18018u, 0x9a49u) == 0x77b18018u);

    // 6. Verify AppleIntelTGLGraphicsVADriver whitelist check passes on patched output
    const uint32_t hwCapsDevId = patchIgpuConfigRead32(0x02u, 0x9a498086u, 0x9a49u);
    const bool vaAccepted = (hwCapsDevId == 0x9a408086u || hwCapsDevId == 0x9a498086u ||
                             hwCapsDevId == 0xff208086u || hwCapsDevId == 0xdeafbeefu);
    assert(vaAccepted);

    std::printf("test_pci_config_read32: ALL PASS (0x00 & 0x02 -> 0x%08x)\n", hwCapsDevId);
    return 0;
}

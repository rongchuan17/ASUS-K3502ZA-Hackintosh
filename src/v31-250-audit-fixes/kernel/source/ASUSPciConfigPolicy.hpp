#pragma once
#include <stdint.h>

namespace ASUSPciConfigPolicy {

static constexpr uint8_t kPciConfigVendorIdOffset = 0x00u;
static constexpr uint8_t kPciConfigDeviceIdOffset = 0x02u;

// On x86 PCI, 32-bit config reads (IOPCIDevice::extendedConfigRead32) align down to a
// 4-byte boundary (offset & ~3). Both offset 0x00 (VendorID) and unaligned offset 0x02
// (DeviceID, as called by AppleIntelTGLGraphics IntelAccelerator::probe) return the
// DWORD at 0x00: bits[15:0] = VendorID (0x8086), bits[31:16] = DeviceID.
// Overwriting bits[15:0] on offset 0x02 corrupts 0x9a498086 -> 0x9a499a49 and breaks
// AppleIntelTGLGraphicsVADriver (all AppleGVA H.264/HEVC hardware decode/encode).
static inline uint32_t patchIgpuConfigRead32(uint8_t offset, uint32_t result, uint32_t spoofedDeviceId) {
    if (offset != kPciConfigVendorIdOffset && offset != kPciConfigDeviceIdOffset) {
        return result;
    }
    // Preserve PCI absent/error sentinel (0xFFFFFFFF) instead of fabricating 0x9A49FFFF.
    if (result == UINT32_MAX) {
        return result;
    }
    const uint32_t device = spoofedDeviceId & 0xFFFFu;
    if (device != ((result >> 16) & 0xFFFFu)) {
        return (result & 0xFFFFu) | (device << 16);
    }
    return result;
}

} // namespace ASUSPciConfigPolicy

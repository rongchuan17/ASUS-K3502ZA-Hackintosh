#pragma once
#include <stdint.h>

// ASUS SDC416E/ATNA56AC01-0, measured under Linux i915 in SDR mode.
namespace ASUSAuxBacklight {
constexpr uint32_t MaximumNits = 400;
constexpr uint32_t InputMaximum = 65535;
constexpr uint32_t ModeAddress = 0x344;
constexpr uint32_t LevelAddress = 0x354;
inline bool matchesSink(const uint8_t *id, const uint8_t *caps) {
    return id && caps && id[0] == 0x14 && id[1] == 0x1e &&
        id[2] == 0xc4 && id[3] == 0x01 && caps[0] == 0x01 &&
        caps[1] == 0x77 && caps[2] == 0x01;
}
inline bool makeSDRPlan(uint32_t input, uint8_t mode, uint8_t &nextMode, uint8_t (&level)[4]) {
    // Do not take over HDR operation, or accept an unverified input scale.
    if ((mode & 0x01) || input > InputMaximum) return false;
    uint32_t nits = static_cast<uint32_t>((static_cast<uint64_t>(input) * MaximumNits + InputMaximum / 2) / InputMaximum);
    if (!nits) nits = 1; // Keep the experimental slider's minimum visible; DPMS is separate.
    nextMode = mode | 0x90; // Enable AUX brightness and SDP override, preserving all color bits.
    level[0] = static_cast<uint8_t>(nits);
    level[1] = static_cast<uint8_t>(nits >> 8);
    level[2] = 0; // Same delay/step settings observed in the Linux capture.
    level[3] = 0;
    return true;
}
}

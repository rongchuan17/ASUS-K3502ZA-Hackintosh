#pragma once
#include <stdint.h>

namespace K35Fan {
constexpr uint32_t ManualModeBit = 1u << 16;
constexpr uint32_t ManualFaultBit = 1u << 17;
constexpr uint32_t ManualRPMMask = 0xffff;
constexpr uint32_t MaxManualTemperatureC = 85;
constexpr uint32_t MaxValidTemperatureC = 125;
// Keep the existing output ceiling while validating the firmware handoff.
constexpr uint8_t MaximumDuty = 240;
constexpr uint32_t RPMDeadband = 150;
constexpr uint64_t ManualUpdateIntervalNS = 1800000000ULL;

constexpr uint32_t filterRPM(uint32_t previous, uint32_t current) {
    return previous ? (2 * previous + current + 1) / 3 : current;
}

constexpr uint32_t setManualMode(uint32_t request, bool manual) {
    return manual ? request | ManualModeBit : 0;
}

constexpr uint32_t setManualTarget(uint32_t request, uint32_t rpm) {
    return (request & ManualModeBit) | rpm;
}

constexpr bool supportsManual(uint8_t configuration, uint8_t routing, uint8_t policy,
                              uint8_t outputMode) {
    // EC 0xBD25 rejects a clear 0x0520 bit 7; 0xBD2C accepts a clear
    // 0x9030 bit 7 and rejects a set bit. 0xBD3D checks the fan descriptor.
    return (configuration & 0x88) == 0x80 && (routing & 0xB0) == 0x80 &&
           (policy & 0x80) && !(outputMode & 0x80);
}

constexpr uint8_t AutomaticBit = 0x80;

// BIOS 312 SF_A clears both policy bits before WF_O. The EC's periodic
// routine at 0x9DD7 writes factory PWM if either bit is still set.
constexpr uint8_t manualPolicy(uint8_t policy) {
    return policy & ~AutomaticBit;
}

constexpr uint8_t restorePolicy(uint8_t current, uint8_t original) {
    return manualPolicy(current) | (original & AutomaticBit);
}

constexpr uint8_t nextDuty(uint8_t current, uint8_t floor, uint32_t rpm, uint32_t target) {
    const int error = int(target) - int(rpm);
    if (error >= -int(RPMDeadband) && error <= int(RPMDeadband)) return current;
    int step = error / 300;
    if (step == 0) step = error > 0 ? 1 : -1;
    if (step > 4) step = 4;
    if (step < -4) step = -4;
    const int requested = current + step;
    if (requested < floor) return floor;
    if (requested > MaximumDuty) return MaximumDuty;
    return uint8_t(requested);
}

constexpr uint8_t minimumManualDuty(uint8_t initialDuty) {
    // Permit a bounded reduction from the current automatic duty.
    return initialDuty > 20 ? uint8_t(initialDuty - 20) : initialDuty;
}

constexpr bool manualTemperatureAllowed(uint32_t current, uint32_t initial, bool reduced) {
    return current != 0 && current < MaxManualTemperatureC &&
           (!reduced || current < initial + 5);
}

constexpr bool useFactoryPerformance(uint32_t temperature, uint32_t target,
                                     uint32_t maximum, bool alreadyUsingFactory) {
    return target != 0 && target == maximum &&
           (alreadyUsingFactory ||
            (temperature >= MaxManualTemperatureC && temperature <= MaxValidTemperatureC));
}
}

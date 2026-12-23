#pragma once

#include <stdint.h>

namespace K35Fan {
constexpr uint32_t TachometerDividend = 2155000;
constexpr uint32_t AlternateFanCurveBit = 0x00100000;

// BIOS 312 FANL: the lowest running target in both curves is count 980.
// The top performance-profile targets are counts 317 and 392 respectively.
constexpr uint16_t factoryMinimumRPM() {
    return TachometerDividend / 980;
}

constexpr uint16_t factoryMaximumRPM(uint32_t profileStatus) {
    return TachometerDividend / ((profileStatus & AlternateFanCurveBit) ? 392 : 317);
}

inline void encodeFpe2(uint16_t rpm, uint8_t *data) {
    const uint16_t encoded = uint16_t(rpm * 4);
    data[0] = uint8_t(encoded >> 8);
    data[1] = uint8_t(encoded);
}

inline bool readTachometer(const volatile uint8_t *field, uint32_t &count) {
    for (unsigned attempt = 0; attempt < 3; ++attempt) {
        const uint8_t high = field[1];
        const uint8_t low = field[0];
        if (field[1] == high) {
            count = uint32_t(high) << 8 | low;
            return true;
        }
    }
    return false;
}

inline bool decodeTachometer(uint32_t count, uint32_t &rpm) {
    // IT5571 BIOS 312, EC firmware routine 0xA860. F0TS is written
    // little-endian at 0x03E8. The RPM quotient is also kept at 0x9056.
    if (count >= 0x3fff) return false;
    rpm = count == 0 ? 0 : TachometerDividend / count;
    return rpm <= 0x3fff;  // Maximum integer representable by SMC fpe2.
}
}

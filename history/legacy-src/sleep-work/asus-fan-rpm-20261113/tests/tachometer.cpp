#include "../src/FanTachometer.hpp"
#include "../src/ManualFanPolicy.hpp"
#include <cassert>
#include <cstdio>

int main() {
    const uint8_t sample[] = {0xfe, 0x01};
    uint32_t count = 0, rpm = 0;
    assert(K35Fan::readTachometer(sample, count) && count == 510);
    assert(K35Fan::decodeTachometer(count, rpm) && rpm == 4225);
    assert(K35Fan::decodeTachometer(796, rpm) && rpm == 2707);
    assert(K35Fan::decodeTachometer(6985, rpm) && rpm == 308);
    assert(K35Fan::decodeTachometer(0, rpm) && rpm == 0);
    assert(!K35Fan::decodeTachometer(1, rpm));
    assert(!K35Fan::decodeTachometer(0x3fff, rpm));
    assert(!K35Fan::decodeTachometer(0xffff, rpm));
    assert(K35Fan::factoryMinimumRPM() == 2198);
    assert(K35Fan::factoryMaximumRPM(0x00030000) == 6798);
    assert(K35Fan::factoryMaximumRPM(0x00130002) == 5497);
    uint8_t encoded[2] {};
    K35Fan::encodeFpe2(2198, encoded);
    assert(encoded[0] == 0x22 && encoded[1] == 0x58);
    K35Fan::encodeFpe2(6798, encoded);
    assert(encoded[0] == 0x6a && encoded[1] == 0x38);
    K35Fan::encodeFpe2(5497, encoded);
    assert(encoded[0] == 0x55 && encoded[1] == 0xe4);
    std::puts("14 tachometer, factory range and SMC encoding cases passed");
    using namespace K35Fan;
    assert(supportsManual(0x80, 0x8c, 0x9c, 0x00));
    assert(!supportsManual(0x88, 0x8c, 0x9c, 0x00));
    assert(!supportsManual(0x80, 0x9c, 0x9c, 0x00));
    assert(!supportsManual(0x80, 0x8c, 0x1c, 0x00));
    assert(!supportsManual(0x80, 0x8c, 0x9c, 0x80));
    assert(minimumManualDuty(74) == 54 && minimumManualDuty(15) == 15);
    assert(nextDuty(74, 54, 3000, 4500) == 78);
    assert(nextDuty(74, 54, 4500, 3000) == 70);
    assert(nextDuty(57, 54, 4500, 3000) == 54);
    assert(nextDuty(239, 54, 3000, 4500) == 240);
    assert(nextDuty(240, 54, 6400, 6798) == 240);
    assert(nextDuty(74, 54, 3000, 3150) == 74);
    assert(nextDuty(74, 54, 3000, 3151) == 75);
    assert(filterRPM(0, 4100) == 4100);
    assert(filterRPM(4100, 4700) == 4300);
    assert(setManualMode(ManualFaultBit, false) == 0);
    assert(setManualMode(setManualTarget(0, 5000), true) == (ManualModeBit | 5000));
    assert(setManualTarget(setManualMode(0, true), 5000) == (ManualModeBit | 5000));
    assert(manualTemperatureAllowed(70, 67, true));
    assert(!manualTemperatureAllowed(72, 67, true));
    assert(!manualTemperatureAllowed(85, 67, false));
    assert(!manualTemperatureAllowed(0, 67, false));
    assert(manualPolicy(0x9c) == 0x1c);
    assert(manualPolicy(0x80) == 0);
    assert(manualPolicy(0x23) == 0x23);
    assert(restorePolicy(0x1c, 0x9c) == 0x9c);
    assert(restorePolicy(0x25, 0x80) == 0xa5);
    assert(restorePolicy(0xa5, 0x23) == 0x25);
    assert(!useFactoryPerformance(84, 6798, 6798, false));
    assert(useFactoryPerformance(85, 6798, 6798, false));
    assert(useFactoryPerformance(93, 6798, 6798, false));
    assert(!useFactoryPerformance(93, 5000, 6798, false));
    assert(!useFactoryPerformance(0, 6798, 6798, false));
    assert(!useFactoryPerformance(126, 6798, 6798, false));
    assert(useFactoryPerformance(80, 6798, 6798, true));
    assert(!useFactoryPerformance(80, 5000, 6798, true));
    std::puts("36 manual fan policy cases passed");
}

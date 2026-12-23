#include "GTLive.hpp"
#include <cassert>
void testGtFreqPolicy() {
    using namespace ASUSGtFreqPolicy;
    Config cfg{};
    State st{};
    const uint64_t t0 = 1000000000ULL;

    // Init starts at midFloor (1050 MHz)
    assert(requestedFloor(st, cfg, t0, 100) == 1050u);

    // 1 calm window (200 ms) keeps 1050 (hysteresis = 2)
    assert(requestedFloor(st, cfg, t0 + 210000000ULL, 102) == 1050u);
    // 2nd calm window steps down to 600 MHz
    assert(requestedFloor(st, cfg, t0 + 420000000ULL, 104) == 600u);

    // Burst (> 50 submits inside <= 200 ms) immediately jumps to 1500 MHz
    assert(requestedFloor(st, cfg, t0 + 450000000ULL, 180) == 1500u);

    // Window ending at t0+660ms after burst (180 -> 260 in 210ms = 380/s >= 300/s) -> stays 1500
    assert(requestedFloor(st, cfg, t0 + 660000000ULL, 260) == 1500u);
    // 1st moderate window (190/s) holds 1500 via downHysteresis=2, 2nd moderate window steps to 1050
    assert(requestedFloor(st, cfg, t0 + 870000000ULL, 300) == 1500u);
    assert(requestedFloor(st, cfg, t0 + 1080000000ULL, 340) == 1050u);

    // High rate (>= 300/s) immediately jumps back up to 1500
    assert(requestedFloor(st, cfg, t0 + 1290000000ULL, 440) == 1500u);

    // K2: Heavy low-submit-count workload (e.g., 30 fps game/render with 60% GPU busy time, only 15 submits/s)
    // must boost to 1500 MHz via busyPct / heavyBatchNs!
    State heavySt{};
    uint64_t activeNs = 0ULL;
    assert(requestedFloor(heavySt, cfg, t0, 10, activeNs, 0ULL) == 1050u);
    activeNs += 100000000ULL; // 100ms busy in 210ms = 47% (>= maxBusyPct 35%), only +3 submits (~14/s)
    assert(requestedFloor(heavySt, cfg, t0 + 210000000ULL, 13, activeNs, 0ULL) == 1500u);
    // Single heavy 10ms live batch boosts immediately even at low submit count:
    State liveSt{};
    assert(requestedFloor(liveSt, cfg, t0, 1, 0ULL, 0ULL) == 1050u);
    assert(requestedFloor(liveSt, cfg, t0 + 50000000ULL, 2, 0ULL, 10000000ULL) == 1500u);

    // K2: >1s idle gap with moderate accumulated submits since start must NOT false-trigger instantBurstSubmits!
    State gapSt{};
    assert(requestedFloor(gapSt, cfg, t0, 0, 0ULL, 0ULL) == 1050u);
    assert(requestedFloor(gapSt, cfg, t0 + 2500000000ULL, 80, 0ULL, 0ULL) == 600u);

    // K2: Monotonic floor normalization (minFloorMhz=1200 must never invert mid=1050)
    Config highMin{};
    highMin.minFloorMhz = 1200u;
    State minSt{};
    assert(requestedFloor(minSt, highMin, t0, 10) == 1200u);
    assert(requestedFloor(minSt, highMin, t0 + 210000000ULL, 10) == 1200u);
    assert(requestedFloor(minSt, highMin, t0 + 420000000ULL, 10) == 1200u);

    // MMIO encode checks
    assert(applyFloorToMmioVal(0u, 0u) == 0u);
    assert(applyFloorToMmioVal(0u, 600u) == ((600u * 3u / 50u) << 23));
    const uint32_t alreadyHigh = (90u << 23); // 1500 MHz
    assert(applyFloorToMmioVal(alreadyHigh, 1050u) == alreadyHigh);
    assert(clampMhz(-5) == 0u);
    assert(clampMhz(2000) == 1500u);
}

int main(){testGtFreqPolicy();}

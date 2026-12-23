#include <initializer_list>
#include "../source/ASUSGtFreqPolicy.hpp"
#include <cassert>
#include <cstdio>
// Isolate one engine, no other submissions. Times are simulated, not IORegistry samples.
int main() {
    using namespace ASUSGtFreqPolicy;
    constexpr uint64_t ms=1000000;
    Config cfg{};
    cfg.minFloorMhz=450; cfg.midSubmitsPerSec=240; cfg.maxSubmitsPerSec=600;
    cfg.instantBurstSubmits=120; cfg.minBusyPctForRateMax=8;
    State s{};
    uint64_t start=ms;
    for (unsigned t:{0u,6u,200u,250u,251u,400u,600u,1000u,1300u}) {
        uint64_t now=(t+1ULL)*ms;
        if (start && now-start>250*ms) start=0;
        const auto age=start ? now-start : 0;
        const auto floor=selectAdaptiveFloorMhz(s,cfg,now,0,0,age);
        printf("ms=%u live_ms=%llu busy=%u floor=%u\n",t,(unsigned long long)(age/ms),s.lastBusyPct,floor);
        if(t>=6 && t<=400) assert(floor==1500);
        if(t>=600) assert(!s.lastBusyPct && floor==450);
    }
}

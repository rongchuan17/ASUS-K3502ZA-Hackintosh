#include "../src/NootedGreen/ASUSPMWorkerGate.hpp"
#include <atomic>
#include <cassert>
#include <chrono>
#include <iostream>
#include <thread>
#include <vector>
#include <cstring>

static void trampolineTests() {
    const uint8_t will[] = {0x55,0x48,0x89,0xe5,0x53,0x50,0x48,0x89,0xfb,0x48,0x81,0xc7,0x08,0x0e,0,0};
    const uint8_t did[] = {0x55,0x48,0x89,0xe5,0x53,0x50,0x48,0x89,0xfb,0x31,0xc0,0xc7,0x84,0x83,0x90,0x12,0,0,0,0,0,0};
    for (auto len : {16u, 22u}) for (auto n : {5u, 6u, len}) for (bool absolute : {false, true}) {
        const uint8_t *prefix = len == 16 ? will : did;
        uint8_t buf[64] {}; std::memcpy(buf, prefix, n);
        uintptr_t original = reinterpret_cast<uintptr_t>(buf), native = original + 0x1000;
        if (absolute) {
            buf[n] = 0xff; buf[n+1] = 0x25;
            uint64_t target = native + n; std::memcpy(buf + n + 6, &target, sizeof(target));
        } else {
            buf[n] = 0xe9; int32_t disp = 0x1000 - 5;
            std::memcpy(buf + n + 1, &disp, sizeof(disp));
        }
        assert(ASUSPMGateAudit::verify(original, native, prefix, len) == n);
        assert(ASUSPMGateAudit::verify(original, native + 1, prefix, len) == 0);
        buf[0] ^= 1;
        assert(ASUSPMGateAudit::verify(original, native, prefix, len) == 0);
    }
}

static void drain(ASUSPMWorkerGate &g) {
    auto end = std::chrono::steady_clock::now() + std::chrono::seconds(5);
    while (g.active()) {
        assert(std::chrono::steady_clock::now() < end);
        std::this_thread::yield();
    }
}

int main() {
    trampolineTests();
    ASUSPMWorkerGate g {};
    assert(g.enter());
    assert(g.active() == 1);
    auto before = g.epoch();
    auto e = g.beginSleep();
    assert(e != before && g.active() == 1 && g.closed());
    assert(!g.enter());
    assert(!g.markReady(e, 2)); // start completion during sleep entry is insufficient
    g.leave(); drain(g);
    g.sleepReturned(e);
    g.wakeEntered(e);
    assert(!g.markReady(e, 1)); // DidWake alone must not open admission
    assert(g.closed());
    assert(g.markReady(e, 2));
    assert(!g.closed() && g.enter()); g.leave();

    auto stale = e;
    e = g.beginSleep(); drain(g); g.sleepReturned(e);
    assert(!g.markReady(stale, 2));
    assert(!g.markReady(e, 2)); // reverse ordering: engine before DidWake
    g.wakeEntered(e);
    assert(g.markReady(e, 1));
    e = g.beginSleep(); drain(g); g.sleepReturned(e); g.wakeEntered(e);
    assert(!g.markReady(stale, 1));
    assert(!g.markReady(e, 1));
    assert(g.closed());
    assert(g.markReady(e, 2));

    std::atomic<bool> stop {false};
    std::atomic<unsigned long long> work {0};
    std::vector<std::thread> workers;
    for (int n = 0; n < 4; ++n) workers.emplace_back([&] {
        while (!stop.load()) {
            if (g.enter()) {
                work.fetch_add(1);
                std::this_thread::yield();
                g.leave();
            } else std::this_thread::yield();
        }
    });
    while (work.load() < 1000) std::this_thread::yield();
    for (int cycle = 0; cycle < 1000; ++cycle) {
        e = g.beginSleep(); drain(g);
        auto count = work.load();
        for (int j = 0; j < 10; ++j) std::this_thread::yield();
        assert(g.closed() && g.active() == 0 && work.load() == count);
        assert(!g.enter());
        g.sleepReturned(e); g.wakeEntered(e);
        assert(!g.markReady(e, 1));
        assert(!g.markReady(e - 1, 2));
        assert(g.markReady(e, 2));
    }
    stop.store(true);
    for (auto &t : workers) t.join();
    assert(g.active() == 0);
    std::cout << "PASS: admission/drain, both wake orders, stale generations, "
                 "1000 concurrent close/open cycles; hardware work=" << work.load() << '\n';
}

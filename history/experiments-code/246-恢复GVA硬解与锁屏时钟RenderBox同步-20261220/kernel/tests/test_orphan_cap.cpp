#include "../source/ASUSOrphanPoolCapPolicy.hpp"
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <vector>

struct MockOrphanNode {
    uint64_t bytes;
    uint32_t age;
    bool gpuCompleted;
    bool freed;
};

// Mirrors exact disassembly of IOAccelOrphanedMemoryPool::pruneReusableOrphanedMemory() @ 0x14bb83bc
static void simulate_apple_prune(std::vector<MockOrphanNode> &pool,
                                 uint64_t maxBytes,
                                 uint32_t timeout,
                                 uint32_t gartCollectorAge,
                                 uint64_t &reusableBytes) {
    for (auto &n : pool) {
        if (n.freed) continue;
        if (reusableBytes > maxBytes || (n.age + timeout) < gartCollectorAge) {
            if (n.gpuCompleted) {
                n.freed = true;
                reusableBytes -= n.bytes;
            }
        } else {
            break;
        }
    }
}

int main() {
    using namespace ASUSOrphanPoolCapPolicy;

    // 1. Standard 40 GB RAM SysMemory pool (10 GB cap, 4800 ticks = 20 min) -> capped to 0 bytes / 120 ticks (30s)
    {
        auto d = evaluate(true, false, 10ULL * 1024 * 1024 * 1024, 0x12c0U);
        assert(d.applied);
        assert(d.outMaxBytes == 0ULL);
        assert(d.outTimeoutTicks == 120U);
    }

    // 2. VidMemory pool (~0ULL, 0) -> MUST pass through untouched
    {
        auto d = evaluate(true, false, ~0ULL, 0U);
        assert(!d.applied);
        assert(d.outMaxBytes == ~0ULL);
        assert(d.outTimeoutTicks == 0U);
    }

    // 3. -ngreenorphanreuse (noOrphanActive=false) -> MUST pass through untouched
    {
        auto d = evaluate(false, false, 10ULL * 1024 * 1024 * 1024, 0x12c0U);
        assert(!d.applied);
        assert(d.outMaxBytes == 10ULL * 1024 * 1024 * 1024);
        assert(d.outTimeoutTicks == 0x12c0U);
    }

    // 4. -ngreennoorphancap (capDisabledByArg=true) -> MUST pass through untouched
    {
        auto d = evaluate(true, true, 10ULL * 1024 * 1024 * 1024, 0x12c0U);
        assert(!d.applied);
        assert(d.outMaxBytes == 10ULL * 1024 * 1024 * 1024);
        assert(d.outTimeoutTicks == 0x12c0U);
    }

    // 5. Smaller incoming timeout (< 120) -> preserves smaller value, never increases it
    {
        auto d = evaluate(true, false, 1024ULL * 1024 * 1024, 60U);
        assert(d.applied);
        assert(d.outMaxBytes == 0ULL);
        assert(d.outTimeoutTicks == 60U);
    }

    // 6. Simulate Apple's 60s prune loop: completed 33 MB / 4 MB dead buffers get swept immediately,
    //    while in-flight GPU buffers (gpuCompleted=false) stay safely pinned until next sweep!
    {
        auto d = evaluate(true, false, 10ULL * 1024 * 1024 * 1024, 0x12c0U);
        std::vector<MockOrphanNode> pool;
        uint64_t total = 0;
        for (int i = 0; i < 50; i++) {
            pool.push_back({33ULL * 1024 * 1024, 1000U + (uint32_t)i, i < 48, false});
            total += 33ULL * 1024 * 1024;
        }
        // Sweep 1 at age=1240 (60s later): 48 completed freed, 2 in-flight preserved
        simulate_apple_prune(pool, d.outMaxBytes, d.outTimeoutTicks, 1240U, total);
        assert(total == 2ULL * 33ULL * 1024 * 1024);
        assert(!pool[48].freed && !pool[49].freed);
        // Once in-flight GPU finishes, next sweep frees remaining 2 down to 0
        pool[48].gpuCompleted = true;
        pool[49].gpuCompleted = true;
        simulate_apple_prune(pool, d.outMaxBytes, d.outTimeoutTicks, 1480U, total);
        assert(total == 0ULL);
        assert(pool[48].freed && pool[49].freed);
    }

    std::printf("PASS ASUSOrphanPoolCapPolicy all 6 cases (sysmem capped, vidmem untouched, inflight safe)\n");
    return 0;
}

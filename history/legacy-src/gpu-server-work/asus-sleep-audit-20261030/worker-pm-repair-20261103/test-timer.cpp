#include "PeriodicThreadCall.hpp"
#include <atomic>
#include <cassert>
#include <chrono>
#include <condition_variable>
#include <cstdio>
#include <functional>
#include <future>
#include <mutex>
#include <thread>

using namespace std::chrono_literals;
struct Context;
struct FakeRuntime {
    struct Item {
        std::mutex mutex;
        std::condition_variable changed;
        void (*fn)(void *, void *) = nullptr;
        void *owner = nullptr;
        bool pending = false, running = false, stop = false, allow = false;
        unsigned started = 0, finished = 0;
        std::thread thread;
    };
    using Lock = std::mutex *;
    using Call = Item *;
    bool failLock = false, failAllocate = false;
    std::atomic<bool> mayWait{true}, failFreeOnce{false};
    std::atomic<unsigned> locks{0}, locksFreed{0}, allocations{0}, frees{0}, arms{0}, waits{0};
    std::atomic<unsigned> lastDelay{0};
    Call item = nullptr;
    std::function<void()> afterThunk; // configured before any arm; never mutated in flight
    Lock allocateLock() { if (failLock) return nullptr; ++locks; return new std::mutex; }
    void destroyLock(Lock l) { ++locksFreed; delete l; }
    void acquire(Lock l) { assert(l); l->lock(); }
    void unlock(Lock l) { l->unlock(); }
    Call allocateOnce(void (*fn)(void *, void *), void *owner) {
        if (failAllocate) return nullptr;
        ++allocations;
        item = new Item;
        item->fn = fn; item->owner = owner;
        Call c = item;
        c->thread = std::thread([this, c] {
            std::unique_lock<std::mutex> g(c->mutex);
            for (;;) {
                c->changed.wait(g, [c] { return c->stop || (c->allow && c->pending); });
                if (c->stop) return;
                assert(!c->running); // ONCE: a resubmission cannot overlap this invocation
                c->pending = false; c->running = true; ++c->started;
                g.unlock();
                c->fn(c->owner, nullptr);
                if (afterThunk) afterThunk(); // kernel invocation has NOT finished yet
                g.lock();
                c->running = false; ++c->finished;
                c->changed.notify_all();
            }
        });
        return item;
    }
    void arm(Call c, uint32_t ms) {
        assert(ms > 0 && ms <= 60000);
        lastDelay = ms;
        std::lock_guard<std::mutex> g(c->mutex);
        assert(!c->stop); c->pending = true; ++arms; c->changed.notify_all();
    }
    void cancelWait(Call c) {
        ++waits;
        std::unique_lock<std::mutex> g(c->mutex);
        c->pending = false;
        const unsigned target = c->started;
        // Match ONCE: wait for pre-existing invocation even if a pending
        // reschedule was cancelled. A later rearm is deliberately NOT removed.
        c->changed.wait(g, [c, target] { return c->finished >= target; });
    }
    bool freeCall(Call c) {
        if (failFreeOnce.exchange(false)) return false;
        {
            std::lock_guard<std::mutex> g(c->mutex);
            assert(!c->pending && !c->running);
            c->stop = true; c->changed.notify_all();
        }
        c->thread.join(); delete c; item = nullptr; ++frees; return true;
    }
    uintptr_t currentThread() const { static thread_local unsigned identity; return reinterpret_cast<uintptr_t>(&identity); }
    bool waitAllowed() const { return mayWait.load(); }
    void retain(void *);
    void release(void *);
    void dispatchAllowed(bool yes = true) {
        std::lock_guard<std::mutex> g(item->mutex);
        item->allow = yes; item->changed.notify_all();
    }
    void assertIdle() {
        std::lock_guard<std::mutex> g(item->mutex);
        assert(!item->pending && !item->running);
    }
    void deliverStaleWhilePaused() { item->fn(item->owner, nullptr); }
};
using Timer = PeriodicThreadCall<FakeRuntime>;
struct Context {
    std::atomic<int> refs{0}, retainCalls{0}, releaseCalls{0};
    std::atomic<unsigned> bodies{0}, accesses{0}, concurrent{0}, peak{0};
    std::atomic<bool> hardwareAllowed{true};
    std::mutex mutex;
    std::condition_variable changed;
    bool hold = false, entered = false, releaseBody = false;
    bool finish = false, testSelfWait = false;
    Timer *timer = nullptr;
    std::function<void()> onRelease;
    void waitFor(unsigned count) {
        std::unique_lock<std::mutex> g(mutex);
        assert(changed.wait_for(g, 5s, [&] { return bodies.load() >= count; }));
    }
};
void FakeRuntime::retain(void *p) { auto &c = *static_cast<Context *>(p); ++c.refs; ++c.retainCalls; }
void FakeRuntime::release(void *p) {
    auto &c = *static_cast<Context *>(p);
    assert(c.refs.fetch_sub(1) == 1); ++c.releaseCalls;
    if (c.onRelease) c.onRelease();
}
static bool payload(void *p, const Timer &timer) {
    auto &c = *static_cast<Context *>(p);
    assert(c.refs.load() == 1);
    unsigned active = ++c.concurrent;
    assert(active == 1);
    c.peak = active;
    {
        std::unique_lock<std::mutex> g(c.mutex);
        ++c.bodies; c.entered = true; c.changed.notify_all();
        if (c.hold) assert(c.changed.wait_for(g, 5s, [&] { return c.releaseBody; }));
    }
    if (c.testSelfWait) {
        assert(c.timer && !c.timer->pause() && !c.timer->shutdown());
        assert(timer.enabled());
    }
    // Stand-ins are only user-memory counters. No hardware is accessed.
    for (unsigned i = 0; i != 4; ++i) {
        if (!timer.enabled()) break;
        assert(c.hardwareAllowed.load());
        ++c.accesses;
    }
    --c.concurrent;
    return !c.finish;
}
static void waitForPhase(Timer &w, Timer::Phase phase) {
    const auto end = std::chrono::steady_clock::now()+5s;
    while (w.state() != phase && std::chrono::steady_clock::now() < end) std::this_thread::yield();
    assert(w.state() == phase);
}
static void release(Context &c) { std::lock_guard<std::mutex> g(c.mutex); c.releaseBody = true; c.changed.notify_all(); }
static void assertClean(FakeRuntime &r, Context &c) {
    assert(c.refs == 0 && c.retainCalls == c.releaseCalls);
    assert(r.allocations == r.frees && r.locks == r.locksFreed && !r.item);
}

int main() {
    unsigned scenarios = 0;
    {
        FakeRuntime r; Context c; Timer w(r);
        assert(!w.resume() && !w.pause());
        assert(!w.initialize(nullptr, payload, 50));
        assert(!w.initialize(&c, nullptr, 50));
        assert(!w.initialize(&c, payload, 0));
        assert(!w.initialize(&c, payload, 60001));
        r.failLock = true; assert(!w.initialize(&c, payload, 50)); r.failLock = false;
        r.failAllocate = true; assert(!w.initialize(&c, payload, 50)); r.failAllocate = false;
        assertClean(r, c);
        assert(w.shutdown() && w.shutdown() && !w.initialize(&c, payload, 50));
        ++scenarios;
    }
    {
        FakeRuntime r; Context c; Timer w(r);
        assert(w.initialize(&c, payload, 50));
        assert(!w.initialize(&c, payload, 50));
        assert(w.pause() && w.resume() && !w.resume());
        // Dispatch is frozen: cancellation must remove pending work.
        assert(w.pause()); r.assertIdle(); assert(c.bodies == 0);
        r.deliverStaleWhilePaused(); assert(c.bodies == 0);
        assert(w.shutdown() && w.shutdown()); assertClean(r, c);
        ++scenarios;
    }
    {
        FakeRuntime r; Context c; Timer w(r); c.hold = true;
        assert(w.initialize(&c, payload, 50) && w.resume());
        r.dispatchAllowed(); c.waitFor(1);
        auto paused = std::async(std::launch::async, [&] { return w.pause(); });
        waitForPhase(w, Timer::Closing);
        assert(paused.wait_for(0ms) == std::future_status::timeout);
        release(c); assert(paused.get()); r.assertIdle();
        c.hardwareAllowed = false;
        const auto n = c.accesses.load(); r.deliverStaleWhilePaused(); assert(c.accesses == n);
        assert(w.shutdown()); assertClean(r, c); ++scenarios;
    }
    {
        FakeRuntime r; Context c; Timer w(r);
        std::mutex m; std::condition_variable cv; bool inEpilogue = false, finishEpilogue = false;
        std::atomic<bool> first{true};
        r.afterThunk = [&] {
            if (!first.exchange(false)) return;
            std::unique_lock<std::mutex> g(m); inEpilogue = true; cv.notify_all();
            assert(cv.wait_for(g, 5s, [&] { return finishEpilogue; }));
        };
        assert(w.initialize(&c, payload, 50) && w.resume()); r.dispatchAllowed();
        { std::unique_lock<std::mutex> g(m); assert(cv.wait_for(g, 5s, [&] { return inEpilogue; })); }
        // Our body has returned and already rearmed. cancel_wait must still
        // wait for the full runtime invocation, even though a pending item exists.
        assert(c.concurrent == 0);
        auto paused = std::async(std::launch::async, [&] { return w.pause(); });
        waitForPhase(w, Timer::Closing);
        assert(paused.wait_for(0ms) == std::future_status::timeout);
        { std::lock_guard<std::mutex> g(m); finishEpilogue = true; cv.notify_all(); }
        assert(paused.get()); r.assertIdle(); assert(w.shutdown()); assertClean(r, c);
        ++scenarios;
    }
    {
        FakeRuntime r; Context c; Timer w(r); c.finish = true; c.testSelfWait = true; c.timer = &w;
        assert(w.initialize(&c, payload, 50) && w.resume()); r.dispatchAllowed();
        waitForPhase(w, Timer::Ended);
        assert(!w.resume() && !w.pause());
        assert(w.shutdown()); assert(c.bodies == 1); assertClean(r, c); ++scenarios;
    }
    {
        FakeRuntime r; Context c; Timer w(r);
        assert(w.initialize(&c, payload, 50) && w.resume());
        r.mayWait = false;
        assert(!w.pause() && !w.shutdown() && w.enabled());
        r.mayWait = true; assert(w.pause());
        r.failFreeOnce = true; assert(!w.shutdown());
        assert(w.state() == Timer::Stopping && c.refs == 1 && r.frees == 0);
        assert(!w.resume() && w.shutdown()); assertClean(r, c); ++scenarios;
    }
    unsigned totalBodies = 0, totalAccesses = 0;
    {
        FakeRuntime r; Context c; Timer w(r); c.hold = true;
        c.onRelease = [&] { assert(w.state() == Timer::Stopped && w.shutdown()); };
        assert(w.initialize(&c, payload, 50) && w.resume()); r.dispatchAllowed(); c.waitFor(1);
        auto stopped = std::async(std::launch::async, [&] { return w.shutdown(); });
        waitForPhase(w, Timer::Stopping);
        assert(stopped.wait_for(0ms) == std::future_status::timeout && c.refs == 1 && r.frees == 0);
        release(c); assert(stopped.get()); assertClean(r, c); ++scenarios;
    }
    {
        FakeRuntime r; Context c; Timer w(r);
        assert(w.initialize(&c, payload, 50)); r.dispatchAllowed();
        for (unsigned round = 0; round != 300; ++round) {
            c.hardwareAllowed = true;
            const unsigned before = c.bodies.load();
            assert(w.resume()); c.waitFor(before+2);
            assert(w.pause()); r.assertIdle();
            c.hardwareAllowed = false;
            const auto accesses = c.accesses.load(), bodies = c.bodies.load();
            r.deliverStaleWhilePaused();
            assert(c.accesses == accesses && c.bodies == bodies && c.concurrent == 0);
        }
        assert(r.allocations == 1 && c.retainCalls == 1 && c.peak == 1);
        totalBodies = c.bodies; totalAccesses = c.accesses;
        assert(w.shutdown()); assertClean(r, c); ++scenarios;
    }
    // A group must close every producer before it starts a blocking drain.
    {
        FakeRuntime r1, r2, r3; Context c1, c2, c3; Timer w1(r1), w2(r2), w3(r3);
        c1.hold = c2.hold = c3.hold = true;
        assert(w1.initialize(&c1, payload, 50) && w2.initialize(&c2, payload, 50) && w3.initialize(&c3, payload, 50));
        assert(w1.resume() && w2.resume() && w3.resume());
        r1.dispatchAllowed(); r2.dispatchAllowed(); r3.dispatchAllowed();
        c1.waitFor(1); c2.waitFor(1); c3.waitFor(1);
        assert(w1.beginPause() && w2.beginPause() && w3.beginPause());
        const auto a1 = r1.arms.load(), a2 = r2.arms.load(), a3 = r3.arms.load();
        auto drained = std::async(std::launch::async, [&] {
            return w1.finishPause() && w2.finishPause() && w3.finishPause();
        });
        release(c3); release(c2);
        assert(drained.wait_for(0ms) == std::future_status::timeout);
        release(c1); assert(drained.get());
        r1.assertIdle(); r2.assertIdle(); r3.assertIdle();
        assert(r1.arms == a1 && r2.arms == a2 && r3.arms == a3);
        const auto s1 = w1.snapshot(), s2 = w2.snapshot(), s3 = w3.snapshot();
        assert(s1.phase == Timer::Paused && s2.phase == Timer::Paused && s3.phase == Timer::Paused);
        assert(!s1.inBody && !s2.inBody && !s3.inBody && s1.dispatches == s1.completed);
        assert(w1.shutdown() && w2.shutdown() && w3.shutdown());
        assertClean(r1,c1); assertClean(r2,c2); assertClean(r3,c3); ++scenarios;
    }
    // A terminal body can still be in the kernel invocation epilogue. The
    // two-phase drain must wait and must NOT make a boot-only task resumable.
    {
        FakeRuntime r; Context c; Timer w(r); c.finish = true;
        std::mutex m; std::condition_variable cv; bool epilogue = false, exit = false;
        r.afterThunk = [&] {
            std::unique_lock<std::mutex> g(m); epilogue = true; cv.notify_all();
            assert(cv.wait_for(g, 5s, [&] { return exit; }));
        };
        assert(w.initialize(&c,payload,50) && w.resume()); r.dispatchAllowed();
        { std::unique_lock<std::mutex> g(m); assert(cv.wait_for(g,5s,[&]{return epilogue;})); }
        assert(w.state() == Timer::Ended && w.beginPause());
        auto drained = std::async(std::launch::async,[&]{return w.finishPause();});
        assert(drained.wait_for(0ms) == std::future_status::timeout);
        { std::lock_guard<std::mutex> g(m); exit = true; cv.notify_all(); }
        assert(drained.get() && w.state() == Timer::Ended && !w.resume());
        assert(w.shutdown()); assertClean(r,c); ++scenarios;
    }
    // A body completing while Closing must remain terminal, rather than
    // becoming Paused and being restarted beyond the FBT attempt limit.
    {
        FakeRuntime r; Context c; Timer w(r); c.hold = true; c.finish = true;
        assert(w.initialize(&c,payload,50) && w.resume()); r.dispatchAllowed(); c.waitFor(1);
        assert(w.beginPause() && w.state() == Timer::Closing);
        release(c); assert(w.finishPause());
        assert(w.state() == Timer::Ended && !w.resume() && c.bodies == 1);
        assert(w.shutdown()); assertClean(r,c); ++scenarios;
    }
    // fwIdle must preserve its 5 s first delay and 100 ms subsequent interval.
    {
        FakeRuntime r; Context c; Timer w(r);
        assert(w.initialize(&c,payload,100) && !w.resume(60001));
        assert(w.resume(5000) && r.lastDelay == 5000); r.dispatchAllowed(); c.waitFor(2);
        assert(w.beginPause() && w.finishPause() && r.lastDelay == 100);
        const auto before = w.snapshot();
        r.deliverStaleWhilePaused(); const auto after = w.snapshot();
        assert(after.completed == before.completed && after.rejected == before.rejected+1);
        assert(after.dispatches == after.completed && !after.inBody);
        assert(w.shutdown()); assertClean(r,c); ++scenarios;
    }
    {
        FakeRuntime r; Context c; Timer w(r);
        assert(!w.beginPause() && !w.finishPause());
        assert(w.initialize(&c,payload,50) && w.resume());
        r.mayWait = false; assert(!w.beginPause() && w.enabled());
        r.mayWait = true; assert(w.beginPause() && w.state() == Timer::Closing);
        r.mayWait = false; assert(!w.finishPause() && w.state() == Timer::Closing);
        r.mayWait = true; assert(w.finishPause() && w.shutdown()); assertClean(r,c); ++scenarios;
    }
    std::printf("{\"scenarios\":%u,\"pause_resume_cycles\":300,\"stress_body_calls\":%u,\"user_memory_access_stand_ins\":%u,\"all_passed\":true}\n",
                scenarios, totalBodies, totalAccesses);
}

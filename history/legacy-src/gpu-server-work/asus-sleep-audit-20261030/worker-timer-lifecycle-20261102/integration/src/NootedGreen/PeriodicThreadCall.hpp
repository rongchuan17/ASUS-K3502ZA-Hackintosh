#pragma once
#include <stdint.h>

// Timer ownership only: this class does NOT determine hardware readiness or PM
// ordering. A single sleepable owner must serialize initialize/resume/pause/
// shutdown, outlive the callbacks, and hold no lock needed by the body while
// pausing. Resume is allowed only after the external power contract is ready.
// The Runtime must supply an allocated ONCE call (no overlapping invocations).
template<class Runtime> class PeriodicThreadCall {
public:
    enum Phase : unsigned { New, Paused, Running, Closing, Ended, Stopping, Stopped };
    using Body = bool (*)(void *, const PeriodicThreadCall &);
private:
    Runtime &rt;
    typename Runtime::Lock lock = nullptr;
    typename Runtime::Call call = nullptr;
    void *context = nullptr;
    Body body = nullptr;
    unsigned phase = New;
    uintptr_t bodyThread = 0;
    uint32_t intervalMs = 0;

    void setPhase(Phase p) { __atomic_store_n(&phase, unsigned(p), __ATOMIC_RELEASE); }
    static void dispatch(void *owner, void *) {
        static_cast<PeriodicThreadCall *>(owner)->invoke();
    }
    void invoke() {
        rt.acquire(lock);
        if (state() != Running) { rt.unlock(lock); return; }
        bodyThread = rt.currentThread();
        rt.unlock(lock);

        const bool again = body(context, *this);

        rt.acquire(lock);
        bodyThread = 0;
        if (state() == Running) {
            if (again) rt.arm(call, intervalMs); // same lock as closing admission
            else setPhase(Ended);              // terminal until shutdown
        }
        rt.unlock(lock);
    }
    bool drain(Phase target) {
        // Reject an unsafe wait before closing. This check cannot prove absence
        // of arbitrary driver lock dependencies; that is an integration duty.
        if (!rt.waitAllowed()) return false;
        rt.acquire(lock);
        if (target == Closing && state() != Running && state() != Closing) {
            rt.unlock(lock);
            return false; // a body may have ended between caller's check and lock
        }
        if (bodyThread && bodyThread == rt.currentThread()) {
            rt.unlock(lock);
            return false; // never cancel_wait on this callback's own stack
        }
        setPhase(target);
        rt.unlock(lock);

        // Must be outside our lock: body exit needs that lock. The boolean
        // result is only "pending was cancelled", not drainage success.
        rt.cancelWait(call);

        rt.acquire(lock);
        const bool drained = bodyThread == 0;
        if (drained && target == Closing) setPhase(Paused);
        rt.unlock(lock);
        return drained;
    }
public:
    constexpr explicit PeriodicThreadCall(Runtime &runtime) : rt(runtime) {}
    PeriodicThreadCall(const PeriodicThreadCall &) = delete;
    PeriodicThreadCall &operator=(const PeriodicThreadCall &) = delete;
    // Explicit shutdown is required; no destructor can implicitly block in an
    // unknown kernel context. After shutdown, owner calls must remain serialized.
    Phase state() const { return Phase(__atomic_load_n(&phase, __ATOMIC_ACQUIRE)); }
    bool enabled() const { return state() == Running; }

    bool initialize(void *ctx, Body fn, uint32_t milliseconds) {
        if (state() != New || !ctx || !fn || !milliseconds || milliseconds > 60000) return false;
        auto newLock = rt.allocateLock();
        if (!newLock) return false;
        auto newCall = rt.allocateOnce(dispatch, this);
        if (!newCall) { rt.destroyLock(newLock); return false; }
        lock = newLock; call = newCall; context = ctx; body = fn; intervalMs = milliseconds;
        rt.retain(context); // one owner retain; never transferred per tick
        setPhase(Paused);
        return true;
    }
    bool resume() {
        // This is a scheduling operation, NOT a hardware-ready certificate.
        // The PM integration must prove readiness before calling it.
        if (state() != Paused) return false;
        rt.acquire(lock);
        setPhase(Running);
        rt.arm(call, intervalMs);
        rt.unlock(lock);
        return true;
    }
    bool pause() {
        const auto p = state();
        if (p == Paused) return true;
        if (p != Running && p != Closing) return false;
        return drain(Closing);
    }
    bool shutdown() {
        const auto p = state();
        if (p == Stopped) return true;
        if (p == New) { setPhase(Stopped); return true; }
        if (!drain(Stopping)) return false;
        // Failed free keeps both context retain and call storage alive. Never
        // release the owner after merely observing a zero body counter.
        if (!rt.freeCall(call)) return false;
        call = nullptr;
        void *oldContext = context;
        context = nullptr; body = nullptr;
        auto oldLock = lock;
        lock = nullptr;
        rt.destroyLock(oldLock);
        setPhase(Stopped);
        // Releasing an IOService can run its destructor. Publish the terminal
        // state first so a teardown reentry never touches freed call storage.
        rt.release(oldContext);
        return true;
    }
};

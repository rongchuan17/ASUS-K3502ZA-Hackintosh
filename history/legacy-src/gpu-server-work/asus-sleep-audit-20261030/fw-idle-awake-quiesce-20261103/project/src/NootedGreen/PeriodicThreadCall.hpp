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
    uint64_t dispatches = 0, completed = 0, rearms = 0, rejected = 0;

    void setPhase(Phase p) { __atomic_store_n(&phase, unsigned(p), __ATOMIC_RELEASE); }
    static void dispatch(void *owner, void *) {
        static_cast<PeriodicThreadCall *>(owner)->invoke();
    }
    void invoke() {
        rt.acquire(lock);
        if (state() != Running) { ++rejected; rt.unlock(lock); return; }
        ++dispatches;
        bodyThread = rt.currentThread();
        rt.unlock(lock);

        const bool again = body(context, *this);

        rt.acquire(lock);
        bodyThread = 0;
        ++completed;
        const auto completedPhase = state();
        if (!again && (completedPhase == Running || completedPhase == Closing))
            setPhase(Ended); // terminal completion wins a concurrent pause
        else if (completedPhase == Running) {
            ++rearms; rt.arm(call, intervalMs); // same lock as closing admission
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
        if (drained && target == Closing && state() == Closing) setPhase(Paused);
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
    struct Snapshot {
        Phase phase;
        bool inBody;
        uint64_t dispatches, completed, rearms, rejected;
    };
    // A serialized owner may query outside arbitrary driver/spin locks. This
    // describes software ownership only, not GT/display power readiness.
    Snapshot snapshot() {
        if (state() == New || state() == Stopped) return {state(), false, 0, 0, 0, 0};
        rt.acquire(lock);
        Snapshot result{state(), bodyThread != 0, dispatches, completed, rearms, rejected};
        rt.unlock(lock);
        return result;
    }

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
    bool resume(uint32_t firstDelayMs = 0) {
        // This is a scheduling operation, NOT a hardware-ready certificate.
        // The PM integration must prove readiness before calling it.
        if (state() != Paused || firstDelayMs > 60000) return false;
        rt.acquire(lock);
        setPhase(Running);
        rt.arm(call, firstDelayMs ? firstDelayMs : intervalMs);
        rt.unlock(lock);
        return true;
    }
    bool pause() {
        const auto p = state();
        if (p == Paused) return true;
        if (p != Running && p != Closing) return false;
        return drain(Closing);
    }
    // Two-phase close lets a group close EVERY producer before waiting for any
    // callback. It does not cancel, wait, or acknowledge power management.
    // Like the original API, lifecycle calls require one serialized owner in
    // a sleepable context; this is not an interrupt-safe admission primitive.
    bool beginPause() {
        if (!rt.waitAllowed()) return false;
        const auto p = state();
        if (p == Paused || p == Ended) return true;
        if (p != Running && p != Closing) return false;
        rt.acquire(lock);
        if (bodyThread && bodyThread == rt.currentThread()) { rt.unlock(lock); return false; }
        const auto current = state();
        const bool ok = current == Running || current == Closing || current == Ended;
        if (current == Running) setPhase(Closing);
        rt.unlock(lock);
        return ok;
    }
    bool finishPause() {
        if (!rt.waitAllowed()) return false;
        const auto p = state();
        if (p == Paused) return true;
        if (p != Closing && p != Ended) return false;
        rt.acquire(lock);
        const bool self = bodyThread && bodyThread == rt.currentThread();
        rt.unlock(lock);
        if (self) return false;
        // Ended still needs to wait for the FULL runtime epilogue; a zero body
        // count is not permission to release the call or its IOService retain.
        rt.cancelWait(call);
        rt.acquire(lock);
        const bool drained = bodyThread == 0;
        if (drained && state() == Closing) setPhase(Paused);
        rt.unlock(lock);
        return drained;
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

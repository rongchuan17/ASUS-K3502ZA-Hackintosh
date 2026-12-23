#pragma once
#include <IOKit/IOLocks.h>
#include <IOKit/IOService.h>
#include <kern/thread.h>
#include <kern/thread_call.h>
#include <machine/machine_routines.h>

// Object-only SDK adapter. No registration, kmod entry, MMIO or power action.
struct KernelThreadCallRuntime {
    using Lock = IOLock *;
    using Call = thread_call_t;
    using Function = void (*)(void *, void *);
    Lock allocateLock() { return IOLockAlloc(); }
    void destroyLock(Lock l) { IOLockFree(l); }
    void acquire(Lock l) { IOLockLock(l); }
    void unlock(Lock l) { IOLockUnlock(l); }
    Call allocateOnce(Function fn, void *p) {
        return thread_call_allocate_with_options(fn, p, THREAD_CALL_PRIORITY_HIGH,
                                                THREAD_CALL_OPTIONS_ONCE);
    }
    void arm(Call c, uint32_t ms) {
        uint64_t deadline = 0;
        clock_interval_to_deadline(ms, kMillisecondScale, &deadline);
        (void)thread_call_enter_delayed(c, deadline);
    }
    void cancelWait(Call c) { (void)thread_call_cancel_wait(c); }
    bool freeCall(Call c) { return thread_call_free(c); }
    uintptr_t currentThread() const { return reinterpret_cast<uintptr_t>(current_thread()); }
    bool waitAllowed() const {
        return ml_get_interrupts_enabled() && !ml_at_interrupt_context();
    }
    void retain(void *p) { static_cast<IOService *>(p)->retain(); }
    void release(void *p) { static_cast<IOService *>(p)->release(); }
};

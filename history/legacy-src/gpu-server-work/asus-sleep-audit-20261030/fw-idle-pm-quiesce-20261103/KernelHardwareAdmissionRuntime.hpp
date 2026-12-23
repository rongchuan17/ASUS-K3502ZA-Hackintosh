#pragma once
#include <IOKit/IOLocks.h>
#include <kern/thread.h>
#include <machine/machine_routines.h>
struct KernelHardwareAdmissionRuntime {
    using Lock=IOLock *;
    Lock allocateLock(){return IOLockAlloc();}
    void acquire(Lock l){IOLockLock(l);}
    void unlock(Lock l){IOLockUnlock(l);}
    void wait(Lock l,void *event){IOLockSleep(l,event,THREAD_UNINT);}
    void notify(Lock l,void *event){IOLockWakeup(l,event,false);}
    uintptr_t currentThread(){return reinterpret_cast<uintptr_t>(current_thread());}
    bool waitAllowed(){return ml_get_interrupts_enabled()&&!ml_at_interrupt_context();}
};

#include "WorkerSleepContract.hpp"
static_assert(__atomic_always_lock_free(8,nullptr),"x86_64 64-bit gate atomics must be lock-free");
static_assert(alignof(WorkerSleepContract)>=8,"atomic state alignment");
// Object-only ABI/SDK check. No kmod entry, IOKit callbacks, MMIO, or installer.
static WorkerSleepContract gate;
extern "C" bool workerContractCompileCheck(){
    if(!gate.initialHardwareReady(true))return false;
    auto lease=gate.enter();auto sleep=gate.close();lease.reset();
    if(!gate.acknowledgeDrained(sleep) || !gate.commitSleep(sleep))return false;
    auto wake=gate.beginWake(sleep);
    gate.engineReady(wake);gate.displayReady(wake);return gate.wakeReturned(wake);
}

#include "PeriodicThreadCall.hpp"
#include "KernelThreadCallRuntime.hpp"
static KernelThreadCallRuntime runtime;
static PeriodicThreadCall<KernelThreadCallRuntime> worker{runtime};
static bool noHardwareBody(void *, const PeriodicThreadCall<KernelThreadCallRuntime> &) { return true; }
// Compiled only; never linked or called. In particular, these are not PM hooks.
extern "C" bool timerOwnerCompileInitialize(IOService *service) {
    return worker.initialize(service, noHardwareBody, 50) && worker.resume();
}
extern "C" bool timerOwnerCompilePause() { return worker.pause(); }
extern "C" bool timerOwnerCompileShutdown() { return worker.shutdown(); }

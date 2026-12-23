#include "project/src/NootedGreen/PeriodicThreadCall.hpp"
#include "project/src/NootedGreen/KernelThreadCallRuntime.hpp"

using Timer = PeriodicThreadCall<KernelThreadCallRuntime>;
// Compile/link-import qualification only: this function is never called by a
// kmod entry point and is NOT a real PM or teardown integration.
bool exerciseOwnerAPI(Timer &first, Timer &second, IOService *service,
                      Timer::Body body) {
    if (!first.initialize(service, body, 50) ||
        !second.initialize(service, body, 100)) return false;
    if (!first.resume() || !second.resume(5000)) return false;
    if (!first.beginPause() || !second.beginPause()) return false;
    if (!first.finishPause() || !second.finishPause()) return false;
    auto a = first.snapshot(); auto b = second.snapshot();
    return !a.inBody && !b.inBody && first.shutdown() && second.shutdown();
}

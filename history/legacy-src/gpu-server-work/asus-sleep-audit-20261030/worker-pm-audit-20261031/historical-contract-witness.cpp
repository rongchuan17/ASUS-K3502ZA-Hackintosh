// Historical S4 code, host-only contract witnesses. No kernel or device API.
#include "ASUSPMWorkerGate-HISTORICAL.hpp"
#include <cassert>
#include <cstdio>
int main() {
    {
        ASUSPMWorkerGate g;
        auto e=g.beginSleep();
        assert(g.closed() && !g.active());
        g.sleepReturned(e);
        // A successful engine start before any wake notification can set bit2.
        // Hardware reachability of this ordering is NOT asserted by this test.
        assert(!g.markReady(e,2));
        auto early=__atomic_load_n(&g.ready,__ATOMIC_ACQUIRE);
        assert((early&3)==2);
        g.wakeEntered(e);
        bool reopened=g.markReady(e,1);
        assert(reopened && !g.closed());
        std::puts("OBSERVED: pre-wake engine readiness credit survives into wake; requires external ordering proof.");
    }
    {
        ASUSPMWorkerGate g;
        auto e=g.beginSleep();g.sleepReturned(e);
        // No native wake/engine callbacks are supplied after a cancelled transition.
        // Historical type offers no explicit cancellation restoration operation.
        for(unsigned i=0;i<1000;i++) assert(!g.enter());
        assert(g.closed() && !g.active());
        std::puts("OBSERVED: absent wake callbacks, cancellation cannot reopen workers through existing gate API.");
    }
    {
        ASUSPMWorkerGate g;
        assert(g.enter());auto e=g.beginSleep();
        assert(g.closed() && g.active()==1 && !g.enter());
        g.leave();g.sleepReturned(e);g.wakeEntered(e);
        assert(!g.markReady(e,1));assert(g.markReady(e,2));
        assert(!g.closed());
        std::puts("CONTROL: admission blocks new workers, drains old work, and reopens on supplied valid events.");
    }
}

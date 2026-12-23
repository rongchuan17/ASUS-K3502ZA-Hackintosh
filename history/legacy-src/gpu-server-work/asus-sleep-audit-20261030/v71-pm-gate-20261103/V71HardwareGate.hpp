#pragma once
#include <stdint.h>
#include <stddef.h>

// A permanent, bounded hardware-payload gate. It does not cancel thread calls,
// infer GPU/power readiness, or synchronize native GTT writers. The integration
// owner must establish readiness before opening and close before power/unmap.
// Runtime's kernel lock is IRQ-safe; read32/write32 are direct volatile BAR
// accesses, with no callbacks, virtual calls, waits or allocations. Storage and
// lock deliberately outlive every callback; this class has no implicit teardown.
template<class Runtime> class V71HardwareGate {
public:
    static constexpr uint32_t EmrRcs=0x20b4, EmrBcs=0x220b4, Error=0x40a0;
    static constexpr uint32_t PteLow=0x800000, PteHigh=0x800004, TlbFlush=0x101008;
    static constexpr uint64_t MinimumBytes=uint64_t(PteHigh)+sizeof(uint32_t);
    struct Ticket { uint64_t epoch=0; };
    struct Window {
        volatile uint32_t *bar;
        uint64_t bytes;
        uint64_t dummyPhys;
    };
    enum Outcome : uint32_t { Unavailable, Closed, Stale, Executed };
    struct Report {
        Outcome outcome=Unavailable;
        uint64_t epoch=0;
        uint32_t emrRcs=0,emrBcs=0,error=0,priorLow=0,wantLow=0;
        bool pteChecked=false,repaired=false;
    };
    struct Snapshot {
        bool initialized=false,configured=false,open=false,sealed=false;
        uint64_t epoch=0,runs=0,restores=0,closedSkips=0,staleSkips=0;
        uint64_t closes=0,resumes=0,configurationRejects=0;
    };
private:
    Runtime &rt;
    typename Runtime::Lock lock=nullptr;
    Window window{nullptr,0,0};
    bool configured=false,open=false,closedEver=false,sealed=false;
    uint64_t epoch=1,runs=0,restores=0,closedSkips=0,staleSkips=0;
    uint64_t closes=0,resumes=0,configurationRejects=0;
    static bool valid(Window w) {
        const auto address=reinterpret_cast<uintptr_t>(w.bar);
        // Validate the complete highest register, including uintptr overflow.
        return address && !(address&3) && w.bytes>=MinimumBytes &&
            MinimumBytes-1<=UINTPTR_MAX-address;
    }
public:
    constexpr explicit V71HardwareGate(Runtime &runtime):rt(runtime){}
    V71HardwareGate(const V71HardwareGate &)=delete;
    bool initialize() {
        // Called once by serialized initialization before publishing entrypoints.
        if(lock)return false;
        lock=rt.allocateLock();return lock!=nullptr;
    }
    Ticket configureAndOpen(Window prepared) {
        if(!lock)return {};
        auto flags=rt.acquire(lock);
        // A late boot initializer cannot undo any PM/teardown close.
        if(configured||closedEver||sealed||!valid(prepared)){
            ++configurationRejects;rt.unlock(lock,flags);return {};
        }
        window=prepared;configured=true;open=true;
        Ticket ticket{epoch};rt.unlock(lock,flags);return ticket;
    }
    Ticket capture() {
        if(!lock)return {};
        auto flags=rt.acquire(lock);
        Ticket ticket{open&&!sealed?epoch:0};
        rt.unlock(lock,flags);return ticket;
    }
    Ticket close() {
        if(!lock)return {};
        auto flags=rt.acquire(lock);
        open=false;closedEver=true;++closes;
        // Every close retires the previous authority, including duplicate
        // notifications. A stale wake cannot reopen a newer closure.
        if(epoch==UINT64_MAX)sealed=true;else ++epoch;
        Ticket ticket{sealed?0:epoch};
        rt.unlock(lock,flags);return ticket;
    }
    Ticket openAfterClose(Ticket authority,Window prepared) {
        // This operation only validates software authority. The integration
        // owner must separately prove SAME-EPOCH hardware readiness.
        if(!lock)return {};
        auto flags=rt.acquire(lock);
        if(open||!closedEver||sealed||!authority.epoch||authority.epoch!=epoch||!valid(prepared)){
            ++configurationRejects;rt.unlock(lock,flags);return {};
        }
        window=prepared;configured=true;open=true;++resumes;
        Ticket ticket{epoch};rt.unlock(lock,flags);return ticket;
    }
    Report run(Ticket captured) {
        Report report;
        if(!lock)return report;
        auto flags=rt.acquire(lock);
        report.epoch=epoch;
        if(!open||sealed){
            ++closedSkips;report.outcome=Closed;rt.unlock(lock,flags);return report;
        }
        if(!captured.epoch||captured.epoch!=epoch){
            ++staleSkips;report.outcome=Stale;rt.unlock(lock,flags);return report;
        }
        // Only fixed bounds-validated direct volatile accesses below. These
        // are the original active B366 V74 diagnostic reads and V116 payload.
        ++runs;report.outcome=Executed;
        report.emrRcs=rt.read32(window.bar,EmrRcs);
        report.emrBcs=rt.read32(window.bar,EmrBcs);
        report.error=rt.read32(window.bar,Error);
        if(window.dummyPhys){
            report.pteChecked=true;
            report.wantLow=uint32_t(window.dummyPhys&0xfffff000ULL)|0x9;
            report.priorLow=rt.read32(window.bar,PteLow);
            // Preserve the original low-only comparison. In particular a
            // high-only mismatch does NOT trigger a new kind of correction.
            if(report.priorLow!=report.wantLow){
                const uint32_t wantHigh=uint32_t(window.dummyPhys>>32);
                rt.write32(window.bar,PteLow,report.wantLow);
                rt.write32(window.bar,PteHigh,wantHigh);
                rt.write32(window.bar,TlbFlush,0x1);
                report.repaired=true;++restores;
            }
        }
        rt.unlock(lock,flags);return report;
    }
    Snapshot snapshot() {
        if(!lock)return {};
        auto flags=rt.acquire(lock);
        Snapshot s{true,configured,open,sealed,epoch,runs,restores,closedSkips,staleSkips,
                   closes,resumes,configurationRejects};
        rt.unlock(lock,flags);return s;
    }
};

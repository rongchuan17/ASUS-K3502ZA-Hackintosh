#pragma once
#include "ASUSDirectLrca.hpp"

// Serializes CUSTOM CPU payloads only. Native GTT writers, hardware consumers,
// mapping lifetime and power-domain ownership remain external responsibilities.
// Kernel Runtime lock/fence methods must be bounded, nonblocking and allocation
// free; all mapping, metadata lookup, cache preparation and logs stay outside.
template<class Runtime> class DirectLrcaTransactions {
    Runtime &rt;
    typename Runtime::Lock lock=nullptr;
    bool closed=false;
public:
    constexpr explicit DirectLrcaTransactions(Runtime &r):rt(r){}
    bool initialize(){if(lock||closed)return false;lock=rt.allocateLock();return lock!=nullptr;}
    struct CopyReport {
        ASUSDirectLrca::CopyResult result;
        bool current,present,stable,readback;
    };
    // The action may only transfer cache pointers under the cache lock. It
    // must not allocate, retain/release, call native code or access hardware.
    // All production cache changes use image -> cache lock order so that a
    // cohort cannot retire between copyIf's validation and its last store.
    template<class Action> bool metadata(Action action){
        if(!lock)return false;
        auto token=rt.acquire(lock);
        if(closed){rt.unlock(lock,token);return false;}
        action();rt.unlock(lock,token);return true;
    }
    bool repair(volatile uint32_t *page,uint32_t start,uint32_t ctl){
        if(!lock||!page)return false;
        auto token=rt.acquire(lock);
        const bool changed=!closed && ASUSDirectLrca::repair(page,start,ctl);
        if(changed)rt.storeFence();
        rt.unlock(lock,token);return changed;
    }
    bool repairFromRegisters(volatile uint32_t *page,const volatile uint32_t *start,
                             const volatile uint32_t *ctl){
        if(!lock||!page||!start||!ctl)return false;
        auto token=rt.acquire(lock);
        bool changed=false;
        if(!closed && page[1]==0x00ffffffU){
            const uint32_t ringStart=*start,ringCtl=*ctl;
            changed=ASUSDirectLrca::repair(page,ringStart,ringCtl);
            if(changed)rt.storeFence();
        }
        rt.unlock(lock,token);return changed;
    }
    template<class Validator> CopyReport copyIf(volatile uint32_t *from,volatile uint32_t *to,
                    const volatile uint32_t *pteLo,const volatile uint32_t *pteHi,Validator current){
        CopyReport report{ASUSDirectLrca::Invalid,false,false,false,false};
        if(!lock||!from||!to||!pteLo||!pteHi)return report;
        auto token=rt.acquire(lock);
        if(closed){rt.unlock(lock,token);return report;}
        report.current=current();
        if(!report.current){rt.unlock(lock,token);return report;}
        const uint32_t lo=*pteLo,hi=*pteHi;
        report.present=(lo&1)!=0;
        if(report.present){
            const uint32_t expected=from[1];
            report.result=ASUSDirectLrca::copy(from,to);
            if(report.result==ASUSDirectLrca::Copied){
                rt.storeFence();
                report.readback=to[1]==expected; // uncached aperture read
            }else report.readback=true;
            // Detection only: a native writer can race outside this lock.
            const uint32_t observedLo=*pteLo,observedHi=*pteHi;
            report.stable=lo==observedLo&&hi==observedHi;
        }
        rt.unlock(lock,token);return report;
    }
    CopyReport copy(volatile uint32_t *from,volatile uint32_t *to,
                    const volatile uint32_t *pteLo,const volatile uint32_t *pteHi){
        return copyIf(from,to,pteLo,pteHi,[]{return true;});
    }
    // Serializes with the payload itself, and refuses later payloads. This
    // does not drain metadata lookup, native callers, timers or GPU commands.
    void close(){if(!lock)return;auto token=rt.acquire(lock);closed=true;rt.unlock(lock,token);}
    // External caller must already have stopped all entry points.
    bool destroyQuiesced(){if(!lock)return true;if(!closed)return false;rt.destroyLock(lock);lock=nullptr;return true;}
};

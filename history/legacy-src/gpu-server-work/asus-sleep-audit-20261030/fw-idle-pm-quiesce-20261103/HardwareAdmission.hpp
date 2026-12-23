#pragma once
#include <stdint.h>

// Tracks custom CPU hardware activity, not GPU work or power ownership.
// All entry points and Lease destruction require a sleepable thread holding
// no native spinlock. Only Lease::cancelled is lock-free for ACK polling under
// a native spinlock. Leases are thread-affine and cannot be moved/transferred.
// The owner/runtime/lock outlive all callers; the lock is permanent after stop.
template<class Runtime> class HardwareAdmission {
    Runtime &rt;
    typename Runtime::Lock lock=nullptr;
    uint64_t epoch=1;
    uint32_t active=0;
    bool running=false,closing=false,terminal=false;
    struct Reader { uintptr_t thread=0;uint32_t depth=0; } readers[16];
    bool owns(uintptr_t thread) const {
        for(const auto &r:readers)if(r.thread==thread&&r.depth)return true;
        return false;
    }
    void leave(uintptr_t thread){
        rt.acquire(lock);
        for(auto &r:readers)if(r.thread==thread&&r.depth){
            if(!--r.depth)r.thread=0;
            --active;
            if(!active)rt.notify(lock,this);
            break;
        }
        rt.unlock(lock);
    }
public:
    constexpr explicit HardwareAdmission(Runtime &r):rt(r){}
    HardwareAdmission(const HardwareAdmission &)=delete;
    struct Ticket { uint64_t epoch;bool valid; };
    struct Snapshot { uint64_t epoch;uint32_t active;bool running,closing,terminal; };
    class Lease {
        friend class HardwareAdmission;
        HardwareAdmission *owner=nullptr;
        uintptr_t thread=0;
        uint64_t epoch=0;
        Lease(HardwareAdmission *o,uintptr_t t,uint64_t e):owner(o),thread(t),epoch(e){}
    public:
        Lease()=default;
        Lease(const Lease &)=delete;
        Lease &operator=(const Lease &)=delete;
        Lease(Lease &&)=delete;
        ~Lease(){reset();}
        explicit operator bool()const{return owner&&owner->rt.currentThread()==thread;}
        bool cancelled()const{
            if(!owner||owner->rt.currentThread()!=thread)return true;
            // May be checked while the hardware body holds a native spinlock.
            // Never acquire our sleepable ownership lock from that context.
            auto *o=owner;
            return !__atomic_load_n(&o->running,__ATOMIC_ACQUIRE)||
                __atomic_load_n(&o->epoch,__ATOMIC_ACQUIRE)!=epoch;
        }
        void reset(){if(owner){auto *o=owner;owner=nullptr;o->leave(thread);}}
    };
    bool initialize(){if(lock)return false;lock=rt.allocateLock();return lock!=nullptr;}
    Ticket initialTicket(){return lock?Ticket{1,true}:Ticket{0,false};}
    bool open(Ticket t){
        if(!lock||!t.valid)return false;
        rt.acquire(lock);
        const bool ok=!terminal&&!running&&!closing&&!active&&t.epoch==epoch;
        if(ok)__atomic_store_n(&running,true,__ATOMIC_RELEASE);
        rt.unlock(lock);return ok;
    }
    Lease tryEnter(){
        if(!lock)return Lease{};
        const auto thread=rt.currentThread();if(!thread)return Lease{};
        bool admitted=false;uint64_t admittedEpoch=0;
        rt.acquire(lock);
        if(running&&!terminal&&active!=UINT32_MAX){
            Reader *slot=nullptr;
            for(auto &r:readers)if(r.thread==thread&&r.depth){slot=&r;break;}
            if(!slot)for(auto &r:readers)if(!r.depth){slot=&r;break;}
            if(slot&&slot->depth!=UINT32_MAX){
                slot->thread=thread;++slot->depth;++active;
                admitted=true;admittedEpoch=epoch;
            }
        }
        rt.unlock(lock);
        // C++17 guaranteed prvalue elision keeps the lease non-transferable.
        if(admitted)return Lease(this,thread,admittedEpoch);
        return Lease{};
    }
    // Linearizes closing before waiting. Duplicate/new closes invalidate all
    // prior wake tickets. Native cleanup of already admitted work is allowed
    // until drain succeeds; cancellation alone is not drainage.
    Ticket beginClose(bool stop=false){
        if(!lock)return {0,false};
        rt.acquire(lock);__atomic_store_n(&running,false,__ATOMIC_RELEASE);closing=true;terminal|=stop;
        if(epoch==UINT64_MAX)terminal=true;else __atomic_store_n(&epoch,epoch+1,__ATOMIC_RELEASE);
        Ticket t{epoch,true};rt.unlock(lock);return t;
    }
    bool drain(Ticket t){
        if(!lock||!t.valid||!rt.waitAllowed())return false;
        rt.acquire(lock);
        if(owns(rt.currentThread())){rt.unlock(lock);return false;}
        while(active&&t.epoch==epoch)rt.wait(lock,this);
        const bool ok=t.epoch==epoch&&!active&&closing;
        if(ok)closing=false;
        rt.unlock(lock);return ok;
    }
    Snapshot snapshot(){
        if(!lock)return {0,0,false,false,false};
        rt.acquire(lock);Snapshot s{epoch,active,running,closing,terminal};rt.unlock(lock);return s;
    }
};

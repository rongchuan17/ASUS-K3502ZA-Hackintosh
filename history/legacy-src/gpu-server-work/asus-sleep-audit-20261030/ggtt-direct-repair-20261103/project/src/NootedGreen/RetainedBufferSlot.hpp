#pragma once
#include <stdint.h>

// CPU object lifetime only. This class does not own a GPU power reference or
// authorize MMIO. Runtime retain is nonblocking; release may destroy the object
// and is ALWAYS outside the slot lock. The serialized lifecycle owner must keep
// this slot/runtime alive until all leases and publishers have returned.
template<class Runtime> class RetainedBufferSlot {
    Runtime &rt;
    typename Runtime::Lock lock = nullptr;
    void *buffer = nullptr;
    void *ownerKey = nullptr;
    uint64_t generation = 0;
    bool closed = false;
    bool everInitialized = false;
    uint32_t readers = 0;
    void giveBack(void *p) {
        // Count the destructor as part of the lease, rather than reporting
        // empty while a last release is still touching native object state.
        rt.release(p);
        auto token = rt.acquire(lock);
        --readers;
        rt.unlock(lock, token);
    }
public:
    constexpr explicit RetainedBufferSlot(Runtime &r) : rt(r) {}
    RetainedBufferSlot(const RetainedBufferSlot &) = delete;
    class Lease {
        friend class RetainedBufferSlot;
        RetainedBufferSlot *owner = nullptr;
        void *value = nullptr;
        uint64_t cohort = 0;
    public:
        Lease() = default;
        Lease(const Lease &) = delete;
        Lease &operator=(const Lease &) = delete;
        Lease(Lease &&other) : owner(other.owner), value(other.value), cohort(other.cohort) {
            other.owner = nullptr; other.value = nullptr;
        }
        ~Lease() { reset(); }
        void *get() const { return value; }
        uint64_t ticket() const { return cohort; }
        void reset() {
            if (!owner) return;
            auto *o=owner; auto *p=value;
            owner=nullptr; value=nullptr;
            o->giveBack(p);
        }
    };
    bool initialize() {
        if (everInitialized) return false;
        lock=rt.allocateLock();
        if (lock) everInitialized=true;
        return lock != nullptr;
    }
    struct Exchange { bool accepted; void *retired; };
    // Ownership transfer only. Caller owns one reference before entry. On
    // success that reference belongs to this slot and the returned reference
    // belongs to the caller. On failure ownership is unchanged. These two
    // primitives never call native retain/release, including under an outer
    // image transaction lock.
    Exchange exchangeRetained(void *owned,void *key=nullptr) {
        if (!lock || !owned) return {false,nullptr};
        auto token=rt.acquire(lock);
        if (closed || generation==UINT64_MAX) { rt.unlock(lock,token); return {false,nullptr}; }
        auto *old=buffer; buffer=owned; ownerKey=key; ++generation;
        rt.unlock(lock,token);
        return {true,old};
    }
    void *takeIf(void *expected,void *key=nullptr) {
        if(!lock||!expected)return nullptr;
        auto token=rt.acquire(lock);
        if(buffer!=expected||ownerKey!=key){rt.unlock(lock,token);return nullptr;}
        auto *old=buffer;buffer=nullptr;ownerKey=nullptr;
        if(generation==UINT64_MAX)closed=true;else ++generation;
        rt.unlock(lock,token);return old;
    }
    bool publish(void *borrowed,void *key=nullptr) {
        if (!lock || !borrowed) return false;
        rt.retain(borrowed); // caller owns borrowed while taking this ref
        auto result=exchangeRetained(borrowed,key);
        if(!result.accepted)rt.release(borrowed);
        if(result.retired)rt.release(result.retired);
        return result.accepted;
    }
    bool clearIf(void *expected,void *key=nullptr) {
        auto *old=takeIf(expected,key);
        if(old)rt.release(old);
        return old!=nullptr;
    }
    bool isCurrent(void *expected,uint64_t ticket) {
        if(!lock||!expected||!ticket)return false;
        auto token=rt.acquire(lock);
        bool current=!closed && buffer==expected && generation==ticket;
        rt.unlock(lock,token);return current;
    }
    Lease acquire() {
        Lease lease;
        if (!lock) return lease;
        auto token=rt.acquire(lock);
        if (!closed && buffer && readers != UINT32_MAX) {
            rt.retain(buffer); ++readers;
            lease.owner=this; lease.value=buffer; lease.cohort=generation;
        }
        rt.unlock(lock,token);
        return lease;
    }
    void close() {
        if (!lock) return;
        auto token=rt.acquire(lock);
        closed=true; auto *old=buffer; buffer=nullptr; ownerKey=nullptr;
        rt.unlock(lock,token);
        if (old) rt.release(old);
    }
    uint32_t activeLeases() {
        if (!lock) return 0;
        auto token=rt.acquire(lock); auto n=readers; rt.unlock(lock,token); return n;
    }
    // Only after the caller has stopped all publishers/readers. No automatic
    // reopen, timeout, destructor wait or inference of hardware readiness.
    bool destroyQuiesced() {
        if (!lock) return true;
        auto token=rt.acquire(lock);
        const bool empty=closed && !buffer && !readers;
        rt.unlock(lock,token);
        if (!empty) return false;
        rt.destroyLock(lock); lock=nullptr; return true;
    }
};

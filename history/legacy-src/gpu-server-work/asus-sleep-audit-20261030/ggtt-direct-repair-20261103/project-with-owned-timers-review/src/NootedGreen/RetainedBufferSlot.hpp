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
    public:
        Lease() = default;
        Lease(const Lease &) = delete;
        Lease &operator=(const Lease &) = delete;
        Lease(Lease &&other) : owner(other.owner), value(other.value) {
            other.owner = nullptr; other.value = nullptr;
        }
        ~Lease() { reset(); }
        void *get() const { return value; }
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
    bool publish(void *borrowed) {
        if (!lock || !borrowed) return false;
        rt.retain(borrowed); // caller still owns borrowed while taking this ref
        auto token=rt.acquire(lock);
        if (closed) { rt.unlock(lock,token); rt.release(borrowed); return false; }
        auto *old=buffer; buffer=borrowed;
        rt.unlock(lock,token);
        if (old) rt.release(old);
        return true;
    }
    Lease acquire() {
        Lease lease;
        if (!lock) return lease;
        auto token=rt.acquire(lock);
        if (!closed && buffer && readers != UINT32_MAX) {
            rt.retain(buffer); ++readers;
            lease.owner=this; lease.value=buffer;
        }
        rt.unlock(lock,token);
        return lease;
    }
    void close() {
        if (!lock) return;
        auto token=rt.acquire(lock);
        closed=true; auto *old=buffer; buffer=nullptr;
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

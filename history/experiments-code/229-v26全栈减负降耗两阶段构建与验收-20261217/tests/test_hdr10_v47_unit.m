/* Exhaustive offline unit + concurrency + overflow + hazard-invariant test for v9hdr10sync_v4_7.m */
#include <assert.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>

static void assert_invariants(void) {
    os_unfair_lock_lock(&g_lock);
    uint32_t pc = 0, pe = 0, fc = 0, fh = 0, fl = 0;
    for (HdrNode *n = g_pending_nodes; n; n = n->next) {
        pc++;
        if (n->state.enqueued_queue != NULL) pe++;
    }
    for (HdrNode *n = g_flights; n; n = n->next) {
        fc++;
        if (flight_is_hazard(n)) fh++;
    }
    for (HdrNode *n = g_node_freelist; n; n = n->next) fl++;
    assert(pc == g_pending_count);
    assert(pe == g_pending_enqueued_count);
    assert(fc == g_flight_count);
    assert(fh == g_flight_hazard_count);
    assert(fl == g_node_freelist_count);
    assert(fl <= HDR_FREELIST_MAX);
    os_unfair_lock_unlock(&g_lock);
}

static void test_inline_and_overflow_sids(void) {
    id cb = (id)(uintptr_t)0x1001;
    void *q1 = (void *)(uintptr_t)0x2001;
    // Record 20 unique XQ reads (exceeds HDR_INLINE_XQR=8 -> heap promotion) + duplicates
    for (uint32_t i = 1; i <= 20; i++) {
        record_cb_xq_surface(cb, 100 + i, false);
        record_cb_xq_surface(cb, 100 + i, false);
    }
    // Record 6 HDR writes (exceeds HDR_INLINE_W=4) + 6 XQ writes (exceeds HDR_INLINE_XQW=4)
    for (uint32_t i = 1; i <= 6; i++) {
        record_cb_both_sids(cb, 200 + i, true, 300 + i, true);
    }
    assert_invariants();
    HdrSubmitInfo info = {0};
    assert(take_pending_submit(cb, q1, true, &info));
    assert(info.ticket != 0);
    assert(info.raw_sid == 201);
    assert(!info.was_enqueued);
    assert(!info.has_wait);
    assert_invariants();
    // Verify flight_may_cpu_wait is true
    assert(flight_may_cpu_wait(info.ticket));
    // Complete and recycle (heap arrays must be freed cleanly with ASan 0 leaks)
    complete_flight(info.ticket);
    assert_invariants();
    assert(g_pending_count == 0 && g_flight_count == 0 && g_node_freelist_count == 1);
}

static void test_enqueue_hazard_and_publish(void) {
    id cb1 = (id)(uintptr_t)0x1010;
    id cb2 = (id)(uintptr_t)0x1011;
    void *q1 = (void *)(uintptr_t)0x2010;
    void *q2 = (void *)(uintptr_t)0x2011;

    record_enqueued_cb(cb1, q1);
    record_cb_xq_surface(cb1, 555, true);
    assert_invariants();
    assert(g_pending_enqueued_count == 1);

    // cb2 on q1 commits while cb1 is still pending+enqueued on q1 -> queue_has_hazard_locked must block CPU wait
    record_cb_xq_surface(cb2, 556, true);
    HdrSubmitInfo i2 = {0};
    assert(take_pending_submit(cb2, q1, true, &i2));
    assert_invariants();
    assert(!flight_may_cpu_wait(i2.ticket));

    // cb1 promotes with wake=false -> hazard remains until publish_flight
    HdrSubmitInfo i1 = {0};
    assert(take_pending_submit(cb1, q1, false, &i1));
    assert(i1.was_enqueued);
    assert(g_pending_enqueued_count == 0);
    assert(g_flight_hazard_count == 1);
    assert_invariants();
    assert(!flight_may_cpu_wait(i2.ticket));

    // publish_flight(i1) clears eligible=true, enqueue_pending=false -> hazard drops to 0!
    publish_flight(i1.ticket);
    assert(g_flight_hazard_count == 0);
    assert_invariants();
    assert(flight_may_cpu_wait(i1.ticket));
    assert(flight_may_cpu_wait(i2.ticket));

    // Conflict check from q2 reading 555 must detect RAW conflict with cb1
    id cb3 = (id)(uintptr_t)0x1012;
    record_cb_xq_surface(cb3, 555, false);
    HdrSubmitInfo i3 = {0};
    assert(take_pending_submit(cb3, q2, true, &i3));
    os_unfair_lock_lock(&g_lock);
    uint64_t raw = 0, war = 0;
    assert(flight_conflict_locked(i3.ticket, true, &raw, &war));
    assert(raw == 1 && war == 0);
    os_unfair_lock_unlock(&g_lock);

    // Dealloc cleanup on cb3 + complete cb1, cb2
    cleanup_cb_dealloc((void *)cb3);
    complete_flight(i1.ticket);
    complete_flight(i2.ticket);
    assert_invariants();
    assert(g_flight_count == 0 && g_pending_count == 0 && g_flight_hazard_count == 0);
}

static void test_freelist_cap_and_dealloc(void) {
    void *q = (void *)(uintptr_t)0x2099;
    uint64_t tickets[100];
    for (int i = 0; i < 100; i++) {
        id cb = (id)(uintptr_t)(0x3000 + i);
        record_cb_xq_surface(cb, 700 + (uint32_t)i, true);
        HdrSubmitInfo info = {0};
        assert(take_pending_submit(cb, q, true, &info));
        tickets[i] = info.ticket;
    }
    assert_invariants();
    for (int i = 0; i < 100; i++) complete_flight(tickets[i]);
    assert_invariants();
    assert(g_node_freelist_count == HDR_FREELIST_MAX);
}

typedef struct { uint64_t ticket; int done; } WaitArg;
static void *waiter_thread(void *arg) {
    WaitArg *wa = (WaitArg *)arg;
    wait_flight_conflicts(wa->ticket, true);
    __atomic_store_n(&wa->done, 1, __ATOMIC_RELEASE);
    return NULL;
}

static void test_cross_queue_wakeup_no_lost_wake(void) {
    void *q1 = (void *)(uintptr_t)0x4001;
    void *q2 = (void *)(uintptr_t)0x4002;
    uint64_t timeouts_before = __atomic_load_n(&g_stat_xq_timeouts, __ATOMIC_RELAXED);
    for (int iter = 0; iter < 120; iter++) {
        id cb1 = (id)(uintptr_t)(0x5000 + iter * 2);
        id cb2 = (id)(uintptr_t)(0x5001 + iter * 2);
        record_cb_xq_surface(cb1, 9001, true);
        HdrSubmitInfo i1 = {0};
        assert(take_pending_submit(cb1, q1, true, &i1));

        record_cb_xq_surface(cb2, 9001, false);
        HdrSubmitInfo i2 = {0};
        assert(take_pending_submit(cb2, q2, true, &i2));

        WaitArg wa = { i2.ticket, 0 };
        pthread_t th;
        assert(pthread_create(&th, NULL, waiter_thread, &wa) == 0);
        // Vary delay slightly to stress race between waiter entering wait and signaller completing
        if (iter % 3 == 0) usleep(150);
        complete_flight(i1.ticket);
        pthread_join(th, NULL);
        assert(wa.done == 1);
        complete_flight(i2.ticket);
    }
    uint64_t timeouts_after = __atomic_load_n(&g_stat_xq_timeouts, __ATOMIC_RELAXED);
    assert(timeouts_after == timeouts_before); // ZERO lost wakeups / ZERO 300ms timeouts!
    assert_invariants();
}

int main(void) {
    test_inline_and_overflow_sids();
    test_enqueue_hazard_and_publish();
    test_freelist_cap_and_dealloc();
    test_cross_queue_wakeup_no_lost_wake();
    v9hdr_maybe_refresh_live_flags();
    printf("HDR10_V47_OFFLINE_TESTS_PASS (freelist=%u, timeouts=%llu)\n",
           g_node_freelist_count, (unsigned long long)g_stat_xq_timeouts);
    return 0;
}

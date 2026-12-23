/* Exhaustive offline unit + concurrency + overflow + hazard-invariant + CALayer/CATransaction
 * test suite for v9hdr10sync_v4_8.m (compiled directly with ASan/UBSan and -O2).
 */
#include "../source/v9hdr10sync_v4_8.m"
#import <QuartzCore/QuartzCore.h>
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
    for (uint32_t i = 1; i <= 20; i++) {
        record_cb_xq_surface(cb, 100 + i, false);
        record_cb_xq_surface(cb, 100 + i, false);
    }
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
    assert(flight_may_cpu_wait(info.ticket));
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

    record_cb_xq_surface(cb2, 556, true);
    HdrSubmitInfo i2 = {0};
    assert(take_pending_submit(cb2, q1, true, &i2));
    assert_invariants();
    assert(!flight_may_cpu_wait(i2.ticket));

    HdrSubmitInfo i1 = {0};
    assert(take_pending_submit(cb1, q1, false, &i1));
    assert(i1.was_enqueued);
    assert(g_pending_enqueued_count == 0);
    assert(g_flight_hazard_count == 1);
    assert_invariants();
    assert(!flight_may_cpu_wait(i2.ticket));

    publish_flight(i1.ticket);
    assert(g_flight_hazard_count == 0);
    assert_invariants();
    assert(flight_may_cpu_wait(i1.ticket));
    assert(flight_may_cpu_wait(i2.ticket));

    id cb3 = (id)(uintptr_t)0x1012;
    record_cb_xq_surface(cb3, 555, false);
    HdrSubmitInfo i3 = {0};
    assert(take_pending_submit(cb3, q2, true, &i3));
    os_unfair_lock_lock(&g_lock);
    uint64_t raw = 0, war = 0;
    assert(flight_conflict_locked(i3.ticket, true, &raw, &war));
    assert(raw == 1 && war == 0);
    os_unfair_lock_unlock(&g_lock);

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
        if (iter % 3 == 0) usleep(150);
        complete_flight(i1.ticket);
        pthread_join(th, NULL);
        assert(wa.done == 1);
        complete_flight(i2.ticket);
    }
    uint64_t timeouts_after = __atomic_load_n(&g_stat_xq_timeouts, __ATOMIC_RELAXED);
    assert(timeouts_after == timeouts_before);
    assert_invariants();
}

// --- v4.8 CALayer / CATransaction unit tests ---

typedef struct {
    uint64_t ticket;
    uint32_t delay_us;
} CompleteArg;

static void *delayed_complete_thread(void *arg) {
    CompleteArg *ca = (CompleteArg *)arg;
    if (ca->delay_us) usleep(ca->delay_us);
    complete_flight(ca->ticket);
    return NULL;
}

static void test_calayer_cftype_and_fourcc_safety(void) {
    g_iosurface_type_id = IOSurfaceGetTypeID();
    assert(g_iosurface_type_id != 0);
    assert(calayer_iosurface_sid(nil) == 0u);
    @autoreleasepool {
        NSObject *obj = [[NSObject alloc] init];
        assert(calayer_iosurface_sid(obj) == 0u);
        assert(calayer_iosurface_sid(@(42)) == 0u);
        assert(calayer_iosurface_sid(@"hello") == 0u);
        assert(calayer_iosurface_sid([NSNull null]) == 0u);
        assert(calayer_iosurface_sid(@{@"a": @1}) == 0u);
        [obj release];
    }
    // Verify 'RGBA' FourCC was added alongside 'BGRA'/'RGhA'/'AR24'
    assert(is_xq_iosurf_fourcc(0x52474241u /* 'RGBA' */));
    assert(is_xq_iosurf_fourcc(0x42475241u /* 'BGRA' */));
    assert(is_xq_iosurf_fourcc(0x52476841u /* 'RGhA' */));
    assert(is_xq_iosurf_fourcc(0x41523234u /* 'AR24' */));
}

static void test_calayer_explicit_nested_tx_and_flush(void) {
    void *q1 = (void *)(uintptr_t)0x6001;
    id cb1 = (id)(uintptr_t)0x6101;
    uint32_t sid1 = 0xAA01u;
    uint32_t sid_unrelated = 0xAA99u;

    record_cb_xq_surface(cb1, sid1, true);
    HdrSubmitInfo i1 = {0};
    assert(take_pending_submit(cb1, q1, true, &i1));

    // Unrelated SID must NOT block even while sid1 is in flight
    uint64_t waits_before = __atomic_load_n(&g_stat_calayer_waits, __ATOMIC_RELAXED);
    wait_calayer_sids(&sid_unrelated, 1u, false, "unit-unrelated");
    assert(__atomic_load_n(&g_stat_calayer_waits, __ATOMIC_RELAXED) == waits_before);

    // Explicit nested transaction: setContents inside begin..begin..commit must NOT wait until outer commit
    t_tx_depth = 0;
    t_tx_sid_count = 0;
    t_tx_overflow = false;

    [CATransaction begin];
    assert(t_tx_depth == 1);
    record_or_sync_calayer_sid(sid1, "setContents");
    record_or_sync_calayer_sid(sid1, "setContents"); // dedup
    assert(t_tx_sid_count == 1 && t_tx_sids[0] == sid1);
    assert(__atomic_load_n(&g_stat_calayer_waits, __ATOMIC_RELAXED) == waits_before);

    [CATransaction begin];
    assert(t_tx_depth == 2);
    record_or_sync_calayer_sid(sid_unrelated, "setContents");
    assert(t_tx_sid_count == 2);
    [CATransaction commit]; // inner commit: must NOT block yet!
    assert(t_tx_depth == 1);
    assert(t_tx_sid_count == 2);
    assert(__atomic_load_n(&g_stat_calayer_waits, __ATOMIC_RELAXED) == waits_before);

    // Spawn completer thread and execute outer commit -> must wait and wake cleanly
    CompleteArg ca = { i1.ticket, 2000 };
    pthread_t th;
    assert(pthread_create(&th, NULL, delayed_complete_thread, &ca) == 0);
    [CATransaction commit];
    pthread_join(th, NULL);

    assert(t_tx_depth == 0);
    assert(t_tx_sid_count == 0);
    assert(__atomic_load_n(&g_stat_calayer_waits, __ATOMIC_RELAXED) == waits_before + 1);
    assert(__atomic_load_n(&g_stat_calayer_timeouts, __ATOMIC_RELAXED) == 0);
    assert(g_flight_count == 0);

    // Test mid-transaction [CATransaction flush]
    id cb2 = (id)(uintptr_t)0x6102;
    uint32_t sid2 = 0xAA02u;
    record_cb_xq_surface(cb2, sid2, true);
    HdrSubmitInfo i2 = {0};
    assert(take_pending_submit(cb2, q1, true, &i2));

    [CATransaction begin];
    record_or_sync_calayer_sid(sid2, "setContents");
    CompleteArg ca2 = { i2.ticket, 1500 };
    assert(pthread_create(&th, NULL, delayed_complete_thread, &ca2) == 0);
    [CATransaction flush];
    pthread_join(th, NULL);
    assert(t_tx_depth == 1);
    assert(t_tx_sid_count == 0);
    assert(__atomic_load_n(&g_stat_calayer_waits, __ATOMIC_RELAXED) == waits_before + 2);
    assert(__atomic_load_n(&g_stat_calayer_timeouts, __ATOMIC_RELAXED) == 0);
    [CATransaction commit];
    assert(t_tx_depth == 0);
    assert_invariants();
}

static void test_calayer_implicit_and_overflow(void) {
    void *q1 = (void *)(uintptr_t)0x6201;

    // 1. Implicit (t_tx_depth == 0) waits immediately
    id cb1 = (id)(uintptr_t)0x6211;
    uint32_t sid1 = 0xBB01u;
    record_cb_xq_surface(cb1, sid1, true);
    HdrSubmitInfo i1 = {0};
    assert(take_pending_submit(cb1, q1, true, &i1));
    uint64_t waits_before = __atomic_load_n(&g_stat_calayer_waits, __ATOMIC_RELAXED);

    CompleteArg ca1 = { i1.ticket, 1500 };
    pthread_t th;
    assert(pthread_create(&th, NULL, delayed_complete_thread, &ca1) == 0);
    record_or_sync_calayer_sid(sid1, "setContents-implicit");
    pthread_join(th, NULL);
    assert(__atomic_load_n(&g_stat_calayer_waits, __ATOMIC_RELAXED) == waits_before + 1);
    assert(__atomic_load_n(&g_stat_calayer_timeouts, __ATOMIC_RELAXED) == 0);

    // 2. Overflow (> CALAYER_TX_MAX_SIDS = 32 distinct SIDs in one tx)
    id cb2 = (id)(uintptr_t)0x6212;
    uint32_t sid_in_flight = 0xBB99u;
    record_cb_xq_surface(cb2, sid_in_flight, true);
    HdrSubmitInfo i2 = {0};
    assert(take_pending_submit(cb2, q1, true, &i2));

    [CATransaction begin];
    for (uint32_t k = 1; k <= CALAYER_TX_MAX_SIDS + 5; k++) {
        record_or_sync_calayer_sid(0xCC00u + k, "setContents-ov");
    }
    assert(t_tx_overflow == true);
    CompleteArg ca2 = { i2.ticket, 1500 };
    assert(pthread_create(&th, NULL, delayed_complete_thread, &ca2) == 0);
    [CATransaction commit];
    pthread_join(th, NULL);
    assert(t_tx_overflow == false);
    assert(__atomic_load_n(&g_stat_calayer_waits, __ATOMIC_RELAXED) == waits_before + 2);
    assert(__atomic_load_n(&g_stat_calayer_timeouts, __ATOMIC_RELAXED) == 0);
    assert_invariants();
}

static void test_calayer_hazard_skip_deadlock_safety(void) {
    void *q1 = (void *)(uintptr_t)0x6301;
    uint64_t skips_before = __atomic_load_n(&g_stat_calayer_skips, __ATOMIC_RELAXED);
    uint64_t timeouts_before = __atomic_load_n(&g_stat_calayer_timeouts, __ATOMIC_RELAXED);

    // Case A: CB with encodeWaitForEvent (has_event_wait == true) must be skipped immediately
    id cb_ev = (id)(uintptr_t)0x6311;
    uint32_t sid_ev = 0xDD01u;
    note_event_wait_cb(cb_ev);
    record_cb_xq_surface(cb_ev, sid_ev, true);
    HdrSubmitInfo i_ev = {0};
    assert(take_pending_submit(cb_ev, q1, true, &i_ev));
    assert(i_ev.has_wait);

    uint64_t t0 = uptime_ns();
    wait_calayer_sids(&sid_ev, 1u, false, "unit-ev-hazard");
    uint64_t elapsed_ms = (uptime_ns() - t0) / 1000000ull;
    assert(elapsed_ms < 50); // Must NOT wait 300ms!
    assert(__atomic_load_n(&g_stat_calayer_skips, __ATOMIC_RELAXED) == skips_before + 1);
    assert(__atomic_load_n(&g_stat_calayer_timeouts, __ATOMIC_RELAXED) == timeouts_before);

    // Case B: Another non-hazard CB on the SAME queue q1 must ALSO be skipped while cb_ev hazard is live
    id cb_peer = (id)(uintptr_t)0x6312;
    uint32_t sid_peer = 0xDD02u;
    record_cb_xq_surface(cb_peer, sid_peer, true);
    HdrSubmitInfo i_peer = {0};
    assert(take_pending_submit(cb_peer, q1, true, &i_peer));

    t0 = uptime_ns();
    wait_calayer_sids(&sid_peer, 1u, false, "unit-queue-hazard");
    elapsed_ms = (uptime_ns() - t0) / 1000000ull;
    assert(elapsed_ms < 50);
    assert(__atomic_load_n(&g_stat_calayer_skips, __ATOMIC_RELAXED) == skips_before + 2);
    assert(__atomic_load_n(&g_stat_calayer_timeouts, __ATOMIC_RELAXED) == timeouts_before);

    complete_flight(i_ev.ticket);
    complete_flight(i_peer.ticket);
    assert_invariants();
}

static void test_calayer_killswitch_and_compositor_orthogonality(void) {
    // Normal mode: both enabled
    g_is_system_compositor = 0;
    __atomic_store_n(&g_live_disabled, 0, __ATOMIC_RELAXED);
    __atomic_store_n(&g_xq_live_disabled, 0, __ATOMIC_RELAXED);
    __atomic_store_n(&g_calayer_live_disabled, 0, __ATOMIC_RELAXED);
    assert(!is_xq_live_disabled_cached());
    assert(!is_calayer_live_disabled_cached());
    assert(!is_iosurf_track_disabled_cached());

    // Disable CALayer only -> XQ and tracking remain active
    __atomic_store_n(&g_calayer_live_disabled, 1, __ATOMIC_RELAXED);
    assert(!is_xq_live_disabled_cached());
    assert(is_calayer_live_disabled_cached());
    assert(!is_iosurf_track_disabled_cached());

    // Disable XQ only -> CALayer and tracking remain active
    __atomic_store_n(&g_calayer_live_disabled, 0, __ATOMIC_RELAXED);
    __atomic_store_n(&g_xq_live_disabled, 1, __ATOMIC_RELAXED);
    assert(is_xq_live_disabled_cached());
    assert(!is_calayer_live_disabled_cached());
    assert(!is_iosurf_track_disabled_cached());

    // Disable both -> tracking disabled
    __atomic_store_n(&g_calayer_live_disabled, 1, __ATOMIC_RELAXED);
    assert(is_iosurf_track_disabled_cached());

    // System compositor (WindowServer) -> all disabled
    __atomic_store_n(&g_xq_live_disabled, 0, __ATOMIC_RELAXED);
    __atomic_store_n(&g_calayer_live_disabled, 0, __ATOMIC_RELAXED);
    g_is_system_compositor = 1;
    assert(is_xq_live_disabled_cached());
    assert(is_calayer_live_disabled_cached());
    assert(is_iosurf_track_disabled_cached());
    g_is_system_compositor = 0;
}

typedef struct { uint32_t sid; int done; } CalayerWaitArg;
static void *calayer_waiter_thread(void *arg) {
    CalayerWaitArg *wa = (CalayerWaitArg *)arg;
    wait_calayer_sids(&wa->sid, 1u, false, "stress");
    __atomic_store_n(&wa->done, 1, __ATOMIC_RELEASE);
    return NULL;
}

static void test_calayer_wakeup_stress_200_iters(void) {
    void *q1 = (void *)(uintptr_t)0x7001;
    uint64_t timeouts_before = __atomic_load_n(&g_stat_calayer_timeouts, __ATOMIC_RELAXED);
    for (int iter = 0; iter < 200; iter++) {
        id cb1 = (id)(uintptr_t)(0x7100 + iter);
        uint32_t sid = 0xE000u + (uint32_t)(iter & 7);
        record_cb_xq_surface(cb1, sid, true);
        HdrSubmitInfo i1 = {0};
        assert(take_pending_submit(cb1, q1, true, &i1));

        CalayerWaitArg wa = { sid, 0 };
        pthread_t th;
        assert(pthread_create(&th, NULL, calayer_waiter_thread, &wa) == 0);
        if (iter % 3 == 0) usleep(100);
        complete_flight(i1.ticket);
        pthread_join(th, NULL);
        assert(wa.done == 1);
    }
    assert(__atomic_load_n(&g_stat_calayer_timeouts, __ATOMIC_RELAXED) == timeouts_before);
    assert_invariants();
}

static void test_real_quartzcore_hooks(void) {
    try_install_calayer_sync();
    int installed = 0;
    uint64_t waits = 0, tos = 0, skips = 0;
    v9hdr10sync_get_calayer_stats(&waits, &tos, &skips, &installed);
    assert(installed == 1);
    assert(g_orig_calayer_setContents != NULL);
    assert(g_orig_catx_begin != NULL);
    assert(g_orig_catx_commit != NULL);
    assert(g_orig_catx_flush != NULL);

    @autoreleasepool {
        [CATransaction begin];
        CALayer *layer = [CALayer layer];
        layer.contents = nil;
        layer.contents = @"non-iosurface-object";
        if ([layer respondsToSelector:@selector(setContentsChanged)]) {
            [layer performSelector:@selector(setContentsChanged)];
        }
        [CATransaction commit];
    }
    assert(t_tx_depth == 0);
    assert(t_in_calayer_sync == 0);
}

int main(void) {
    test_real_quartzcore_hooks();
    test_inline_and_overflow_sids();
    test_enqueue_hazard_and_publish();
    test_freelist_cap_and_dealloc();
    test_cross_queue_wakeup_no_lost_wake();
    test_calayer_cftype_and_fourcc_safety();
    test_calayer_explicit_nested_tx_and_flush();
    test_calayer_implicit_and_overflow();
    test_calayer_hazard_skip_deadlock_safety();
    test_calayer_killswitch_and_compositor_orthogonality();
    test_calayer_wakeup_stress_200_iters();
    v9hdr_maybe_refresh_live_flags();
    uint64_t cw = 0, ct = 0, cs = 0;
    int ci = 0;
    v9hdr10sync_get_calayer_stats(&cw, &ct, &cs, &ci);
    printf("HDR10_V48_OFFLINE_TESTS_PASS (freelist=%u, xq_timeouts=%llu, calayer_installed=%d, calayer_waits=%llu, calayer_skips=%llu, calayer_timeouts=%llu)\n",
           g_node_freelist_count, (unsigned long long)g_stat_xq_timeouts,
           ci, (unsigned long long)cw, (unsigned long long)cs, (unsigned long long)ct);
    return 0;
}

/* Exhaustive offline unit + concurrency + overflow + hazard-invariant + CALayer/CATransaction
 * + v4.9 (CGIOSurfaceContext / waitUntilScheduled / presentDrawable / CAMetalDrawable)
 * test suite for v9hdr10sync_v4_9.m (compiled with -O2, ASan+UBSan, and TSan).
 */
#include "../source/v9hdr10sync_v4_10.m"
#import <QuartzCore/QuartzCore.h>
#include <assert.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>

// --- Mock ObjC classes for deterministic offline testing of v4.9 Metal hooks ---

static int g_mock_dr_deallocs = 0;

@interface V49MockQueue : NSObject {
    NSString *_lbl;
}
- (NSString *)label;
- (void)setLabel:(NSString *)lbl;
@end
@implementation V49MockQueue
- (NSString *)label { return _lbl; }
- (void)setLabel:(NSString *)lbl {
    if (_lbl != lbl) {
        [_lbl release];
        _lbl = [lbl copy];
    }
}
- (void)dealloc {
    [_lbl release];
    [super dealloc];
}
@end

@interface V49MockDrawable : NSObject {
    uint32_t _sid;
    int _presentCalls;
    int _presentAtCalls;
    int _presentMinCalls;
    int _presentOptsCalls;
    int _directSyncCheck;
}
- (instancetype)initWithSid:(uint32_t)sid;
- (uint32_t)surfaceID;
- (void)present;
- (void)presentAtTime:(double)t;
- (void)presentAfterMinimumDuration:(double)d;
- (void)presentWithOptions:(id)opts;
- (int)presentCalls;
- (int)presentAtCalls;
- (int)presentMinCalls;
- (int)presentOptsCalls;
@end
@implementation V49MockDrawable
- (instancetype)initWithSid:(uint32_t)sid {
    self = [super init];
    if (self) { _sid = sid; }
    return self;
}
- (uint32_t)surfaceID { return _sid; }
- (void)present {
    sync_cametal_drawable_if_direct(self, "mock.present");
    _presentCalls++;
}
- (void)presentAtTime:(double)t { (void)t; _presentAtCalls++; }
- (void)presentAfterMinimumDuration:(double)d { (void)d; _presentMinCalls++; }
- (void)presentWithOptions:(id)opts { (void)opts; _presentOptsCalls++; }
- (int)presentCalls { return _presentCalls; }
- (int)presentAtCalls { return _presentAtCalls; }
- (int)presentMinCalls { return _presentMinCalls; }
- (int)presentOptsCalls { return _presentOptsCalls; }
- (void)dealloc {
    __atomic_fetch_add(&g_mock_dr_deallocs, 1, __ATOMIC_RELAXED);
    [super dealloc];
}
@end

@interface V49MockCB : NSObject {
    @public
    V49MockQueue *_q;
    NSMutableArray *_schedHandlers;
    NSMutableArray *_compHandlers;
    int _commitCalls;
    int _waitSchedCalls;
    int _waitCompCalls;
    uint8_t _wakeOnCommit;
}
- (instancetype)initWithQueue:(V49MockQueue *)q wake:(uint8_t)wake;
- (id)commandQueue;
- (void)addScheduledHandler:(void (^)(id<MTLCommandBuffer>))blk;
- (void)addCompletedHandler:(void (^)(id<MTLCommandBuffer>))blk;
- (void)waitUntilScheduled;
- (void)waitUntilCompleted;
- (void)commit;
- (void)presentDrawable:(id)dr;
- (void)presentDrawable:(id)dr atTime:(double)t;
- (void)presentDrawable:(id)dr afterMinimumDuration:(double)d;
- (void)presentDrawable:(id)dr options:(id)opts;
- (void)fireScheduled;
- (void)fireCompleted;
@end
@implementation V49MockCB
- (instancetype)initWithQueue:(V49MockQueue *)q wake:(uint8_t)wake {
    self = [super init];
    if (self) {
        _q = [q retain];
        _schedHandlers = [[NSMutableArray alloc] init];
        _compHandlers  = [[NSMutableArray alloc] init];
        _wakeOnCommit  = wake;
    }
    return self;
}
- (id)commandQueue { return _q; }
- (void)addScheduledHandler:(void (^)(id<MTLCommandBuffer>))blk {
    if (blk) {
        id c = [blk copy];
        [_schedHandlers addObject:c];
        [c release];
    }
}
- (void)addCompletedHandler:(void (^)(id<MTLCommandBuffer>))blk {
    if (blk) {
        id c = [blk copy];
        [_compHandlers addObject:c];
        [c release];
    }
}
- (void)waitUntilScheduled { _waitSchedCalls++; }
- (void)waitUntilCompleted { _waitCompCalls++; }
- (void)commit { _commitCalls++; }
- (void)presentDrawable:(id)dr {
    // Mirrors Apple _MTLCommandBuffer -presentDrawable: calling presentDrawable:options:
    [self presentDrawable:dr options:nil];
}
- (void)presentDrawable:(id)dr atTime:(double)t {
    [self addScheduledHandler:^(id<MTLCommandBuffer> cb) {
        (void)cb;
        [dr presentAtTime:t];
    }];
}
- (void)presentDrawable:(id)dr afterMinimumDuration:(double)d {
    [self addScheduledHandler:^(id<MTLCommandBuffer> cb) {
        (void)cb;
        [dr presentAfterMinimumDuration:d];
    }];
}
- (void)presentDrawable:(id)dr options:(id)opts {
    [self addScheduledHandler:^(id<MTLCommandBuffer> cb) {
        (void)cb;
        if (opts) [dr presentWithOptions:opts];
        else [dr present];
    }];
}
- (void)fireScheduled {
    NSArray *arr = [_schedHandlers copy];
    [_schedHandlers removeAllObjects];
    for (id b in arr) {
        ((void (^)(id<MTLCommandBuffer>))b)((id<MTLCommandBuffer>)self);
    }
    [arr release];
}
- (void)fireCompleted {
    NSArray *arr = [_compHandlers copy];
    [_compHandlers removeAllObjects];
    for (id b in arr) {
        ((void (^)(id<MTLCommandBuffer>))b)((id<MTLCommandBuffer>)self);
    }
    [arr release];
}
- (void)dealloc {
    [_schedHandlers release];
    [_compHandlers release];
    [_q release];
    [super dealloc];
}
@end

static void mock_native_commit(id self, SEL _cmd) { (void)_cmd; ((V49MockCB *)self)->_commitCalls++; }
static void mock_native_waitSched(id self, SEL _cmd) { (void)_cmd; ((V49MockCB *)self)->_waitSchedCalls++; }
static void mock_native_addSched(id self, SEL _cmd, id blk) {
    (void)_cmd;
    if (blk) {
        id c = [blk copy];
        [((V49MockCB *)self)->_schedHandlers addObject:c];
        [c release];
    }
}
static void mock_native_present(id self, SEL _cmd, id dr) {
    (void)_cmd;
    // Simulates Apple's _MTLCommandBuffer -presentDrawable: invoking [self presentDrawable:dr options:nil]
    hook_cb_presentDrawableOptions(self, @selector(presentDrawable:options:), dr, nil);
}
static void mock_native_presentAt(id self, SEL _cmd, id dr, double t) {
    (void)_cmd;
    hook_cb_addScheduledHandler(self, @selector(addScheduledHandler:), ^(id<MTLCommandBuffer> cb) {
        (void)cb; [dr presentAtTime:t];
    });
}
static void mock_native_presentMin(id self, SEL _cmd, id dr, double d) {
    (void)_cmd;
    hook_cb_addScheduledHandler(self, @selector(addScheduledHandler:), ^(id<MTLCommandBuffer> cb) {
        (void)cb; [dr presentAfterMinimumDuration:d];
    });
}
static void mock_native_presentOpts(id self, SEL _cmd, id dr, id opts) {
    (void)_cmd;
    hook_cb_addScheduledHandler(self, @selector(addScheduledHandler:), ^(id<MTLCommandBuffer> cb) {
        (void)cb;
        if (opts) [dr presentWithOptions:opts];
        else [dr present];
    });
}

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

// --- Inherited v4.8 core tests ---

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
    assert(info.xq_write_sid == 301);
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
    assert(__atomic_load_n(&g_stat_xq_timeouts, __ATOMIC_RELAXED) == timeouts_before);
    assert_invariants();
}

typedef struct { uint64_t ticket; uint32_t delay_us; } CompleteArg;
static void *delayed_complete_thread(void *arg) {
    CompleteArg *ca = (CompleteArg *)arg;
    if (ca->delay_us) usleep(ca->delay_us);
    complete_flight(ca->ticket);
    return NULL;
}

static void test_calayer_cftype_and_v49_fourcc_safety(void) {
    g_iosurface_type_id = IOSurfaceGetTypeID();
    assert(g_iosurface_type_id != 0);
    assert(calayer_iosurface_sid(nil) == 0u);
    @autoreleasepool {
        NSObject *obj = [[NSObject alloc] init];
        assert(calayer_iosurface_sid(obj) == 0u);
        assert(calayer_iosurface_sid(@(42)) == 0u);
        assert(calayer_iosurface_sid(@"hello") == 0u);
        [obj release];
    }
    assert(is_xq_iosurf_fourcc(0x52474241u /* 'RGBA' */));
    assert(is_xq_iosurf_fourcc(0x42475241u /* 'BGRA' */));
    assert(is_xq_iosurf_fourcc(0x42475258u /* 'BGRX' */));
    assert(is_xq_iosurf_fourcc(0x52474258u /* 'RGBX' */));
    assert(is_xq_iosurf_fourcc(0x58523234u /* 'XR24' */));
    assert(is_xq_iosurf_fourcc(0x42473130u /* 'BG10' */));
    assert(is_xq_iosurf_fourcc(0x62363461u /* 'b64a' */));
    assert(is_xq_iosurf_fourcc(0x41524742u /* 'ARGB' */));
    assert(is_xq_iosurf_fourcc(0x41424752u /* 'ABGR' */));
    assert(!is_xq_iosurf_fourcc(0xdeadbeefu));
}

static void test_calayer_explicit_nested_tx_and_flush(void) {
    void *q1 = (void *)(uintptr_t)0x6001;
    id cb1 = (id)(uintptr_t)0x6101;
    uint32_t sid1 = 0xAA01u, sid_unrelated = 0xAA99u;

    record_cb_xq_surface(cb1, sid1, true);
    HdrSubmitInfo i1 = {0};
    assert(take_pending_submit(cb1, q1, true, &i1));

    uint64_t waits_before = __atomic_load_n(&g_stat_calayer_waits, __ATOMIC_RELAXED);
    wait_calayer_sids(&sid_unrelated, 1u, false, "unit-unrelated");
    assert(__atomic_load_n(&g_stat_calayer_waits, __ATOMIC_RELAXED) == waits_before);

    t_tx_depth = 0; t_tx_sid_count = 0; t_tx_overflow = false;
    [CATransaction begin];
    record_or_sync_calayer_sid(sid1, "setContents");
    record_or_sync_calayer_sid(sid1, "setContents");
    assert(t_tx_sid_count == 1 && t_tx_sids[0] == sid1);
    [CATransaction begin];
    record_or_sync_calayer_sid(sid_unrelated, "setContents");
    [CATransaction commit];
    assert(t_tx_depth == 1);

    CompleteArg ca = { i1.ticket, 1500 };
    pthread_t th;
    assert(pthread_create(&th, NULL, delayed_complete_thread, &ca) == 0);
    [CATransaction commit];
    pthread_join(th, NULL);
    assert(t_tx_depth == 0 && t_tx_sid_count == 0);
    assert(__atomic_load_n(&g_stat_calayer_waits, __ATOMIC_RELAXED) == waits_before + 1);
    assert(__atomic_load_n(&g_stat_calayer_timeouts, __ATOMIC_RELAXED) == 0);
    assert_invariants();
}

// --- New v4.9 unit tests ---

static void test_v49_ca_queue_cache_and_eviction(void) {
    g_sel_label = @selector(label);
    @autoreleasepool {
        V49MockQueue *qCA = [[V49MockQueue alloc] init];
        [qCA setLabel:@"com.apple.coreanimation.CGIOSurfaceContext"];
        V49MockQueue *qCA2 = [[V49MockQueue alloc] init];
        [qCA2 setLabel:@"com.apple.coreanimation.command-queue"];
        V49MockQueue *qApp = [[V49MockQueue alloc] init];
        [qApp setLabel:@"com.apple.WebKit.ANGLE"];
        V49MockQueue *qNil = [[V49MockQueue alloc] init];

        V49MockQueue *qRB = [[V49MockQueue alloc] init];
        [qRB setLabel:@"RenderBox"];
        V49MockQueue *qRB2 = [[V49MockQueue alloc] init];
        [qRB2 setLabel:@"com.apple.RenderBox.worker"];

        assert(classify_iosurf_sync_queue((void *)qCA) == 2u);
        assert(classify_iosurf_sync_queue((void *)qCA) == 2u);  // cache hit
        assert(classify_iosurf_sync_queue((void *)qCA2) == 2u);
        assert(classify_iosurf_sync_queue((void *)qRB) == 3u);
        assert(classify_iosurf_sync_queue((void *)qRB) == 3u);  // cache hit
        assert(classify_iosurf_sync_queue((void *)qRB2) == 3u);
        assert(classify_iosurf_sync_queue((void *)qApp) == 1u);
        assert(classify_iosurf_sync_queue((void *)qNil) == 1u);

        // Dynamic relabel via ca_queue_store_kind (as hook_q_setLabel does)
        [qNil setLabel:@"com.apple.coreanimation.CGMetalContext"];
        ca_queue_store_kind((void *)qNil, classify_sync_queue_label([qNil label]));
        assert(classify_iosurf_sync_queue((void *)qNil) == 2u);
        [qNil setLabel:@"RenderBox"];
        ca_queue_store_kind((void *)qNil, classify_sync_queue_label([qNil label]));
        assert(classify_iosurf_sync_queue((void *)qNil) == 3u);

        // Overflow > CA_QUEUE_CACHE_MAX (64) entries cleanly
        for (uintptr_t k = 1; k <= 90; k++) {
            ca_queue_store_kind((void *)(0x90000 + k * 8), (uint8_t)(1u + (k % 3u)));
        }
        assert(g_ca_q_cache_count == CA_QUEUE_CACHE_MAX);

        // Evict
        ca_queue_evict((void *)qCA);
        ca_queue_evict((void *)qCA2);
        ca_queue_evict((void *)qRB);
        ca_queue_evict((void *)qRB2);
        ca_queue_evict((void *)qApp);
        ca_queue_evict((void *)qNil);
        for (uintptr_t k = 1; k <= 90; k++) ca_queue_evict((void *)(0x90000 + k * 8));
        assert(g_ca_q_cache_count == 0);

        [qCA release]; [qCA2 release]; [qRB release]; [qRB2 release]; [qApp release]; [qNil release];
    }
}

static void test_v49_cgiosurf_commit_and_hazard_skip(void) {
    // Wire Metal selectors & mock original IMPs
    g_sel_label              = @selector(label);
    g_sel_commandQueue       = @selector(commandQueue);
    g_sel_waitUntilCompleted = @selector(waitUntilCompleted);
    g_sel_addCompletedHandler = @selector(addCompletedHandler:);
    g_orig_cb_commit         = mock_native_commit;
    Ivar iv = class_getInstanceVariable([V49MockCB class], "_wakeOnCommit");
    assert(iv != NULL);
    g_ivar_wakeOnCommit = ivar_getOffset(iv);

    uint64_t cg_w0 = __atomic_load_n(&g_stat_cgiosurf_waits, __ATOMIC_RELAXED);
    uint64_t cg_s0 = __atomic_load_n(&g_stat_cgiosurf_skips, __ATOMIC_RELAXED);
    uint64_t raw0  = __atomic_load_n(&g_stat_raw_waits, __ATOMIC_RELAXED);

    @autoreleasepool {
        V49MockQueue *qCA  = [[V49MockQueue alloc] init];
        [qCA setLabel:@"com.apple.coreanimation.CGIOSurfaceContext"];
        V49MockQueue *qApp = [[V49MockQueue alloc] init];
        [qApp setLabel:@"app.custom.queue"];

        // 1. CA queue + BGRA IOSurface write -> MUST call waitUntilCompleted!
        V49MockCB *cb1 = [[V49MockCB alloc] initWithQueue:qCA wake:1];
        record_cb_xq_surface(cb1, 0xF001u, true);
        hook_cb_commit(cb1, @selector(commit));
        assert(cb1->_commitCalls == 1);
        assert(cb1->_waitCompCalls == 1);
        assert(__atomic_load_n(&g_stat_cgiosurf_waits, __ATOMIC_RELAXED) == cg_w0 + 1);
        [cb1 fireCompleted];
        [cb1 release];

        // 2. Non-CA queue + BGRA IOSurface write -> MUST NOT call waitUntilCompleted in commit!
        V49MockCB *cb2 = [[V49MockCB alloc] initWithQueue:qApp wake:1];
        record_cb_xq_surface(cb2, 0xF002u, true);
        hook_cb_commit(cb2, @selector(commit));
        assert(cb2->_commitCalls == 1);
        assert(cb2->_waitCompCalls == 0);
        assert(__atomic_load_n(&g_stat_cgiosurf_waits, __ATOMIC_RELAXED) == cg_w0 + 1);
        [cb2 fireCompleted];
        [cb2 release];

        // 3. CA queue + read-only IOSurface (no write) -> MUST NOT wait!
        V49MockCB *cb3 = [[V49MockCB alloc] initWithQueue:qCA wake:1];
        record_cb_xq_surface(cb3, 0xF003u, false);
        hook_cb_commit(cb3, @selector(commit));
        assert(cb3->_waitCompCalls == 0);
        assert(__atomic_load_n(&g_stat_cgiosurf_waits, __ATOMIC_RELAXED) == cg_w0 + 1);
        [cb3 fireCompleted];
        [cb3 release];

        // 4. CA queue + HDR10 write -> waits ONCE via HDR10 raw_wait, MUST NOT double-wait!
        V49MockCB *cb4 = [[V49MockCB alloc] initWithQueue:qCA wake:1];
        record_cb_both_sids(cb4, 0xF004u, true, 0xF004u, true);
        hook_cb_commit(cb4, @selector(commit));
        assert(cb4->_waitCompCalls == 1);
        assert(__atomic_load_n(&g_stat_raw_waits, __ATOMIC_RELAXED) == raw0 + 1);
        assert(__atomic_load_n(&g_stat_cgiosurf_waits, __ATOMIC_RELAXED) == cg_w0 + 1);
        [cb4 fireCompleted];
        [cb4 release];

        // 5. CA queue + encodeWaitForEvent hazard -> MUST skip (no deadlock!)
        V49MockCB *cb5 = [[V49MockCB alloc] initWithQueue:qCA wake:1];
        note_event_wait_cb(cb5);
        record_cb_xq_surface(cb5, 0xF005u, true);
        hook_cb_commit(cb5, @selector(commit));
        assert(cb5->_waitCompCalls == 0);
        assert(__atomic_load_n(&g_stat_cgiosurf_skips, __ATOMIC_RELAXED) == cg_s0 + 1);
        [cb5 fireCompleted];
        [cb5 release];

        // 6. CA queue + wake==0 (commitAndWaitUntilSubmitted deferred path) -> waits in finish_commit_and_wait!
        V49MockCB *cb6 = [[V49MockCB alloc] initWithQueue:qCA wake:0];
        record_cb_xq_surface(cb6, 0xF006u, true);
        DeferredSubmitAction act = {0};
        t_deferred_action = &act;
        hook_cb_commit(cb6, @selector(commit));
        t_deferred_action = NULL;
        assert(cb6->_waitCompCalls == 0);
        assert(act.cg_wait_cb == cb6 && act.cg_wait_sid == 0xF006u);
        finish_commit_and_wait(cb6, YES, &act, "commitAndWaitUntilSubmitted");
        assert(cb6->_waitCompCalls == 1);
        assert(__atomic_load_n(&g_stat_cgiosurf_waits, __ATOMIC_RELAXED) == cg_w0 + 2);
        [cb6 fireCompleted];
        [cb6 release];

        ca_queue_evict((void *)qCA);
        ca_queue_evict((void *)qApp);
        [qCA release];
        [qApp release];

        // --- v4.10 RenderBox queue tests ---
        uint64_t rb_w0 = __atomic_load_n(&g_stat_renderbox_waits, __ATOMIC_RELAXED);
        uint64_t rb_s0 = __atomic_load_n(&g_stat_renderbox_skips, __ATOMIC_RELAXED);
        uint64_t cg_w_snap = __atomic_load_n(&g_stat_cgiosurf_waits, __ATOMIC_RELAXED);
        V49MockQueue *qRB = [[V49MockQueue alloc] init];
        [qRB setLabel:@"RenderBox"];

        // 7. RenderBox queue + 'l10r'/IOSurface write -> waits and increments renderbox_waits (NOT cgiosurf_waits!)
        V49MockCB *cbRB1 = [[V49MockCB alloc] initWithQueue:qRB wake:1];
        record_cb_xq_surface(cbRB1, 0xF101u, true);
        hook_cb_commit(cbRB1, @selector(commit));
        assert(cbRB1->_waitCompCalls == 1);
        assert(__atomic_load_n(&g_stat_renderbox_waits, __ATOMIC_RELAXED) == rb_w0 + 1);
        assert(__atomic_load_n(&g_stat_cgiosurf_waits, __ATOMIC_RELAXED) == cg_w_snap);
        [cbRB1 fireCompleted];
        [cbRB1 release];

        // 8. RenderBox queue + encodeWaitForEvent hazard -> skipped cleanly (zero deadlock!)
        V49MockCB *cbRB2 = [[V49MockCB alloc] initWithQueue:qRB wake:1];
        note_event_wait_cb(cbRB2);
        record_cb_xq_surface(cbRB2, 0xF102u, true);
        hook_cb_commit(cbRB2, @selector(commit));
        assert(cbRB2->_waitCompCalls == 0);
        assert(__atomic_load_n(&g_stat_renderbox_skips, __ATOMIC_RELAXED) == rb_s0 + 1);
        [cbRB2 fireCompleted];
        [cbRB2 release];

        // 9. RenderBox queue + wake==0 deferred commitAndWaitUntilSubmitted -> waits cleanly!
        V49MockCB *cbRB3 = [[V49MockCB alloc] initWithQueue:qRB wake:0];
        record_cb_xq_surface(cbRB3, 0xF103u, true);
        DeferredSubmitAction actRB = {0};
        t_deferred_action = &actRB;
        hook_cb_commit(cbRB3, @selector(commit));
        t_deferred_action = NULL;
        assert(cbRB3->_waitCompCalls == 0);
        assert(actRB.cg_wait_cb == cbRB3 && actRB.cg_wait_sid == 0xF103u && actRB.cg_wait_is_rb == 1u);
        finish_commit_and_wait(cbRB3, YES, &actRB, "commitAndWaitUntilSubmitted");
        assert(cbRB3->_waitCompCalls == 1);
        assert(__atomic_load_n(&g_stat_renderbox_waits, __ATOMIC_RELAXED) == rb_w0 + 2);
        [cbRB3 fireCompleted];
        [cbRB3 release];

        // 10. RenderBox kill-switch disables RenderBox while leaving CGIOSurfaceContext untouched
        __atomic_store_n(&g_renderbox_live_disabled, 1, __ATOMIC_RELAXED);
        V49MockCB *cbRB4 = [[V49MockCB alloc] initWithQueue:qRB wake:1];
        record_cb_xq_surface(cbRB4, 0xF104u, true);
        hook_cb_commit(cbRB4, @selector(commit));
        assert(cbRB4->_waitCompCalls == 0);
        assert(__atomic_load_n(&g_stat_renderbox_waits, __ATOMIC_RELAXED) == rb_w0 + 2);
        [cbRB4 fireCompleted];
        [cbRB4 release];
        __atomic_store_n(&g_renderbox_live_disabled, 0, __ATOMIC_RELAXED);

        ca_queue_evict((void *)qRB);
        [qRB release];
    }
    assert_invariants();
}

static void test_v49_wait_until_scheduled_upgrade_and_hazard(void) {
    g_orig_cb_waitUntilScheduled = mock_native_waitSched;
    uint64_t up0 = __atomic_load_n(&g_stat_sched_upgrades, __ATOMIC_RELAXED);
    uint64_t sk0 = __atomic_load_n(&g_stat_sched_skips, __ATOMIC_RELAXED);

    @autoreleasepool {
        V49MockQueue *qApp = [[V49MockQueue alloc] init];
        [qApp setLabel:@"ANGLE.Metal"];

        // 1. Non-IOSurface CB -> native waitUntilScheduled
        V49MockCB *cb0 = [[V49MockCB alloc] initWithQueue:qApp wake:1];
        hook_cb_waitUntilScheduled(cb0, @selector(waitUntilScheduled));
        assert(cb0->_waitSchedCalls == 1 && cb0->_waitCompCalls == 0);
        [cb0 release];

        // 2. IOSurface-writing CB -> upgraded to waitUntilCompleted!
        V49MockCB *cb1 = [[V49MockCB alloc] initWithQueue:qApp wake:1];
        record_cb_xq_surface(cb1, 0xF101u, true);
        hook_cb_commit(cb1, @selector(commit));
        assert(cb1->_waitCompCalls == 0);
        hook_cb_waitUntilScheduled(cb1, @selector(waitUntilScheduled));
        assert(cb1->_waitSchedCalls == 0 && cb1->_waitCompCalls == 1);
        assert(__atomic_load_n(&g_stat_sched_upgrades, __ATOMIC_RELAXED) == up0 + 1);
        [cb1 fireCompleted];
        [cb1 release];

        // 3. IOSurface-writing CB with encodeWaitForEvent hazard -> skips upgrade (no deadlock!)
        V49MockCB *cb2 = [[V49MockCB alloc] initWithQueue:qApp wake:1];
        note_event_wait_cb(cb2);
        record_cb_xq_surface(cb2, 0xF102u, true);
        hook_cb_commit(cb2, @selector(commit));
        hook_cb_waitUntilScheduled(cb2, @selector(waitUntilScheduled));
        assert(cb2->_waitSchedCalls == 1 && cb2->_waitCompCalls == 0);
        assert(__atomic_load_n(&g_stat_sched_skips, __ATOMIC_RELAXED) == sk0 + 1);
        [cb2 fireCompleted];
        [cb2 release];

        ca_queue_evict((void *)qApp);
        [qApp release];
    }
    assert_invariants();
}

static void test_v49_present_drawable_redirect_and_memory_safety(void) {
    g_orig_cb_addScheduledHandler    = mock_native_addSched;
    g_orig_cb_presentDrawable        = mock_native_present;
    g_orig_cb_presentDrawableAtTime  = mock_native_presentAt;
    g_orig_cb_presentDrawableMinDur  = mock_native_presentMin;
    g_orig_cb_presentDrawableOptions = mock_native_presentOpts;
    g_sel_dr_surfaceID               = @selector(surfaceID);

    uint64_t def0 = __atomic_load_n(&g_stat_present_deferred, __ATOMIC_RELAXED);
    uint64_t dir0 = __atomic_load_n(&g_stat_present_direct_waits, __ATOMIC_RELAXED);
    int deallocs0 = __atomic_load_n(&g_mock_dr_deallocs, __ATOMIC_RELAXED);

    @autoreleasepool {
        V49MockQueue *q = [[V49MockQueue alloc] init];

        // 1. presentDrawable: redirects to addCompletedHandler; user addScheduledHandler is untouched!
        V49MockCB *cb1 = [[V49MockCB alloc] initWithQueue:q wake:1];
        V49MockDrawable *dr1 = [[V49MockDrawable alloc] initWithSid:0xF201u];
        __block int userSchedBefore = 0, userSchedAfter = 0;

        hook_cb_addScheduledHandler(cb1, @selector(addScheduledHandler:), ^(id<MTLCommandBuffer> c) { (void)c; userSchedBefore++; });
        record_cb_xq_surface(cb1, 0xF201u, true);
        hook_cb_presentDrawable(cb1, @selector(presentDrawable:), dr1);
        hook_cb_addScheduledHandler(cb1, @selector(addScheduledHandler:), ^(id<MTLCommandBuffer> c) { (void)c; userSchedAfter++; });
        hook_cb_commit(cb1, @selector(commit));

        assert(__atomic_load_n(&g_stat_present_deferred, __ATOMIC_RELAXED) == def0 + 1);
        assert(t_intercept_present_sched == 0 && t_intercept_present_cb == NULL);

        // Fire scheduled -> user handlers run, drawable MUST NOT be presented yet!
        [cb1 fireScheduled];
        assert(userSchedBefore == 1 && userSchedAfter == 1);
        assert([dr1 presentCalls] == 0);

        // Fire completed -> appleBlock runs FIRST (while ticket still in g_flights!) -> MUST NOT self-deadlock!
        [cb1 fireCompleted];
        assert([dr1 presentCalls] == 1);
        assert(__atomic_load_n(&g_stat_present_direct_waits, __ATOMIC_RELAXED) == dir0);
        assert(t_in_completed_present == 0);
        [dr1 release];
        [cb1 release];

        // 2. Test presentDrawable:atTime:, afterMinimumDuration:, options:
        V49MockCB *cb2 = [[V49MockCB alloc] initWithQueue:q wake:1];
        V49MockDrawable *dr2 = [[V49MockDrawable alloc] initWithSid:0xF202u];
        hook_cb_presentDrawableAtTime(cb2, @selector(presentDrawable:atTime:), dr2, 123.45);
        hook_cb_presentDrawableMinDur(cb2, @selector(presentDrawable:afterMinimumDuration:), dr2, 0.008);
        hook_cb_presentDrawableOptions(cb2, @selector(presentDrawable:options:), dr2, @{@"mode": @1});
        assert(__atomic_load_n(&g_stat_present_deferred, __ATOMIC_RELAXED) == def0 + 4);
        [cb2 fireScheduled];
        assert([dr2 presentAtCalls] == 0 && [dr2 presentMinCalls] == 0 && [dr2 presentOptsCalls] == 0);
        [cb2 fireCompleted];
        assert([dr2 presentAtCalls] == 1 && [dr2 presentMinCalls] == 1 && [dr2 presentOptsCalls] == 1);
        [dr2 release];
        [cb2 release];

        // 3. Discarded (never committed) CB with presentDrawable -> zero leak!
        V49MockCB *cbDrop = [[V49MockCB alloc] initWithQueue:q wake:1];
        V49MockDrawable *drDrop = [[V49MockDrawable alloc] initWithSid:0xF203u];
        hook_cb_presentDrawable(cbDrop, @selector(presentDrawable:), drDrop);
        [drDrop release];
        [cbDrop release]; // must release drDrop via block dispose!

        // 4. Direct [dr present] on app thread while write is in-flight -> waits & wakes cleanly!
        V49MockCB *cbDir = [[V49MockCB alloc] initWithQueue:q wake:1];
        V49MockDrawable *drDir = [[V49MockDrawable alloc] initWithSid:0xF204u];
        record_cb_xq_surface(cbDir, 0xF204u, true);
        HdrSubmitInfo info = {0};
        assert(take_pending_submit(cbDir, (void *)q, true, &info));
        CompleteArg ca = { info.ticket, 1500 };
        pthread_t th;
        assert(pthread_create(&th, NULL, delayed_complete_thread, &ca) == 0);
        [drDir present];
        pthread_join(th, NULL);
        assert([drDir presentCalls] == 1);
        assert(__atomic_load_n(&g_stat_present_direct_waits, __ATOMIC_RELAXED) == dir0 + 1);
        assert(__atomic_load_n(&g_stat_calayer_timeouts, __ATOMIC_RELAXED) == 0);

        // 5. Direct [dr present] on an IOAccel-labeled dispatch queue -> skips immediately (anti-deadlock)!
        record_cb_xq_surface(cbDir, 0xF204u, true);
        HdrSubmitInfo info2 = {0};
        assert(take_pending_submit(cbDir, (void *)q, true, &info2));
        dispatch_queue_t ioq = dispatch_queue_create("com.apple.IOAccel.notify", DISPATCH_QUEUE_SERIAL);
        uint64_t t0 = uptime_ns();
        dispatch_sync(ioq, ^{
            [drDir present];
        });
        uint64_t dt_ms = (uptime_ns() - t0) / 1000000ull;
        assert(dt_ms < 50); // Must NOT wait 300ms!
        assert(__atomic_load_n(&g_stat_present_direct_waits, __ATOMIC_RELAXED) == dir0 + 1);
        dispatch_release(ioq);
        complete_flight(info2.ticket);

        [drDir release];
        [cbDir release];
        ca_queue_evict((void *)q);
        [q release];
    }
    assert(__atomic_load_n(&g_mock_dr_deallocs, __ATOMIC_RELAXED) == deallocs0 + 4);
    assert_invariants();
}

static void test_v49_killswitch_orthogonality(void) {
    g_is_system_compositor = 0;
    __atomic_store_n(&g_live_disabled, 0, __ATOMIC_RELAXED);
    __atomic_store_n(&g_xq_live_disabled, 1, __ATOMIC_RELAXED);
    __atomic_store_n(&g_calayer_live_disabled, 1, __ATOMIC_RELAXED);
    __atomic_store_n(&g_cgiosurf_live_disabled, 1, __ATOMIC_RELAXED);
    __atomic_store_n(&g_renderbox_live_disabled, 1, __ATOMIC_RELAXED);
    __atomic_store_n(&g_sched_live_disabled, 1, __ATOMIC_RELAXED);
    __atomic_store_n(&g_present_live_disabled, 1, __ATOMIC_RELAXED);
    assert(is_iosurf_track_disabled_cached());

    // Enabling ANY single v4.9/v4.10 path keeps IOSurface tracking enabled
    __atomic_store_n(&g_cgiosurf_live_disabled, 0, __ATOMIC_RELAXED);
    assert(!is_iosurf_track_disabled_cached());
    __atomic_store_n(&g_cgiosurf_live_disabled, 1, __ATOMIC_RELAXED);

    __atomic_store_n(&g_renderbox_live_disabled, 0, __ATOMIC_RELAXED);
    assert(!is_iosurf_track_disabled_cached());
    __atomic_store_n(&g_renderbox_live_disabled, 1, __ATOMIC_RELAXED);

    __atomic_store_n(&g_sched_live_disabled, 0, __ATOMIC_RELAXED);
    assert(!is_iosurf_track_disabled_cached());
    __atomic_store_n(&g_sched_live_disabled, 1, __ATOMIC_RELAXED);

    __atomic_store_n(&g_present_live_disabled, 0, __ATOMIC_RELAXED);
    assert(!is_iosurf_track_disabled_cached());

    // Compositor mode disables everything
    g_is_system_compositor = 1;
    assert(is_cgiosurf_live_disabled_cached());
    assert(is_renderbox_live_disabled_cached());
    assert(is_present_live_disabled_cached());
    assert(is_iosurf_track_disabled_cached());
    g_is_system_compositor = 0;

    // Restore all enabled
    __atomic_store_n(&g_xq_live_disabled, 0, __ATOMIC_RELAXED);
    __atomic_store_n(&g_calayer_live_disabled, 0, __ATOMIC_RELAXED);
    __atomic_store_n(&g_cgiosurf_live_disabled, 0, __ATOMIC_RELAXED);
    __atomic_store_n(&g_renderbox_live_disabled, 0, __ATOMIC_RELAXED);
    __atomic_store_n(&g_sched_live_disabled, 0, __ATOMIC_RELAXED);
    __atomic_store_n(&g_present_live_disabled, 0, __ATOMIC_RELAXED);
}

static void *ca_cache_stress_worker(void *arg) {
    uintptr_t tid = (uintptr_t)arg;
    for (int i = 0; i < 400; i++) {
        void *q = (void *)(0xA0000 + ((tid * 16 + (uintptr_t)(i & 15)) * 8));
        ca_queue_store_kind(q, (uint8_t)(1u + (i % 3)));
        if ((i & 7) == 0) ca_queue_evict(q);
    }
    return NULL;
}

typedef struct { uint32_t sid; int done; } CalayerWaitArg;
static void *calayer_waiter_thread(void *arg) {
    CalayerWaitArg *wa = (CalayerWaitArg *)arg;
    wait_calayer_sids(&wa->sid, 1u, false, "stress");
    __atomic_store_n(&wa->done, 1, __ATOMIC_RELEASE);
    return NULL;
}

static void test_multithreaded_stress(void) {
    pthread_t workers[4];
    for (uintptr_t t = 0; t < 4; t++) assert(pthread_create(&workers[t], NULL, ca_cache_stress_worker, (void *)t) == 0);
    for (int t = 0; t < 4; t++) pthread_join(workers[t], NULL);
    for (uintptr_t t = 0; t < 4; t++) {
        for (uintptr_t k = 0; k < 16; k++) ca_queue_evict((void *)(0xA0000 + ((t * 16 + k) * 8)));
    }
    assert(g_ca_q_cache_count == 0);

    void *q1 = (void *)(uintptr_t)0x7001;
    uint64_t timeouts_before = __atomic_load_n(&g_stat_calayer_timeouts, __ATOMIC_RELAXED);
    for (int iter = 0; iter < 150; iter++) {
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
    try_install_drawable_sync();
    int ci = 0, pi = 0, di = 0;
    uint64_t cw = 0, ct = 0, cs = 0;
    v9hdr10sync_get_calayer_stats(&cw, &ct, &cs, &ci);
    v9hdr10sync_get_v49_stats(NULL, NULL, NULL, NULL, NULL, NULL, &pi, &di);
    assert(ci == 1 && di == 1);
    assert(g_orig_calayer_setContents != NULL);
    assert(g_orig_dr_present != NULL);
    assert(g_orig_dr_presentOptions != NULL);
}

int main(void) {
    test_real_quartzcore_hooks();
    test_inline_and_overflow_sids();
    test_enqueue_hazard_and_publish();
    test_freelist_cap_and_dealloc();
    test_cross_queue_wakeup_no_lost_wake();
    test_calayer_cftype_and_v49_fourcc_safety();
    test_calayer_explicit_nested_tx_and_flush();
    test_v49_ca_queue_cache_and_eviction();
    test_v49_cgiosurf_commit_and_hazard_skip();
    test_v49_wait_until_scheduled_upgrade_and_hazard();
    test_v49_present_drawable_redirect_and_memory_safety();
    test_v49_killswitch_orthogonality();
    test_multithreaded_stress();
    v9hdr_maybe_refresh_live_flags();

    uint64_t cgw=0, cgs=0, su=0, ss=0, pd=0, pdw=0, rbw=0, rbs=0; int pi=0, di=0;
    v9hdr10sync_get_v49_stats(&cgw, &cgs, &su, &ss, &pd, &pdw, &pi, &di);
    v9hdr10sync_get_v410_stats(&rbw, &rbs);
    assert(rbw == 2 && rbs == 1);
    printf("HDR10_V410_OFFLINE_TESTS_PASS (freelist=%u, xq_to=%llu, ca_to=%llu, cg_waits=%llu, cg_skips=%llu, rb_waits=%llu, rb_skips=%llu, sched_up=%llu, sched_skips=%llu, pres_def=%llu, pres_dir=%llu, dr_inst=%d)\n",
           g_node_freelist_count, (unsigned long long)g_stat_xq_timeouts,
           (unsigned long long)g_stat_calayer_timeouts,
           (unsigned long long)cgw, (unsigned long long)cgs,
           (unsigned long long)rbw, (unsigned long long)rbs,
           (unsigned long long)su, (unsigned long long)ss,
           (unsigned long long)pd, (unsigned long long)pdw, di);
    return 0;
}

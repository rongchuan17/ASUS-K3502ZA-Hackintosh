#!/usr/bin/env python3
"""Apply Round 1/2/3 audit fixes to hdr10sync v4.13, mtlinitfix v4.47, v9depthfix, and autoload v6.4."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def replace_exact(rel: str, old: str, new: str, label: str, count: int = 1):
    p = ROOT / rel
    text = p.read_text()
    found = text.count(old)
    if found != count:
        raise RuntimeError(f"[{label}] {rel}: expected {count} match(es), found {found}\nOLD:\n{old[:240]}")
    p.write_text(text.replace(old, new, count))
    print(f"OK  {label} ({rel})")


def main():
    # =========================================================================
    # 1. hdr10sync v4.13 (P1-U1, P1-U2, P1-U3, R2-P1-H1)
    # =========================================================================
    hrel = "hdr10sync/v9hdr10sync_v4_13.m"
    # P1-U1: skip n->gpu_done in flight_conflict_locked & calayer_conflict_locked
    replace_exact(
        hrel,
        "        if (n->ticket >= ticket || n->queue == self->queue || flight_is_hazard(n)) continue;",
        "        if (n->ticket >= ticket || n->queue == self->queue || __atomic_load_n(&n->gpu_done, __ATOMIC_ACQUIRE) || flight_is_hazard(n)) continue;",
        "P1-U1 flight_conflict_locked skip gpu_done",
    )
    replace_exact(
        hrel,
        """        if (p->xq_write_count == 0) continue;
        bool match = false;""",
        """        if (p->xq_write_count == 0 || __atomic_load_n(&n->gpu_done, __ATOMIC_ACQUIRE)) continue;
        bool match = false;""",
        "P1-U1 calayer_conflict_locked skip gpu_done",
    )
    # P1-U1: set t_in_completed_present=1 inside hook_cb_addCompletedHandler
    replace_exact(
        hrel,
        """        void (^wrapped)(id<MTLCommandBuffer>) = ^(id<MTLCommandBuffer> done) {
            // Signal GPU execution done BEFORE running the app callback so internal waits never deadlock on app locks.
            mark_cb_gpu_done((void *)done);
            origBlk(done);
        };""",
        """        void (^wrapped)(id<MTLCommandBuffer>) = ^(id<MTLCommandBuffer> done) {
            // Signal GPU execution done BEFORE running the app callback and mark callback TLS
            // so internal waits never self-deadlock on arbitrary dispatch queues (P1-U1).
            mark_cb_gpu_done((void *)done);
            int prev = t_in_completed_present;
            t_in_completed_present = 1;
            @try { origBlk(done); }
            @finally { t_in_completed_present = prev; }
        };""",
        "P1-U1 hook_cb_addCompletedHandler TLS guard",
    )
    # P1-U2: mark_cb_gpu_done inside hook_cb_addScheduledHandler deferred wrapper + copy block
    replace_exact(
        hrel,
        """        void (^origBlk)(id<MTLCommandBuffer>) = (void (^)(id<MTLCommandBuffer>))block;
        void (^wrapped)(id<MTLCommandBuffer>) = ^(id<MTLCommandBuffer> done) {
            int prev = t_in_completed_present;
            t_in_completed_present = 1;
            @try { origBlk(done); }
            @finally { t_in_completed_present = prev; }
        };
        fast_cb_add_completed(self, wrapped);""",
        """        void (^origBlk)(id<MTLCommandBuffer>) = [((void (^)(id<MTLCommandBuffer>))block) copy];
        void (^wrapped)(id<MTLCommandBuffer>) = ^(id<MTLCommandBuffer> done) {
            mark_cb_gpu_done((void *)done);
            int prev = t_in_completed_present;
            t_in_completed_present = 1;
            @try { origBlk(done); }
            @finally { t_in_completed_present = prev; }
        };
        g_orig_cb_addCompletedHandler(self, sel_registerName("addCompletedHandler:"), wrapped);
        [origBlk release];""",
        "P1-U2 hook_cb_addScheduledHandler mark_cb_gpu_done + block copy",
    )
    # P1-U3: check g_is_system_compositor & g_live_disabled early in wait_flight_conflicts
    replace_exact(
        hrel,
        """static void wait_flight_conflicts(uint64_t ticket, bool xq) {
    if (__builtin_expect(__atomic_load_n(&g_flight_count, __ATOMIC_ACQUIRE) <= 1, 1)) return;""",
        """static void wait_flight_conflicts(uint64_t ticket, bool xq) {
    if (__builtin_expect(g_is_system_compositor || __atomic_load_n(&g_live_disabled, __ATOMIC_ACQUIRE), 0)) return;
    if (__builtin_expect(__atomic_load_n(&g_flight_count, __ATOMIC_ACQUIRE) <= 1, 1)) return;""",
        "P1-U3 wait_flight_conflicts skip WindowServer/disabled",
    )
    # R2-P1-H1: publish_flight (clear enqueue_pending) BEFORE wait_flight_conflicts on enqueued CB
    replace_exact(
        hrel,
        """        if (xq_active || info.raw_sid != 0) {
            wait_flight_conflicts(ticket, xq_active);
        }
    }
    call_native_commit_preserving_tls(self, cmd);
    const bool matches_deferred = (t_deferred_action && t_deferred_action->owner_cb == self);
    if (wake) {
        if (__builtin_expect(info.was_enqueued, 0)) publish_flight(ticket);""",
        """        if (__builtin_expect(wake && info.was_enqueued, 0)) {
            publish_flight(ticket);
        }
        if (xq_active || info.raw_sid != 0) {
            wait_flight_conflicts(ticket, xq_active);
        }
    }
    call_native_commit_preserving_tls(self, cmd);
    const bool matches_deferred = (t_deferred_action && t_deferred_action->owner_cb == self);
    if (wake) {
        // already published above before wait_flight_conflicts (R2-P1-H1)""",
        "R2-P1-H1 publish_flight before wait_flight_conflicts",
    )
    # Version string v4.12 -> v4.13
    hp = ROOT / hrel
    ht = hp.read_text()
    ht = ht.replace("v9hdr10sync v4.12", "v9hdr10sync v4.13")
    hp.write_text(ht)
    print("OK  version label v4.13 (hdr10sync)")

    # =========================================================================
    # 2. mtlinitfix v4.47 (P0-5, R2-P1-M1..M4, R2-P1-X1)
    # =========================================================================
    mrel = "mtlinitfix/source/queue-candidate.m"
    # R2-P1-M1: pass cb (not NULL) into queue_has_dependency_hazard_locked
    replace_exact(
        mrel,
        """static bool queue_conflict_state_locked(void *q, uint8_t mask, bool any, uint64_t before, bool *blocked) {
    // GPU dependencies can require later CPU submissions. Never wait on that
    // queue from the CPU; retain identities until their actual completion.
    const bool hazard = queue_has_dependency_hazard_locked(q,NULL);""",
        """static bool queue_conflict_state_locked(void *q, void *self_cb, uint8_t mask, bool any, uint64_t before, bool *blocked) {
    // GPU dependencies can require later CPU submissions. Never wait on that
    // queue from the CPU; retain identities until their actual completion.
    // Pass self_cb so an explicit-enqueue/wake==0 CB never suppresses its own waits (R2-P1-M1).
    const bool hazard = queue_has_dependency_hazard_locked(q, self_cb);""",
        "R2-P1-M1 queue_conflict_state_locked pass self_cb",
    )
    # Update callers of queue_conflict_state_locked / queue_conflict_locked
    mp = ROOT / mrel
    mt = mp.read_text()
    mt = mt.replace(
        "return queue_conflict_state_locked(q,mask,any,before,NULL);",
        "return queue_conflict_state_locked(q,NULL,mask,any,before,NULL);",
    )
    mp.write_text(mt)
    # Check any direct calls to queue_conflict_state_locked
    mt = mp.read_text()
    if "queue_conflict_state_locked(q," in mt:
        # update any 5-arg callsite (not the definition or our 6-arg call)
        import re
        mt2 = re.sub(
            r'queue_conflict_state_locked\(q,\s*(?!NULL,|self_cb,)([^,]+),\s*([^,]+),\s*([^,]+),\s*([^)]+)\)',
            r'queue_conflict_state_locked(q, NULL, \1, \2, \3, \4)',
            mt,
        )
        if mt2 != mt:
            mp.write_text(mt2)
            print("OK  updated extra queue_conflict_state_locked callsite(s)")

    # P0-5 + R2-P1-M2: flush_dependency_tail never silently throttles Managed/event-dependent RCS writers
    replace_exact(
        mrel,
        """            else if(snap.engine==ENGINE_RCS && snap.has_rcs_write){
                const bool crit = opposite || heldRender;
                needed=true;
                ok=drain_rcs_samecb(cb,&snap,"dependency-tail",crit,&throttled);
            }""",
        """            else if(snap.engine==ENGINE_RCS && snap.has_rcs_write){
                // P0-5 [MTL-H1] + R2-P1-M2: event-dependent and Managed-IOSurface RCS writers
                // (including mixed Managed+Private CBs) must never be silently dropped by BCS rate guard.
                const bool crit = opposite || heldRender || snap.has_ev_wait ||
                                  (snap.managed_count > 0) || snap.has_overflow_managed_write;
                needed=true;
                ok=drain_rcs_samecb(cb,&snap,"dependency-tail",crit,&throttled);
            }""",
        "P0-5 / R2-P1-M2 flush_dependency_tail critical RCS/Managed drain",
    )

    # R2-P1-M3: don't permanently latch g_odm_blocked=1 before Metal device classes exist
    replace_exact(
        mrel,
        """static void install_odm_gpu_shield(void) {
    if (__atomic_exchange_n(&g_odm_blocked, 1, __ATOMIC_ACQ_REL)) return;
    swizzle_odm_device_class(objc_getClass("MTLIGAccelDevice"));
    swizzle_odm_device_class(objc_getClass("MTLIOAccelDevice"));
    Class clsBaseDev = objc_getClass("MTLIOAccelDevice");""",
        """static void install_odm_gpu_shield(void) {
    Class clsIGDev = objc_getClass("MTLIGAccelDevice");
    Class clsBaseDev = objc_getClass("MTLIOAccelDevice");
    if (!clsIGDev && !clsBaseDev) return; // R2-P1-M3: retry when Metal classes load
    if (__atomic_exchange_n(&g_odm_blocked, 1, __ATOMIC_ACQ_REL)) return;
    swizzle_odm_device_class(clsIGDev);
    swizzle_odm_device_class(clsBaseDev);""",
        "R2-P1-M3 defer g_odm_blocked latch until Metal classes loaded",
    )

    # R2-P1-M4: track resolveTexture when storeAction == MTLStoreActionUnknown
    replace_exact(
        mrel,
        "if (__builtin_expect(sa == MTLStoreActionMultisampleResolve || sa == MTLStoreActionStoreAndMultisampleResolve, 0)) {",
        "if (__builtin_expect(sa == MTLStoreActionMultisampleResolve || sa == MTLStoreActionStoreAndMultisampleResolve || sa == MTLStoreActionUnknown, 0)) {",
        "R2-P1-M4 track resolveTexture for MTLStoreActionUnknown",
    )

    # R2-P1-X1: guard wait_queue_inflight when running inside a completion callback
    replace_exact(
        mrel,
        """static void wait_queue_inflight(void *q, uint8_t mask, bool any, uint64_t before) {
    uint64_t deadline=uptime_ns()+SPLIT_WAIT_TIMEOUT_NS;""",
        """static void wait_queue_inflight(void *q, uint8_t mask, bool any, uint64_t before) {
    // R2-P1-X1: avoid self-deadlock on Metal serial completion queue callbacks.
    if (t_in_preinit != 0) return;
    uint64_t deadline=uptime_ns()+SPLIT_WAIT_TIMEOUT_NS;""",
        "R2-P1-X1 wait_queue_inflight guard",
    )

    # Version string v4.46 -> v4.47
    mt = mp.read_text()
    mt = mt.replace("v4.46", "v4.47")
    mp.write_text(mt)
    print("OK  version label v4.47 (mtlinitfix)")

    # =========================================================================
    # 3. v9depthfix.m (P1-U8: grace delay before MTLHeap reuse)
    # =========================================================================
    replace_exact(
        "mtlinitfix/source/v9depthfix.m",
        """    @try {
        if(!heap.usedSize && [heap maxAvailableSizeWithAlignment:sa.align]>=sa.size)
            return [heap newTextureWithDescriptor:td];
        return nil;
    } @finally { [heap release]; }""",
        """    @try {
        // P1-U8: require a >=32ms idle cooldown before reusing a zero-usedSize heap to avoid
        // aliasing memory still in flight on an unretainedReferences command buffer.
        uint64_t now_ns = clock_gettime_nsec_np(CLOCK_UPTIME_RAW);
        uint64_t last_ns = __atomic_load_n(&v9_last_use, __ATOMIC_RELAXED);
        if (now_ns >= last_ns && (now_ns - last_ns) < 32000000ULL) return nil;
        if(!heap.usedSize && [heap maxAvailableSizeWithAlignment:sa.align]>=sa.size)
            return [heap newTextureWithDescriptor:td];
        return nil;
    } @finally { [heap release]; }""",
        "P1-U8 v9depthfix 32ms cooldown before MTLHeap reuse",
    )

    # =========================================================================
    # 4. v9av1_autoload_v6_4.c (R2-P1-X5, R3-P2)
    # =========================================================================
    arel = "autoload/v9av1_autoload_v6_4.c"
    replace_exact(
        arel,
        """static int is_common_denied_process(const char *prog) {
    if (!prog || !*prog) return 0;
    static const char *const deny[] = {
        "loginwindow", "launchd", "UserEventAgent",
        "ControlCenter", "Dock", "NotificationCenter", "SystemUIServer",
        "coreaudiod", "bluetoothd", "mds", "mds_stores", "Spotlight",
        "distnoted", "cfprefsd", "tccd", "trustd", "securityd",
        "logd", "syslogd", "configd", "airportd", "kernelmanagerd",
        NULL
    };
    for (int i = 0; deny[i]; i++) {
        if (strcmp(prog, deny[i]) == 0) return 1;
    }
    return 0;
}""",
        """// R3-P2: proper boolean env parsing (treat "0" / "" as false instead of true).
static int v9_env_true(const char *name) {
    const char *v = getenv(name);
    if (!v || v[0] == '\\0' || (v[0] == '0' && v[1] == '\\0')) return 0;
    return 1;
}

static int is_common_denied_process(const char *prog) {
    // R3-P2: fail closed on NULL/empty progname; R2-P1-X5: align deny list with mtlinitfix.
    if (!prog || !*prog) return 1;
    static const char *const deny[] = {
        "loginwindow", "launchd", "UserEventAgent",
        "ControlCenter", "Dock", "com.apple.dock.extra",
        "NotificationCenter", "SystemUIServer",
        "CoreServicesUIAgent", "UniversalControl", "OnDeviceModelService",
        "SecurityAgent", "SecurityAgentHelper", "LockScreen",
        "coreaudiod", "bluetoothd", "mds", "mds_stores", "mdworker", "mdworker_shared",
        "Spotlight", "trustdFileHelper",
        "distnoted", "cfprefsd", "tccd", "trustd", "securityd",
        "logd", "syslogd", "configd", "airportd", "kernelmanagerd",
        NULL
    };
    for (int i = 0; deny[i]; i++) {
        if (strcmp(prog, deny[i]) == 0) return 1;
    }
    return 0;
}""",
        "R2-P1-X5 / R3-P2 autoload v6.4 deny-list + env parser",
    )
    ap = ROOT / arel
    at = ap.read_text()
    at = at.replace("getenv(\"V9HDR10_LOGINWINDOW_DISABLE\")", "v9_env_true(\"V9HDR10_LOGINWINDOW_DISABLE\")")
    at = at.replace("getenv(\"V9HDR10_V46_FORCE\")", "v9_env_true(\"V9HDR10_V46_FORCE\")")
    at = at.replace("getenv(\"V9HDR10_SYNC_FORCE\")", "v9_env_true(\"V9HDR10_SYNC_FORCE\")")
    at = at.replace("getenv(\"V9HDR10_SYNC_DISABLE\")", "v9_env_true(\"V9HDR10_SYNC_DISABLE\")")
    at = at.replace("getenv(\"V9MTL_V411_FORCE\")", "(v9_env_true(\"V9MTL_V411_FORCE\") || v9_env_true(\"V9MTL_INITFIX_FORCE\"))")
    at = at.replace("getenv(\"V9MTL_INITFIX_DISABLE\")", "v9_env_true(\"V9MTL_INITFIX_DISABLE\")")
    at = at.replace("getenv(\"V9AV1_DISABLE\")", "v9_env_true(\"V9AV1_DISABLE\")")
    at = at.replace("getenv(\"V9AV1_LOG\")", "v9_env_true(\"V9AV1_LOG\")")
    at = at.replace("getenv(\"V9H264ENC_DISABLE\")", "v9_env_true(\"V9H264ENC_DISABLE\")")
    at = at.replace("getenv(\"V9HEVCENC_DISABLE\")", "v9_env_true(\"V9HEVCENC_DISABLE\")")
    at = at.replace("getenv(\"V9AV1_AUTOLOAD_DISABLE\")", "v9_env_true(\"V9AV1_AUTOLOAD_DISABLE\")")
    at = at.replace("getenv(\"V9AV1_AUTOLOAD_V6_FORCE\")", "v9_env_true(\"V9AV1_AUTOLOAD_V6_FORCE\")")
    at = at.replace("v9av1-v6.3:", "v9av1-v6.4:")
    ap.write_text(at)
    print("OK  R3-P2 autoload v6.4 proper env_true() + version v6.4")

    print("ALL Step 4 patches applied cleanly!")


if __name__ == "__main__":
    main()

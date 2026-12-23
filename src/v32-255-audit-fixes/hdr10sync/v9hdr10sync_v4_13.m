/* v9hdr10sync v4.13 (derived from v4.11), K3502ZA ADL-P/Tahoe full cross-process IOSurface present sync.
 * Fixes v31 independent audit findings [HDR-H1], [HDR-H2/AUTO-H1], [HDR-M2], [HDR-M3], [HDR-M4], [HDR-L1]:
 *   - [HDR-H1]: Guard wait_inflight_sids, wait_flight_conflicts, hook_cb_waitUntilScheduled, and
 *               finish_*_wait_after_submit against t_in_completed_present != 0 || on_metal_internal_callback_queue().
 *   - [HDR-H2]: Resolve v9mtlinitfix_is_internal_sync_surface via same-dir dlopen(..., RTLD_LAZY | RTLD_NOLOAD)
 *               so autoload's RTLD_LOCAL no longer breaks cross-library lookup; retry safely when new dyld images load.
 *   - [HDR-M2]: Separate g_install_lock from g_lock (never call ObjC runtime or os_log_create under g_lock).
 *   - [HDR-M3]: pthread_once for g_oslog, atomic g_is_system_compositor/g_log_enabled, check CGLLockContext/CGLSetCurrentContext.
 *   - [HDR-M4]: @try/@finally around t_in_calayer_sync guards; clean stale v4.9/v4.11 log strings to v4.12.
 */

#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <IOSurface/IOSurface.h>
#import <dispatch/dispatch.h>
#import <mach/mach_time.h>
#import <mach-o/dyld.h>
#import <objc/message.h>
#import <objc/runtime.h>
#import <os/lock.h>
#import <os/log.h>
#include <dlfcn.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

#define XQ_WAIT_TIMEOUT_NS       (300ull * 1000000ull)
#define CALAYER_WAIT_TIMEOUT_NS  (300ull * 1000000ull)
#define CALAYER_TX_MAX_SIDS      32u
#define CA_QUEUE_CACHE_MAX       64u
#define HDR_FREELIST_MAX         64u
#define HDR_INLINE_W             4u
#define HDR_INLINE_R             4u
#define HDR_INLINE_XQW           4u
#define HDR_INLINE_XQR           8u

typedef struct {
    void *cb, *enqueued_queue;
    uint32_t *write_heap, *read_heap, *xq_write_heap, *xq_read_heap;
    uint32_t write_inline[HDR_INLINE_W];
    uint32_t read_inline[HDR_INLINE_R];
    uint32_t xq_write_inline[HDR_INLINE_XQW];
    uint32_t xq_read_inline[HDR_INLINE_XQR];
    size_t write_count, read_count, xq_write_count, xq_read_count;
    size_t write_cap, read_cap, xq_write_cap, xq_read_cap;
    bool has_event_wait;
} PendingCB;

typedef struct HdrNode {
    PendingCB state;
    uint64_t ticket;
    void *queue;
    bool eligible, hazard, enqueue_pending, gpu_done;
    struct HdrNode *next;
} HdrNode;

typedef struct {
    id owner_cb;
    id raw_wait_cb;
    uint32_t raw_wait_sid;
    id cg_wait_cb;
    uint32_t cg_wait_sid;
    uint8_t cg_wait_is_rb;
    uint64_t ticket;
} DeferredSubmitAction;

static __thread DeferredSubmitAction *t_deferred_action = NULL;
static __thread void *t_committing_cb = NULL;
static __thread int   t_intercept_present_sched = 0;
static __thread void *t_intercept_present_cb = NULL;
static __thread int   t_in_completed_present = 0;

typedef struct {
    void *queue;
    uint8_t is_ca; // 1 = other, 2 = com.apple.coreanimation.*, 3 = RenderBox
} CAQueueEntry;

static CAQueueEntry g_ca_q_cache[CA_QUEUE_CACHE_MAX];
static uint32_t     g_ca_q_cache_count = 0;
static uint32_t     g_ca_q_cache_next  = 0;
static uint64_t     g_ca_q_label_gen   = 0;

static os_unfair_lock  g_lock = OS_UNFAIR_LOCK_INIT;
static os_unfair_lock  g_install_lock = OS_UNFAIR_LOCK_INIT;
static pthread_mutex_t g_xq_wait_mtx = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t  g_xq_wait_cv  = PTHREAD_COND_INITIALIZER;
static int             g_xq_waiters  = 0;

static HdrNode *g_pending_nodes = NULL;
static HdrNode *g_flights = NULL;
static HdrNode *g_node_freelist = NULL;
static uint32_t g_node_freelist_count = 0;
static uint32_t g_pending_count = 0;
static uint32_t g_flight_count = 0;
static uint32_t g_flight_hazard_count = 0;
static uint32_t g_pending_enqueued_count = 0;
static uint64_t g_reader_gen = 0;
static uint64_t g_stat_alloc_failures = 0;
static int      g_hooks_installed = 0;
static int      g_q_init_hook_installed = 0;
static int      g_log_enabled = 0;
static ptrdiff_t g_ivar_wakeOnCommit = -1;
static int      g_is_system_compositor = 0;

static void    *g_first_queue = NULL;
static int      g_multi_queue_seen = 0;

static uint64_t g_stat_raw_waits = 0;
static uint64_t g_stat_war_waits = 0;
static uint64_t g_stat_ev_skips  = 0;
static uint64_t g_stat_hold_skips = 0;
static uint64_t g_stat_xq_raw_waits = 0;
static uint64_t g_stat_xq_war_waits = 0;
static uint64_t g_stat_xq_timeouts  = 0;
static uint64_t g_stat_internal_sync_skips = 0;
static uint64_t g_stat_hdr10_xq_records = 0;
static uint64_t g_stat_dependency_skips = 0;
static uint64_t g_stat_calayer_waits    = 0;
static uint64_t g_stat_calayer_timeouts = 0;
static uint64_t g_stat_calayer_skips    = 0;
static uint64_t g_stat_cgiosurf_waits   = 0;
static uint64_t g_stat_cgiosurf_skips   = 0;
static uint64_t g_stat_renderbox_waits  = 0;
static uint64_t g_stat_renderbox_skips  = 0;
static uint64_t g_stat_sched_upgrades   = 0;
static uint64_t g_stat_sched_skips      = 0;
static uint64_t g_stat_present_deferred = 0;
static uint64_t g_stat_present_direct_waits = 0;
static uint64_t g_stat_gpu_done_waits = 0;
static uint64_t g_stat_gpu_done_timeouts = 0;
static uint64_t g_stat_gpu_done_max_ns = 0;
static uint64_t g_stat_gpu_done_deadline_skips = 0;
static uint64_t g_stat_qcache_stale_drops = 0;
static uint64_t g_stat_gpu_wait_hist[8] = {0}; // <0.25, <1, <4, <16, <50, <150, <300, >=300 ms
static uint64_t g_gpu_wait_timeout_ns = XQ_WAIT_TIMEOUT_NS;
static int      g_gpu_wait_timeout_inited = 0;
static mach_timebase_info_data_t g_timebase = {0, 0};

typedef int (*V9MtlIsInternalSyncFn)(uint32_t sid);
static V9MtlIsInternalSyncFn g_fn_mtl_is_internal_sync = NULL;
static uint32_t g_fn_mtl_sync_last_img_count = 0;
static SEL      g_sel_label = NULL;

// Non-blocking CAS live-flag cache + cached env + /Library/GPUBundles mtime gate
static uint64_t g_live_check_epoch = 0;
static int      g_live_flag_updating = 0;
static int      g_live_disabled  = 0;
static int      g_tggl_live_disabled = 0;
static int      g_xq_live_disabled = 0;
static int      g_syphon_live_disabled = 0;
static int      g_calayer_live_disabled = 0;
static int      g_cgiosurf_live_disabled = 0;
static int      g_renderbox_live_disabled = 0;
static int      g_sched_live_disabled = 0;
static int      g_present_live_disabled = 0;
static int      g_env_forced = 0;
static int      g_env_sync_disable = 0;
static int      g_env_sync_log = 0;
static int      g_env_tggl_disable = 0;
static int      g_env_xq_disable = 0;
static int      g_env_syphon_disable = 0;
static int      g_env_calayer_disable = 0;
static int      g_env_cgiosurf_disable = 0;
static int      g_env_renderbox_disable = 0;
static int      g_env_sched_disable = 0;
static int      g_env_present_disable = 0;
static pthread_once_t g_env_once = PTHREAD_ONCE_INIT;
static int64_t  g_gpubundles_mtime_sec = -1;
static int64_t  g_gpubundles_mtime_nsec = -1;
static int      g_lib_hdr_dis = 0;
static int      g_lib_tggl_dis = 0;
static int      g_lib_xq_dis = 0;
static int      g_lib_syphon_dis = 0;
static int      g_lib_calayer_dis = 0;
static int      g_lib_cgiosurf_dis = 0;
static int      g_lib_renderbox_dis = 0;
static int      g_lib_sched_dis = 0;
static int      g_lib_present_dis = 0;
static pthread_once_t g_oslog_once = PTHREAD_ONCE_INIT;
static os_log_t g_oslog = NULL;

static void hdr_init_oslog_impl(void) {
    g_oslog = os_log_create("org.local.asus.v9hdr10sync", "sync");
}

static inline os_log_t hdr_oslog(void) {
    pthread_once(&g_oslog_once, hdr_init_oslog_impl);
    return g_oslog;
}

static inline bool on_metal_internal_callback_queue(void) {
    const char *ql = dispatch_queue_get_label(DISPATCH_CURRENT_QUEUE_LABEL);
    if (!ql) return false;
    return strstr(ql, "IOAccel") != NULL || strstr(ql, "MTL") != NULL || strstr(ql, "Metal") != NULL;
}

static inline bool in_internal_nonblocking_callback(void) {
    return t_in_completed_present != 0 || on_metal_internal_callback_queue();
}

// Shared lazy CGL/OpenGL resolver (no -framework OpenGL link dependency)
typedef void *(*CGLGetCtxFn)(void);
typedef int   (*CGLSetCtxFn)(void *);
typedef int   (*CGLLockFn)(void *);
typedef void  (*GlFinishFn)(void);

static pthread_once_t g_gl_resolve_once     = PTHREAD_ONCE_INIT;
static int            g_gl_funcs_ready      = 0;
static CGLGetCtxFn    pCGLGetCurrentContext = NULL;
static CGLSetCtxFn    pCGLSetCurrentContext = NULL;
static CGLLockFn      pCGLLockContext       = NULL;
static CGLLockFn      pCGLUnlockContext     = NULL;
static GlFinishFn     pGlFinish             = NULL;

// Telegram TGVideoCameraGLRenderer glFinish() sync
typedef void *(*CopyRenderedPBIMP)(id, SEL, void *);
static CopyRenderedPBIMP g_orig_tg_copyRendered = NULL;
static ptrdiff_t         g_ivar_tg_glctx        = -1;
static int               g_tggl_hook_installed  = 0;
static uint64_t          g_stat_tggl_finishes   = 0;

// OBS Syphon.framework glFinish() sync
typedef void (*SyphonFlushIMP)(id, SEL);
static SyphonFlushIMP g_orig_syphon_coregl_flush   = NULL;
static SyphonFlushIMP g_orig_syphon_legacygl_flush = NULL;
static ptrdiff_t      g_ivar_syphon_cglctx         = -1;
static int            g_syphon_coregl_installed    = 0;
static int            g_syphon_legacygl_installed  = 0;
static int            g_syphon_check_pending       = 0;
static int            g_dyld_callback_registered   = 0;
static uint64_t       g_stat_syphon_finishes       = 0;

// CALayer / CATransaction cross-process IOSurface present sync (no QuartzCore link dependency)
typedef void (*CALayerSetContentsIMP)(id, SEL, id);
typedef void (*CALayerVoidIMP)(id, SEL);
static CALayerSetContentsIMP g_orig_calayer_setContents        = NULL;
static CALayerVoidIMP        g_orig_calayer_setContentsChanged = NULL;
static CALayerVoidIMP        g_orig_catx_begin                 = NULL;
static CALayerVoidIMP        g_orig_catx_commit                = NULL;
static CALayerVoidIMP        g_orig_catx_flush                 = NULL;
static SEL                   g_sel_calayer_contents            = NULL;
static CFTypeID              g_iosurface_type_id               = 0;
static int                   g_calayer_hooks_installed         = 0;
static int                   g_present_hooks_installed         = 0;
static int                   g_drawable_hooks_installed        = 0;
typedef void (*DrawableTimeIMP)(id, SEL, double);
typedef void (*DrawableObjIMP)(id, SEL, id);
static CALayerVoidIMP        g_orig_dr_present                 = NULL;
static DrawableTimeIMP       g_orig_dr_presentAtTime           = NULL;
static DrawableTimeIMP       g_orig_dr_presentMinDur           = NULL;
static DrawableObjIMP        g_orig_dr_presentOptions          = NULL;
static SEL                   g_sel_dr_surfaceID                = NULL;
static SEL                   g_sel_dr_texture                  = NULL;
static __thread uint32_t     t_tx_sids[CALAYER_TX_MAX_SIDS];
static __thread uint32_t     t_tx_sid_count                    = 0;
static __thread uint32_t     t_tx_depth                        = 0;
static __thread bool         t_tx_overflow                     = false;
static __thread int          t_in_calayer_sync                 = 0;

static SEL   g_sel_iosurface = NULL;
static SEL   g_sel_usage = NULL;
static SEL   g_sel_commandBuffer = NULL;
static SEL   g_sel_commandQueue = NULL;
static SEL   g_sel_waitUntilCompleted = NULL;
static SEL   g_sel_addCompletedHandler = NULL;
static SEL   g_sel_colorAttachments = NULL;
static SEL   g_sel_objAtIdxSub = NULL;
static SEL   g_sel_texture = NULL;
static SEL   g_sel_resolveTexture = NULL;
static SEL   g_sel_storeAction = NULL;
static SEL   g_sel_status = NULL;
static Class g_cls_igaccel_tex = Nil;
static Class g_cls_ioaccel_tex = Nil;
static Class g_cls_igaccel_cb  = Nil;

typedef id (*CbQueueIMP)(id, SEL);
typedef void (*CbAddCompletedIMP)(id, SEL, void (^)(id<MTLCommandBuffer>));
typedef NSUInteger (*CbStatusIMP)(id, SEL);
static CbQueueIMP        g_imp_cb_commandQueue = NULL;
static CbAddCompletedIMP g_imp_cb_addCompletedHandler = NULL;
static CbStatusIMP       g_imp_cb_status = NULL;

// Saved original IMPs
typedef id   (*Encoder1ObjIMP)(id, SEL, id);
typedef void (*SetTexAtIdxIMP)(id, SEL, id, NSUInteger);
typedef void (*SetTexRangeIMP)(id, SEL, const id *, NSRange);
typedef void (*EncodeWaitEvIMP)(id, SEL, id, uint64_t);
typedef void (*EncodeWaitEvToIMP)(id, SEL, id, uint64_t, uint64_t);
typedef void (*VoidIMP)(id, SEL);
typedef BOOL (*CommitWaitIMP)(id, SEL);
typedef BOOL (*CommitWaitDeadlineIMP)(id, SEL, uint64_t);
typedef id   (*QueueInitIMP)(id, SEL, id, id);
typedef void (*QueueSetLabelIMP)(id, SEL, id);
typedef void (*CbHandlerIMP)(id, SEL, id);
typedef void (*CbPresentIMP)(id, SEL, id);
typedef void (*CbPresentTimeIMP)(id, SEL, id, double);
typedef void (*CbPresentOptsIMP)(id, SEL, id, id);
typedef void (*BlitTexToTexIMP)(id, SEL, id, NSUInteger, NSUInteger, MTLOrigin, MTLSize, id, NSUInteger, NSUInteger, MTLOrigin);
typedef void (*BlitTexToTexOptsIMP)(id, SEL, id, NSUInteger, NSUInteger, MTLOrigin, MTLSize, id, NSUInteger, NSUInteger, MTLOrigin, MTLBlitOption);
typedef void (*BlitBufToTexIMP)(id, SEL, id, NSUInteger, NSUInteger, NSUInteger, MTLSize, id, NSUInteger, NSUInteger, MTLOrigin);
typedef void (*BlitBufToTexOptsIMP)(id, SEL, id, NSUInteger, NSUInteger, NSUInteger, MTLSize, id, NSUInteger, NSUInteger, MTLOrigin, MTLBlitOption);
typedef void (*BlitTexToBufIMP)(id, SEL, id, NSUInteger, NSUInteger, MTLOrigin, MTLSize, id, NSUInteger, NSUInteger, NSUInteger);
typedef void (*BlitTexToBufOptsIMP)(id, SEL, id, NSUInteger, NSUInteger, MTLOrigin, MTLSize, id, NSUInteger, NSUInteger, NSUInteger, MTLBlitOption);

static Encoder1ObjIMP        g_orig_renderEncDesc = NULL;
static Encoder1ObjIMP        g_orig_parallelRenderEncDesc = NULL;
static SetTexAtIdxIMP        g_orig_ce_setTex = NULL;
static SetTexRangeIMP        g_orig_ce_setTexs = NULL;
static SetTexAtIdxIMP        g_orig_re_setFragTex = NULL;
static SetTexRangeIMP        g_orig_re_setFragTexs = NULL;
static SetTexAtIdxIMP        g_orig_re_setVertTex = NULL;
static SetTexRangeIMP        g_orig_re_setVertTexs = NULL;
static BlitTexToTexIMP       g_orig_be_texToTex = NULL;
static BlitTexToTexOptsIMP   g_orig_be_texToTexOpts = NULL;
static BlitBufToTexIMP       g_orig_be_bufToTex = NULL;
static BlitBufToTexOptsIMP   g_orig_be_bufToTexOpts = NULL;
static BlitTexToBufIMP       g_orig_be_texToBuf = NULL;
static BlitTexToBufOptsIMP   g_orig_be_texToBufOpts = NULL;
static EncodeWaitEvIMP       g_orig_cb_waitEvent = NULL;
static EncodeWaitEvToIMP     g_orig_cb_waitEventTo = NULL;
static VoidIMP               g_orig_cb_enqueue = NULL;
static VoidIMP               g_orig_cb_commit = NULL;
static CommitWaitIMP         g_orig_cb_commitAndWait = NULL;
static CommitWaitDeadlineIMP g_orig_cb_commitAndWaitDeadline = NULL;
static VoidIMP               g_orig_cb_waitUntilScheduled = NULL;
static CbHandlerIMP          g_orig_cb_addScheduledHandler = NULL;
static CbHandlerIMP          g_orig_cb_addCompletedHandler = NULL;
static CbPresentIMP          g_orig_cb_presentDrawable = NULL;
static CbPresentTimeIMP      g_orig_cb_presentDrawableAtTime = NULL;
static CbPresentTimeIMP      g_orig_cb_presentDrawableMinDur = NULL;
static CbPresentOptsIMP      g_orig_cb_presentDrawableOptions = NULL;
static VoidIMP               g_orig_cb_dealloc = NULL;
static QueueInitIMP          g_orig_q_init = NULL;
static QueueSetLabelIMP      g_orig_q_setLabel = NULL;
static VoidIMP               g_orig_q_dealloc = NULL;

static void init_cached_env_impl(void) {
    g_env_forced = (getenv("V9HDR10_V410_FORCE") != NULL ||
                    getenv("V9HDR10_V49_FORCE") != NULL ||
                    getenv("V9HDR10_V48_FORCE") != NULL ||
                    getenv("V9HDR10_V47_FORCE") != NULL ||
                    getenv("V9HDR10_V46_FORCE") != NULL ||
                    getenv("V9HDR10_V45_FORCE") != NULL ||
                    getenv("V9HDR10_V44_FORCE") != NULL ||
                    getenv("V9HDR10_V42_FORCE") != NULL ||
                    getenv("V9HDR10_SYNC_FORCE") != NULL) ? 1 : 0;
    g_env_sync_disable     = (getenv("V9HDR10_SYNC_DISABLE") != NULL) ? 1 : 0;
    g_env_sync_log         = (getenv("V9HDR10_SYNC_LOG") != NULL) ? 1 : 0;
    g_env_tggl_disable     = (getenv("V9TGGL_SYNC_DISABLE") != NULL) ? 1 : 0;
    g_env_xq_disable       = (getenv("V9XQ_IOSURF_SYNC_DISABLE") != NULL) ? 1 : 0;
    g_env_syphon_disable   = (getenv("V9SYPHON_SYNC_DISABLE") != NULL) ? 1 : 0;
    g_env_calayer_disable  = (getenv("V9CALAYER_SYNC_DISABLE") != NULL) ? 1 : 0;
    g_env_cgiosurf_disable = (getenv("V9CGIOSURF_SYNC_DISABLE") != NULL) ? 1 : 0;
    g_env_renderbox_disable = (getenv("V9RENDERBOX_SYNC_DISABLE") != NULL) ? 1 : 0;
    g_env_sched_disable    = (getenv("V9SCHED_SYNC_DISABLE") != NULL) ? 1 : 0;
    g_env_present_disable  = (getenv("V9PRESENT_SYNC_DISABLE") != NULL) ? 1 : 0;
}

static inline void ensure_cached_env(void) {
    pthread_once(&g_env_once, init_cached_env_impl);
}

static inline bool is_forced_env(void) {
    ensure_cached_env();
    return g_env_forced != 0;
}

static inline bool is_disabled(void) {
    if (is_forced_env()) return false;
    if (g_env_sync_disable) return true;
    if (access("/tmp/hdr10-sync-disable", F_OK) == 0) return true;
    if (access("/Library/GPUBundles/hdr10-sync-disable", F_OK) == 0) return true;
    return false;
}

static inline bool is_syphon_disabled_static(void) {
    ensure_cached_env();
    if (g_env_syphon_disable) return true;
    if (access("/tmp/v9syphon-sync-disable", F_OK) == 0) return true;
    if (access("/Library/GPUBundles/v9syphon-sync-disable", F_OK) == 0) return true;
    return false;
}

static inline bool is_calayer_disabled_static(void) {
    ensure_cached_env();
    if (g_env_calayer_disable) return true;
    if (access("/tmp/v9calayer-sync-disable", F_OK) == 0) return true;
    if (access("/Library/GPUBundles/v9calayer-sync-disable", F_OK) == 0) return true;
    return false;
}

static inline bool is_present_disabled_static(void) {
    ensure_cached_env();
    if (g_env_present_disable) return true;
    if (access("/tmp/v9present-sync-disable", F_OK) == 0) return true;
    if (access("/Library/GPUBundles/v9present-sync-disable", F_OK) == 0) return true;
    return false;
}

static inline uint64_t v9hdr_approx_epoch(void) {
    // Userspace commpage read (~2.15 s bucket, >= 1, zero syscall on x86_64 macOS).
    return (clock_gettime_nsec_np(CLOCK_UPTIME_RAW_APPROX) >> 31) + 1ull;
}

static __attribute__((noinline)) void v9hdr_refresh_live_flags_slow(uint64_t epoch) {
    // Non-blocking CAS: at most one thread refreshes per 2.15s bucket; peers never stall on VFS syscalls.
    if (__atomic_exchange_n(&g_live_flag_updating, 1, __ATOMIC_ACQ_REL) != 0) return;
    uint64_t prev = __atomic_load_n(&g_live_check_epoch, __ATOMIC_RELAXED);
    if (epoch > prev) {
        ensure_cached_env();
        struct stat st;
        if (stat("/Library/GPUBundles", &st) == 0) {
            int64_t ms = (int64_t)st.st_mtimespec.tv_sec;
            int64_t mn = (int64_t)st.st_mtimespec.tv_nsec;
            if (ms != g_gpubundles_mtime_sec || mn != g_gpubundles_mtime_nsec) {
                g_lib_hdr_dis = (access("/Library/GPUBundles/hdr10-sync-disable", F_OK) == 0) ? 1 : 0;
                if (!g_is_system_compositor) {
                    g_lib_tggl_dis     = (access("/Library/GPUBundles/v9tggl-sync-disable", F_OK) == 0) ? 1 : 0;
                    g_lib_xq_dis       = (access("/Library/GPUBundles/v9xq-iosurf-sync-disable", F_OK) == 0) ? 1 : 0;
                    g_lib_syphon_dis   = (access("/Library/GPUBundles/v9syphon-sync-disable", F_OK) == 0) ? 1 : 0;
                    g_lib_calayer_dis  = (access("/Library/GPUBundles/v9calayer-sync-disable", F_OK) == 0) ? 1 : 0;
                    g_lib_cgiosurf_dis = (access("/Library/GPUBundles/v9cgiosurf-sync-disable", F_OK) == 0) ? 1 : 0;
                    g_lib_renderbox_dis = (access("/Library/GPUBundles/v9renderbox-sync-disable", F_OK) == 0) ? 1 : 0;
                    g_lib_sched_dis    = (access("/Library/GPUBundles/v9sched-sync-disable", F_OK) == 0) ? 1 : 0;
                    g_lib_present_dis  = (access("/Library/GPUBundles/v9present-sync-disable", F_OK) == 0) ? 1 : 0;
                }
                g_gpubundles_mtime_sec = ms;
                g_gpubundles_mtime_nsec = mn;
            }
        }
        int dis = g_env_forced ? 0 : (
            (access("/tmp/hdr10-sync-disable", F_OK) == 0 || g_lib_hdr_dis) ? 1 : 0);
        int dbg = (g_env_sync_log || access("/tmp/hdr10-sync-debug", F_OK) == 0) ? 1 : 0;
        int tg_dis = 1, xq_dis = 1, sy_dis = 1, ca_dis = 1, cg_dis = 1, rb_dis = 1, sc_dis = 1, pr_dis = 1;
        if (!g_is_system_compositor) {
            tg_dis = (g_env_tggl_disable || g_lib_tggl_dis ||
                      access("/tmp/v9tggl-sync-disable", F_OK) == 0) ? 1 : 0;
            xq_dis = (g_env_xq_disable || g_lib_xq_dis ||
                      access("/tmp/v9xq-iosurf-sync-disable", F_OK) == 0) ? 1 : 0;
            sy_dis = (g_env_syphon_disable || g_lib_syphon_dis ||
                      access("/tmp/v9syphon-sync-disable", F_OK) == 0) ? 1 : 0;
            ca_dis = (g_env_calayer_disable || g_lib_calayer_dis ||
                      access("/tmp/v9calayer-sync-disable", F_OK) == 0) ? 1 : 0;
            cg_dis = (g_env_cgiosurf_disable || g_lib_cgiosurf_dis ||
                      access("/tmp/v9cgiosurf-sync-disable", F_OK) == 0) ? 1 : 0;
            rb_dis = (g_env_renderbox_disable || g_lib_renderbox_dis ||
                      access("/tmp/v9renderbox-sync-disable", F_OK) == 0) ? 1 : 0;
            sc_dis = (g_env_sched_disable || g_lib_sched_dis ||
                      access("/tmp/v9sched-sync-disable", F_OK) == 0) ? 1 : 0;
            pr_dis = (g_env_present_disable || g_lib_present_dis ||
                      access("/tmp/v9present-sync-disable", F_OK) == 0) ? 1 : 0;
        }
        __atomic_store_n(&g_live_disabled, dis, __ATOMIC_RELAXED);
        __atomic_store_n(&g_tggl_live_disabled, tg_dis, __ATOMIC_RELAXED);
        __atomic_store_n(&g_xq_live_disabled, xq_dis, __ATOMIC_RELAXED);
        __atomic_store_n(&g_syphon_live_disabled, sy_dis, __ATOMIC_RELAXED);
        __atomic_store_n(&g_calayer_live_disabled, ca_dis, __ATOMIC_RELAXED);
        __atomic_store_n(&g_cgiosurf_live_disabled, cg_dis, __ATOMIC_RELAXED);
        __atomic_store_n(&g_renderbox_live_disabled, rb_dis, __ATOMIC_RELAXED);
        __atomic_store_n(&g_sched_live_disabled, sc_dis, __ATOMIC_RELAXED);
        __atomic_store_n(&g_present_live_disabled, pr_dis, __ATOMIC_RELAXED);
        __atomic_store_n(&g_log_enabled, dbg, __ATOMIC_RELAXED);
        __atomic_store_n(&g_live_check_epoch, epoch, __ATOMIC_RELEASE);
    }
    __atomic_store_n(&g_live_flag_updating, 0, __ATOMIC_RELEASE);
}

static inline void v9hdr_maybe_refresh_live_flags(void) {
    uint64_t epoch = v9hdr_approx_epoch();
    if (__builtin_expect(__atomic_load_n(&g_live_check_epoch, __ATOMIC_ACQUIRE) != epoch, 0)) {
        v9hdr_refresh_live_flags_slow(epoch);
    }
}

static inline bool is_live_disabled_slow(void) {
    v9hdr_maybe_refresh_live_flags();
    return __atomic_load_n(&g_live_disabled, __ATOMIC_RELAXED) != 0;
}

static inline bool is_xq_live_disabled_cached(void) {
    if (g_is_system_compositor) return true;
    return (__atomic_load_n(&g_live_disabled, __ATOMIC_RELAXED) != 0 ||
            __atomic_load_n(&g_xq_live_disabled, __ATOMIC_RELAXED) != 0);
}

static inline bool is_calayer_live_disabled_cached(void) {
    if (g_is_system_compositor) return true;
    return (__atomic_load_n(&g_live_disabled, __ATOMIC_RELAXED) != 0 ||
            __atomic_load_n(&g_calayer_live_disabled, __ATOMIC_RELAXED) != 0);
}

static inline bool is_calayer_live_disabled(void) {
    if (g_is_system_compositor) return true;
    v9hdr_maybe_refresh_live_flags();
    return is_calayer_live_disabled_cached();
}

static inline bool is_cgiosurf_live_disabled_cached(void) {
    if (g_is_system_compositor) return true;
    return (__atomic_load_n(&g_live_disabled, __ATOMIC_RELAXED) != 0 ||
            __atomic_load_n(&g_cgiosurf_live_disabled, __ATOMIC_RELAXED) != 0);
}

static inline bool is_renderbox_live_disabled_cached(void) {
    if (g_is_system_compositor) return true;
    return (__atomic_load_n(&g_live_disabled, __ATOMIC_RELAXED) != 0 ||
            __atomic_load_n(&g_renderbox_live_disabled, __ATOMIC_RELAXED) != 0);
}

static inline bool is_sched_live_disabled(void) {
    if (g_is_system_compositor) return true;
    v9hdr_maybe_refresh_live_flags();
    return (__atomic_load_n(&g_live_disabled, __ATOMIC_RELAXED) != 0 ||
            __atomic_load_n(&g_sched_live_disabled, __ATOMIC_RELAXED) != 0);
}

static inline bool is_present_live_disabled_cached(void) {
    if (g_is_system_compositor) return true;
    return (__atomic_load_n(&g_live_disabled, __ATOMIC_RELAXED) != 0 ||
            __atomic_load_n(&g_present_live_disabled, __ATOMIC_RELAXED) != 0);
}

static inline bool is_present_live_disabled(void) {
    if (g_is_system_compositor) return true;
    v9hdr_maybe_refresh_live_flags();
    return is_present_live_disabled_cached();
}

static inline bool is_iosurf_track_disabled_cached(void) {
    if (g_is_system_compositor) return true;
    if (__atomic_load_n(&g_live_disabled, __ATOMIC_RELAXED) != 0) return true;
    return (__atomic_load_n(&g_xq_live_disabled, __ATOMIC_RELAXED) != 0 &&
            __atomic_load_n(&g_calayer_live_disabled, __ATOMIC_RELAXED) != 0 &&
            __atomic_load_n(&g_cgiosurf_live_disabled, __ATOMIC_RELAXED) != 0 &&
            __atomic_load_n(&g_renderbox_live_disabled, __ATOMIC_RELAXED) != 0 &&
            __atomic_load_n(&g_sched_live_disabled, __ATOMIC_RELAXED) != 0 &&
            __atomic_load_n(&g_present_live_disabled, __ATOMIC_RELAXED) != 0);
}

static inline bool is_iosurf_track_disabled(void) {
    if (g_is_system_compositor) return true;
    v9hdr_maybe_refresh_live_flags();
    return is_iosurf_track_disabled_cached();
}

static inline bool is_syphon_live_disabled(void) {
    if (g_is_system_compositor) return true;
    v9hdr_maybe_refresh_live_flags();
    return (__atomic_load_n(&g_live_disabled, __ATOMIC_RELAXED) != 0 ||
            __atomic_load_n(&g_syphon_live_disabled, __ATOMIC_RELAXED) != 0);
}

static inline void note_seen_queue(void *q) {
    if (!q || g_is_system_compositor) return;
    if (__builtin_expect(__atomic_load_n(&g_multi_queue_seen, __ATOMIC_RELAXED) != 0, 1)) return;
    void *expected = NULL;
    if (__atomic_compare_exchange_n(&g_first_queue, &expected, q, false, __ATOMIC_RELEASE, __ATOMIC_ACQUIRE)) {
        return;
    }
    if (expected != q) {
        __atomic_store_n(&g_multi_queue_seen, 1, __ATOMIC_RELEASE);
    }
}

static inline bool is_hdr10_fourcc(OSType fmt) {
    return fmt == 0x6c313072u /* 'l10r' */ ||
           fmt == 0x4c313072u /* 'L10r' */ ||
           fmt == 0x77333072u /* 'w30r' */ ||
           fmt == 0x5231306bu /* 'R10k' */;
}

static inline bool is_xq_iosurf_fourcc(OSType fmt) {
    return fmt == 0x52476841u /* 'RGhA' */ ||
           fmt == 0x42475241u /* 'BGRA' */ ||
           fmt == 0x52474241u /* 'RGBA' */ ||
           fmt == 0x42475258u /* 'BGRX' */ ||
           fmt == 0x52474258u /* 'RGBX' */ ||
           fmt == 0x41523234u /* 'AR24' */ ||
           fmt == 0x58523234u /* 'XR24' */ ||
           fmt == 0x42473130u /* 'BG10' */ ||
           fmt == 0x62363461u /* 'b64a' */ ||
           fmt == 0x41524742u /* 'ARGB' */ ||
           fmt == 0x41424752u /* 'ABGR' */ ||
           fmt == 0x34323076u /* '420v' */ ||
           fmt == 0x34323066u /* '420f' */ ||
           fmt == 0x78343230u /* 'x420' */ ||
           fmt == 0x78663230u /* 'xf20' */ ||
           fmt == 0x32767579u /* '2vuy' */;
}

// --- QuartzCore / CGIOSurfaceContext & RenderBox command queue classification cache ---

static inline uint8_t classify_sync_queue_label(id lbl) {
    if (!lbl || ![lbl isKindOfClass:[NSString class]]) return 1u;
    const char *s = [(NSString *)lbl UTF8String];
    if (!s) return 1u;
    if (strncmp(s, "com.apple.coreanimation.", 24) == 0) return 2u;
    if (strcmp(s, "RenderBox") == 0 || strncmp(s, "com.apple.RenderBox", 19) == 0) return 3u;
    return 1u;
}

static void ca_queue_store_kind_locked(void *q, uint8_t st) {
    for (uint32_t i = 0; i < g_ca_q_cache_count; i++) {
        if (g_ca_q_cache[i].queue == q) {
            g_ca_q_cache[i].is_ca = st;
            return;
        }
    }
    if (g_ca_q_cache_count < CA_QUEUE_CACHE_MAX) {
        g_ca_q_cache[g_ca_q_cache_count].queue = q;
        g_ca_q_cache[g_ca_q_cache_count].is_ca = st;
        g_ca_q_cache_count++;
    } else {
        uint32_t slot = g_ca_q_cache_next++ % CA_QUEUE_CACHE_MAX;
        g_ca_q_cache[slot].queue = q;
        g_ca_q_cache[slot].is_ca = st;
    }
}

static void ca_queue_store_kind(void *q, uint8_t st) {
    if (!q) return;
    if (st == 0u) st = 1u;
    os_unfair_lock_lock(&g_lock);
    g_ca_q_label_gen++;
    ca_queue_store_kind_locked(q, st);
    os_unfair_lock_unlock(&g_lock);
}

static void ca_queue_store_kind_if_gen(void *q, uint8_t st, uint64_t expected_gen) {
    if (!q) return;
    if (st == 0u) st = 1u;
    os_unfair_lock_lock(&g_lock);
    if (g_ca_q_label_gen == expected_gen) {
        ca_queue_store_kind_locked(q, st);
    } else {
        __atomic_fetch_add(&g_stat_qcache_stale_drops, 1ull, __ATOMIC_RELAXED);
    }
    os_unfair_lock_unlock(&g_lock);
}

static void ca_queue_evict(void *q) {
    if (!q) return;
    os_unfair_lock_lock(&g_lock);
    g_ca_q_label_gen++;
    for (uint32_t i = 0; i < g_ca_q_cache_count; i++) {
        if (g_ca_q_cache[i].queue == q) {
            g_ca_q_cache[i] = g_ca_q_cache[g_ca_q_cache_count - 1];
            g_ca_q_cache_count--;
            break;
        }
    }
    os_unfair_lock_unlock(&g_lock);
}

static uint8_t classify_iosurf_sync_queue(void *q) {
    if (!q || g_is_system_compositor) return 1u;
    uint8_t cached = 0;
    uint64_t start_gen = 0;
    os_unfair_lock_lock(&g_lock);
    start_gen = g_ca_q_label_gen;
    for (uint32_t i = 0; i < g_ca_q_cache_count; i++) {
        if (g_ca_q_cache[i].queue == q) {
            cached = g_ca_q_cache[i].is_ca;
            break;
        }
    }
    os_unfair_lock_unlock(&g_lock);
    if (__builtin_expect(cached != 0, 1)) return cached;

    // Cache miss: query queue.label outside g_lock (never call ObjC under g_lock),
    // then store only if no concurrent setLabel:/dealloc bumped g_ca_q_label_gen.
    uint8_t kind = 1u;
    id qObj = (id)q;
    if (g_sel_label && [qObj respondsToSelector:g_sel_label]) {
        id lbl = ((id (*)(id, SEL))objc_msgSend)(qObj, g_sel_label);
        kind = classify_sync_queue_label(lbl);
    }
    ca_queue_store_kind_if_gen(q, kind, start_gen);
    return kind;
}

static inline bool is_metal_io_tex(id tex) {
    if (!tex) return false;
    Class tc = object_getClass(tex);
    if (__builtin_expect(tc != g_cls_igaccel_tex, 0)) {
        if (!g_cls_ioaccel_tex || ![tex isKindOfClass:g_cls_ioaccel_tex]) return false;
    }
    return true;
}

typedef struct {
    uint32_t hdr_sid;
    uint32_t xq_sid;
    bool     xq_write;
} TexSidInfo;

static bool is_internal_mtlinitfix_sync_tex_slow(id tex, uint32_t sid) {
    V9MtlIsInternalSyncFn fn = __atomic_load_n(&g_fn_mtl_is_internal_sync, __ATOMIC_ACQUIRE);
    if (!fn) {
        uint32_t icnt = _dyld_image_count();
        uint32_t last = __atomic_load_n(&g_fn_mtl_sync_last_img_count, __ATOMIC_ACQUIRE);
        if (icnt != last || last == 0) {
            void *h = NULL;
            Dl_info dli;
            memset(&dli, 0, sizeof(dli));
            if (dladdr((void *)is_internal_mtlinitfix_sync_tex_slow, &dli) && dli.dli_fname) {
                const char *slash = strrchr(dli.dli_fname, '/');
                if (slash && slash > dli.dli_fname) {
                    char mtl_path[PATH_MAX];
                    size_t dlen = (size_t)(slash - dli.dli_fname);
                    if (dlen < sizeof(mtl_path) - 32u) {
                        memcpy(mtl_path, dli.dli_fname, dlen);
                        int n = snprintf(mtl_path + dlen, sizeof(mtl_path) - dlen, "/libv9mtlinitfix.dylib");
                        if (n > 0 && (size_t)n < sizeof(mtl_path) - dlen) {
                            h = dlopen(mtl_path, RTLD_LAZY | RTLD_NOLOAD);
                        }
                    }
                }
            }
            if (!h) {
                h = dlopen("/Library/GPUBundles/V9AV1/libv9mtlinitfix.dylib", RTLD_LAZY | RTLD_NOLOAD);
            }
            if (h) {
                fn = (V9MtlIsInternalSyncFn)dlsym(h, "v9mtlinitfix_is_internal_sync_surface");
            }
            if (!fn) {
                fn = (V9MtlIsInternalSyncFn)dlsym(RTLD_DEFAULT, "v9mtlinitfix_is_internal_sync_surface");
            }
            if (fn) {
                __atomic_store_n(&g_fn_mtl_is_internal_sync, fn, __ATOMIC_RELEASE);
            }
            __atomic_store_n(&g_fn_mtl_sync_last_img_count, icnt, __ATOMIC_RELEASE);
        }
    }
    if (fn && fn(sid)) {
        __atomic_fetch_add(&g_stat_internal_sync_skips, 1ull, __ATOMIC_RELAXED);
        return true;
    }
    if (tex && g_sel_label && [tex respondsToSelector:g_sel_label]) {
        id lbl = ((id (*)(id, SEL))objc_msgSend)(tex, g_sel_label);
        if (lbl && [lbl isKindOfClass:[NSString class]] &&
            [(NSString *)lbl isEqualToString:@"com.k3502za.v9mtlinitfix.internal.syncTex"]) {
            __atomic_fetch_add(&g_stat_internal_sync_skips, 1ull, __ATOMIC_RELAXED);
            return true;
        }
    }
    return false;
}

static inline bool is_internal_mtlinitfix_sync_tex(id tex, IOSurfaceRef ios, uint32_t sid) {
    if (__builtin_expect(IOSurfaceGetWidth(ios) <= 4 && IOSurfaceGetHeight(ios) <= 4, 0)) {
        return is_internal_mtlinitfix_sync_tex_slow(tex, sid);
    }
    return false;
}

static __attribute__((noinline)) TexSidInfo inspect_iosurface_sids_slow(id tex, IOSurfaceRef ios, bool require_hdr_write, bool check_xq, bool query_xq_write) {
    TexSidInfo res = {0, 0, false};
    OSType fmt = IOSurfaceGetPixelFormat(ios);
    bool hdr = is_hdr10_fourcc(fmt);
    if (__builtin_expect(hdr, 0)) {
        uint32_t sid = (uint32_t)IOSurfaceGetID(ios);
        bool have_usage = false;
        NSUInteger usage = 0;
        if (require_hdr_write) {
            usage = ((NSUInteger (*)(id, SEL))objc_msgSend)(tex, g_sel_usage);
            have_usage = true;
            if ((usage & MTLTextureUsageShaderWrite) != 0) res.hdr_sid = sid;
        } else {
            res.hdr_sid = sid;
        }
        if (check_xq && !is_internal_mtlinitfix_sync_tex(tex, ios, sid)) {
            if (query_xq_write) {
                if (!have_usage) usage = ((NSUInteger (*)(id, SEL))objc_msgSend)(tex, g_sel_usage);
                res.xq_write = ((usage & MTLTextureUsageShaderWrite) != 0);
            }
            res.xq_sid = sid;
            __atomic_fetch_add(&g_stat_hdr10_xq_records, 1ull, __ATOMIC_RELAXED);
        }
        return res;
    }
    if (check_xq && is_xq_iosurf_fourcc(fmt)) {
        uint32_t sid = (uint32_t)IOSurfaceGetID(ios);
        if (is_internal_mtlinitfix_sync_tex(tex, ios, sid)) return res;
        if (query_xq_write) {
            NSUInteger usage = ((NSUInteger (*)(id, SEL))objc_msgSend)(tex, g_sel_usage);
            res.xq_write = ((usage & MTLTextureUsageShaderWrite) != 0);
        }
        res.xq_sid = sid;
    }
    return res;
}

static inline __attribute__((always_inline)) TexSidInfo inspect_texture_sids(id tex, bool require_hdr_write, bool check_xq, bool query_xq_write) {
    TexSidInfo res = {0, 0, false};
    if (__builtin_expect(!is_metal_io_tex(tex), 0)) return res;
    IOSurfaceRef ios = ((IOSurfaceRef (*)(id, SEL))objc_msgSend)(tex, g_sel_iosurface);
    if (__builtin_expect(!ios, 1)) return res;
    return inspect_iosurface_sids_slow(tex, ios, require_hdr_write, check_xq, query_xq_write);
}

static inline uint32_t texture_xq_sid(id tex, bool *out_has_shader_write) {
    if (out_has_shader_write) *out_has_shader_write = false;
    if (g_is_system_compositor) return 0;
    if (__builtin_expect(!is_metal_io_tex(tex), 0)) return 0;

    IOSurfaceRef ios = ((IOSurfaceRef (*)(id, SEL))objc_msgSend)(tex, g_sel_iosurface);
    if (__builtin_expect(!ios, 1)) return 0;
    OSType fmt = IOSurfaceGetPixelFormat(ios);
    bool hdr = is_hdr10_fourcc(fmt);
    if (!hdr && !is_xq_iosurf_fourcc(fmt)) return 0;

    uint32_t sid = (uint32_t)IOSurfaceGetID(ios);
    if (is_internal_mtlinitfix_sync_tex(tex, ios, sid)) return 0;
    if (hdr) __atomic_fetch_add(&g_stat_hdr10_xq_records, 1ull, __ATOMIC_RELAXED);

    if (out_has_shader_write) {
        NSUInteger usage = ((NSUInteger (*)(id, SEL))objc_msgSend)(tex, g_sel_usage);
        *out_has_shader_write = ((usage & MTLTextureUsageShaderWrite) != 0);
    }
    return sid;
}

static inline const uint32_t *sid_arr_c(const uint32_t *inl, const uint32_t *heap) {
    return heap ? heap : inl;
}

static inline bool flight_is_hazard(const HdrNode *n) {
    return n->hazard || n->enqueue_pending || !n->eligible;
}

static inline void reset_node_heap(HdrNode *n) {
    PendingCB *p = &n->state;
    if (__builtin_expect(p->write_heap != NULL, 0))    { free(p->write_heap);    p->write_heap = NULL; }
    if (__builtin_expect(p->read_heap != NULL, 0))     { free(p->read_heap);     p->read_heap = NULL; }
    if (__builtin_expect(p->xq_write_heap != NULL, 0)) { free(p->xq_write_heap); p->xq_write_heap = NULL; }
    if (__builtin_expect(p->xq_read_heap != NULL, 0))  { free(p->xq_read_heap);  p->xq_read_heap = NULL; }
}

static inline void reset_node_fields(HdrNode *n) {
    n->state.cb = NULL;
    n->state.enqueued_queue = NULL;
    n->state.write_heap = NULL;
    n->state.read_heap = NULL;
    n->state.xq_write_heap = NULL;
    n->state.xq_read_heap = NULL;
    n->state.write_count = 0;
    n->state.read_count = 0;
    n->state.xq_write_count = 0;
    n->state.xq_read_count = 0;
    n->state.write_cap = HDR_INLINE_W;
    n->state.read_cap = HDR_INLINE_R;
    n->state.xq_write_cap = HDR_INLINE_XQW;
    n->state.xq_read_cap = HDR_INLINE_XQR;
    n->state.has_event_wait = false;
    n->ticket = 0;
    n->queue = NULL;
    n->eligible = false;
    n->hazard = false;
    n->enqueue_pending = false;
    n->next = NULL;
}

static inline HdrNode *alloc_node_locked(void) {
    HdrNode *n;
    if (__builtin_expect(g_node_freelist != NULL, 1)) {
        n = g_node_freelist;
        g_node_freelist = n->next;
        g_node_freelist_count--;
    } else {
        n = (HdrNode *)malloc(sizeof(*n));
        if (!n) {
            __atomic_fetch_add(&g_stat_alloc_failures, 1ull, __ATOMIC_RELAXED);
            return NULL;
        }
    }
    reset_node_fields(n);
    return n;
}

static inline void recycle_node_list(HdrNode *list) {
    if (!list) return;
    // Free any overflow heap arrays outside g_lock.
    HdrNode *tail = list;
    uint32_t cnt = 1;
    reset_node_heap(tail);
    while (tail->next) {
        tail = tail->next;
        reset_node_heap(tail);
        cnt++;
    }
    HdrNode *to_free = NULL;
    os_unfair_lock_lock(&g_lock);
    if (g_node_freelist_count + cnt <= HDR_FREELIST_MAX) {
        tail->next = g_node_freelist;
        g_node_freelist = list;
        g_node_freelist_count += cnt;
    } else {
        HdrNode *cur = list;
        while (cur) {
            HdrNode *nxt = cur->next;
            if (g_node_freelist_count < HDR_FREELIST_MAX) {
                cur->next = g_node_freelist;
                g_node_freelist = cur;
                g_node_freelist_count++;
            } else {
                cur->next = to_free;
                to_free = cur;
            }
            cur = nxt;
        }
    }
    os_unfair_lock_unlock(&g_lock);
    while (to_free) {
        HdrNode *nxt = to_free->next;
        free(to_free);
        to_free = nxt;
    }
}

static inline void recycle_node_locked_or_free(HdrNode *n, HdrNode **deferred_free) {
    PendingCB *p = &n->state;
    if (__builtin_expect(!p->write_heap && !p->read_heap && !p->xq_write_heap && !p->xq_read_heap &&
                         g_node_freelist_count < HDR_FREELIST_MAX, 1)) {
        n->next = g_node_freelist;
        g_node_freelist = n;
        g_node_freelist_count++;
    } else {
        n->next = *deferred_free;
        *deferred_free = n;
    }
}

static inline void broadcast_xq_waiters(void) {
    pthread_mutex_lock(&g_xq_wait_mtx);
    pthread_cond_broadcast(&g_xq_wait_cv);
    pthread_mutex_unlock(&g_xq_wait_mtx);
}

static inline bool waiters_present_locked(void) {
    // Synchronized via g_lock against wait_flight_conflicts incrementing g_xq_waiters before g_lock.
    return __atomic_load_n(&g_xq_waiters, __ATOMIC_RELAXED) > 0;
}

static PendingCB *find_or_alloc_pending_locked(void *cb, bool create) {
    for (HdrNode *n = g_pending_nodes; n; n = n->next) {
        if (n->state.cb == cb) return &n->state;
    }
    if (!create) return NULL;
    HdrNode *n = alloc_node_locked();
    if (!n) return NULL;
    n->state.cb = cb;
    n->next = g_pending_nodes;
    g_pending_nodes = n;
    __atomic_fetch_add(&g_pending_count, 1u, __ATOMIC_RELEASE);
    return &n->state;
}

static inline bool append_sid_unique_inline(uint32_t *inl, uint32_t **heap, size_t *count, size_t *cap, uint32_t sid) {
    uint32_t *arr = *heap ? *heap : inl;
    size_t n = *count;
    for (size_t i = 0; i < n; i++) {
        if (arr[i] == sid) return true;
    }
    if (__builtin_expect(n == *cap, 0)) {
        size_t next = (*cap) * 2;
        if (next < *cap || next > SIZE_MAX / sizeof(uint32_t)) return false;
        uint32_t *p;
        if (*heap) {
            p = (uint32_t *)realloc(*heap, next * sizeof(uint32_t));
        } else {
            p = (uint32_t *)malloc(next * sizeof(uint32_t));
            if (p) memcpy(p, inl, n * sizeof(uint32_t));
        }
        if (!p) return false;
        *heap = p;
        *cap = next;
        arr = p;
    }
    arr[n] = sid;
    *count = n + 1;
    return true;
}

static inline bool append_cb_surface_locked(PendingCB *p, uint32_t sid, bool write, bool xq) {
    if (xq && write) return append_sid_unique_inline(p->xq_write_inline, &p->xq_write_heap, &p->xq_write_count, &p->xq_write_cap, sid);
    if (xq)          return append_sid_unique_inline(p->xq_read_inline,  &p->xq_read_heap,  &p->xq_read_count,  &p->xq_read_cap,  sid);
    if (write)       return append_sid_unique_inline(p->write_inline,    &p->write_heap,    &p->write_count,    &p->write_cap,    sid);
    return                  append_sid_unique_inline(p->read_inline,     &p->read_heap,     &p->read_count,     &p->read_cap,     sid);
}

static void record_cb_surface_kind(id cb, uint32_t sid, bool write, bool xq) {
    if (!cb || !sid) return;
    os_unfair_lock_lock(&g_lock);
    PendingCB *p = find_or_alloc_pending_locked((void *)cb, true);
    bool ok = (p != NULL);
    if (p) ok = append_cb_surface_locked(p, sid, write, xq);
    if (!ok && p) __atomic_fetch_add(&g_stat_alloc_failures, 1ull, __ATOMIC_RELAXED);
    os_unfair_lock_unlock(&g_lock);
}

static __attribute__((unused)) inline void record_cb_surface(id cb, uint32_t sid, bool write) { record_cb_surface_kind(cb, sid, write, false); }
static __attribute__((unused)) inline void record_cb_xq_surface(id cb, uint32_t sid, bool write) { record_cb_surface_kind(cb, sid, write, true); }

static void record_cb_both_sids(id cb, uint32_t hdr_sid, bool hdr_write, uint32_t xq_sid, bool xq_write) {
    if (!cb || (!hdr_sid && !xq_sid)) return;
    os_unfair_lock_lock(&g_lock);
    PendingCB *p = find_or_alloc_pending_locked((void *)cb, true);
    if (p) {
        if (hdr_sid && !append_cb_surface_locked(p, hdr_sid, hdr_write, false))
            __atomic_fetch_add(&g_stat_alloc_failures, 1ull, __ATOMIC_RELAXED);
        if (xq_sid && !append_cb_surface_locked(p, xq_sid, xq_write, true))
            __atomic_fetch_add(&g_stat_alloc_failures, 1ull, __ATOMIC_RELAXED);
    }
    os_unfair_lock_unlock(&g_lock);
}

static bool drop_pending_cb(id cb) {
    if (__builtin_expect(__atomic_load_n(&g_pending_count, __ATOMIC_ACQUIRE) == 0, 1)) return false;
    HdrNode *deferred = NULL;
    bool found = false;
    bool wake = false;
    os_unfair_lock_lock(&g_lock);
    for (HdrNode **p = &g_pending_nodes; *p; p = &(*p)->next) {
        if ((*p)->state.cb == (void *)cb) {
            HdrNode *removed = *p;
            *p = removed->next;
            __atomic_fetch_sub(&g_pending_count, 1u, __ATOMIC_RELEASE);
            if (removed->state.enqueued_queue != NULL) g_pending_enqueued_count--;
            recycle_node_locked_or_free(removed, &deferred);
            found = true;
            wake = waiters_present_locked();
            break;
        }
    }
    os_unfair_lock_unlock(&g_lock);
    if (deferred) recycle_node_list(deferred);
    if (wake) broadcast_xq_waiters();
    return found;
}

static void note_event_wait_cb(id cb) {
    os_unfair_lock_lock(&g_lock);
    PendingCB *p = find_or_alloc_pending_locked((void *)cb, true);
    if (p) p->has_event_wait = true;
    os_unfair_lock_unlock(&g_lock);
}

static void record_enqueued_cb(id cb, void *q) {
    bool wake = false;
    os_unfair_lock_lock(&g_lock);
    for (HdrNode *n = g_flights; n; n = n->next) {
        if (n->state.cb == (void *)cb) {
            os_unfair_lock_unlock(&g_lock);
            return;
        }
    }
    PendingCB *p = find_or_alloc_pending_locked((void *)cb, true);
    if (p) {
        if (p->enqueued_queue == NULL && q != NULL) g_pending_enqueued_count++;
        else if (p->enqueued_queue != NULL && q == NULL) g_pending_enqueued_count--;
        p->enqueued_queue = q;
    }
    wake = waiters_present_locked();
    os_unfair_lock_unlock(&g_lock);
    if (__builtin_expect(wake, 0)) broadcast_xq_waiters();
}

static inline uint64_t uptime_ns(void) {
    struct timespec ts;
    clock_gettime(CLOCK_UPTIME_RAW, &ts);
    return (uint64_t)ts.tv_sec * 1000000000ull + (uint64_t)ts.tv_nsec;
}

static inline bool queue_has_hazard_locked(void *q, void *self) {
    if (__builtin_expect(g_flight_hazard_count == 0 && g_pending_enqueued_count == 0, 1)) return false;
    if (g_flight_hazard_count > 0) {
        for (HdrNode *n = g_flights; n; n = n->next) {
            if (n->queue == q && n->state.cb != self && flight_is_hazard(n)) return true;
        }
    }
    if (g_pending_enqueued_count > 0) {
        for (HdrNode *n = g_pending_nodes; n; n = n->next) {
            if (n->state.enqueued_queue == q && n->state.cb != self) return true;
        }
    }
    return false;
}

typedef struct {
    uint64_t ticket;
    uint32_t raw_sid;
    uint32_t xq_write_sid;
    bool has_wait;
    bool was_enqueued;
} HdrSubmitInfo;

static bool take_pending_submit(id cb, void *q, bool can_publish, HdrSubmitInfo *out) {
    if (__atomic_load_n(&g_pending_count, __ATOMIC_ACQUIRE) == 0) return false;
    bool found = false;
    bool wake = false;
    os_unfair_lock_lock(&g_lock);
    for (HdrNode **link = &g_pending_nodes; *link; link = &(*link)->next) {
        if ((*link)->state.cb != (void *)cb) continue;
        HdrNode *n = *link;
        *link = n->next;
        __atomic_fetch_sub(&g_pending_count, 1u, __ATOMIC_RELEASE);
        PendingCB *p = &n->state;
        bool was_enq = (p->enqueued_queue != NULL);
        if (was_enq) g_pending_enqueued_count--;

        out->raw_sid = p->write_count ? sid_arr_c(p->write_inline, p->write_heap)[0] : 0u;
        out->xq_write_sid = p->xq_write_count ? sid_arr_c(p->xq_write_inline, p->xq_write_heap)[0] : 0u;
        out->has_wait = p->has_event_wait;
        out->was_enqueued = was_enq;

        n->hazard = p->has_event_wait;
        n->enqueue_pending = was_enq;
        n->eligible = can_publish;
        n->gpu_done = false;
        n->queue = q;
        n->ticket = ++g_reader_gen;
        n->next = g_flights;
        g_flights = n;
        if (flight_is_hazard(n)) g_flight_hazard_count++;
        __atomic_fetch_add(&g_flight_count, 1u, __ATOMIC_RELEASE);

        out->ticket = n->ticket;
        found = true;
        wake = waiters_present_locked();
        break;
    }
    os_unfair_lock_unlock(&g_lock);
    if (__builtin_expect(wake, 0)) broadcast_xq_waiters();
    return found;
}

static bool flight_may_cpu_wait(uint64_t ticket) {
    if (!ticket || __builtin_expect(__atomic_load_n(&g_flight_count, __ATOMIC_ACQUIRE) == 0, 0)) return false;
    bool allowed = false;
    os_unfair_lock_lock(&g_lock);
    for (HdrNode *n = g_flights; n; n = n->next) {
        if (n->ticket == ticket) {
            allowed = !flight_is_hazard(n) && !queue_has_hazard_locked(n->queue, n->state.cb);
            break;
        }
    }
    os_unfair_lock_unlock(&g_lock);
    return allowed;
}

static void publish_flight(uint64_t ticket) {
    if (!ticket || __builtin_expect(__atomic_load_n(&g_flight_count, __ATOMIC_ACQUIRE) == 0, 0)) return;
    bool wake = false;
    os_unfair_lock_lock(&g_lock);
    for (HdrNode *n = g_flights; n; n = n->next) {
        if (n->ticket == ticket) {
            bool was_haz = flight_is_hazard(n);
            n->eligible = true;
            n->enqueue_pending = false;
            bool now_haz = flight_is_hazard(n);
            if (was_haz && !now_haz) g_flight_hazard_count--;
            wake = waiters_present_locked();
            break;
        }
    }
    os_unfair_lock_unlock(&g_lock);
    if (__builtin_expect(wake, 0)) broadcast_xq_waiters();
}

static void mark_cb_gpu_done(void *cb) {
    if (!cb || __builtin_expect(__atomic_load_n(&g_flight_count, __ATOMIC_ACQUIRE) == 0, 0)) return;
    bool wake = false;
    os_unfair_lock_lock(&g_lock);
    for (HdrNode *n = g_flights; n; n = n->next) {
        if (n->state.cb == cb && !n->gpu_done) {
            n->gpu_done = true;
            wake = waiters_present_locked();
            break;
        }
    }
    os_unfair_lock_unlock(&g_lock);
    if (__builtin_expect(wake, 0)) broadcast_xq_waiters();
}

static uint64_t get_gpu_wait_timeout_ns(void) {
    if (!__atomic_load_n(&g_gpu_wait_timeout_inited, __ATOMIC_ACQUIRE)) {
        const char *env = getenv("V9HDR10_GPU_WAIT_TIMEOUT_MS");
        uint64_t val = XQ_WAIT_TIMEOUT_NS;
        if (env && *env) {
            long ms = strtol(env, NULL, 10);
            if (ms > 0 && ms <= 5000) val = (uint64_t)ms * 1000000ull;
        }
        __atomic_store_n(&g_gpu_wait_timeout_ns, val, __ATOMIC_RELEASE);
        __atomic_store_n(&g_gpu_wait_timeout_inited, 1, __ATOMIC_RELEASE);
    }
    return __atomic_load_n(&g_gpu_wait_timeout_ns, __ATOMIC_ACQUIRE);
}

static void record_gpu_wait_sample(uint64_t elapsed_ns) {
    __atomic_fetch_add(&g_stat_gpu_done_waits, 1ull, __ATOMIC_RELAXED);
    uint64_t prevMax = __atomic_load_n(&g_stat_gpu_done_max_ns, __ATOMIC_RELAXED);
    while (elapsed_ns > prevMax &&
           !__atomic_compare_exchange_n(&g_stat_gpu_done_max_ns, &prevMax, elapsed_ns, true,
                                        __ATOMIC_RELAXED, __ATOMIC_RELAXED)) {
    }
    size_t bucket = 7;
    if (elapsed_ns < 250000ull) bucket = 0;
    else if (elapsed_ns < 1000000ull) bucket = 1;
    else if (elapsed_ns < 4000000ull) bucket = 2;
    else if (elapsed_ns < 16000000ull) bucket = 3;
    else if (elapsed_ns < 50000000ull) bucket = 4;
    else if (elapsed_ns < 150000000ull) bucket = 5;
    else if (elapsed_ns < 300000000ull) bucket = 6;
    __atomic_fetch_add(&g_stat_gpu_wait_hist[bucket], 1ull, __ATOMIC_RELAXED);
}

static bool flight_is_gpu_done_locked(uint64_t ticket) {
    for (HdrNode *n = g_flights; n; n = n->next) {
        if (n->ticket == ticket) return n->gpu_done;
    }
    return true; // removed by complete_flight / cleanup_cb_dealloc
}

// Waits boundedly for GPU execution of `ticket` WITHOUT waiting for app addCompletedHandler:
// blocks to return (eliminates H4 deadlock and H2 unbounded waits).
static bool wait_cb_gpu_done_bounded(uint64_t ticket, uint64_t max_wait_ns) {
    if (!ticket) return true;
    if (max_wait_ns == 0) {
        __atomic_fetch_add(&g_stat_gpu_done_deadline_skips, 1ull, __ATOMIC_RELAXED);
        return false;
    }
    if (__atomic_load_n(&g_flight_count, __ATOMIC_ACQUIRE) == 0) return true;
    os_unfair_lock_lock(&g_lock);
    bool fast_done = flight_is_gpu_done_locked(ticket);
    os_unfair_lock_unlock(&g_lock);
    if (fast_done) return true;

    uint64_t start = uptime_ns();
    uint64_t deadline = start + max_wait_ns;
    for (;;) {
        pthread_mutex_lock(&g_xq_wait_mtx);
        __atomic_fetch_add(&g_xq_waiters, 1, __ATOMIC_SEQ_CST);
        os_unfair_lock_lock(&g_lock);
        bool done = flight_is_gpu_done_locked(ticket);
        os_unfair_lock_unlock(&g_lock);
        if (done) {
            __atomic_fetch_sub(&g_xq_waiters, 1, __ATOMIC_SEQ_CST);
            pthread_mutex_unlock(&g_xq_wait_mtx);
            record_gpu_wait_sample(uptime_ns() - start);
            return true;
        }
        uint64_t now = uptime_ns();
        if (now >= deadline) {
            __atomic_fetch_add(&g_stat_gpu_done_timeouts, 1ull, __ATOMIC_RELAXED);
            __atomic_fetch_sub(&g_xq_waiters, 1, __ATOMIC_SEQ_CST);
            pthread_mutex_unlock(&g_xq_wait_mtx);
            record_gpu_wait_sample(now - start);
            return false;
        }
        uint64_t rem = deadline - now;
        struct timespec rel = { (time_t)(rem / 1000000000ull), (long)(rem % 1000000000ull) };
        pthread_cond_timedwait_relative_np(&g_xq_wait_cv, &g_xq_wait_mtx, &rel);
        __atomic_fetch_sub(&g_xq_waiters, 1, __ATOMIC_SEQ_CST);
        pthread_mutex_unlock(&g_xq_wait_mtx);
    }
}

static uint64_t remaining_ns_for_mach_deadline(uint64_t mach_deadline) {
    uint64_t cap = get_gpu_wait_timeout_ns();
    if (mach_deadline == 0) return cap;
    if (g_timebase.denom == 0) mach_timebase_info(&g_timebase);
    uint64_t now = mach_absolute_time();
    if (mach_deadline <= now) return 0;
    uint64_t dt = mach_deadline - now;
    uint64_t ns = (g_timebase.numer == g_timebase.denom)
                      ? dt
                      : (uint64_t)((__uint128_t)dt * g_timebase.numer / g_timebase.denom);
    return (ns < cap) ? ns : cap;
}

static void complete_flight(uint64_t ticket) {
    if (!ticket || __builtin_expect(__atomic_load_n(&g_flight_count, __ATOMIC_ACQUIRE) == 0, 0)) return;
    HdrNode *deferred = NULL;
    bool wake = false;
    os_unfair_lock_lock(&g_lock);
    for (HdrNode **p = &g_flights; *p; p = &(*p)->next) {
        if ((*p)->ticket == ticket) {
            HdrNode *removed = *p;
            *p = removed->next;
            if (flight_is_hazard(removed)) g_flight_hazard_count--;
            __atomic_fetch_sub(&g_flight_count, 1u, __ATOMIC_RELEASE);
            recycle_node_locked_or_free(removed, &deferred);
            wake = waiters_present_locked();
            break;
        }
    }
    os_unfair_lock_unlock(&g_lock);
    if (__builtin_expect(deferred != NULL, 0)) recycle_node_list(deferred);
    if (__builtin_expect(wake, 0)) broadcast_xq_waiters();
}

static void cleanup_cb_dealloc(void *cb) {
    if (__builtin_expect(__atomic_load_n(&g_pending_count, __ATOMIC_ACQUIRE) == 0 &&
                         __atomic_load_n(&g_flight_count, __ATOMIC_ACQUIRE) == 0, 1)) {
        return;
    }
    HdrNode *deferred = NULL;
    bool any = false;
    bool wake = false;
    os_unfair_lock_lock(&g_lock);
    if (g_pending_nodes) {
        for (HdrNode **p = &g_pending_nodes; *p; p = &(*p)->next) {
            if ((*p)->state.cb == cb) {
                HdrNode *removed = *p;
                *p = removed->next;
                __atomic_fetch_sub(&g_pending_count, 1u, __ATOMIC_RELEASE);
                if (removed->state.enqueued_queue != NULL) g_pending_enqueued_count--;
                recycle_node_locked_or_free(removed, &deferred);
                any = true;
                break;
            }
        }
    }
    if (g_flights) {
        uint32_t rc = 0;
        for (HdrNode **p = &g_flights; *p; ) {
            HdrNode *n = *p;
            if (n->state.cb == cb) {
                *p = n->next;
                if (flight_is_hazard(n)) g_flight_hazard_count--;
                recycle_node_locked_or_free(n, &deferred);
                rc++;
                any = true;
            } else {
                p = &n->next;
            }
        }
        if (rc) __atomic_fetch_sub(&g_flight_count, rc, __ATOMIC_RELEASE);
    }
    if (any) wake = waiters_present_locked();
    os_unfair_lock_unlock(&g_lock);
    if (__builtin_expect(deferred != NULL, 0)) recycle_node_list(deferred);
    if (__builtin_expect(wake, 0)) broadcast_xq_waiters();
}

static void clear_queue_hazards(void *q) {
    ca_queue_evict(q);
    if (__builtin_expect(__atomic_load_n(&g_flight_count, __ATOMIC_ACQUIRE) == 0, 1)) return;
    HdrNode *deferred = NULL;
    uint32_t removed_count = 0;
    bool wake = false;
    os_unfair_lock_lock(&g_lock);
    for (HdrNode **p = &g_flights; *p; ) {
        HdrNode *n = *p;
        if (n->queue == q) {
            *p = n->next;
            if (flight_is_hazard(n)) g_flight_hazard_count--;
            recycle_node_locked_or_free(n, &deferred);
            removed_count++;
        } else {
            p = &n->next;
        }
    }
    if (removed_count) {
        __atomic_fetch_sub(&g_flight_count, removed_count, __ATOMIC_RELEASE);
        wake = waiters_present_locked();
    }
    os_unfair_lock_unlock(&g_lock);
    if (deferred) recycle_node_list(deferred);
    if (__builtin_expect(wake, 0)) broadcast_xq_waiters();
}

static inline bool sids_intersect(const uint32_t *a, size_t na, const uint32_t *b, size_t nb) {
    if (!na || !nb) return false;
    for (size_t i = 0; i < na; i++) {
        uint32_t v = a[i];
        for (size_t j = 0; j < nb; j++) {
            if (v == b[j]) return true;
        }
    }
    return false;
}

static bool flight_conflict_locked(uint64_t ticket, bool xq, uint64_t *raw, uint64_t *war) {
    HdrNode *self = NULL;
    for (HdrNode *n = g_flights; n; n = n->next) {
        if (n->ticket == ticket) { self = n; break; }
    }
    if (!self || flight_is_hazard(self) || queue_has_hazard_locked(self->queue, self->state.cb)) return false;
    const PendingCB *p = &self->state;
    const uint32_t *p_w   = sid_arr_c(p->write_inline, p->write_heap);
    const uint32_t *p_xqw = sid_arr_c(p->xq_write_inline, p->xq_write_heap);
    const uint32_t *p_xqr = sid_arr_c(p->xq_read_inline, p->xq_read_heap);

    bool found = false;
    for (HdrNode *n = g_flights; n; n = n->next) {
        if (n->ticket >= ticket || n->queue == self->queue || __atomic_load_n(&n->gpu_done, __ATOMIC_ACQUIRE) || flight_is_hazard(n)) continue;
        const PendingCB *other = &n->state;
        const uint32_t *o_r   = sid_arr_c(other->read_inline, other->read_heap);
        const uint32_t *o_xqw = sid_arr_c(other->xq_write_inline, other->xq_write_heap);
        const uint32_t *o_xqr = sid_arr_c(other->xq_read_inline, other->xq_read_heap);

        bool hdrwar = sids_intersect(p_w, p->write_count, o_r, other->read_count);
        bool xraw = xq && (sids_intersect(p_xqr, p->xq_read_count, o_xqw, other->xq_write_count) ||
                           sids_intersect(p_xqw, p->xq_write_count, o_xqw, other->xq_write_count));
        bool xwar = xq && sids_intersect(p_xqw, p->xq_write_count, o_xqr, other->xq_read_count);
        if (!hdrwar && !xraw && !xwar) continue;
        if (queue_has_hazard_locked(n->queue, n->state.cb)) continue;
        found = true;
        if (raw && xraw) (*raw)++;
        if (war && (hdrwar || xwar)) (*war)++;
    }
    return found;
}

static void wait_flight_conflicts(uint64_t ticket, bool xq) {
    if (__builtin_expect(g_is_system_compositor || __atomic_load_n(&g_live_disabled, __ATOMIC_ACQUIRE), 0)) return;
    if (__builtin_expect(__atomic_load_n(&g_flight_count, __ATOMIC_ACQUIRE) <= 1, 1)) return;
    if (__builtin_expect(in_internal_nonblocking_callback(), 0)) return;
    os_unfair_lock_lock(&g_lock);
    bool fast_conflict = flight_conflict_locked(ticket, xq, NULL, NULL);
    os_unfair_lock_unlock(&g_lock);
    if (__builtin_expect(!fast_conflict, 1)) return;

    uint64_t deadline = uptime_ns() + XQ_WAIT_TIMEOUT_NS;
    bool counted = false;
    for (;;) {
        pthread_mutex_lock(&g_xq_wait_mtx);
        __atomic_fetch_add(&g_xq_waiters, 1, __ATOMIC_SEQ_CST);
        uint64_t raw = 0, war = 0;
        os_unfair_lock_lock(&g_lock);
        bool conflict = flight_conflict_locked(ticket, xq, &raw, &war);
        os_unfair_lock_unlock(&g_lock);
        if (!counted && conflict) {
            counted = true;
            __atomic_fetch_add(&g_stat_xq_raw_waits, raw, __ATOMIC_RELAXED);
            __atomic_fetch_add(&g_stat_xq_war_waits, war, __ATOMIC_RELAXED);
            __atomic_fetch_add(&g_stat_war_waits, war, __ATOMIC_RELAXED);
        }
        if (!conflict) {
            __atomic_fetch_sub(&g_xq_waiters, 1, __ATOMIC_SEQ_CST);
            pthread_mutex_unlock(&g_xq_wait_mtx);
            return;
        }
        uint64_t now = uptime_ns();
        if (now >= deadline) {
            __atomic_fetch_add(&g_stat_xq_timeouts, 1ull, __ATOMIC_RELAXED);
            __atomic_fetch_sub(&g_xq_waiters, 1, __ATOMIC_SEQ_CST);
            pthread_mutex_unlock(&g_xq_wait_mtx);
            return;
        }
        uint64_t rem = deadline - now;
        struct timespec rel = { (time_t)(rem / 1000000000ull), (long)(rem % 1000000000ull) };
        pthread_cond_timedwait_relative_np(&g_xq_wait_cv, &g_xq_wait_mtx, &rel);
        __atomic_fetch_sub(&g_xq_waiters, 1, __ATOMIC_SEQ_CST);
        pthread_mutex_unlock(&g_xq_wait_mtx);
    }
}

static void finish_raw_wait_after_submit(id cb_obj, uint64_t ticket, uint32_t sid, uint64_t max_wait_ns, const char *via) {
    (void)cb_obj;
    if (__builtin_expect(in_internal_nonblocking_callback(), 0)) return;
    (void)wait_cb_gpu_done_bounded(ticket, max_wait_ns);
    uint64_t n = __atomic_fetch_add(&g_stat_raw_waits, 1ull, __ATOMIC_RELAXED) + 1;
    if (__builtin_expect(n == 1 || (__atomic_load_n(&g_log_enabled, __ATOMIC_RELAXED) && (n <= 5 || (n % 60) == 0)), 0)) {
        unsigned long long war = (unsigned long long)__atomic_load_n(&g_stat_war_waits, __ATOMIC_RELAXED);
        unsigned long long evs = (unsigned long long)__atomic_load_n(&g_stat_ev_skips, __ATOMIC_RELAXED);
        os_log_t lg = hdr_oslog();
        if (lg) {
            os_log(lg, "v9hdr10sync v4.13[%{public}s] via=%{public}s raw_waits=%llu war_waits=%llu ev_skips=%llu sid=0x%x",
                   getprogname() ? getprogname() : "?", via, (unsigned long long)n, war, evs, sid);
        }
        if (__atomic_load_n(&g_log_enabled, __ATOMIC_RELAXED)) {
            fprintf(stderr, "[v9hdr10sync v4.13:%s pid=%d] via=%s raw_waits=%llu war_waits=%llu ev_skips=%llu sid=0x%x\n",
                    getprogname() ? getprogname() : "?", (int)getpid(), via,
                    (unsigned long long)n, war, evs, sid);
        }
    }
}

static void finish_cgiosurf_wait_after_submit(id cb_obj, uint64_t ticket, uint32_t sid, uint64_t max_wait_ns, const char *via) {
    (void)cb_obj;
    if (__builtin_expect(in_internal_nonblocking_callback(), 0)) return;
    (void)wait_cb_gpu_done_bounded(ticket, max_wait_ns);
    uint64_t n = __atomic_fetch_add(&g_stat_cgiosurf_waits, 1ull, __ATOMIC_RELAXED) + 1;
    if (__builtin_expect(n == 1 || (__atomic_load_n(&g_log_enabled, __ATOMIC_RELAXED) && (n <= 5 || (n % 120) == 0)), 0)) {
        const char *prog = getprogname() ? getprogname() : "?";
        os_log_t lg = hdr_oslog();
        if (lg) {
            os_log(lg, "v9hdr10sync v4.13[%{public}s] cgiosurf_sync via=%{public}s waits=%llu sid=0x%x",
                   prog, via, (unsigned long long)n, sid);
        }
        if (__atomic_load_n(&g_log_enabled, __ATOMIC_RELAXED)) {
            fprintf(stderr, "[v9hdr10sync v4.13:%s pid=%d] cgiosurf_sync via=%s waits=%llu sid=0x%x\n",
                    prog, (int)getpid(), via, (unsigned long long)n, sid);
        }
    }
}

static void finish_renderbox_wait_after_submit(id cb_obj, uint64_t ticket, uint32_t sid, uint64_t max_wait_ns, const char *via) {
    (void)cb_obj;
    if (__builtin_expect(in_internal_nonblocking_callback(), 0)) return;
    (void)wait_cb_gpu_done_bounded(ticket, max_wait_ns);
    uint64_t n = __atomic_fetch_add(&g_stat_renderbox_waits, 1ull, __ATOMIC_RELAXED) + 1;
    if (__builtin_expect(n == 1 || (__atomic_load_n(&g_log_enabled, __ATOMIC_RELAXED) && (n <= 5 || (n % 120) == 0)), 0)) {
        const char *prog = getprogname() ? getprogname() : "?";
        os_log_t lg = hdr_oslog();
        if (lg) {
            os_log(lg, "v9hdr10sync v4.13[%{public}s] renderbox_sync via=%{public}s waits=%llu sid=0x%x",
                   prog, via, (unsigned long long)n, sid);
        }
        if (__atomic_load_n(&g_log_enabled, __ATOMIC_RELAXED)) {
            fprintf(stderr, "[v9hdr10sync v4.13:%s pid=%d] renderbox_sync via=%s waits=%llu sid=0x%x\n",
                    prog, (int)getpid(), via, (unsigned long long)n, sid);
        }
    }
}

static inline uint8_t read_wake_on_commit(id cb_obj) {
    if (g_ivar_wakeOnCommit <= 0) return 0;
    return *((const uint8_t *)cb_obj + g_ivar_wakeOnCommit);
}

static inline void *fast_cb_queue(id cb) {
    if (__builtin_expect(g_imp_cb_commandQueue && object_getClass(cb) == g_cls_igaccel_cb, 1)) {
        return (void *)g_imp_cb_commandQueue(cb, g_sel_commandQueue);
    }
    return (void *)((id (*)(id, SEL))objc_msgSend)(cb, g_sel_commandQueue);
}

static inline void fast_cb_add_completed(id cb, void (^handler)(id<MTLCommandBuffer>)) {
    if (__builtin_expect(g_imp_cb_addCompletedHandler && object_getClass(cb) == g_cls_igaccel_cb, 1)) {
        g_imp_cb_addCompletedHandler(cb, g_sel_addCompletedHandler, handler);
        return;
    }
    ((void (*)(id, SEL, void (^)(id<MTLCommandBuffer>)))objc_msgSend)(cb, g_sel_addCompletedHandler, handler);
}

// Forward declarations for lazy hooks
static void try_install_syphon_gl_sync(void);
static void try_install_calayer_sync(void);
static void try_install_drawable_sync(void);

static inline void check_pending_syphon_hooks(void) {
    if (__builtin_expect(__atomic_load_n(&g_syphon_check_pending, __ATOMIC_ACQUIRE) != 0, 0)) {
        if (__atomic_exchange_n(&g_syphon_check_pending, 0, __ATOMIC_ACQ_REL) != 0) {
            try_install_syphon_gl_sync();
            try_install_calayer_sync();
            try_install_drawable_sync();
        }
    }
}

// --- Swizzled Metal Methods ---

static id hook_renderEncDesc_common(id self, SEL _cmd, id desc, Encoder1ObjIMP origImp) {
    check_pending_syphon_hooks();
    id enc = origImp(self, _cmd, desc);
    if (__builtin_expect(!enc || !desc || g_is_system_compositor, 0)) return enc;
    if (__builtin_expect(is_iosurf_track_disabled(), 0)) return enc;

    uint32_t sids[16];
    size_t n_sids = 0;
    id atts = ((id (*)(id, SEL))objc_msgSend)(desc, g_sel_colorAttachments);
    if (atts) {
        for (NSUInteger i = 0; i < 8; i++) {
            id att = ((id (*)(id, SEL, NSUInteger))objc_msgSend)(atts, g_sel_objAtIdxSub, i);
            if (!att) continue;
            NSUInteger sa = ((NSUInteger (*)(id, SEL))objc_msgSend)(att, g_sel_storeAction);
            if (sa == MTLStoreActionDontCare) continue;
            id tex = ((id (*)(id, SEL))objc_msgSend)(att, g_sel_texture);
            if (tex) {
                uint32_t sid = texture_xq_sid(tex, NULL);
                if (sid != 0 && n_sids < 16) sids[n_sids++] = sid;
            }
            if (sa == MTLStoreActionMultisampleResolve || sa == MTLStoreActionStoreAndMultisampleResolve || sa == MTLStoreActionUnknown) {
                id rtex = ((id (*)(id, SEL))objc_msgSend)(att, g_sel_resolveTexture);
                if (rtex) {
                    uint32_t rsid = texture_xq_sid(rtex, NULL);
                    if (rsid != 0 && n_sids < 16) sids[n_sids++] = rsid;
                }
            }
        }
    }
    if (n_sids > 0) {
        os_unfair_lock_lock(&g_lock);
        PendingCB *p = find_or_alloc_pending_locked((void *)self, true);
        if (p) {
            for (size_t k = 0; k < n_sids; k++) {
                if (!append_cb_surface_locked(p, sids[k], true, true))
                    __atomic_fetch_add(&g_stat_alloc_failures, 1ull, __ATOMIC_RELAXED);
            }
        }
        os_unfair_lock_unlock(&g_lock);
    }
    return enc;
}

static id hook_renderEncDesc(id self, SEL _cmd, id desc) {
    return hook_renderEncDesc_common(self, _cmd, desc, g_orig_renderEncDesc);
}

static id hook_parallelRenderEncDesc(id self, SEL _cmd, id desc) {
    return hook_renderEncDesc_common(self, _cmd, desc, g_orig_parallelRenderEncDesc);
}

static void hook_ce_setTex(id self, SEL _cmd, id tex, NSUInteger idx) {
    g_orig_ce_setTex(self, _cmd, tex, idx);
    bool check_xq = !is_iosurf_track_disabled_cached();
    TexSidInfo ti = inspect_texture_sids(tex, true, check_xq, true);
    if (__builtin_expect(ti.hdr_sid != 0 || ti.xq_sid != 0, 0)) {
        id cb = ((id (*)(id, SEL))objc_msgSend)(self, g_sel_commandBuffer);
        record_cb_both_sids(cb, ti.hdr_sid, true, ti.xq_sid, ti.xq_write);
    }
}

static void hook_ce_setTexs(id self, SEL _cmd, const id *texs, NSRange range) {
    g_orig_ce_setTexs(self, _cmd, texs, range);
    if (!texs || range.length == 0) return;
    bool check_xq = !is_iosurf_track_disabled_cached();
    TexSidInfo batch[32];
    size_t nb = 0;
    id cb = nil;
    for (NSUInteger i = 0; i < range.length; i++) {
        TexSidInfo ti = inspect_texture_sids(texs[i], true, check_xq, true);
        if (__builtin_expect(ti.hdr_sid != 0 || ti.xq_sid != 0, 0)) {
            if (!cb) cb = ((id (*)(id, SEL))objc_msgSend)(self, g_sel_commandBuffer);
            if (nb < 32) batch[nb++] = ti;
            else record_cb_both_sids(cb, ti.hdr_sid, true, ti.xq_sid, ti.xq_write);
        }
    }
    if (nb > 0 && cb) {
        os_unfair_lock_lock(&g_lock);
        PendingCB *p = find_or_alloc_pending_locked((void *)cb, true);
        if (p) {
            for (size_t k = 0; k < nb; k++) {
                if (batch[k].hdr_sid && !append_cb_surface_locked(p, batch[k].hdr_sid, true, false))
                    __atomic_fetch_add(&g_stat_alloc_failures, 1ull, __ATOMIC_RELAXED);
                if (batch[k].xq_sid && !append_cb_surface_locked(p, batch[k].xq_sid, batch[k].xq_write, true))
                    __atomic_fetch_add(&g_stat_alloc_failures, 1ull, __ATOMIC_RELAXED);
            }
        }
        os_unfair_lock_unlock(&g_lock);
    }
}

static void hook_re_setFragTex(id self, SEL _cmd, id tex, NSUInteger idx) {
    g_orig_re_setFragTex(self, _cmd, tex, idx);
    bool check_xq = !is_xq_live_disabled_cached();
    TexSidInfo ti = inspect_texture_sids(tex, false, check_xq, false);
    if (__builtin_expect(ti.hdr_sid != 0 || ti.xq_sid != 0, 0)) {
        id cb = ((id (*)(id, SEL))objc_msgSend)(self, g_sel_commandBuffer);
        record_cb_both_sids(cb, ti.hdr_sid, false, ti.xq_sid, false);
    }
}

static void hook_re_setFragTexs(id self, SEL _cmd, const id *texs, NSRange range) {
    g_orig_re_setFragTexs(self, _cmd, texs, range);
    if (!texs || range.length == 0) return;
    bool check_xq = !is_xq_live_disabled_cached();
    TexSidInfo batch[32];
    size_t nb = 0;
    id cb = nil;
    for (NSUInteger i = 0; i < range.length; i++) {
        TexSidInfo ti = inspect_texture_sids(texs[i], false, check_xq, false);
        if (__builtin_expect(ti.hdr_sid != 0 || ti.xq_sid != 0, 0)) {
            if (!cb) cb = ((id (*)(id, SEL))objc_msgSend)(self, g_sel_commandBuffer);
            if (nb < 32) batch[nb++] = ti;
            else record_cb_both_sids(cb, ti.hdr_sid, false, ti.xq_sid, false);
        }
    }
    if (nb > 0 && cb) {
        os_unfair_lock_lock(&g_lock);
        PendingCB *p = find_or_alloc_pending_locked((void *)cb, true);
        if (p) {
            for (size_t k = 0; k < nb; k++) {
                if (batch[k].hdr_sid && !append_cb_surface_locked(p, batch[k].hdr_sid, false, false))
                    __atomic_fetch_add(&g_stat_alloc_failures, 1ull, __ATOMIC_RELAXED);
                if (batch[k].xq_sid && !append_cb_surface_locked(p, batch[k].xq_sid, false, true))
                    __atomic_fetch_add(&g_stat_alloc_failures, 1ull, __ATOMIC_RELAXED);
            }
        }
        os_unfair_lock_unlock(&g_lock);
    }
}

static void hook_re_setVertTex(id self, SEL _cmd, id tex, NSUInteger idx) {
    g_orig_re_setVertTex(self, _cmd, tex, idx);
    bool check_xq = !is_xq_live_disabled_cached();
    TexSidInfo ti = inspect_texture_sids(tex, false, check_xq, false);
    if (__builtin_expect(ti.hdr_sid != 0 || ti.xq_sid != 0, 0)) {
        id cb = ((id (*)(id, SEL))objc_msgSend)(self, g_sel_commandBuffer);
        record_cb_both_sids(cb, ti.hdr_sid, false, ti.xq_sid, false);
    }
}

static void hook_re_setVertTexs(id self, SEL _cmd, const id *texs, NSRange range) {
    g_orig_re_setVertTexs(self, _cmd, texs, range);
    if (!texs || range.length == 0) return;
    bool check_xq = !is_xq_live_disabled_cached();
    TexSidInfo batch[32];
    size_t nb = 0;
    id cb = nil;
    for (NSUInteger i = 0; i < range.length; i++) {
        TexSidInfo ti = inspect_texture_sids(texs[i], false, check_xq, false);
        if (__builtin_expect(ti.hdr_sid != 0 || ti.xq_sid != 0, 0)) {
            if (!cb) cb = ((id (*)(id, SEL))objc_msgSend)(self, g_sel_commandBuffer);
            if (nb < 32) batch[nb++] = ti;
            else record_cb_both_sids(cb, ti.hdr_sid, false, ti.xq_sid, false);
        }
    }
    if (nb > 0 && cb) {
        os_unfair_lock_lock(&g_lock);
        PendingCB *p = find_or_alloc_pending_locked((void *)cb, true);
        if (p) {
            for (size_t k = 0; k < nb; k++) {
                if (batch[k].hdr_sid && !append_cb_surface_locked(p, batch[k].hdr_sid, false, false))
                    __atomic_fetch_add(&g_stat_alloc_failures, 1ull, __ATOMIC_RELAXED);
                if (batch[k].xq_sid && !append_cb_surface_locked(p, batch[k].xq_sid, false, true))
                    __atomic_fetch_add(&g_stat_alloc_failures, 1ull, __ATOMIC_RELAXED);
            }
        }
        os_unfair_lock_unlock(&g_lock);
    }
}

static inline void record_blit_xq(id encoder, id srcTex, id dstTex) {
    if (__builtin_expect(g_is_system_compositor, 0)) return;
    if (__builtin_expect(is_iosurf_track_disabled(), 0)) return;
    uint32_t s = (srcTex && !is_xq_live_disabled_cached()) ? texture_xq_sid(srcTex, NULL) : 0u;
    uint32_t d = dstTex ? texture_xq_sid(dstTex, NULL) : 0u;
    if (__builtin_expect(s == 0 && d == 0, 1)) return;
    id cb = ((id (*)(id, SEL))objc_msgSend)(encoder, g_sel_commandBuffer);
    if (!cb) return;
    os_unfair_lock_lock(&g_lock);
    PendingCB *p = find_or_alloc_pending_locked((void *)cb, true);
    if (p) {
        if (s && !append_cb_surface_locked(p, s, false, true))
            __atomic_fetch_add(&g_stat_alloc_failures, 1ull, __ATOMIC_RELAXED);
        if (d && !append_cb_surface_locked(p, d, true, true))
            __atomic_fetch_add(&g_stat_alloc_failures, 1ull, __ATOMIC_RELAXED);
    }
    os_unfair_lock_unlock(&g_lock);
}

static void hook_be_texToTex(id self, SEL _cmd, id srcTex, NSUInteger sSlice, NSUInteger sLvl,
                             MTLOrigin sOrig, MTLSize sSize, id dstTex, NSUInteger dSlice,
                             NSUInteger dLvl, MTLOrigin dOrig) {
    g_orig_be_texToTex(self, _cmd, srcTex, sSlice, sLvl, sOrig, sSize, dstTex, dSlice, dLvl, dOrig);
    record_blit_xq(self, srcTex, dstTex);
}

static void hook_be_texToTexOpts(id self, SEL _cmd, id srcTex, NSUInteger sSlice, NSUInteger sLvl,
                                 MTLOrigin sOrig, MTLSize sSize, id dstTex, NSUInteger dSlice,
                                 NSUInteger dLvl, MTLOrigin dOrig, MTLBlitOption opts) {
    g_orig_be_texToTexOpts(self, _cmd, srcTex, sSlice, sLvl, sOrig, sSize, dstTex, dSlice, dLvl, dOrig, opts);
    record_blit_xq(self, srcTex, dstTex);
}

static void hook_be_bufToTex(id self, SEL _cmd, id srcBuf, NSUInteger sOff, NSUInteger sBpr,
                             NSUInteger sBpi, MTLSize sSize, id dstTex, NSUInteger dSlice,
                             NSUInteger dLvl, MTLOrigin dOrig) {
    g_orig_be_bufToTex(self, _cmd, srcBuf, sOff, sBpr, sBpi, sSize, dstTex, dSlice, dLvl, dOrig);
    record_blit_xq(self, nil, dstTex);
}

static void hook_be_bufToTexOpts(id self, SEL _cmd, id srcBuf, NSUInteger sOff, NSUInteger sBpr,
                                 NSUInteger sBpi, MTLSize sSize, id dstTex, NSUInteger dSlice,
                                 NSUInteger dLvl, MTLOrigin dOrig, MTLBlitOption opts) {
    g_orig_be_bufToTexOpts(self, _cmd, srcBuf, sOff, sBpr, sBpi, sSize, dstTex, dSlice, dLvl, dOrig, opts);
    record_blit_xq(self, nil, dstTex);
}

static void hook_be_texToBuf(id self, SEL _cmd, id srcTex, NSUInteger sSlice, NSUInteger sLvl,
                             MTLOrigin sOrig, MTLSize sSize, id dstBuf, NSUInteger dOff,
                             NSUInteger dBpr, NSUInteger dBpi) {
    g_orig_be_texToBuf(self, _cmd, srcTex, sSlice, sLvl, sOrig, sSize, dstBuf, dOff, dBpr, dBpi);
    record_blit_xq(self, srcTex, nil);
}

static void hook_be_texToBufOpts(id self, SEL _cmd, id srcTex, NSUInteger sSlice, NSUInteger sLvl,
                                 MTLOrigin sOrig, MTLSize sSize, id dstBuf, NSUInteger dOff,
                                 NSUInteger dBpr, NSUInteger dBpi, MTLBlitOption opts) {
    g_orig_be_texToBufOpts(self, _cmd, srcTex, sSlice, sLvl, sOrig, sSize, dstBuf, dOff, dBpr, dBpi, opts);
    record_blit_xq(self, srcTex, nil);
}

static void hook_cb_waitEvent(id self, SEL _cmd, id ev, uint64_t val) {
    g_orig_cb_waitEvent(self, _cmd, ev, val);
    note_event_wait_cb(self);
}

static void hook_cb_waitEventTo(id self, SEL _cmd, id ev, uint64_t val, uint64_t timeout) {
    g_orig_cb_waitEventTo(self, _cmd, ev, val, timeout);
    note_event_wait_cb(self);
}

static inline bool cb_enqueue_is_new(id cb) {
    if (__builtin_expect(g_imp_cb_status && object_getClass(cb) == g_cls_igaccel_cb, 1)) {
        return g_imp_cb_status(cb, g_sel_status) == MTLCommandBufferStatusNotEnqueued;
    }
    SEL status = g_sel_status ? g_sel_status : sel_registerName("status");
    return ![cb respondsToSelector:status] || ((NSUInteger (*)(id, SEL))objc_msgSend)(cb, status) == MTLCommandBufferStatusNotEnqueued;
}

static void hook_cb_enqueue(id self, SEL cmd) {
    if (!g_is_system_compositor && t_committing_cb != (void *)self && !is_iosurf_track_disabled() && cb_enqueue_is_new(self)) {
        void *q = fast_cb_queue(self);
        record_enqueued_cb(self, q);
    }
    g_orig_cb_enqueue(self, cmd);
}

static inline void call_native_commit_preserving_tls(id self, SEL cmd) {
    void *prev = t_committing_cb;
    t_committing_cb = (void *)self;
    @try { g_orig_cb_commit(self, cmd); }
    @finally { t_committing_cb = prev; }
}

static void hook_cb_commit(id self, SEL cmd) {
    check_pending_syphon_hooks();
    if (__atomic_load_n(&g_pending_count, __ATOMIC_ACQUIRE) == 0) {
        call_native_commit_preserving_tls(self, cmd);
        return;
    }
    if (__builtin_expect(is_live_disabled_slow(), 0)) {
        drop_pending_cb(self);
        call_native_commit_preserving_tls(self, cmd);
        return;
    }
    void *q = fast_cb_queue(self);
    uint8_t wake = read_wake_on_commit(self);
    HdrSubmitInfo info = {0};
    if (!take_pending_submit(self, q, wake != 0, &info)) {
        call_native_commit_preserving_tls(self, cmd);
        return;
    }
    note_seen_queue(q);
    // Epoch was just refreshed in is_live_disabled_slow(); read cached xq flag directly.
    bool xq_active = !is_xq_live_disabled_cached() && __atomic_load_n(&g_multi_queue_seen, __ATOMIC_ACQUIRE) != 0;
    uint64_t ticket = info.ticket;
    if (__builtin_expect(ticket != 0, 1)) {
        void (^handler)(id<MTLCommandBuffer>) = ^(id<MTLCommandBuffer> done) {
            (void)done;
            complete_flight(ticket);
        };
        fast_cb_add_completed(self, handler);
        if (__builtin_expect(wake && info.was_enqueued, 0)) {
            publish_flight(ticket);
        }
        if (xq_active || info.raw_sid != 0) {
            wait_flight_conflicts(ticket, xq_active);
        }
    }
    call_native_commit_preserving_tls(self, cmd);
    const bool matches_deferred = (t_deferred_action && t_deferred_action->owner_cb == self);
    if (wake) {
        // already published above before wait_flight_conflicts (R2-P1-H1)
    } else if (matches_deferred) {
        t_deferred_action->ticket = ticket;
    }
    const uint64_t wait_budget_ns = get_gpu_wait_timeout_ns();
    bool waited_cpu = false;
    if (__builtin_expect(info.raw_sid != 0, 0)) {
        if (info.has_wait) {
            __atomic_fetch_add(&g_stat_ev_skips, 1ull, __ATOMIC_RELAXED);
        } else if (wake) {
            if (flight_may_cpu_wait(ticket)) {
                finish_raw_wait_after_submit(self, ticket, info.raw_sid, wait_budget_ns, "commit");
                waited_cpu = true;
            } else {
                __atomic_fetch_add(&g_stat_dependency_skips, 1ull, __ATOMIC_RELAXED);
            }
        } else if (matches_deferred) {
            t_deferred_action->raw_wait_cb = self;
            t_deferred_action->raw_wait_sid = info.raw_sid;
        } else {
            __atomic_fetch_add(&g_stat_hold_skips, 1ull, __ATOMIC_RELAXED);
        }
    }
    if (__builtin_expect(!waited_cpu && info.xq_write_sid != 0 &&
                         (!is_cgiosurf_live_disabled_cached() || !is_renderbox_live_disabled_cached()), 0)) {
        uint8_t qk = classify_iosurf_sync_queue(q);
        bool want_cg = (qk == 2u && !is_cgiosurf_live_disabled_cached());
        bool want_rb = (qk == 3u && !is_renderbox_live_disabled_cached());
        if (__builtin_expect(want_cg || want_rb, 0)) {
            uint64_t *skip_stat = want_rb ? &g_stat_renderbox_skips : &g_stat_cgiosurf_skips;
            if (info.has_wait) {
                __atomic_fetch_add(skip_stat, 1ull, __ATOMIC_RELAXED);
            } else if (wake) {
                if (flight_may_cpu_wait(ticket)) {
                    if (want_rb) finish_renderbox_wait_after_submit(self, ticket, info.xq_write_sid, wait_budget_ns, "commit");
                    else finish_cgiosurf_wait_after_submit(self, ticket, info.xq_write_sid, wait_budget_ns, "commit");
                } else {
                    __atomic_fetch_add(skip_stat, 1ull, __ATOMIC_RELAXED);
                }
            } else if (matches_deferred) {
                if (t_deferred_action->raw_wait_cb != self) {
                    t_deferred_action->cg_wait_cb = self;
                    t_deferred_action->cg_wait_sid = info.xq_write_sid;
                    t_deferred_action->cg_wait_is_rb = want_rb ? 1u : 0u;
                }
            } else {
                __atomic_fetch_add(skip_stat, 1ull, __ATOMIC_RELAXED);
            }
        }
    }
}

static BOOL finish_commit_and_wait(id self, BOOL result, DeferredSubmitAction *act, uint64_t max_wait_ns, const char *via) {
    if (act->owner_cb != self) return result;
    if (result && act->ticket) publish_flight(act->ticket);
    if (result && act->raw_wait_cb == self) {
        if (flight_may_cpu_wait(act->ticket)) finish_raw_wait_after_submit(self, act->ticket, act->raw_wait_sid, max_wait_ns, via);
        else __atomic_fetch_add(&g_stat_dependency_skips, 1ull, __ATOMIC_RELAXED);
    } else if (result && act->cg_wait_cb == self) {
        if (flight_may_cpu_wait(act->ticket)) {
            if (act->cg_wait_is_rb) finish_renderbox_wait_after_submit(self, act->ticket, act->cg_wait_sid, max_wait_ns, via);
            else finish_cgiosurf_wait_after_submit(self, act->ticket, act->cg_wait_sid, max_wait_ns, via);
        } else {
            __atomic_fetch_add(act->cg_wait_is_rb ? &g_stat_renderbox_skips : &g_stat_cgiosurf_skips, 1ull, __ATOMIC_RELAXED);
        }
    }
    // A false deadline result does not prove cancellation; keep identity until completion/dealloc.
    return result;
}

static void hook_cb_waitUntilScheduled(id self, SEL cmd) {
    uint64_t upgrade_ticket = 0;
    uint32_t hit_sid = 0;
    if (__builtin_expect(!__atomic_load_n(&g_is_system_compositor, __ATOMIC_RELAXED) &&
                         __atomic_load_n(&g_flight_count, __ATOMIC_ACQUIRE) != 0 &&
                         !in_internal_nonblocking_callback() &&
                         !is_sched_live_disabled(), 0)) {
        bool skipped_hazard = false;
        os_unfair_lock_lock(&g_lock);
        for (HdrNode *n = g_flights; n; n = n->next) {
            if (n->state.cb != (void *)self) continue;
            if (n->state.xq_write_count > 0) {
                if (!flight_is_hazard(n) && !queue_has_hazard_locked(n->queue, n->state.cb)) {
                    upgrade_ticket = n->ticket;
                    hit_sid = sid_arr_c(n->state.xq_write_inline, n->state.xq_write_heap)[0];
                } else {
                    skipped_hazard = true;
                }
            }
            break;
        }
        os_unfair_lock_unlock(&g_lock);
        if (upgrade_ticket) {
            // Preserve scheduled semantics first, then wait boundedly on GPU-done (never blocking on app callbacks).
            g_orig_cb_waitUntilScheduled(self, cmd);
            (void)wait_cb_gpu_done_bounded(upgrade_ticket, get_gpu_wait_timeout_ns());
            uint64_t n = __atomic_fetch_add(&g_stat_sched_upgrades, 1ull, __ATOMIC_RELAXED) + 1;
            if (__builtin_expect(n == 1 || (__atomic_load_n(&g_log_enabled, __ATOMIC_RELAXED) && (n <= 5 || (n % 120) == 0)), 0)) {
                const char *prog = getprogname() ? getprogname() : "?";
                os_log_t lg = hdr_oslog();
                if (lg) {
                    os_log(lg, "v9hdr10sync v4.13[%{public}s] sched_upgrade waits=%llu sid=0x%x",
                           prog, (unsigned long long)n, hit_sid);
                }
                if (__atomic_load_n(&g_log_enabled, __ATOMIC_RELAXED)) {
                    fprintf(stderr, "[v9hdr10sync v4.13:%s pid=%d] sched_upgrade waits=%llu sid=0x%x\n",
                            prog, (int)getpid(), (unsigned long long)n, hit_sid);
                }
            }
            return;
        }
        if (skipped_hazard) {
            __atomic_fetch_add(&g_stat_sched_skips, 1ull, __ATOMIC_RELAXED);
        }
    }
    g_orig_cb_waitUntilScheduled(self, cmd);
}

static void hook_cb_addCompletedHandler(id self, SEL cmd, id block) {
    if (__builtin_expect(!g_is_system_compositor && block != nil, 1)) {
        void (^origBlk)(id<MTLCommandBuffer>) = [((void (^)(id<MTLCommandBuffer>))block) copy];
        void (^wrapped)(id<MTLCommandBuffer>) = ^(id<MTLCommandBuffer> done) {
            // Signal GPU execution done BEFORE running the app callback and mark callback TLS
            // so internal waits never self-deadlock on arbitrary dispatch queues (P1-U1).
            mark_cb_gpu_done((void *)done);
            int prev = t_in_completed_present;
            t_in_completed_present = 1;
            @try { origBlk(done); }
            @finally { t_in_completed_present = prev; }
        };
        g_orig_cb_addCompletedHandler(self, cmd, wrapped);
        [origBlk release];
        return;
    }
    g_orig_cb_addCompletedHandler(self, cmd, block);
}

static void hook_cb_addScheduledHandler(id self, SEL cmd, id block) {
    if (__builtin_expect(t_intercept_present_sched != 0 &&
                         t_intercept_present_cb == (void *)self &&
                         block != nil, 0)) {
        t_intercept_present_sched = 0;
        void (^origBlk)(id<MTLCommandBuffer>) = [((void (^)(id<MTLCommandBuffer>))block) copy];
        void (^wrapped)(id<MTLCommandBuffer>) = ^(id<MTLCommandBuffer> done) {
            mark_cb_gpu_done((void *)done);
            int prev = t_in_completed_present;
            t_in_completed_present = 1;
            @try { origBlk(done); }
            @finally { t_in_completed_present = prev; }
        };
        g_orig_cb_addCompletedHandler(self, sel_registerName("addCompletedHandler:"), wrapped);
        [origBlk release];
        uint64_t n = __atomic_fetch_add(&g_stat_present_deferred, 1ull, __ATOMIC_RELAXED) + 1;
        if (__builtin_expect(n == 1 || (__atomic_load_n(&g_log_enabled, __ATOMIC_RELAXED) && (n <= 5 || (n % 120) == 0)), 0)) {
            const char *prog = getprogname() ? getprogname() : "?";
            os_log_t lg = hdr_oslog();
            if (lg) {
                os_log(lg, "v9hdr10sync v4.13[%{public}s] present_deferred count=%llu",
                       prog, (unsigned long long)n);
            }
            if (__atomic_load_n(&g_log_enabled, __ATOMIC_RELAXED)) {
                fprintf(stderr, "[v9hdr10sync v4.13:%s pid=%d] present_deferred count=%llu\n",
                        prog, (int)getpid(), (unsigned long long)n);
            }
        }
        return;
    }
    g_orig_cb_addScheduledHandler(self, cmd, block);
}

static void hook_cb_presentDrawable(id self, SEL cmd, id drawable) {
    if (__builtin_expect(!g_is_system_compositor && drawable != nil &&
                         t_intercept_present_sched == 0 && !is_present_live_disabled(), 1)) {
        t_intercept_present_sched = 1;
        t_intercept_present_cb = (void *)self;
        @try { g_orig_cb_presentDrawable(self, cmd, drawable); }
        @finally { t_intercept_present_sched = 0; t_intercept_present_cb = NULL; }
        return;
    }
    g_orig_cb_presentDrawable(self, cmd, drawable);
}

static void hook_cb_presentDrawableAtTime(id self, SEL cmd, id drawable, double t) {
    if (__builtin_expect(!g_is_system_compositor && drawable != nil &&
                         t_intercept_present_sched == 0 && !is_present_live_disabled(), 1)) {
        t_intercept_present_sched = 1;
        t_intercept_present_cb = (void *)self;
        @try { g_orig_cb_presentDrawableAtTime(self, cmd, drawable, t); }
        @finally { t_intercept_present_sched = 0; t_intercept_present_cb = NULL; }
        return;
    }
    g_orig_cb_presentDrawableAtTime(self, cmd, drawable, t);
}

static void hook_cb_presentDrawableMinDur(id self, SEL cmd, id drawable, double d) {
    if (__builtin_expect(!g_is_system_compositor && drawable != nil &&
                         t_intercept_present_sched == 0 && !is_present_live_disabled(), 1)) {
        t_intercept_present_sched = 1;
        t_intercept_present_cb = (void *)self;
        @try { g_orig_cb_presentDrawableMinDur(self, cmd, drawable, d); }
        @finally { t_intercept_present_sched = 0; t_intercept_present_cb = NULL; }
        return;
    }
    g_orig_cb_presentDrawableMinDur(self, cmd, drawable, d);
}

static void hook_cb_presentDrawableOptions(id self, SEL cmd, id drawable, id opts) {
    if (__builtin_expect(!g_is_system_compositor && drawable != nil &&
                         t_intercept_present_sched == 0 && !is_present_live_disabled(), 1)) {
        t_intercept_present_sched = 1;
        t_intercept_present_cb = (void *)self;
        @try { g_orig_cb_presentDrawableOptions(self, cmd, drawable, opts); }
        @finally { t_intercept_present_sched = 0; t_intercept_present_cb = NULL; }
        return;
    }
    g_orig_cb_presentDrawableOptions(self, cmd, drawable, opts);
}

static void hook_q_setLabel(id self, SEL cmd, id label) {
    g_orig_q_setLabel(self, cmd, label);
    if (!g_is_system_compositor && self) {
        ca_queue_store_kind((void *)self, classify_sync_queue_label(label));
    }
}

static BOOL hook_cb_commitAndWait(id self, SEL cmd) {
    DeferredSubmitAction act = {0}, *prev = t_deferred_action;
    act.owner_cb = self;
    t_deferred_action = &act;
    BOOL result;
    @try { result = g_orig_cb_commitAndWait(self, cmd); }
    @finally { t_deferred_action = prev; }
    return finish_commit_and_wait(self, result, &act, get_gpu_wait_timeout_ns(), "commitAndWaitUntilSubmitted");
}

static BOOL hook_cb_commitAndWaitDeadline(id self, SEL cmd, uint64_t deadline) {
    DeferredSubmitAction act = {0}, *prev = t_deferred_action;
    act.owner_cb = self;
    t_deferred_action = &act;
    BOOL result;
    @try { result = g_orig_cb_commitAndWaitDeadline(self, cmd, deadline); }
    @finally { t_deferred_action = prev; }
    return finish_commit_and_wait(self, result, &act, remaining_ns_for_mach_deadline(deadline), "commitAndWaitDeadline");
}

static void hook_cb_dealloc(id self, SEL cmd) {
    cleanup_cb_dealloc((void *)self);
    g_orig_cb_dealloc(self, cmd);
}

static void hook_q_dealloc(id self, SEL cmd) {
    clear_queue_hazards((void *)self);
    g_orig_q_dealloc(self, cmd);
}

// --- Safe Swizzle Helper & Installation ---

static void swizzle_direct_or_override(Class cls, SEL sel, IMP newImp, void **outOrig) {
    Method m = class_getInstanceMethod(cls, sel);
    if (!m) return;
    IMP origImp = method_getImplementation(m);
    if (!origImp || origImp == newImp) return;
    __atomic_store_n(outOrig, (void *)origImp, __ATOMIC_RELEASE);
    const char *types = method_getTypeEncoding(m);
    if (!class_addMethod(cls, sel, newImp, types)) {
        method_setImplementation(m, newImp);
    }
}

static void try_install_igaccel_hooks(void) {
    if (__atomic_load_n(&g_hooks_installed, __ATOMIC_ACQUIRE)) return;

    os_unfair_lock_lock(&g_install_lock);
    if (g_hooks_installed) {
        os_unfair_lock_unlock(&g_install_lock);
        return;
    }

    Class clsCB = objc_getClass("MTLIGAccelCommandBuffer");
    Class clsCE = objc_getClass("MTLIGAccelComputeCommandEncoder");
    Class clsRE = objc_getClass("MTLIGAccelRenderCommandEncoder");
    if (!clsCB || !clsCE || !clsRE) {
        os_unfair_lock_unlock(&g_install_lock);
        return;
    }

    Class clsBaseCB = objc_getClass("_MTLCommandBuffer");
    if (clsBaseCB) {
        Ivar iv = class_getInstanceVariable(clsBaseCB, "_wakeOnCommit");
        if (iv) g_ivar_wakeOnCommit = ivar_getOffset(iv);
    }

    g_sel_iosurface           = sel_registerName("iosurface");
    g_sel_usage               = sel_registerName("usage");
    g_sel_commandBuffer       = sel_registerName("commandBuffer");
    g_sel_commandQueue        = sel_registerName("commandQueue");
    g_sel_waitUntilCompleted  = sel_registerName("waitUntilCompleted");
    g_sel_addCompletedHandler = sel_registerName("addCompletedHandler:");
    g_sel_colorAttachments    = sel_registerName("colorAttachments");
    g_sel_objAtIdxSub         = sel_registerName("objectAtIndexedSubscript:");
    g_sel_texture             = sel_registerName("texture");
    g_sel_resolveTexture      = sel_registerName("resolveTexture");
    g_sel_storeAction         = sel_registerName("storeAction");
    g_sel_status              = sel_registerName("status");
    g_sel_label               = sel_registerName("label");
    g_cls_igaccel_tex         = objc_getClass("MTLIGAccelTexture");
    g_cls_ioaccel_tex         = objc_getClass("MTLIOAccelTexture");
    g_cls_igaccel_cb          = clsCB;

    Method mQ = class_getInstanceMethod(clsCB, g_sel_commandQueue);
    Method mC = class_getInstanceMethod(clsCB, g_sel_addCompletedHandler);
    Method mS = class_getInstanceMethod(clsCB, g_sel_status);
    if (mQ) g_imp_cb_commandQueue = (CbQueueIMP)method_getImplementation(mQ);
    if (mC) g_imp_cb_addCompletedHandler = (CbAddCompletedIMP)method_getImplementation(mC);
    if (mS) g_imp_cb_status = (CbStatusIMP)method_getImplementation(mS);

    if (!g_is_system_compositor) {
        swizzle_direct_or_override(clsCB, sel_registerName("renderCommandEncoderWithDescriptor:"), (IMP)hook_renderEncDesc, (void **)&g_orig_renderEncDesc);
        swizzle_direct_or_override(clsCB, sel_registerName("parallelRenderCommandEncoderWithDescriptor:"), (IMP)hook_parallelRenderEncDesc, (void **)&g_orig_parallelRenderEncDesc);
        swizzle_direct_or_override(clsCB, sel_registerName("enqueue"), (IMP)hook_cb_enqueue, (void **)&g_orig_cb_enqueue);
        swizzle_direct_or_override(clsRE, sel_registerName("setVertexTexture:atIndex:"), (IMP)hook_re_setVertTex, (void **)&g_orig_re_setVertTex);
        swizzle_direct_or_override(clsRE, sel_registerName("setVertexTextures:withRange:"), (IMP)hook_re_setVertTexs, (void **)&g_orig_re_setVertTexs);

        Class clsBE = objc_getClass("MTLIGAccelBlitCommandEncoder");
        if (clsBE) {
            swizzle_direct_or_override(clsBE, sel_registerName("copyFromTexture:sourceSlice:sourceLevel:sourceOrigin:sourceSize:toTexture:destinationSlice:destinationLevel:destinationOrigin:"), (IMP)hook_be_texToTex, (void **)&g_orig_be_texToTex);
            swizzle_direct_or_override(clsBE, sel_registerName("copyFromTexture:sourceSlice:sourceLevel:sourceOrigin:sourceSize:toTexture:destinationSlice:destinationLevel:destinationOrigin:options:"), (IMP)hook_be_texToTexOpts, (void **)&g_orig_be_texToTexOpts);
            swizzle_direct_or_override(clsBE, sel_registerName("copyFromBuffer:sourceOffset:sourceBytesPerRow:sourceBytesPerImage:sourceSize:toTexture:destinationSlice:destinationLevel:destinationOrigin:"), (IMP)hook_be_bufToTex, (void **)&g_orig_be_bufToTex);
            swizzle_direct_or_override(clsBE, sel_registerName("copyFromBuffer:sourceOffset:sourceBytesPerRow:sourceBytesPerImage:sourceSize:toTexture:destinationSlice:destinationLevel:destinationOrigin:options:"), (IMP)hook_be_bufToTexOpts, (void **)&g_orig_be_bufToTexOpts);
            swizzle_direct_or_override(clsBE, sel_registerName("copyFromTexture:sourceSlice:sourceLevel:sourceOrigin:sourceSize:toBuffer:destinationOffset:destinationBytesPerRow:destinationBytesPerImage:"), (IMP)hook_be_texToBuf, (void **)&g_orig_be_texToBuf);
            swizzle_direct_or_override(clsBE, sel_registerName("copyFromTexture:sourceSlice:sourceLevel:sourceOrigin:sourceSize:toBuffer:destinationOffset:destinationBytesPerRow:destinationBytesPerImage:options:"), (IMP)hook_be_texToBufOpts, (void **)&g_orig_be_texToBufOpts);
        }

        Class clsQ = objc_getClass("MTLIOAccelCommandQueue");
        if (clsQ) {
            swizzle_direct_or_override(clsQ, sel_registerName("dealloc"), (IMP)hook_q_dealloc, (void **)&g_orig_q_dealloc);
            if (class_getInstanceMethod(clsQ, sel_registerName("setLabel:"))) {
                swizzle_direct_or_override(clsQ, sel_registerName("setLabel:"), (IMP)hook_q_setLabel, (void **)&g_orig_q_setLabel);
            }
        }
        if (class_getInstanceMethod(clsCB, sel_registerName("waitUntilScheduled"))) {
            swizzle_direct_or_override(clsCB, sel_registerName("waitUntilScheduled"), (IMP)hook_cb_waitUntilScheduled, (void **)&g_orig_cb_waitUntilScheduled);
        }
        if (class_getInstanceMethod(clsCB, sel_registerName("addCompletedHandler:"))) {
            swizzle_direct_or_override(clsCB, sel_registerName("addCompletedHandler:"), (IMP)hook_cb_addCompletedHandler, (void **)&g_orig_cb_addCompletedHandler);
        }
        if (class_getInstanceMethod(clsCB, sel_registerName("addScheduledHandler:"))) {
            swizzle_direct_or_override(clsCB, sel_registerName("addScheduledHandler:"), (IMP)hook_cb_addScheduledHandler, (void **)&g_orig_cb_addScheduledHandler);
            if (class_getInstanceMethod(clsCB, sel_registerName("presentDrawable:"))) {
                swizzle_direct_or_override(clsCB, sel_registerName("presentDrawable:"), (IMP)hook_cb_presentDrawable, (void **)&g_orig_cb_presentDrawable);
            }
            if (class_getInstanceMethod(clsCB, sel_registerName("presentDrawable:atTime:"))) {
                swizzle_direct_or_override(clsCB, sel_registerName("presentDrawable:atTime:"), (IMP)hook_cb_presentDrawableAtTime, (void **)&g_orig_cb_presentDrawableAtTime);
            }
            if (class_getInstanceMethod(clsCB, sel_registerName("presentDrawable:afterMinimumDuration:"))) {
                swizzle_direct_or_override(clsCB, sel_registerName("presentDrawable:afterMinimumDuration:"), (IMP)hook_cb_presentDrawableMinDur, (void **)&g_orig_cb_presentDrawableMinDur);
            }
            if (class_getInstanceMethod(clsCB, sel_registerName("presentDrawable:options:"))) {
                swizzle_direct_or_override(clsCB, sel_registerName("presentDrawable:options:"), (IMP)hook_cb_presentDrawableOptions, (void **)&g_orig_cb_presentDrawableOptions);
            }
            if (g_orig_cb_presentDrawable || g_orig_cb_presentDrawableOptions) {
                __atomic_store_n(&g_present_hooks_installed, 1, __ATOMIC_RELEASE);
            }
        }
    }
    swizzle_direct_or_override(clsCE, sel_registerName("setTexture:atIndex:"), (IMP)hook_ce_setTex, (void **)&g_orig_ce_setTex);
    swizzle_direct_or_override(clsCE, sel_registerName("setTextures:withRange:"), (IMP)hook_ce_setTexs, (void **)&g_orig_ce_setTexs);
    swizzle_direct_or_override(clsRE, sel_registerName("setFragmentTexture:atIndex:"), (IMP)hook_re_setFragTex, (void **)&g_orig_re_setFragTex);
    swizzle_direct_or_override(clsRE, sel_registerName("setFragmentTextures:withRange:"), (IMP)hook_re_setFragTexs, (void **)&g_orig_re_setFragTexs);
    swizzle_direct_or_override(clsCB, sel_registerName("encodeWaitForEvent:value:"), (IMP)hook_cb_waitEvent, (void **)&g_orig_cb_waitEvent);
    swizzle_direct_or_override(clsCB, sel_registerName("encodeWaitForEvent:value:timeout:"), (IMP)hook_cb_waitEventTo, (void **)&g_orig_cb_waitEventTo);
    swizzle_direct_or_override(clsCB, sel_registerName("commit"), (IMP)hook_cb_commit, (void **)&g_orig_cb_commit);
    swizzle_direct_or_override(clsCB, sel_registerName("commitAndWaitUntilSubmitted"), (IMP)hook_cb_commitAndWait, (void **)&g_orig_cb_commitAndWait);
    swizzle_direct_or_override(clsCB, sel_registerName("commitAndWaitUntilSubmittedWithDeadline:"), (IMP)hook_cb_commitAndWaitDeadline, (void **)&g_orig_cb_commitAndWaitDeadline);
    swizzle_direct_or_override(clsCB, sel_registerName("dealloc"), (IMP)hook_cb_dealloc, (void **)&g_orig_cb_dealloc);

    __atomic_store_n(&g_hooks_installed, 1, __ATOMIC_RELEASE);
    os_unfair_lock_unlock(&g_install_lock);

    os_log_t lg = hdr_oslog();
    const char *prog = getprogname() ? getprogname() : "?";
    if (strcmp(prog, "WindowServer") == 0 || __atomic_load_n(&g_log_enabled, __ATOMIC_RELAXED)) {
        os_log(lg, "v9hdr10sync v4.13[%{public}s]: hooks installed (sys=%d profile=%{public}s wakeOff=%td rend=%p ce=%p re=%p rev=%p cb=%p caw=%p ch=%p pres=%d)",
               prog, __atomic_load_n(&g_is_system_compositor, __ATOMIC_RELAXED),
               g_is_system_compositor ? "compositor-minimal-tex-event-commit" : "full-client",
               g_ivar_wakeOnCommit, (void *)g_orig_renderEncDesc,
               (void *)g_orig_ce_setTex, (void *)g_orig_re_setFragTex, (void *)g_orig_re_setVertTex,
               (void *)g_orig_cb_commit, (void *)g_orig_cb_commitAndWait,
               (void *)g_orig_cb_addCompletedHandler, g_present_hooks_installed);
    }
    if (__atomic_load_n(&g_log_enabled, __ATOMIC_RELAXED)) {
        fprintf(stderr, "[v9hdr10sync v4.13:%s pid=%d] installed hooks (sys=%d profile=%s wakeOff=%td rend=%p ce=%p re=%p rev=%p cb=%p caw=%p ch=%p pres=%d)\n",
                prog, (int)getpid(), __atomic_load_n(&g_is_system_compositor, __ATOMIC_RELAXED),
                g_is_system_compositor ? "compositor-minimal-tex-event-commit" : "full-client",
                g_ivar_wakeOnCommit,
                (void *)g_orig_renderEncDesc,
                (void *)g_orig_ce_setTex, (void *)g_orig_re_setFragTex, (void *)g_orig_re_setVertTex,
                (void *)g_orig_cb_commit, (void *)g_orig_cb_commitAndWait,
                (void *)g_orig_cb_addCompletedHandler, g_present_hooks_installed);
    }
}

static id hook_q_init(id self, SEL _cmd, id dev, id desc) {
    check_pending_syphon_hooks();
    if (__builtin_expect(!__atomic_load_n(&g_hooks_installed, __ATOMIC_ACQUIRE), 0)) {
        try_install_igaccel_hooks();
    }
    id res = g_orig_q_init(self, _cmd, dev, desc);
    if (res) note_seen_queue((void *)res);
    return res;
}

// --- Lazy OpenGL/CGL resolution (no direct OpenGL.framework link) ---

static inline bool is_tggl_disabled(void) {
    ensure_cached_env();
    if (g_env_tggl_disable) return true;
    if (access("/tmp/v9tggl-sync-disable", F_OK) == 0) return true;
    if (access("/Library/GPUBundles/v9tggl-sync-disable", F_OK) == 0) return true;
    return false;
}

static inline bool is_tggl_live_disabled(void) {
    return __atomic_load_n(&g_tggl_live_disabled, __ATOMIC_RELAXED) != 0;
}

static void resolve_gl_funcs_impl(void) {
    void *glh = dlopen("/System/Library/Frameworks/OpenGL.framework/OpenGL", RTLD_LAZY | RTLD_NOLOAD);
    if (!glh) glh = RTLD_DEFAULT;
    pCGLGetCurrentContext = (CGLGetCtxFn)dlsym(glh, "CGLGetCurrentContext");
    pCGLSetCurrentContext = (CGLSetCtxFn)dlsym(glh, "CGLSetCurrentContext");
    pCGLLockContext       = (CGLLockFn)dlsym(glh, "CGLLockContext");
    pCGLUnlockContext     = (CGLLockFn)dlsym(glh, "CGLUnlockContext");
    pGlFinish             = (GlFinishFn)dlsym(glh, "glFinish");
    g_gl_funcs_ready = (pCGLGetCurrentContext && pCGLSetCurrentContext &&
                        pCGLLockContext && pCGLUnlockContext && pGlFinish) ? 1 : 0;
}

static inline bool resolve_gl_funcs_once(void) {
    pthread_once(&g_gl_resolve_once, resolve_gl_funcs_impl);
    return g_gl_funcs_ready != 0;
}

// --- Item 3a: Telegram TGVideoCameraGLRenderer glFinish() ---

static void *hook_tg_copyRendered(id self, SEL _cmd, void *srcPB) {
    void *outPB = g_orig_tg_copyRendered(self, _cmd, srcPB);
    if (!outPB || is_live_disabled_slow() || is_tggl_live_disabled()) return outPB;
    if (g_ivar_tg_glctx <= 0) return outPB;
    void *ctx = *(void **)((uint8_t *)self + g_ivar_tg_glctx);
    if (ctx && resolve_gl_funcs_once()) {
        void *prev = pCGLGetCurrentContext();
        if (pCGLLockContext(ctx) == 0) {
            if (pCGLSetCurrentContext(ctx) == 0) {
                pGlFinish();
                if (prev != ctx) (void)pCGLSetCurrentContext(prev);
            }
            (void)pCGLUnlockContext(ctx);
            uint64_t n = __atomic_fetch_add(&g_stat_tggl_finishes, 1ull, __ATOMIC_RELAXED) + 1;
            os_log_t lg = hdr_oslog();
            if (n == 1 && lg) {
                os_log(lg, "v9hdr10sync[Telegram] glFinish synced TGVideoCameraGLRenderer (n=%llu)",
                       (unsigned long long)n);
            }
        }
    }
    return outPB;
}

static void try_install_tg_gl_sync(void) {
    if (__atomic_load_n(&g_tggl_hook_installed, __ATOMIC_ACQUIRE)) return;
    if (g_is_system_compositor || is_tggl_disabled()) return;

    Class clsTG = objc_getClass("TGVideoCameraGLRenderer");
    if (!clsTG) return;

    Ivar iv = class_getInstanceVariable(clsTG, "_currentContext");
    if (!iv) return;
    ptrdiff_t off = ivar_getOffset(iv);
    if (off <= 0) return;

    os_unfair_lock_lock(&g_install_lock);
    if (g_tggl_hook_installed) {
        os_unfair_lock_unlock(&g_install_lock);
        return;
    }
    g_ivar_tg_glctx = off;
    swizzle_direct_or_override(clsTG, sel_registerName("copyRenderedPixelBuffer:"),
                               (IMP)hook_tg_copyRendered, (void **)&g_orig_tg_copyRendered);
    __atomic_store_n(&g_tggl_hook_installed, 1, __ATOMIC_RELEASE);
    os_unfair_lock_unlock(&g_install_lock);

    os_log_t lg = hdr_oslog();
    if (lg) {
        os_log(lg, "v9hdr10sync v4.13[Telegram]: installed TGVideoCameraGLRenderer glFinish sync (ctxOff=%td orig=%p)",
               g_ivar_tg_glctx, (void *)g_orig_tg_copyRendered);
    }
}

// --- Item 3b: OBS Syphon.framework glFinish() ---

static void hook_syphon_coregl_flush(id self, SEL _cmd) {
    if (g_orig_syphon_coregl_flush) {
        g_orig_syphon_coregl_flush(self, _cmd);
    }
    if (is_syphon_live_disabled()) return;
    if (resolve_gl_funcs_once() && pCGLGetCurrentContext() != NULL) {
        pGlFinish();
        uint64_t n = __atomic_fetch_add(&g_stat_syphon_finishes, 1ull, __ATOMIC_RELAXED) + 1;
        if (__builtin_expect(n == 1, 0) && g_oslog) {
            os_log(g_oslog, "v9hdr10sync[%{public}s] glFinish synced SyphonServerRendererCoreGL (n=%llu)",
                   getprogname() ? getprogname() : "?", (unsigned long long)n);
        }
    }
}

static void hook_syphon_legacygl_flush(id self, SEL _cmd) {
    if (g_orig_syphon_legacygl_flush) {
        g_orig_syphon_legacygl_flush(self, _cmd);
    }
    if (is_syphon_live_disabled()) return;
    if (resolve_gl_funcs_once()) {
        void *ctx = (g_ivar_syphon_cglctx > 0) ? *(void **)((uint8_t *)self + g_ivar_syphon_cglctx) : NULL;
        if (ctx) {
            void *prev = pCGLGetCurrentContext();
            if (prev != ctx) {
                if (pCGLLockContext(ctx) == 0) {
                    if (pCGLSetCurrentContext(ctx) == 0) {
                        pGlFinish();
                        (void)pCGLSetCurrentContext(prev);
                    }
                    (void)pCGLUnlockContext(ctx);
                }
            } else {
                pGlFinish();
            }
        } else if (pCGLGetCurrentContext() != NULL) {
            pGlFinish();
        }
        uint64_t n = __atomic_fetch_add(&g_stat_syphon_finishes, 1ull, __ATOMIC_RELAXED) + 1;
        if (__builtin_expect(n == 1, 0) && g_oslog) {
            os_log(g_oslog, "v9hdr10sync[%{public}s] glFinish synced SyphonServerRendererLegacyGL (n=%llu)",
                   getprogname() ? getprogname() : "?", (unsigned long long)n);
        }
    }
}

static void try_install_syphon_gl_sync(void) {
    if (g_is_system_compositor || is_syphon_disabled_static()) return;
    if (__atomic_load_n(&g_syphon_coregl_installed, __ATOMIC_ACQUIRE) &&
        __atomic_load_n(&g_syphon_legacygl_installed, __ATOMIC_ACQUIRE)) {
        return;
    }

    Class clsCore = objc_getClass("SyphonServerRendererCoreGL");
    Class clsLeg  = objc_getClass("SyphonServerRendererLegacyGL");
    if (!clsCore && !clsLeg) return;

    os_unfair_lock_lock(&g_install_lock);
    SEL selFlush = sel_registerName("flush");
    bool didCore = false, didLeg = false;
    if (clsCore && !g_syphon_coregl_installed) {
        swizzle_direct_or_override(clsCore, selFlush, (IMP)hook_syphon_coregl_flush, (void **)&g_orig_syphon_coregl_flush);
        __atomic_store_n(&g_syphon_coregl_installed, 1, __ATOMIC_RELEASE);
        didCore = true;
    }
    if (clsLeg && !g_syphon_legacygl_installed) {
        Ivar iv = class_getInstanceVariable(clsLeg, "cgl_ctx");
        if (!iv) iv = class_getInstanceVariable(clsLeg, "_cgl_ctx");
        if (iv) g_ivar_syphon_cglctx = ivar_getOffset(iv);
        swizzle_direct_or_override(clsLeg, selFlush, (IMP)hook_syphon_legacygl_flush, (void **)&g_orig_syphon_legacygl_flush);
        __atomic_store_n(&g_syphon_legacygl_installed, 1, __ATOMIC_RELEASE);
        didLeg = true;
    }
    os_unfair_lock_unlock(&g_install_lock);

    os_log_t lg = hdr_oslog();
    if ((didCore || didLeg) && lg) {
        os_log(lg, "v9hdr10sync v4.13[%{public}s]: installed Syphon glFinish sync (core=%d legacy=%d ctxOff=%td)",
               getprogname() ? getprogname() : "?", didCore ? 1 : 0, didLeg ? 1 : 0, g_ivar_syphon_cglctx);
    }
    if ((didCore || didLeg) && __atomic_load_n(&g_log_enabled, __ATOMIC_RELAXED)) {
        fprintf(stderr, "[v9hdr10sync v4.13:%s pid=%d] installed Syphon glFinish sync (core=%d legacy=%d ctxOff=%td)\n",
                getprogname() ? getprogname() : "?", (int)getpid(), didCore ? 1 : 0, didLeg ? 1 : 0, g_ivar_syphon_cglctx);
    }
}

// --- Item 4 (v4.8): CALayer / CATransaction cross-process IOSurface present sync ---

static inline uint32_t calayer_iosurface_sid(id contents) {
    if (__builtin_expect(!contents || g_iosurface_type_id == 0, 1)) return 0u;
    if (__builtin_expect(CFGetTypeID((CFTypeRef)contents) != g_iosurface_type_id, 1)) return 0u;
    IOSurfaceRef ios = (IOSurfaceRef)contents;
    uint32_t sid = (uint32_t)IOSurfaceGetID(ios);
    if (__builtin_expect(sid == 0, 0)) return 0u;
    if (__builtin_expect(IOSurfaceGetWidth(ios) <= 4 && IOSurfaceGetHeight(ios) <= 4, 0)) return 0u;
    return sid;
}

static bool calayer_conflict_locked(const uint32_t *sids, uint32_t count, bool overflow,
                                    uint32_t *out_sid, bool *out_dep_skipped) {
    bool skipped_any = false;
    for (HdrNode *n = g_flights; n; n = n->next) {
        const PendingCB *p = &n->state;
        if (p->xq_write_count == 0 || __atomic_load_n(&n->gpu_done, __ATOMIC_ACQUIRE)) continue;
        bool match = false;
        uint32_t matched_sid = 0;
        const uint32_t *xqw = sid_arr_c(p->xq_write_inline, p->xq_write_heap);
        if (__builtin_expect(overflow, 0)) {
            match = true;
            matched_sid = xqw[0];
        } else {
            for (uint32_t i = 0; i < count && !match; i++) {
                uint32_t target = sids[i];
                for (size_t j = 0; j < p->xq_write_count; j++) {
                    if (xqw[j] == target) {
                        match = true;
                        matched_sid = target;
                        break;
                    }
                }
            }
        }
        if (!match) continue;
        if (flight_is_hazard(n) || queue_has_hazard_locked(n->queue, n->state.cb)) {
            skipped_any = true;
            continue;
        }
        if (out_sid) *out_sid = matched_sid;
        return true;
    }
    if (out_dep_skipped) *out_dep_skipped = skipped_any;
    return false;
}

static bool wait_inflight_sids(const uint32_t *sids, uint32_t count, bool overflow,
                               const char *via, uint64_t *wait_counter, const char *log_tag) {
    if (__builtin_expect((!overflow && count == 0) ||
                         __atomic_load_n(&g_flight_count, __ATOMIC_ACQUIRE) == 0, 1)) {
        return false;
    }
    if (__builtin_expect(in_internal_nonblocking_callback(), 0)) {
        return false;
    }

    uint32_t fast_sid = 0;
    bool fast_skip = false;
    os_unfair_lock_lock(&g_lock);
    bool fast_conflict = calayer_conflict_locked(sids, count, overflow, &fast_sid, &fast_skip);
    os_unfair_lock_unlock(&g_lock);
    if (__builtin_expect(!fast_conflict, 1)) {
        if (__builtin_expect(fast_skip, 0)) {
            __atomic_fetch_add(&g_stat_calayer_skips, 1ull, __ATOMIC_RELAXED);
        }
        return false;
    }

    uint64_t deadline = uptime_ns() + CALAYER_WAIT_TIMEOUT_NS;
    bool counted = false;
    for (;;) {
        pthread_mutex_lock(&g_xq_wait_mtx);
        __atomic_fetch_add(&g_xq_waiters, 1, __ATOMIC_SEQ_CST);
        uint32_t hit_sid = 0;
        bool dep_skip = false;
        os_unfair_lock_lock(&g_lock);
        bool conflict = calayer_conflict_locked(sids, count, overflow, &hit_sid, &dep_skip);
        os_unfair_lock_unlock(&g_lock);
        if (!counted && conflict) {
            counted = true;
            uint64_t n = __atomic_fetch_add(wait_counter, 1ull, __ATOMIC_RELAXED) + 1;
            if (__builtin_expect(n == 1 || (__atomic_load_n(&g_log_enabled, __ATOMIC_RELAXED) && (n <= 5 || (n % 120) == 0)), 0)) {
                const char *prog = getprogname() ? getprogname() : "?";
                os_log_t lg = hdr_oslog();
                if (lg) {
                    os_log(lg, "v9hdr10sync v4.13[%{public}s] %{public}s via=%{public}s waits=%llu sid=0x%x",
                           prog, log_tag, via, (unsigned long long)n, hit_sid);
                }
                if (__atomic_load_n(&g_log_enabled, __ATOMIC_RELAXED)) {
                    fprintf(stderr, "[v9hdr10sync v4.13:%s pid=%d] %s via=%s waits=%llu sid=0x%x\n",
                            prog, (int)getpid(), log_tag, via, (unsigned long long)n, hit_sid);
                }
            }
        }
        if (!conflict) {
            if (!counted && dep_skip) {
                __atomic_fetch_add(&g_stat_calayer_skips, 1ull, __ATOMIC_RELAXED);
            }
            __atomic_fetch_sub(&g_xq_waiters, 1, __ATOMIC_SEQ_CST);
            pthread_mutex_unlock(&g_xq_wait_mtx);
            return counted;
        }
        uint64_t now = uptime_ns();
        if (now >= deadline) {
            __atomic_fetch_add(&g_stat_calayer_timeouts, 1ull, __ATOMIC_RELAXED);
            __atomic_fetch_sub(&g_xq_waiters, 1, __ATOMIC_SEQ_CST);
            pthread_mutex_unlock(&g_xq_wait_mtx);
            return counted;
        }
        uint64_t rem = deadline - now;
        struct timespec rel = { (time_t)(rem / 1000000000ull), (long)(rem % 1000000000ull) };
        pthread_cond_timedwait_relative_np(&g_xq_wait_cv, &g_xq_wait_mtx, &rel);
        __atomic_fetch_sub(&g_xq_waiters, 1, __ATOMIC_SEQ_CST);
        pthread_mutex_unlock(&g_xq_wait_mtx);
    }
}

static bool wait_calayer_sids(const uint32_t *sids, uint32_t count, bool overflow, const char *via) {
    if (__builtin_expect(is_calayer_live_disabled(), 0)) return false;
    return wait_inflight_sids(sids, count, overflow, via, &g_stat_calayer_waits, "calayer_sync");
}

static inline void record_or_sync_calayer_sid(uint32_t sid, const char *via) {
    if (__builtin_expect(sid == 0 || is_calayer_live_disabled_cached(), 0)) return;
    if (t_tx_depth > 0) {
        if (!t_tx_overflow) {
            for (uint32_t i = 0; i < t_tx_sid_count; i++) {
                if (t_tx_sids[i] == sid) return;
            }
            if (t_tx_sid_count < CALAYER_TX_MAX_SIDS) {
                t_tx_sids[t_tx_sid_count++] = sid;
            } else {
                t_tx_overflow = true;
            }
        }
        return;
    }
    wait_calayer_sids(&sid, 1u, false, via);
}

static inline void drain_tx_sids(const char *via) {
    uint32_t cnt = t_tx_sid_count;
    bool ov = t_tx_overflow;
    if (__builtin_expect(cnt == 0 && !ov, 1)) return;
    uint32_t local_sids[CALAYER_TX_MAX_SIDS];
    if (cnt > 0 && !ov) memcpy(local_sids, t_tx_sids, cnt * sizeof(uint32_t));
    t_tx_sid_count = 0;
    t_tx_overflow = false;
    wait_calayer_sids(local_sids, cnt, ov, via);
}

static void hook_calayer_setContents(id self, SEL _cmd, id contents) {
    if (__builtin_expect(t_in_calayer_sync == 0 && contents != nil && !__atomic_load_n(&g_is_system_compositor, __ATOMIC_RELAXED), 1)) {
        int prev = t_in_calayer_sync;
        t_in_calayer_sync = 1;
        @try {
            uint32_t sid = calayer_iosurface_sid(contents);
            if (__builtin_expect(sid != 0, 0)) {
                record_or_sync_calayer_sid(sid, "setContents");
            }
        } @finally {
            t_in_calayer_sync = prev;
        }
    }
    g_orig_calayer_setContents(self, _cmd, contents);
}

static void hook_calayer_setContentsChanged(id self, SEL _cmd) {
    if (__builtin_expect(t_in_calayer_sync == 0 && !__atomic_load_n(&g_is_system_compositor, __ATOMIC_RELAXED) && g_sel_calayer_contents != NULL, 1)) {
        int prev = t_in_calayer_sync;
        t_in_calayer_sync = 1;
        @try {
            id contents = ((id (*)(id, SEL))objc_msgSend)(self, g_sel_calayer_contents);
            uint32_t sid = calayer_iosurface_sid(contents);
            if (__builtin_expect(sid != 0, 0)) {
                record_or_sync_calayer_sid(sid, "setContentsChanged");
            }
        } @finally {
            t_in_calayer_sync = prev;
        }
    }
    g_orig_calayer_setContentsChanged(self, _cmd);
}

static void hook_catx_begin(id self, SEL _cmd) {
    g_orig_catx_begin(self, _cmd);
    if (__builtin_expect(!__atomic_load_n(&g_is_system_compositor, __ATOMIC_RELAXED), 1)) {
        if (t_tx_depth == 0) {
            t_tx_sid_count = 0;
            t_tx_overflow = false;
        }
        t_tx_depth++;
    }
}

static void hook_catx_commit(id self, SEL _cmd) {
    if (__builtin_expect(!__atomic_load_n(&g_is_system_compositor, __ATOMIC_RELAXED), 1)) {
        if (t_tx_depth > 0) t_tx_depth--;
        if (t_tx_depth == 0 && t_in_calayer_sync == 0) {
            int prev = t_in_calayer_sync;
            t_in_calayer_sync = 1;
            @try {
                drain_tx_sids("CATransaction.commit");
            } @finally {
                t_in_calayer_sync = prev;
            }
        }
    }
    g_orig_catx_commit(self, _cmd);
}

static void hook_catx_flush(id self, SEL _cmd) {
    if (__builtin_expect(!__atomic_load_n(&g_is_system_compositor, __ATOMIC_RELAXED) && t_in_calayer_sync == 0, 1)) {
        int prev = t_in_calayer_sync;
        t_in_calayer_sync = 1;
        @try {
            drain_tx_sids("CATransaction.flush");
        } @finally {
            t_in_calayer_sync = prev;
        }
    }
    g_orig_catx_flush(self, _cmd);
}

static void try_install_calayer_sync(void) {
    if (g_is_system_compositor || is_calayer_disabled_static()) return;
    if (__atomic_load_n(&g_calayer_hooks_installed, __ATOMIC_ACQUIRE)) return;

    Class clsLayer = objc_getClass("CALayer");
    Class clsTx    = objc_getClass("CATransaction");
    if (!clsLayer || !clsTx) return;

    os_unfair_lock_lock(&g_install_lock);
    if (g_calayer_hooks_installed) {
        os_unfair_lock_unlock(&g_install_lock);
        return;
    }
    g_iosurface_type_id = IOSurfaceGetTypeID();
    g_sel_calayer_contents = sel_registerName("contents");

    swizzle_direct_or_override(clsLayer, sel_registerName("setContents:"),
                               (IMP)hook_calayer_setContents, (void **)&g_orig_calayer_setContents);
    if (class_getInstanceMethod(clsLayer, sel_registerName("setContentsChanged"))) {
        swizzle_direct_or_override(clsLayer, sel_registerName("setContentsChanged"),
                                   (IMP)hook_calayer_setContentsChanged, (void **)&g_orig_calayer_setContentsChanged);
    }

    Class metaTx = object_getClass((id)clsTx);
    if (metaTx) {
        swizzle_direct_or_override(metaTx, sel_registerName("begin"),
                                   (IMP)hook_catx_begin, (void **)&g_orig_catx_begin);
        swizzle_direct_or_override(metaTx, sel_registerName("commit"),
                                   (IMP)hook_catx_commit, (void **)&g_orig_catx_commit);
        swizzle_direct_or_override(metaTx, sel_registerName("flush"),
                                   (IMP)hook_catx_flush, (void **)&g_orig_catx_flush);
    }

    __atomic_store_n(&g_calayer_hooks_installed, 1, __ATOMIC_RELEASE);
    os_unfair_lock_unlock(&g_install_lock);

    if (__atomic_load_n(&g_log_enabled, __ATOMIC_RELAXED)) {
        const char *prog = getprogname() ? getprogname() : "?";
        os_log_t lg = hdr_oslog();
        if (lg) {
            os_log(lg, "v9hdr10sync v4.13[%{public}s]: installed CALayer/CATransaction IOSurface sync (setC=%p chg=%p txC=%p)",
                   prog, (void *)g_orig_calayer_setContents, (void *)g_orig_calayer_setContentsChanged, (void *)g_orig_catx_commit);
        }
        fprintf(stderr, "[v9hdr10sync v4.13:%s pid=%d] installed CALayer/CATransaction IOSurface sync (setC=%p chg=%p txC=%p)\n",
                prog, (int)getpid(), (void *)g_orig_calayer_setContents, (void *)g_orig_calayer_setContentsChanged, (void *)g_orig_catx_commit);
    }
}

// --- Item 5 (v4.9): Direct CAMetalDrawable -present* sync guard (with IOAccel/Metal queue anti-deadlock guard) ---

static inline uint32_t cametal_drawable_sid(id drawable) {
    if (!drawable) return 0u;
    if (g_sel_dr_surfaceID && [drawable respondsToSelector:g_sel_dr_surfaceID]) {
        uint32_t sid = ((uint32_t (*)(id, SEL))objc_msgSend)(drawable, g_sel_dr_surfaceID);
        if (sid != 0) return sid;
    }
    if (g_sel_dr_texture && g_sel_iosurface && [drawable respondsToSelector:g_sel_dr_texture]) {
        id tex = ((id (*)(id, SEL))objc_msgSend)(drawable, g_sel_dr_texture);
        if (tex && is_metal_io_tex(tex)) {
            IOSurfaceRef ios = ((IOSurfaceRef (*)(id, SEL))objc_msgSend)(tex, g_sel_iosurface);
            if (ios) return (uint32_t)IOSurfaceGetID(ios);
        }
    }
    return 0u;
}

static void sync_cametal_drawable_if_direct(id drawable, const char *via) {
    if (__builtin_expect(g_is_system_compositor || t_in_calayer_sync != 0 ||
                         t_in_completed_present != 0 ||
                         __atomic_load_n(&g_flight_count, __ATOMIC_ACQUIRE) == 0 ||
                         is_present_live_disabled_cached(), 1)) {
        return;
    }
    if (__builtin_expect(on_metal_internal_callback_queue(), 0)) return;
    if (__builtin_expect(is_present_live_disabled(), 0)) return;
    int prev = t_in_calayer_sync;
    t_in_calayer_sync = 1;
    @try {
        uint32_t sid = cametal_drawable_sid(drawable);
        if (sid != 0) {
            wait_inflight_sids(&sid, 1u, false, via, &g_stat_present_direct_waits, "drawable_present_sync");
        }
    } @finally {
        t_in_calayer_sync = prev;
    }
}

static void hook_dr_present(id self, SEL cmd) {
    sync_cametal_drawable_if_direct(self, "CAMetalDrawable.present");
    g_orig_dr_present(self, cmd);
}

static void hook_dr_presentAtTime(id self, SEL cmd, double t) {
    sync_cametal_drawable_if_direct(self, "CAMetalDrawable.presentAtTime");
    g_orig_dr_presentAtTime(self, cmd, t);
}

static void hook_dr_presentMinDur(id self, SEL cmd, double d) {
    sync_cametal_drawable_if_direct(self, "CAMetalDrawable.presentMinDur");
    g_orig_dr_presentMinDur(self, cmd, d);
}

static void hook_dr_presentOptions(id self, SEL cmd, id opts) {
    sync_cametal_drawable_if_direct(self, "CAMetalDrawable.presentWithOptions");
    g_orig_dr_presentOptions(self, cmd, opts);
}

static void try_install_drawable_sync(void) {
    if (g_is_system_compositor || is_present_disabled_static()) return;
    if (__atomic_load_n(&g_drawable_hooks_installed, __ATOMIC_ACQUIRE)) return;

    Class clsDr = objc_getClass("CAMetalDrawable");
    if (!clsDr) return;

    os_unfair_lock_lock(&g_install_lock);
    if (g_drawable_hooks_installed) {
        os_unfair_lock_unlock(&g_install_lock);
        return;
    }
    g_sel_dr_surfaceID = sel_registerName("surfaceID");
    g_sel_dr_texture   = sel_registerName("texture");
    if (class_getInstanceMethod(clsDr, sel_registerName("present"))) {
        swizzle_direct_or_override(clsDr, sel_registerName("present"),
                                   (IMP)hook_dr_present, (void **)&g_orig_dr_present);
    }
    if (class_getInstanceMethod(clsDr, sel_registerName("presentAtTime:"))) {
        swizzle_direct_or_override(clsDr, sel_registerName("presentAtTime:"),
                                   (IMP)hook_dr_presentAtTime, (void **)&g_orig_dr_presentAtTime);
    }
    if (class_getInstanceMethod(clsDr, sel_registerName("presentAfterMinimumDuration:"))) {
        swizzle_direct_or_override(clsDr, sel_registerName("presentAfterMinimumDuration:"),
                                   (IMP)hook_dr_presentMinDur, (void **)&g_orig_dr_presentMinDur);
    }
    if (class_getInstanceMethod(clsDr, sel_registerName("presentWithOptions:"))) {
        swizzle_direct_or_override(clsDr, sel_registerName("presentWithOptions:"),
                                   (IMP)hook_dr_presentOptions, (void **)&g_orig_dr_presentOptions);
    }
    __atomic_store_n(&g_drawable_hooks_installed, 1, __ATOMIC_RELEASE);
    os_unfair_lock_unlock(&g_install_lock);
}

static void on_dyld_add_image(const struct mach_header *mh, intptr_t vmaddr_slide) {
    (void)mh; (void)vmaddr_slide;
    __atomic_store_n(&g_syphon_check_pending, 1, __ATOMIC_RELEASE);
}

__attribute__((visibility("default")))
void v9hdr10sync_check_lazy_hooks(void) {
    if (is_disabled()) return;
    try_install_syphon_gl_sync();
    try_install_calayer_sync();
    try_install_drawable_sync();
}

__attribute__((visibility("default")))
void v9hdr10sync_ensure_installed(void) {
    if (is_disabled()) return;
    const char *prog = getprogname();
    __atomic_store_n(&g_is_system_compositor,
                     (getenv("V9HDR10_TEST_COMPOSITOR") != NULL ||
                      (prog && strcmp(prog, "WindowServer") == 0)) ? 1 : 0,
                     __ATOMIC_RELEASE);

    ensure_cached_env();
    if (g_env_sync_log || access("/tmp/hdr10-sync-debug", F_OK) == 0) {
        __atomic_store_n(&g_log_enabled, 1, __ATOMIC_RELAXED);
    }
    v9hdr_maybe_refresh_live_flags();

    try_install_igaccel_hooks();
    try_install_tg_gl_sync();
    try_install_syphon_gl_sync();
    try_install_calayer_sync();
    try_install_drawable_sync();

    if (!g_is_system_compositor && (!is_syphon_disabled_static() || !is_calayer_disabled_static() || !is_present_disabled_static())) {
        if (__atomic_exchange_n(&g_dyld_callback_registered, 1, __ATOMIC_ACQ_REL) == 0) {
            _dyld_register_func_for_add_image(on_dyld_add_image);
        }
    }

    Class clsQ = objc_getClass("MTLIOAccelCommandQueue");
    if (clsQ && (!g_is_system_compositor || !__atomic_load_n(&g_hooks_installed, __ATOMIC_ACQUIRE))) {
        if (__atomic_exchange_n(&g_q_init_hook_installed, 1, __ATOMIC_ACQ_REL) == 0) {
            swizzle_direct_or_override(clsQ, sel_registerName("initWithDevice:descriptor:"),
                                       (IMP)hook_q_init, (void **)&g_orig_q_init);
        }
    }
}

__attribute__((constructor))
static void v9hdr10sync_ctor(void) {
    v9hdr10sync_ensure_installed();
}

__attribute__((visibility("default")))
void v9hdr10sync_get_tracking_stats(uint64_t *pending, uint64_t *inflight, uint64_t *oom, uint64_t *timeouts) {
    uint64_t a = 0, b = 0;
    os_unfair_lock_lock(&g_lock);
    for (HdrNode *n = g_pending_nodes; n; n = n->next) a++;
    for (HdrNode *n = g_flights; n; n = n->next) b++;
    os_unfair_lock_unlock(&g_lock);
    if (pending)  *pending  = a;
    if (inflight) *inflight = b;
    if (oom)      *oom      = __atomic_load_n(&g_stat_alloc_failures, __ATOMIC_RELAXED);
    if (timeouts) *timeouts = __atomic_load_n(&g_stat_xq_timeouts, __ATOMIC_RELAXED);
}

__attribute__((visibility("default")))
void v9hdr10sync_get_dependency_stats(uint64_t *skips) {
    if (skips) *skips = __atomic_load_n(&g_stat_dependency_skips, __ATOMIC_RELAXED);
}

__attribute__((visibility("default")))
void v9hdr10sync_get_v46_stats(uint64_t *internal_sync_skips, uint64_t *hdr10_xq_records) {
    if (internal_sync_skips) *internal_sync_skips = __atomic_load_n(&g_stat_internal_sync_skips, __ATOMIC_RELAXED);
    if (hdr10_xq_records) *hdr10_xq_records = __atomic_load_n(&g_stat_hdr10_xq_records, __ATOMIC_RELAXED);
}

__attribute__((visibility("default")))
void v9hdr10sync_get_calayer_stats(uint64_t *waits, uint64_t *timeouts, uint64_t *skips, int *installed) {
    if (waits)     *waits     = __atomic_load_n(&g_stat_calayer_waits, __ATOMIC_RELAXED);
    if (timeouts)  *timeouts  = __atomic_load_n(&g_stat_calayer_timeouts, __ATOMIC_RELAXED);
    if (skips)     *skips     = __atomic_load_n(&g_stat_calayer_skips, __ATOMIC_RELAXED);
    if (installed) *installed = __atomic_load_n(&g_calayer_hooks_installed, __ATOMIC_ACQUIRE);
}

__attribute__((visibility("default")))
void v9hdr10sync_get_v49_stats(uint64_t *cgiosurf_waits, uint64_t *cgiosurf_skips,
                               uint64_t *sched_upgrades, uint64_t *sched_skips,
                               uint64_t *present_deferred, uint64_t *present_direct_waits,
                               int *present_installed, int *drawable_installed) {
    if (cgiosurf_waits)       *cgiosurf_waits       = __atomic_load_n(&g_stat_cgiosurf_waits, __ATOMIC_RELAXED);
    if (cgiosurf_skips)       *cgiosurf_skips       = __atomic_load_n(&g_stat_cgiosurf_skips, __ATOMIC_RELAXED);
    if (sched_upgrades)       *sched_upgrades       = __atomic_load_n(&g_stat_sched_upgrades, __ATOMIC_RELAXED);
    if (sched_skips)          *sched_skips          = __atomic_load_n(&g_stat_sched_skips, __ATOMIC_RELAXED);
    if (present_deferred)     *present_deferred     = __atomic_load_n(&g_stat_present_deferred, __ATOMIC_RELAXED);
    if (present_direct_waits) *present_direct_waits = __atomic_load_n(&g_stat_present_direct_waits, __ATOMIC_RELAXED);
    if (present_installed)    *present_installed    = __atomic_load_n(&g_present_hooks_installed, __ATOMIC_ACQUIRE);
    if (drawable_installed)   *drawable_installed   = __atomic_load_n(&g_drawable_hooks_installed, __ATOMIC_ACQUIRE);
}

__attribute__((visibility("default")))
void v9hdr10sync_get_v410_stats(uint64_t *renderbox_waits, uint64_t *renderbox_skips) {
    if (renderbox_waits) *renderbox_waits = __atomic_load_n(&g_stat_renderbox_waits, __ATOMIC_RELAXED);
    if (renderbox_skips) *renderbox_skips = __atomic_load_n(&g_stat_renderbox_skips, __ATOMIC_RELAXED);
}

__attribute__((visibility("default")))
void v9hdr10sync_get_v411_stats(uint64_t *gpu_done_waits, uint64_t *gpu_done_timeouts,
                                uint64_t *gpu_done_max_ns, uint64_t *deadline_skips,
                                uint64_t *qcache_stale_drops, uint64_t hist_out[8]) {
    if (gpu_done_waits)     *gpu_done_waits     = __atomic_load_n(&g_stat_gpu_done_waits, __ATOMIC_RELAXED);
    if (gpu_done_timeouts)  *gpu_done_timeouts  = __atomic_load_n(&g_stat_gpu_done_timeouts, __ATOMIC_RELAXED);
    if (gpu_done_max_ns)    *gpu_done_max_ns    = __atomic_load_n(&g_stat_gpu_done_max_ns, __ATOMIC_RELAXED);
    if (deadline_skips)     *deadline_skips     = __atomic_load_n(&g_stat_gpu_done_deadline_skips, __ATOMIC_RELAXED);
    if (qcache_stale_drops) *qcache_stale_drops = __atomic_load_n(&g_stat_qcache_stale_drops, __ATOMIC_RELAXED);
    if (hist_out) {
        for (int i = 0; i < 8; i++) hist_out[i] = __atomic_load_n(&g_stat_gpu_wait_hist[i], __ATOMIC_RELAXED);
    }
}

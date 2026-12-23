/* v9mtlinitfix v4.44 (lazy consumer-side RCS->CCS event sync: eliminates eager producer-side dummy RenderPass +
 * BCS synchronizeResource drain on pure-RCS encodeSignalEvent for SkiaGraphite/Dawn/Metal apps, performing the
 * RCS->BCS cache flush on demand at computeCommandEncoder entry when the CB waited on an MTLEvent/MTLSharedEvent;
 * preserves 100% of v4.43 ABI exports, SplitCB zero-BCS invariant, CCS->RCS drains, and cross-engine safety).
 */

#define V9MTL_VERSION_STR "v4.44"

#import <Foundation/Foundation.h>
#import <IOSurface/IOSurface.h>
#import <Metal/Metal.h>
#import <objc/message.h>
#import <objc/runtime.h>
#import <os/lock.h>
#import <os/log.h>
#include <crt_externs.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

#define MAX_CACHED_DEVICES    8
#define MAX_MANAGED_PER_CB    16
#define SPLIT_WAIT_TIMEOUT_NS (250ull * 1000000ull)
#define MQ_PACE_DEFAULT_TIMEOUT_MS 25
#define MQ_PACE_DEFAULT_LIMIT 3
#define MQ_PACE_DEFAULT_BATCH_LIMIT 4
#define MQ_PACE_DEFAULT_TOTAL_MIN 0
#define MQ_PACE_DEFAULT_BATCH_TOTAL_MIN 10
#define MQ_PACE_STRIPES       16u
#define MQ_Q_PROFILE_SLOTS    32u
#define MQ_SHALLOW_WINDOW_NS  (500ull * 1000000ull)
#define MQ_SHALLOW_DECAY_NS   (250ull * 1000000ull)
#define MQ_BACKOFF_STREAK     8u
#define MQ_BACKOFF_NS         (8ull * 1000000ull)
#define BCS_RATE_LIMIT_PER_S  120u
#define BCS_HOT_STREAK_LIMIT  3u
#define BCS_COOLDOWN_SECS     10ull
#define BCS_CRIT_RATE_LIMIT_PER_S 240u
#define BCS_CRIT_COOLDOWN_SECS    5ull
#define CB_FREELIST_MAX       64u
#define Q_FREELIST_MAX        128u

enum {
    ENGINE_NONE = 0,
    ENGINE_RCS  = 1,
    ENGINE_CCS  = 2,
};

typedef struct {
    void *device;       // non-owning pointer key (MTLDevice)
    void *dummyTex;     // CFRetain'd 4x4 MTLStorageModePrivate BGRA8Unorm RenderTarget (v1)
    void *syncTex;      // CFRetain'd 4x4 IOSurface-backed Managed BGRA8Unorm sync texture (v4.1)
    void *syncPipe;     // CFRetain'd 1-thread MTLComputePipelineState for CCS->RCS drain (v4.1)
    void *msaaTex;      // CFRetain'd 4x4 4x-MSAA BGRA8Unorm RenderTarget for cold-start warmup
    void *msaaResTex;   // CFRetain'd 4x4 1x BGRA8Unorm resolve RenderTarget for cold-start warmup
    int   syncTexFailed;
    int   syncPipeFailed;
    int   msaaWarmed; // 0=retryable, 1=encoded, 2=in progress
} DeviceSyncEntry;

typedef struct {
    void    *cb;
    void    *q;
    uint8_t  engine;
    uint8_t  engine_mask;
    uint8_t  has_rcs_write;
    uint8_t  has_ccs_dirty;
    uint8_t  has_private_write;
    uint8_t  has_ev_wait;
    uint8_t  explicitly_enqueued, pace_observer;
    uint64_t enqueue_order;
    uint8_t  is_signal_only;
    uint8_t  has_tail_bcs_sync;
    uint8_t  has_overflow_managed_write;
    uint8_t  managed_count;
    uint8_t  has_ccs_ev_drained;
    void    *managed_writes[MAX_MANAGED_PER_CB];
    uint64_t seq;
} CbTrackSlot;

// Active entries are removed only at commit/dealloc/completion, never by LRU.
typedef struct CbTrackNode { CbTrackSlot state; struct CbTrackNode *next; } CbTrackNode;
typedef struct QueueInflightNode {
    void *q, *cb; // identity keys only; never messaged or retained
    uint64_t ticket;
    uint8_t engine_mask, eligible, dependency_hazard, enqueue_pending, pace_finished;
    struct QueueInflightNode *next;
} QueueInflightNode;
// The outer API only acknowledges its receiver. A different deferred CB
// submitted on this thread must not consume or overwrite that acknowledgement.
typedef struct { uint64_t ticket; void *owner; bool initial; } DeferredQueueSubmit;
static __thread DeferredQueueSubmit *t_deferred_submit = NULL;
static __thread void *t_committing_cb = NULL;

static os_unfair_lock   g_lock = OS_UNFAIR_LOCK_INIT;
static DeviceSyncEntry  g_devices[MAX_CACHED_DEVICES];
static uint32_t         g_internal_sync_sids[MAX_CACHED_DEVICES];
static int              g_hooks_installed = 0;
static int              g_odm_blocked = 0;
static int              g_log_enabled = 0;
static uint64_t         g_live_check_epoch = 0;
static int              g_live_forced = 0;
static int              g_live_disabled = 0;
static int              g_sync_live_disabled = 0;
static int              g_legacy_managed_sync = 0;
static int              g_eager_signal_rcs_drain = 0;
static int              g_comp_preinit = 0;
static int              g_depth_live_disabled = 0;
static int              g_clearfix_live_disabled = 0;
static int              g_proc_policy_cached = 0;
static void            *g_msaa_warmed_fast_dev = NULL;
static int              g_mq_pace_limit = MQ_PACE_DEFAULT_LIMIT;
static int              g_mq_pace_batch_limit = MQ_PACE_DEFAULT_BATCH_LIMIT;
static int              g_mq_pace_interactive = 1;
static int              g_mq_pace_timeout_ms = MQ_PACE_DEFAULT_TIMEOUT_MS;
static int              g_mq_pace_total_min = MQ_PACE_DEFAULT_TOTAL_MIN;
static int              g_mq_pace_batch_total_min = MQ_PACE_DEFAULT_BATCH_TOTAL_MIN;

static uint64_t         g_stat_preinits = 0;
static uint64_t         g_stat_rcs_to_ccs = 0;
static uint64_t         g_stat_ccs_to_rcs = 0;
static uint64_t         g_stat_signal_drains = 0;
static uint64_t         g_stat_lazy_signal_skips = 0;
static uint64_t         g_stat_consumer_ccs_drains = 0;
static uint64_t         g_stat_present_drains = 0;
static uint64_t         g_stat_bcs_drains = 0;
static uint64_t         g_stat_split_waits = 0;
static uint64_t         g_stat_split_timeouts = 0;
static uint64_t         g_stat_sync_encoder_failures = 0, g_stat_sync_resource_failures = 0;
static uint64_t         g_stat_compute_enc_aborted_on_sync_fail = 0;
static uint64_t         g_stat_transition_fallback_ok = 0;
static uint64_t         g_stat_bcs_throttled = 0;
static uint64_t         g_stat_already_synced_skips = 0;
static uint64_t         g_stat_dep_drain_throttled = 0;
static uint64_t         g_stat_critical_sync_bypasses = 0;
static uint64_t         g_stat_mq_pace_waits = 0;
static uint64_t         g_stat_mq_pace_timeouts = 0;
static uint64_t         g_stat_mq_pace_backoffs = 0;
static uint64_t         g_stat_mq_pace_wait_ns_max = 0;
static uint64_t         g_stat_sync_drains_critical = 0;
static uint64_t         g_stat_sync_drains_noncritical = 0;
static uint64_t         g_stat_sync_throttled_noncritical = 0;
static uint64_t         g_stat_sync_throttled_critical = 0;
static uint64_t         g_stat_sync_fallback_critical = 0;
static uint64_t         g_stat_partial_sync_retained = 0;
static uint64_t         g_stat_overflow_managed_retained = 0;
static uint64_t         g_stat_spurious_wakes_avoided = 0;
static uint64_t         g_stat_synctex_drains = 0;
static uint64_t         g_stat_mq_pace_completed_wakes = 0;
static uint64_t         g_stat_v416_normal_sync_ok = 0;
static uint64_t         g_stat_v416_noncrit_throttled = 0;
static uint64_t         g_stat_v416_crit_bypass_ok = 0;
static uint64_t         g_stat_v416_crit_fallback_ok = 0;
static uint64_t         g_stat_v416_sync_failed = 0;
static uint64_t         g_stat_v416_normal_sync_ns = 0;
static uint64_t         g_stat_v417_crit_bypass_ns = 0;
static uint64_t         g_stat_v416_crit_fallback_ns = 0;
static os_log_t         g_oslog = NULL;

static os_unfair_lock    g_eng_lock = OS_UNFAIR_LOCK_INIT;
static CbTrackNode      *g_cb_nodes = NULL;
static CbTrackNode      *g_cb_free = NULL;
static uint32_t          g_cb_free_n = 0;
static QueueInflightNode *g_q_nodes = NULL;
static QueueInflightNode *g_q_free = NULL;
static uint32_t          g_q_free_n = 0;
static uint64_t g_stat_alloc_failures = 0;
static uint64_t g_stat_dependency_skips = 0, g_stat_submit_handoffs = 0;
static uint64_t g_stat_dependency_drains=0,g_stat_dependency_drain_failures=0;
static uint64_t          g_eng_seq = 0;
static uint64_t          g_q_gen = 0;

static pthread_mutex_t   g_split_mtx = PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t    g_split_cv  = PTHREAD_COND_INITIALIZER;
static int               g_split_waiters = 0;
// All membership changes and signals are protected by g_split_mtx.
// Queue pointers are opaque identities and are never dereferenced here.
typedef struct {void *q; unsigned users; pthread_cond_t cv;} SplitLane;
static SplitLane g_split_lanes[32] = {
    [0 ... 31] = {NULL,0,PTHREAD_COND_INITIALIZER}
};
static unsigned g_split_overflow;
static SplitLane *join_split_lane(void *q) {
    SplitLane *freeLane=NULL;
    for(unsigned i=0;i<32;++i){
        SplitLane *l=&g_split_lanes[i];
        if(l->users && l->q==q){++l->users;return l;}
        if(!l->users && !freeLane)freeLane=l;
    }
    if(freeLane){freeLane->q=q;freeLane->users=1;}
    else ++g_split_overflow;
    return freeLane;
}
static void leave_split_lane(SplitLane *l) {
    if(!l)--g_split_overflow;
    else if(!--l->users)l->q=NULL;
}

typedef struct {
    pthread_mutex_t mtx;
    pthread_cond_t  cv;
    int             waiters;
    uint64_t watched_depths;
} PaceStripe;
// Registration under the stripe mutex precedes the final locked predicate
// check. A stale bit can only cause an extra wake. Clear only on last exit.
static uint32_t pace_active_stripes;
static inline void pace_enter(PaceStripe *st, unsigned idx, unsigned total, unsigned batch) {
    uint64_t depths=(1ull<<total)|(1ull<<batch); // both bounded to 0..32
    __atomic_fetch_or(&st->watched_depths,depths,__ATOMIC_SEQ_CST);
    if (__atomic_fetch_add(&st->waiters,1,__ATOMIC_SEQ_CST)==0)
        __atomic_fetch_or(&pace_active_stripes,1u<<idx,__ATOMIC_SEQ_CST);
}
static inline void pace_leave(PaceStripe *st,unsigned idx) {
    if (__atomic_fetch_sub(&st->waiters,1,__ATOMIC_SEQ_CST)==1) {
        __atomic_fetch_and(&pace_active_stripes,~(1u<<idx),__ATOMIC_SEQ_CST);
        __atomic_store_n(&st->watched_depths,0,__ATOMIC_SEQ_CST);
    }
}
static PaceStripe g_pace_stripes[MQ_PACE_STRIPES] = {
    { PTHREAD_MUTEX_INITIALIZER, PTHREAD_COND_INITIALIZER, 0 },
    { PTHREAD_MUTEX_INITIALIZER, PTHREAD_COND_INITIALIZER, 0 },
    { PTHREAD_MUTEX_INITIALIZER, PTHREAD_COND_INITIALIZER, 0 },
    { PTHREAD_MUTEX_INITIALIZER, PTHREAD_COND_INITIALIZER, 0 },
    { PTHREAD_MUTEX_INITIALIZER, PTHREAD_COND_INITIALIZER, 0 },
    { PTHREAD_MUTEX_INITIALIZER, PTHREAD_COND_INITIALIZER, 0 },
    { PTHREAD_MUTEX_INITIALIZER, PTHREAD_COND_INITIALIZER, 0 },
    { PTHREAD_MUTEX_INITIALIZER, PTHREAD_COND_INITIALIZER, 0 },
    { PTHREAD_MUTEX_INITIALIZER, PTHREAD_COND_INITIALIZER, 0 },
    { PTHREAD_MUTEX_INITIALIZER, PTHREAD_COND_INITIALIZER, 0 },
    { PTHREAD_MUTEX_INITIALIZER, PTHREAD_COND_INITIALIZER, 0 },
    { PTHREAD_MUTEX_INITIALIZER, PTHREAD_COND_INITIALIZER, 0 },
    { PTHREAD_MUTEX_INITIALIZER, PTHREAD_COND_INITIALIZER, 0 },
    { PTHREAD_MUTEX_INITIALIZER, PTHREAD_COND_INITIALIZER, 0 },
    { PTHREAD_MUTEX_INITIALIZER, PTHREAD_COND_INITIALIZER, 0 },
    { PTHREAD_MUTEX_INITIALIZER, PTHREAD_COND_INITIALIZER, 0 },
};
typedef struct {
    void    *q;
    uint64_t last_shallow_ns;
    uint64_t last_seen_ns;
    uint64_t last_decay_ns;
    uint64_t backoff_until_ns;
    uint32_t burst_hits;
    uint32_t shallow_hits;
    uint32_t ema_inflight_x100;
    uint32_t consec_timeouts;
} QueuePaceProfile;
static QueuePaceProfile g_q_profiles[MQ_Q_PROFILE_SLOTS];

// BCS rate guard state (protected by g_bcs_lock)
static os_unfair_lock    g_bcs_lock = OS_UNFAIR_LOCK_INIT;
static uint64_t          g_bcs_cur_sec = 0;
static uint32_t          g_bcs_sec_count = 0;
static uint32_t          g_bcs_hot_streak = 0;
static uint64_t          g_bcs_cooldown_until = 0;
static uint64_t          g_bcs_crit_cur_sec = 0;
static uint32_t          g_bcs_crit_sec_count = 0;
static uint32_t          g_bcs_crit_hot_streak = 0;
static uint64_t          g_bcs_crit_cooldown_until = 0;

static ptrdiff_t         g_ivar_renderCtxState = -1;
static ptrdiff_t         g_ivar_currentEncoder = -1;
static ptrdiff_t         g_ivar_wakeOnCommit = -1;

static SEL g_sel_device = NULL;
static SEL g_sel_commandQueue = NULL;
static SEL g_sel_commandBuffer = NULL;
static SEL g_sel_renderEncWithDesc = NULL;
static SEL g_sel_endEncoding = NULL;
static SEL g_sel_syncResource = NULL;
static SEL g_sel_blitEnc = NULL;
static SEL g_sel_compEnc = NULL;
static SEL g_sel_colorAttachments = NULL;
static SEL g_sel_depthAttachment = NULL;
static SEL g_sel_stencilAttachment = NULL;
static SEL g_sel_objAtIdxSub = NULL;
static SEL g_sel_texture = NULL;
static SEL g_sel_resolveTexture = NULL;
static SEL g_sel_storeAction = NULL;
static SEL g_sel_storageMode = NULL;
static SEL g_sel_iosurface = NULL;
static SEL g_sel_addCompletedHandler = NULL;

typedef id   (*Encoder0IMP)(id, SEL);
typedef id   (*Encoder1ObjIMP)(id, SEL, id);
typedef id   (*Encoder1UIntIMP)(id, SEL, NSUInteger);
typedef void (*VoidIMP)(id, SEL);
typedef void (*Void1ObjIMP)(id, SEL, id);
typedef id   (*QueueInitIMP)(id, SEL, id, id);
typedef id   (*CommandQueueIMP)(id, SEL);
typedef NSUInteger (*StatusIMP)(id, SEL);
typedef void (*AddCompletedHandlerIMP)(id, SEL, void (^)(id<MTLCommandBuffer>));
typedef void (*EncodeSignalEventIMP)(id, SEL, id, uint64_t);
typedef void (*EncodeWaitEvIMP)(id, SEL, id, uint64_t);
typedef void (*EncodeWaitEvToIMP)(id, SEL, id, uint64_t, uint64_t);
typedef void (*PresentDrawableIMP)(id, SEL, id);
typedef void (*PresentDrawableTimeIMP)(id, SEL, id, CFTimeInterval);

static Encoder0IMP            g_orig_blitEnc = NULL;
static Encoder1ObjIMP         g_orig_blitEncDesc = NULL;
static Encoder0IMP            g_orig_compEnc = NULL;
static Encoder1UIntIMP        g_orig_compEncType = NULL;
static Encoder1ObjIMP         g_orig_compEncDesc = NULL;
static Encoder1ObjIMP         g_orig_renderEncDesc = NULL;
static Encoder1ObjIMP         g_orig_parallelRenderEncDesc = NULL;
static VoidIMP                g_orig_cb_commit = NULL;
static VoidIMP                g_orig_cb_enqueue = NULL;
static VoidIMP                g_orig_cb_dealloc = NULL;
static QueueInitIMP           g_orig_q_init = NULL;
static VoidIMP                g_orig_q_dealloc = NULL;
static EncodeSignalEventIMP   g_orig_encodeSignalEvent = NULL;
static EncodeWaitEvIMP        g_orig_cb_waitEvent = NULL;
static EncodeWaitEvToIMP      g_orig_cb_waitEventTo = NULL;
static PresentDrawableIMP     g_orig_presentDrawable = NULL;
static PresentDrawableTimeIMP g_orig_presentDrawableAtTime = NULL;
static PresentDrawableTimeIMP g_orig_presentDrawableMinDur = NULL;
static Void1ObjIMP            g_orig_blit_syncResource = NULL;
static Class                  g_cls_cb = Nil;
static SEL                    g_sel_status = NULL;
static StatusIMP              g_imp_cb_status = NULL;
static AddCompletedHandlerIMP g_imp_cb_addCompletedHandler = NULL;
static CommandQueueIMP        g_imp_cb_commandQueue = NULL;

static __thread int t_in_preinit = 0;

static const char *kCcsSyncShaderSrc =
    "#include <metal_stdlib>\n"
    "using namespace metal;\n"
    "kernel void v9_ccs_sync_touch(texture2d<half, access::write> t [[texture(0)]]) {\n"
    "    t.write(half4(0.0h), uint2(0, 0));\n"
    "}\n";

static inline uint64_t uptime_ns(void) {
    return clock_gettime_nsec_np(CLOCK_UPTIME_RAW);
}

static inline const char *effective_progname(void) {
    const char *t = getenv("V9MTL_TEST_PROG");
    if (t && *t) return t;
    return getprogname();
}

static bool is_denied_process(const char *prog) {
    if (!prog || !*prog) return false;
    static const char *const deny_exact[] = {
        "WindowServer",
        "loginwindow",
        "CoreServicesUIAgent",
        "NotificationCenter",
        "SystemUIServer",
        "UniversalControl",
        "SCIM_Extension",
        "TCIM_Extension",
        "CursorUIViewService",
        "ViewBridgeAuxiliary",
        NULL
    };
    for (int i = 0; deny_exact[i]; i++) {
        if (strcmp(prog, deny_exact[i]) == 0) return true;
    }
    static const char *const deny_prefix[] = {
        "Wallpaper",
        "SecurityAgent",
        "Dock",
        "LockScreen",
        "ScreenSaver",
        "TextInput",
        "ControlCenter",
        NULL
    };
    for (int i = 0; deny_prefix[i]; i++) {
        size_t len = strlen(deny_prefix[i]);
        if (strncmp(prog, deny_prefix[i], len) == 0) return true;
    }
    return false;
}

static inline bool is_forced_env(void) {
    return (getenv("K3502ZA_QUEUE_TRIAL_ONLY") != NULL || getenv("V9MTL_V44_FORCE") != NULL || getenv("V9MTL_V45_FORCE") != NULL || getenv("V9MTL_V47_FORCE") != NULL || getenv("V9MTL_V48_FORCE") != NULL || getenv("V9MTL_V49_FORCE") != NULL || getenv("V9MTL_V410_FORCE") != NULL || getenv("V9MTL_V411_FORCE") != NULL || getenv("V9MTL_V412_FORCE") != NULL || getenv("V9MTL_V413_FORCE") != NULL || getenv("V9MTL_V414_FORCE") != NULL || getenv("V9MTL_V415_FORCE") != NULL || getenv("V9MTL_V416_FORCE") != NULL || getenv("V9MTL_V417_FORCE") != NULL || getenv("V9MTL_V428_FORCE") != NULL || getenv("V9MTL_V429_FORCE") != NULL || getenv("V9MTL_V434_FORCE") != NULL || getenv("V9MTL_V442_FORCE") != NULL || getenv("V9MTL_V443_FORCE") != NULL || getenv("V9MTL_V444_FORCE") != NULL || getenv("V9MTL_INITFIX_FORCE") != NULL);
}

static inline bool is_disabled_env(void) {
    if (is_forced_env()) return false;
    if (getenv("V9MTL_INITFIX_DISABLE")) return true;
    if (access("/tmp/v9mtl-initfix-disable", F_OK) == 0) return true;
    if (access("/Library/GPUBundles/v9mtl-initfix-disable", F_OK) == 0) return true;
    return false;
}

static bool is_on_device_model_service_process(void);

static void v9mtl_refresh_live_flags_body(uint64_t epoch) {
    static struct timespec g_mtime_tmp = {0, -1};
    static struct timespec g_mtime_gpu = {0, -1};
    static int g_f_dis_tmp = 0, g_f_dis_gpu = 0;
    static int g_f_sync_tmp = 0, g_f_sync_gpu = 0;
    static int g_f_dbg_tmp = 0;
    static int g_f_depth_gpu = 0;
    static int g_f_cf_tmp = 0, g_f_cf_gpu = 0;
    static int g_f_mq_tmp = 0, g_f_mq_gpu = 0;

    struct stat st;
    if (stat("/tmp", &st) == 0) {
        if (st.st_mtimespec.tv_sec != g_mtime_tmp.tv_sec || st.st_mtimespec.tv_nsec != g_mtime_tmp.tv_nsec) {
            g_f_dis_tmp = (access("/tmp/v9mtl-initfix-disable", F_OK) == 0) ? 1 : 0;
            g_f_sync_tmp = (access("/tmp/v9mtl-enginesync-disable", F_OK) == 0 ||
                            access("/tmp/v9mtl-rccfix-disable", F_OK) == 0) ? 1 : 0;
            g_f_dbg_tmp = (access("/tmp/v9mtl-initfix-debug", F_OK) == 0) ? 1 : 0;
            g_f_cf_tmp = (access("/tmp/v9clearfix-disable", F_OK) == 0) ? 1 : 0;
            g_f_mq_tmp = (access("/tmp/v9mtl-mqpace-disable", F_OK) == 0) ? 1 : 0;
            g_mtime_tmp = st.st_mtimespec;
        }
    } else {
        g_f_dis_tmp = g_f_sync_tmp = g_f_dbg_tmp = g_f_cf_tmp = g_f_mq_tmp = 0;
        g_mtime_tmp.tv_sec = 0; g_mtime_tmp.tv_nsec = -1;
    }

    if (stat("/Library/GPUBundles", &st) == 0) {
        if (st.st_mtimespec.tv_sec != g_mtime_gpu.tv_sec || st.st_mtimespec.tv_nsec != g_mtime_gpu.tv_nsec) {
            g_f_dis_gpu = (access("/Library/GPUBundles/v9mtl-initfix-disable", F_OK) == 0) ? 1 : 0;
            g_f_sync_gpu = (access("/Library/GPUBundles/v9mtl-enginesync-disable", F_OK) == 0 ||
                            access("/Library/GPUBundles/v9mtl-rccfix-disable", F_OK) == 0) ? 1 : 0;
            g_f_depth_gpu = (access("/Library/GPUBundles/v9depthfix-disable", F_OK) == 0) ? 1 : 0;
            g_f_cf_gpu = (access("/Library/GPUBundles/v9clearfix-disable", F_OK) == 0) ? 1 : 0;
            g_f_mq_gpu = (access("/Library/GPUBundles/v9mtl-mqpace-disable", F_OK) == 0) ? 1 : 0;
            g_mtime_gpu = st.st_mtimespec;
        }
    } else {
        g_f_dis_gpu = g_f_sync_gpu = g_f_depth_gpu = g_f_cf_gpu = g_f_mq_gpu = 0;
        g_mtime_gpu.tv_sec = 0; g_mtime_gpu.tv_nsec = -1;
    }

    static int env_inited = 0;
    static int env_forced = 0;
    static int env_dis = 0;
    static int env_sync_dis = 0;
    static int env_dbg = 0;
    static int env_depth_dis = 0;
    static int env_cf_dis = 0;
    static int env_mq_has = 0, env_mq_val = MQ_PACE_DEFAULT_LIMIT;
    static int env_inter_has = 0, env_inter_val = 1;
    static int env_batch_has = 0, env_batch_val = MQ_PACE_DEFAULT_BATCH_LIMIT;
    static int env_to_has = 0, env_to_val = MQ_PACE_DEFAULT_TIMEOUT_MS;
    static int env_tot_has = 0, env_tot_val = MQ_PACE_DEFAULT_TOTAL_MIN;
    static int env_btot_has = 0, env_btot_val = MQ_PACE_DEFAULT_BATCH_TOTAL_MIN;
    static int env_legacy_managed = 0;
    static int env_eager_sig_rcs = 0;
    static int env_comp_preinit = 0;
    if (__builtin_expect(!env_inited, 0)) {
        env_forced = is_forced_env() ? 1 : 0;
        env_dis = (getenv("V9MTL_INITFIX_DISABLE") != NULL) ? 1 : 0;
        env_sync_dis = (getenv("V9MTL_ENGINESYNC_DISABLE") != NULL ||
                        getenv("V9MTL_RCCFIX_DISABLE") != NULL) ? 1 : 0;
        env_dbg = (getenv("V9MTL_INITFIX_LOG") != NULL) ? 1 : 0;
        env_depth_dis = (getenv("V9DEPTH_DISABLE") != NULL) ? 1 : 0;
        env_cf_dis = (getenv("V9CLEARFIX_DISABLE") != NULL) ? 1 : 0;
        const char *mq_env = getenv("V9MTL_MQ_PACE");
        if (mq_env && *mq_env) {
            int v = atoi(mq_env);
            env_mq_has = 1;
            env_mq_val = (v <= 0) ? 0 : (v > 8 ? 8 : v);
        }
        const char *inter_env = getenv("V9MTL_MQ_PACE_INTERACTIVE");
        if (inter_env && *inter_env) {
            env_inter_has = 1;
            env_inter_val = (atoi(inter_env) != 0) ? 1 : 0;
        }
        const char *batch_env = getenv("V9MTL_MQ_PACE_BATCH");
        if (batch_env && *batch_env) {
            int v = atoi(batch_env);
            env_batch_has = 1;
            env_batch_val = (v <= 0) ? 0 : (v > 8 ? 8 : v);
        }
        const char *to_env = getenv("V9MTL_MQ_PACE_TIMEOUT_MS");
        if (to_env && *to_env) {
            int v = atoi(to_env);
            env_to_has = 1;
            env_to_val = (v < 1) ? 1 : (v > 100 ? 100 : v);
        }
        const char *tot_env = getenv("V9MTL_MQ_PACE_TOTAL_MIN");
        if (tot_env && *tot_env) {
            int v = atoi(tot_env);
            env_tot_has = 1;
            env_tot_val = (v <= 0) ? 0 : (v > 32 ? 32 : v);
        }
        const char *btot_env = getenv("V9MTL_MQ_PACE_BATCH_TOTAL_MIN");
        if (btot_env && *btot_env) {
            int v = atoi(btot_env);
            env_btot_has = 1;
            env_btot_val = (v <= 0) ? 0 : (v > 32 ? 32 : v);
        }
        env_legacy_managed = (getenv("V9MTL_LEGACY_MANAGED_SYNC") != NULL) ? 1 : 0;
        const char *eager_sig_env = getenv("V9MTL_EAGER_SIGNAL_RCS_DRAIN");
        env_eager_sig_rcs = (eager_sig_env && atoi(eager_sig_env) != 0) ? 1 : 0;
        const char *comp_pre_env = getenv("V9MTL_COMP_PREINIT");
        env_comp_preinit = (comp_pre_env && atoi(comp_pre_env) != 0) ? 1 : 0;
        env_inited = 1;
    }

    int forced = env_forced;
    int dis = (env_dis || g_f_dis_tmp || g_f_dis_gpu) ? 1 : 0;
    int sync_dis = (env_sync_dis || g_f_sync_tmp || g_f_sync_gpu) ? 1 : 0;
    int dbg = (env_dbg || g_f_dbg_tmp) ? 1 : 0;
    int depth_dis = (env_depth_dis || g_f_depth_gpu) ? 1 : 0;
    int clearfix_dis = (env_cf_dis || g_f_cf_tmp || g_f_cf_gpu) ? 1 : 0;
    int mq_limit = env_mq_has ? env_mq_val : ((g_f_mq_tmp || g_f_mq_gpu) ? 0 : MQ_PACE_DEFAULT_LIMIT);
    int mq_inter = env_inter_has ? env_inter_val : 1;
    int mq_batch = env_batch_has ? env_batch_val : ((mq_limit > 0) ? MQ_PACE_DEFAULT_BATCH_LIMIT : 0);
    int mq_to = env_to_has ? env_to_val : MQ_PACE_DEFAULT_TIMEOUT_MS;
    int mq_total_min = env_tot_has ? env_tot_val : MQ_PACE_DEFAULT_TOTAL_MIN;
    int mq_batch_total_min = env_btot_has ? env_btot_val : MQ_PACE_DEFAULT_BATCH_TOTAL_MIN;
    int legacy_managed = env_legacy_managed;
    int eager_sig_rcs = env_eager_sig_rcs;
    int comp_preinit = env_comp_preinit;
    __atomic_store_n(&g_live_forced, forced, __ATOMIC_RELAXED);
    __atomic_store_n(&g_live_disabled, dis, __ATOMIC_RELAXED);
    __atomic_store_n(&g_sync_live_disabled, sync_dis, __ATOMIC_RELAXED);
    __atomic_store_n(&g_legacy_managed_sync, legacy_managed, __ATOMIC_RELAXED);
    __atomic_store_n(&g_eager_signal_rcs_drain, eager_sig_rcs, __ATOMIC_RELAXED);
    __atomic_store_n(&g_comp_preinit, comp_preinit, __ATOMIC_RELAXED);
    __atomic_store_n(&g_log_enabled, dbg, __ATOMIC_RELAXED);
    __atomic_store_n(&g_depth_live_disabled, depth_dis, __ATOMIC_RELAXED);
    __atomic_store_n(&g_clearfix_live_disabled, clearfix_dis, __ATOMIC_RELAXED);
    __atomic_store_n(&g_mq_pace_limit, mq_limit, __ATOMIC_RELAXED);
    __atomic_store_n(&g_mq_pace_interactive, mq_inter, __ATOMIC_RELAXED);
    __atomic_store_n(&g_mq_pace_batch_limit, mq_batch, __ATOMIC_RELAXED);
    __atomic_store_n(&g_mq_pace_timeout_ms, mq_to, __ATOMIC_RELAXED);
    __atomic_store_n(&g_mq_pace_total_min, mq_total_min, __ATOMIC_RELAXED);
    __atomic_store_n(&g_mq_pace_batch_total_min, mq_batch_total_min, __ATOMIC_RELAXED);
    __atomic_store_n(&g_live_check_epoch, epoch, __ATOMIC_RELEASE);
}

static inline uint64_t v9mtl_epoch_for_ns(uint64_t ns) {
    // Keep zero reserved without merging adjacent 2^31 ns buckets.
    return (ns >> 31) + 1ull;
}

static inline uint64_t v9mtl_live_epoch(void) {
    return v9mtl_epoch_for_ns(clock_gettime_nsec_np(CLOCK_UPTIME_RAW_APPROX));
}

static void v9mtl_refresh_if_newer(uint64_t epoch) {
    // A delayed reader must not roll back the published epoch. Only the
    // winning writer reads flags. Other encoders never wait for file I/O.
    static int updating;
    if (__atomic_exchange_n(&updating, 1, __ATOMIC_ACQUIRE)) return;
    if (epoch > __atomic_load_n(&g_live_check_epoch, __ATOMIC_ACQUIRE))
        v9mtl_refresh_live_flags_body(epoch);
    __atomic_store_n(&updating, 0, __ATOMIC_RELEASE);
}

static inline void v9mtl_maybe_refresh_live_flags(void) {
    static dispatch_once_t init_once;
    dispatch_once(&init_once, ^{
        int proc_dis = (is_denied_process(effective_progname()) || is_on_device_model_service_process()) ? 1 : 0;
        __atomic_store_n(&g_proc_policy_cached, proc_dis, __ATOMIC_RELAXED);
        v9mtl_refresh_live_flags_body(v9mtl_live_epoch());
    });
    uint64_t epoch = v9mtl_live_epoch();
    uint64_t prev = __atomic_load_n(&g_live_check_epoch, __ATOMIC_ACQUIRE);
    if (__builtin_expect(epoch > prev, 0)) v9mtl_refresh_if_newer(epoch);
}

static inline bool is_live_disabled_slow(void) {
    v9mtl_maybe_refresh_live_flags();
    if (__atomic_load_n(&g_live_forced, __ATOMIC_RELAXED)) return false;
    return __atomic_load_n(&g_live_disabled, __ATOMIC_RELAXED) != 0;
}

static inline bool v9mtl_depth_disabled_fast(void) {
    v9mtl_maybe_refresh_live_flags();
    if (__atomic_load_n(&g_proc_policy_cached, __ATOMIC_RELAXED) != 0) return true;
    if (!__atomic_load_n(&g_live_forced, __ATOMIC_RELAXED) &&
        __atomic_load_n(&g_live_disabled, __ATOMIC_RELAXED) != 0) return true;
    return __atomic_load_n(&g_depth_live_disabled, __ATOMIC_RELAXED) != 0;
}

static inline bool v9mtl_clearfix_disabled_cached(void) {
    if (__atomic_load_n(&g_proc_policy_cached, __ATOMIC_RELAXED) != 0) return true;
    if (!__atomic_load_n(&g_live_forced, __ATOMIC_RELAXED) &&
        __atomic_load_n(&g_live_disabled, __ATOMIC_RELAXED) != 0) return true;
    return __atomic_load_n(&g_clearfix_live_disabled, __ATOMIC_RELAXED) != 0;
}

static inline bool v9mtl_clearfix_disabled_fast(void) {
    v9mtl_maybe_refresh_live_flags();
    return v9mtl_clearfix_disabled_cached();
}

static inline bool is_enginesync_disabled_cached(void) {
    if (!__atomic_load_n(&g_live_forced, __ATOMIC_RELAXED) &&
        __atomic_load_n(&g_live_disabled, __ATOMIC_RELAXED) != 0) return true;
    return __atomic_load_n(&g_sync_live_disabled, __ATOMIC_RELAXED) != 0;
}

static inline bool is_enginesync_disabled_live(void) {
    v9mtl_maybe_refresh_live_flags();
    return is_enginesync_disabled_cached();
}

static bool bcs_rate_guard_allow_tiered(bool critical, bool *out_crit_fallback, bool *out_crit_bypass) {
    if (out_crit_fallback) *out_crit_fallback = false;
    if (out_crit_bypass) *out_crit_bypass = false;
    bool tripped = false;

    os_unfair_lock_lock(&g_bcs_lock);
    struct timespec ts;
    clock_gettime(CLOCK_UPTIME_RAW, &ts);
    uint64_t now = (uint64_t)ts.tv_sec;
    if (critical) {
        // Critical same-CB coherence (RCS<->CCS and Managed signalEvent/dependency):
        // never enter a multi-second silent blackout; under high sustained rate (>=240/s),
        // enforce lightweight 4x4 syncTex fallback (even if legacy managed sync was requested).
        bool proactive_cooling = (now < g_bcs_cooldown_until);
        bool fallback_needed = (now < g_bcs_crit_cooldown_until);
        if (!fallback_needed) {
            if (now > g_bcs_crit_cur_sec) {
                if (g_bcs_crit_cur_sec != 0 && (now - g_bcs_crit_cur_sec) == 1 &&
                    g_bcs_crit_sec_count > BCS_CRIT_RATE_LIMIT_PER_S) {
                    g_bcs_crit_hot_streak++;
                } else {
                    g_bcs_crit_hot_streak = 0;
                }
                g_bcs_crit_cur_sec = now;
                g_bcs_crit_sec_count = 0;
                if (g_bcs_crit_hot_streak >= BCS_HOT_STREAK_LIMIT) {
                    g_bcs_crit_cooldown_until = now + BCS_CRIT_COOLDOWN_SECS;
                    g_bcs_crit_hot_streak = 0;
                    tripped = true;
                    fallback_needed = true;
                }
            }
            if (!tripped) {
                g_bcs_crit_sec_count++;
            }
        }
        os_unfair_lock_unlock(&g_bcs_lock);
        if (tripped) {
            __atomic_fetch_add(&g_stat_sync_throttled_critical, 1ull, __ATOMIC_RELAXED);
            if (g_oslog) {
                const char *prog = getprogname() ? getprogname() : "?";
                os_log(g_oslog, "v9mtlinitfix %{public}s[%{public}s]: critical BCS0 high-rate (>%u/s for %us), using 4x4 syncTex fallback",
                       V9MTL_VERSION_STR, prog, BCS_CRIT_RATE_LIMIT_PER_S, BCS_HOT_STREAK_LIMIT);
            }
        }
        if (fallback_needed) {
            if (out_crit_fallback) *out_crit_fallback = true;
            __atomic_fetch_add(&g_stat_sync_fallback_critical, 1ull, __ATOMIC_RELAXED);
        }
        if (proactive_cooling) {
            if (out_crit_bypass) *out_crit_bypass = true;
            __atomic_fetch_add(&g_stat_critical_sync_bypasses, 1ull, __ATOMIC_RELAXED);
        }
        __atomic_fetch_add(&g_stat_sync_drains_critical, 1ull, __ATOMIC_RELAXED);
        return true;
    }

    if (now < g_bcs_cooldown_until) {
        os_unfair_lock_unlock(&g_bcs_lock);
        __atomic_fetch_add(&g_stat_bcs_throttled, 1ull, __ATOMIC_RELAXED);
        __atomic_fetch_add(&g_stat_sync_throttled_noncritical, 1ull, __ATOMIC_RELAXED);
        __atomic_fetch_add(&g_stat_v416_noncrit_throttled, 1ull, __ATOMIC_RELAXED);
        return false;
    }
    if (now > g_bcs_cur_sec) {
        if (g_bcs_cur_sec != 0 && (now - g_bcs_cur_sec) == 1 && g_bcs_sec_count > BCS_RATE_LIMIT_PER_S) {
            g_bcs_hot_streak++;
        } else {
            g_bcs_hot_streak = 0;
        }
        g_bcs_cur_sec = now;
        g_bcs_sec_count = 0;
        if (g_bcs_hot_streak >= BCS_HOT_STREAK_LIMIT) {
            g_bcs_cooldown_until = now + BCS_COOLDOWN_SECS;
            g_bcs_hot_streak = 0;
            tripped = true;
        }
    }
    if (!tripped) {
        g_bcs_sec_count++;
    }
    os_unfair_lock_unlock(&g_bcs_lock);

    if (tripped) {
        __atomic_fetch_add(&g_stat_bcs_throttled, 1ull, __ATOMIC_RELAXED);
        __atomic_fetch_add(&g_stat_sync_throttled_noncritical, 1ull, __ATOMIC_RELAXED);
        __atomic_fetch_add(&g_stat_v416_noncrit_throttled, 1ull, __ATOMIC_RELAXED);
        if (g_oslog) {
            const char *prog = getprogname() ? getprogname() : "?";
            os_log(g_oslog, "v9mtlinitfix %{public}s[%{public}s]: BCS0 rate-guard tripped (>%u/s for %us), 10s cooldown",
                   V9MTL_VERSION_STR, prog, BCS_RATE_LIMIT_PER_S, BCS_HOT_STREAK_LIMIT);
        }
        return false;
    }
    __atomic_fetch_add(&g_stat_sync_drains_noncritical, 1ull, __ATOMIC_RELAXED);
    return true;
}

static bool __attribute__((unused)) bcs_rate_guard_allow(void) {
    return bcs_rate_guard_allow_tiered(false, NULL, NULL);
}

// --- Per-device resource cache (never holds g_lock across Metal/IOSurface creation) ---

static int find_or_reserve_device_slot_locked(void *key) {
    int free_idx = -1;
    for (int i = 0; i < MAX_CACHED_DEVICES; i++) {
        if (g_devices[i].device == key) return i;
        if (free_idx < 0 && g_devices[i].device == NULL) free_idx = i;
    }
    if (free_idx >= 0) {
        memset(&g_devices[free_idx], 0, sizeof(DeviceSyncEntry));
        g_devices[free_idx].device = key;
    }
    return free_idx;
}

static id get_or_create_dummy_texture(id dev) {
    if (!dev) return nil;
    void *key = (void *)dev;

    os_unfair_lock_lock(&g_lock);
    int idx = find_or_reserve_device_slot_locked(key);
    if (idx >= 0 && g_devices[idx].dummyTex != NULL) {
        id tex = (id)g_devices[idx].dummyTex;
        os_unfair_lock_unlock(&g_lock);
        return tex;
    }
    os_unfair_lock_unlock(&g_lock);

    id<MTLTexture> newTex = nil;
    @autoreleasepool {
        MTLTextureDescriptor *td = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm
                                                                                      width:4
                                                                                     height:4
                                                                                  mipmapped:NO];
        td.storageMode = MTLStorageModePrivate;
        td.usage = MTLTextureUsageRenderTarget;
        newTex = [(id<MTLDevice>)dev newTextureWithDescriptor:td];
    }
    if (!newTex) return nil;

    os_unfair_lock_lock(&g_lock);
    idx = find_or_reserve_device_slot_locked(key);
    if (idx >= 0) {
        if (g_devices[idx].dummyTex != NULL) {
            id existing = (id)g_devices[idx].dummyTex;
            os_unfair_lock_unlock(&g_lock);
            [newTex release];
            return existing;
        }
        g_devices[idx].dummyTex = (void *)newTex; // +1 retained for process lifetime
        os_unfair_lock_unlock(&g_lock);
        return newTex;
    }
    os_unfair_lock_unlock(&g_lock);
    return [newTex autorelease];
}

static id get_or_create_sync_texture(id dev) {
    if (!dev) return nil;
    void *key = (void *)dev;

    os_unfair_lock_lock(&g_lock);
    int idx = find_or_reserve_device_slot_locked(key);
    if (idx >= 0) {
        if (g_devices[idx].syncTex) {
            id tex = (id)g_devices[idx].syncTex;
            os_unfair_lock_unlock(&g_lock);
            return tex;
        }
        if (g_devices[idx].syncTexFailed) {
            os_unfair_lock_unlock(&g_lock);
            return nil;
        }
    }
    os_unfair_lock_unlock(&g_lock);

    id<MTLTexture> newTex = nil;
    uint32_t newSid = 0;
    @autoreleasepool {
        NSDictionary *surfProps = @{
            (id)kIOSurfaceWidth:           @4,
            (id)kIOSurfaceHeight:          @4,
            (id)kIOSurfaceBytesPerElement: @4,
            (id)kIOSurfaceBytesPerRow:     @64,
            (id)kIOSurfaceAllocSize:       @256,
            (id)kIOSurfacePixelFormat:     @(0x42475241U), // 'BGRA'
        };
        IOSurfaceRef surf = IOSurfaceCreate((__bridge CFDictionaryRef)surfProps);
        if (surf) {
            newSid = (uint32_t)IOSurfaceGetID(surf);
            MTLTextureDescriptor *td = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm
                                                                                          width:4
                                                                                         height:4
                                                                                      mipmapped:NO];
            td.storageMode = MTLStorageModeManaged;
            td.usage = MTLTextureUsageRenderTarget | MTLTextureUsageShaderRead | MTLTextureUsageShaderWrite;
            newTex = [(id<MTLDevice>)dev newTextureWithDescriptor:td iosurface:surf plane:0];
            if (newTex) [newTex setLabel:@"com.k3502za.v9mtlinitfix.internal.syncTex"];
            CFRelease(surf);
        }
    }

    if (!newTex) {
        os_unfair_lock_lock(&g_lock);
        idx = find_or_reserve_device_slot_locked(key);
        if (idx >= 0) g_devices[idx].syncTexFailed = 1;
        os_unfair_lock_unlock(&g_lock);
        return nil;
    }

    os_unfair_lock_lock(&g_lock);
    idx = find_or_reserve_device_slot_locked(key);
    if (idx >= 0) {
        if (g_devices[idx].syncTex != NULL) {
            id existing = (id)g_devices[idx].syncTex;
            os_unfair_lock_unlock(&g_lock);
            [newTex release];
            return existing;
        }
        g_devices[idx].syncTex = (void *)newTex; // +1 retained
        if (newSid != 0) __atomic_store_n(&g_internal_sync_sids[idx], newSid, __ATOMIC_RELEASE);
        os_unfair_lock_unlock(&g_lock);
        return newTex;
    }
    os_unfair_lock_unlock(&g_lock);
    [newTex release];
    return nil;
}

static id get_or_create_sync_pipeline(id dev) {
    if (!dev) return nil;
    void *key = (void *)dev;

    os_unfair_lock_lock(&g_lock);
    int idx = find_or_reserve_device_slot_locked(key);
    if (idx >= 0) {
        if (g_devices[idx].syncPipe != NULL) {
            id pipe = (id)g_devices[idx].syncPipe;
            os_unfair_lock_unlock(&g_lock);
            return pipe;
        }
        if (g_devices[idx].syncPipeFailed) {
            os_unfair_lock_unlock(&g_lock);
            return nil;
        }
    }
    os_unfair_lock_unlock(&g_lock);

    id<MTLComputePipelineState> newPipe = nil;
    @autoreleasepool {
        NSError *err = nil;
        NSString *src = [NSString stringWithUTF8String:kCcsSyncShaderSrc];
        id<MTLLibrary> lib = [(id<MTLDevice>)dev newLibraryWithSource:src options:nil error:&err];
        if (lib) {
            id<MTLFunction> fn = [lib newFunctionWithName:@"v9_ccs_sync_touch"];
            if (fn) {
                newPipe = [(id<MTLDevice>)dev newComputePipelineStateWithFunction:fn error:&err];
                [fn release];
            }
            [lib release];
        }
    }

    if (!newPipe) {
        os_unfair_lock_lock(&g_lock);
        idx = find_or_reserve_device_slot_locked(key);
        if (idx >= 0) g_devices[idx].syncPipeFailed = 1;
        os_unfair_lock_unlock(&g_lock);
        return nil;
    }

    os_unfair_lock_lock(&g_lock);
    idx = find_or_reserve_device_slot_locked(key);
    if (idx >= 0) {
        if (g_devices[idx].syncPipe != NULL) {
            id existing = (id)g_devices[idx].syncPipe;
            os_unfair_lock_unlock(&g_lock);
            [newPipe release];
            return existing;
        }
        g_devices[idx].syncPipe = (void *)newPipe; // +1 retained
        os_unfair_lock_unlock(&g_lock);
        return newPipe;
    }
    os_unfair_lock_unlock(&g_lock);
    return [newPipe autorelease];
}

// --- v1 Render HW State Init ---

static void ensure_render_hw_state_initialized(id cb, const char *via) {
    if (__builtin_expect(t_in_preinit != 0, 0)) return;
    if (__builtin_expect(g_ivar_renderCtxState <= 0, 0)) return;

    void *rcs = *(void **)((uint8_t *)cb + g_ivar_renderCtxState);
    if (rcs != NULL) return;

    if (g_ivar_currentEncoder > 0) {
        void *cur = *(void **)((uint8_t *)cb + g_ivar_currentEncoder);
        if (cur != NULL) return;
    }

    if (__builtin_expect(is_live_disabled_slow(), 0)) return;

    id dev = ((id (*)(id, SEL))objc_msgSend)(cb, g_sel_device);
    id tex = get_or_create_dummy_texture(dev);
    if (!tex) return;

    const int previous_preinit=t_in_preinit;
    t_in_preinit = 1;
    @try {
        @autoreleasepool {
            MTLRenderPassDescriptor *rpd = [MTLRenderPassDescriptor renderPassDescriptor];
            MTLRenderPassColorAttachmentDescriptor *att = rpd.colorAttachments[0];
            att.texture = (id<MTLTexture>)tex;
            att.loadAction = MTLLoadActionDontCare;
            att.storeAction = MTLStoreActionDontCare;

            id re = g_orig_renderEncDesc
                        ? g_orig_renderEncDesc(cb, g_sel_renderEncWithDesc, rpd)
                        : ((id (*)(id, SEL, id))objc_msgSend)(cb, g_sel_renderEncWithDesc, rpd);
            if (re) {
                ((void (*)(id, SEL))objc_msgSend)(re, g_sel_endEncoding);
            }
        }
    } @finally { t_in_preinit=previous_preinit; }

    uint64_t n = __atomic_fetch_add(&g_stat_preinits, 1ull, __ATOMIC_RELAXED) + 1;
    if (__builtin_expect(n == 1 || (__atomic_load_n(&g_log_enabled, __ATOMIC_RELAXED) && (n <= 10 || (n % 200) == 0)), 0)) {
        void *rcs_after = *(void **)((uint8_t *)cb + g_ivar_renderCtxState);
        const char *prog = getprogname() ? getprogname() : "?";
        if (g_oslog) {
            os_log(g_oslog, "v9mtlinitfix[%{public}s] via=%{public}s preinits=%llu rcs=%p",
                   prog, via, (unsigned long long)n, rcs_after);
        }
        if (__atomic_load_n(&g_log_enabled, __ATOMIC_RELAXED)) {
            fprintf(stderr, "[v9mtlinitfix:%s pid=%d] via=%s preinits=%llu rcs=%p\n",
                    prog, (int)getpid(), via, (unsigned long long)n, rcs_after);
        }
    }
}

// --- v4.1 Per-CB / Per-Queue Tracking & SplitCB Bounded CV Wait ---

static inline uint32_t pace_stripe_idx(void *q) {
    uintptr_t v = (uintptr_t)q;
    return (uint32_t)(((v >> 5) ^ (v >> 13)) & (MQ_PACE_STRIPES - 1u));
}

static inline void signal_pace_stripe_if_any(void *q) {
    if (!q) return;
    PaceStripe *st = &g_pace_stripes[pace_stripe_idx(q)];
    __atomic_thread_fence(__ATOMIC_SEQ_CST);
    if (__builtin_expect(__atomic_load_n(&st->waiters, __ATOMIC_SEQ_CST) > 0, 0)) {
        pthread_mutex_lock(&st->mtx);
        pthread_cond_broadcast(&st->cv);
        pthread_mutex_unlock(&st->mtx);
    }
}

static inline id fast_cb_commandQueue(id cb) {
    if (__builtin_expect(g_cls_cb != Nil && object_getClass(cb) == g_cls_cb && g_imp_cb_commandQueue != NULL, 1)) {
        return g_imp_cb_commandQueue(cb, g_sel_commandQueue);
    }
    return ((id (*)(id, SEL))objc_msgSend)(cb, g_sel_commandQueue);
}

static inline void signal_all_pace_stripes_if_any(void) {
    uint32_t mask = __atomic_load_n(&pace_active_stripes, __ATOMIC_SEQ_CST);
    if (__builtin_expect(mask == 0, 1)) return;
    while (mask) {
        unsigned i = (unsigned)__builtin_ctz(mask);
        mask &= mask - 1u;
        pthread_mutex_lock(&g_pace_stripes[i].mtx);
        pthread_cond_broadcast(&g_pace_stripes[i].cv);
        pthread_mutex_unlock(&g_pace_stripes[i].mtx);
    }
}

static inline void signal_split_waiters_if_any(void *q) {
    __atomic_thread_fence(__ATOMIC_SEQ_CST);
    if (__builtin_expect(__atomic_load_n(&g_split_waiters, __ATOMIC_SEQ_CST) > 0, 0)) {
        pthread_mutex_lock(&g_split_mtx);
        for(unsigned i=0;i<32;++i){
            SplitLane *l=&g_split_lanes[i];
            if(l->users && (!q || l->q==q))pthread_cond_broadcast(&l->cv);
        }
        // Overflow waiters can coexist with a lane for the same queue.
        if(g_split_overflow)pthread_cond_broadcast(&g_split_cv);
        pthread_mutex_unlock(&g_split_mtx);
    }
}

static inline void release_managed_array(void *const *arr, uint8_t count) {
    for (uint8_t i = 0; i < count; i++) {
        if (arr[i]) CFRelease((CFTypeRef)arr[i]);
    }
}

static inline void release_cb_snapshot(CbTrackSlot *snap) {
    if (!snap) return;
    release_managed_array(snap->managed_writes, snap->managed_count);
    snap->managed_count = 0;
    memset(snap->managed_writes, 0, sizeof(snap->managed_writes));
}

static inline CbTrackNode *alloc_cb_node_locked(void) {
    if (g_cb_free) {
        CbTrackNode *n = g_cb_free;
        g_cb_free = n->next;
        g_cb_free_n--;
        memset(n, 0, sizeof(*n));
        return n;
    }
    return (CbTrackNode *)calloc(1, sizeof(CbTrackNode));
}

static inline void recycle_cb_node_locked(CbTrackNode *n) {
    if (!n) return;
    if (g_cb_free_n < CB_FREELIST_MAX) {
        n->next = g_cb_free;
        g_cb_free = n;
        g_cb_free_n++;
    } else {
        free(n);
    }
}

static inline QueueInflightNode *alloc_q_node_locked(void) {
    if (g_q_free) {
        QueueInflightNode *n = g_q_free;
        g_q_free = n->next;
        g_q_free_n--;
        memset(n, 0, sizeof(*n));
        return n;
    }
    return (QueueInflightNode *)calloc(1, sizeof(QueueInflightNode));
}

static inline void recycle_q_node_locked(QueueInflightNode *n) {
    if (!n) return;
    if (g_q_free_n < Q_FREELIST_MAX) {
        n->next = g_q_free;
        g_q_free = n;
        g_q_free_n++;
    } else {
        free(n);
    }
}

static CbTrackSlot *find_or_alloc_cb_locked(void *cbp, void *qp, bool create,
                                            void **evicted_out, uint8_t *evicted_n) {
    (void)evicted_out;
    if (evicted_n) *evicted_n = 0;
    for (CbTrackNode *n=g_cb_nodes; n; n=n->next)
        if (n->state.cb==cbp) return &n->state;
    if (!create) return NULL;
    CbTrackNode *n=alloc_cb_node_locked();
    if (!n) { __atomic_fetch_add(&g_stat_alloc_failures,1,__ATOMIC_RELAXED); return NULL; }
    n->state.cb=cbp; n->state.q=qp; n->state.seq=++g_eng_seq;
    n->next=g_cb_nodes; __atomic_store_n(&g_cb_nodes, n, __ATOMIC_RELEASE);
    return &n->state;
}

static bool queue_has_dependency_hazard_locked(void *q,void *self) {
    for(QueueInflightNode *n=g_q_nodes;n;n=n->next)
        if(n->q==q && n->cb!=self && (n->dependency_hazard || n->enqueue_pending || !n->eligible))return true;
    for(CbTrackNode *n=g_cb_nodes;n;n=n->next)
        if(n->state.q==q && n->state.cb!=self && n->state.explicitly_enqueued)return true;
    return false;
}
static void record_cb_enqueued(id cb,void *q) {
    os_unfair_lock_lock(&g_eng_lock);
    // TLS does not cover native enqueue dispatched onto another thread.
    for(QueueInflightNode*n=g_q_nodes;n;n=n->next)if(n->cb==(void*)cb){os_unfair_lock_unlock(&g_eng_lock);return;}
    CbTrackSlot *s=find_or_alloc_cb_locked((void*)cb,q,true,NULL,NULL);
    const bool invalidate_pace = s && !s->explicitly_enqueued;
    if (s) {
        s->q = q;
        if (!s->explicitly_enqueued) s->enqueue_order = ++g_eng_seq;
        s->explicitly_enqueued = 1;
    }
    os_unfair_lock_unlock(&g_eng_lock);
    signal_split_waiters_if_any(q);
    // This transition also invalidates the global optional pacing predicate.
    if (invalidate_pace) signal_all_pace_stripes_if_any();
}
// Call only while holding g_eng_lock. Preserve the hazard outcome separately.
static bool queue_conflict_state_locked(void *q, void *self_cb, uint8_t mask, bool any, uint64_t before, bool *blocked) {
    // GPU dependencies can require later CPU submissions. Never wait on that
    // queue from the CPU; retain identities until their actual completion.
    // Pass self_cb so an explicit-enqueue/wake==0 CB never suppresses its own waits (R2-P1-M1).
    const bool hazard = queue_has_dependency_hazard_locked(q, self_cb);
    if (blocked) *blocked = hazard;
    if (hazard) return false;
    for (QueueInflightNode *n=g_q_nodes; n; n=n->next) {
        if (n->q!=q || !n->eligible || n->ticket>=before) continue;
        if (any || ((mask & (1u<<ENGINE_RCS)) && (n->engine_mask & (1u<<ENGINE_CCS))) ||
                   ((mask & (1u<<ENGINE_CCS)) && (n->engine_mask & (1u<<ENGINE_RCS)))) return true;
    }
    return false;
}

static bool queue_conflict_locked(void *q, uint8_t mask, bool any, uint64_t before) {
    return queue_conflict_state_locked(q,NULL,mask,any,before,NULL);
}

static inline void copy_cb_snapshot_locked(const CbTrackSlot *s, CbTrackSlot *out) {
    memcpy(out, s, sizeof(*out));
    for (uint8_t m = 0; m < out->managed_count; m++) {
        if (out->managed_writes[m]) CFRetain((CFTypeRef)out->managed_writes[m]);
    }
}

// Same lock and decision point as get_cb_snapshot. Only the RCS drain
// consumes the retained list. All other decisions return a scalar.
static uint8_t transition_source(id cb, uint8_t target, CbTrackSlot *out) {
    if (!cb) return ENGINE_NONE;
    if (__builtin_expect(__atomic_load_n(&g_cb_nodes, __ATOMIC_ACQUIRE) == NULL, 0)) return ENGINE_NONE;
    uint8_t source = ENGINE_NONE;
    os_unfair_lock_lock(&g_eng_lock);
    CbTrackSlot *s = find_or_alloc_cb_locked((void *)cb, NULL, false, NULL, NULL);
    // [MTL-M1] Check has_ccs_dirty independent of current s->engine so a failed drain_ccs_samecb
    // cannot be masked when a subsequent encoder updates s->engine to ENGINE_RCS.
    if (s && target == ENGINE_RCS && s->has_ccs_dirty)
        source = ENGINE_CCS;
    else if (s && target == ENGINE_CCS && s->engine == ENGINE_RCS && s->has_rcs_write && out) {
        copy_cb_snapshot_locked(s, out);
        source = ENGINE_RCS;
    }
    os_unfair_lock_unlock(&g_eng_lock);
    return source;
}

static bool get_cb_snapshot(id cb, CbTrackSlot *out) {
    if (!cb || !out) return false;
    if (__builtin_expect(__atomic_load_n(&g_cb_nodes, __ATOMIC_ACQUIRE) == NULL, 0)) return false;
    void *cbp = (void *)cb;
    os_unfair_lock_lock(&g_eng_lock);
    CbTrackSlot *s = find_or_alloc_cb_locked(cbp, NULL, false, NULL, NULL);
    if (!s) {
        os_unfair_lock_unlock(&g_eng_lock);
        return false;
    }
    copy_cb_snapshot_locked(s, out);
    os_unfair_lock_unlock(&g_eng_lock);
    return true;
}

static bool take_cb_snapshot(id cb, CbTrackSlot *out) {
    if (!cb) return false;
    if (__builtin_expect(__atomic_load_n(&g_cb_nodes, __ATOMIC_ACQUIRE) == NULL, 0)) return false;
    CbTrackSlot saved;
    bool found = false;
    os_unfair_lock_lock(&g_eng_lock);
    for (CbTrackNode **p=&g_cb_nodes; *p; p=&(*p)->next) {
        if ((*p)->state.cb==(void *)cb) {
            CbTrackNode *removed=*p;
            __atomic_store_n(p, removed->next, __ATOMIC_RELEASE);
            saved = removed->state;
            found = true;
            recycle_cb_node_locked(removed);
            break;
        }
    }
    os_unfair_lock_unlock(&g_eng_lock);
    if (!found) return false;
    if (out) *out = saved;
    else release_cb_snapshot(&saved);
    return true;
}

typedef struct {
    void    *q;
    uint8_t  engine;
    uint8_t  engine_mask;
    uint8_t  has_ev_wait;
    uint8_t  is_signal_only;
    uint8_t  explicitly_enqueued;
} CommitSnap;

static bool get_cb_commit_snap(id cb, CommitSnap *out) {
    if (!cb || !out) return false;
    if (__builtin_expect(__atomic_load_n(&g_cb_nodes, __ATOMIC_ACQUIRE) == NULL, 0)) return false;
    void *cbp = (void *)cb;
    os_unfair_lock_lock(&g_eng_lock);
    CbTrackSlot *s = find_or_alloc_cb_locked(cbp, NULL, false, NULL, NULL);
    if (!s) {
        os_unfair_lock_unlock(&g_eng_lock);
        return false;
    }
    out->q = s->q;
    out->engine = s->engine;
    out->engine_mask = s->engine_mask;
    out->has_ev_wait = s->has_ev_wait;
    out->is_signal_only = s->is_signal_only;
    out->explicitly_enqueued = s->explicitly_enqueued;
    os_unfair_lock_unlock(&g_eng_lock);
    return true;
}

static void finish_cb_unlink_and_check_conflict(
    id cb, void *q, uint8_t mask, bool check_conflict, bool any_sig, uint64_t ticket,
    bool *out_conflict, bool *out_hazard) {
    void *to_rel[MAX_MANAGED_PER_CB];
    uint8_t rel_n = 0;
    bool conflict = false, hazard = false;
    os_unfair_lock_lock(&g_eng_lock);
    if (cb) {
        for (CbTrackNode **p = &g_cb_nodes; *p; p = &(*p)->next) {
            if ((*p)->state.cb == (void *)cb) {
                CbTrackNode *removed = *p;
                __atomic_store_n(p, removed->next, __ATOMIC_RELEASE);
                uint8_t mc = removed->state.managed_count;
                if (__builtin_expect(mc > 0, 0)) {
                    if (mc > MAX_MANAGED_PER_CB) mc = MAX_MANAGED_PER_CB;
                    rel_n = mc;
                    memcpy(to_rel, removed->state.managed_writes, (size_t)mc * sizeof(void *));
                }
                recycle_cb_node_locked(removed);
                break;
            }
        }
    }
    if (check_conflict) {
        conflict = queue_conflict_state_locked(q, NULL, mask, any_sig, ticket, &hazard);
    }
    os_unfair_lock_unlock(&g_eng_lock);
    if (__builtin_expect(rel_n > 0, 0)) release_managed_array(to_rel, rel_n);
    if (out_conflict) *out_conflict = conflict;
    if (out_hazard) *out_hazard = hazard;
}

static void note_cb_native_bcs_sync(id cb, id resource) {
    if (!cb) return;
    void *cbp = (void *)cb;
    void *res = (void *)resource;
    void *to_release[MAX_MANAGED_PER_CB];
    uint8_t rel_n = 0;
    bool retained_other = false;
    bool retained_overflow = false;
    os_unfair_lock_lock(&g_eng_lock);
    CbTrackSlot *s = find_or_alloc_cb_locked(cbp, NULL, false, NULL, NULL);
    if (s) {
        if (s->managed_count > 0 && res != NULL) {
            uint8_t keep = 0;
            for (uint8_t m = 0; m < s->managed_count && m < MAX_MANAGED_PER_CB; m++) {
                if (s->managed_writes[m] == res) {
                    to_release[rel_n++] = s->managed_writes[m];
                } else {
                    s->managed_writes[keep++] = s->managed_writes[m];
                }
            }
            for (uint8_t m = keep; m < MAX_MANAGED_PER_CB; m++) {
                s->managed_writes[m] = NULL;
            }
            s->managed_count = keep;
        }
        // A native IOSurface-Managed synchronizeResource: executes a real BCS barrier
        // (flushing private RCS/CCS writes). Only clear has_rcs_write completely when
        // no OTHER unsynchronized Managed IOSurface texture AND no overflow-managed writes remain.
        s->has_ccs_dirty = 0;
        s->has_tail_bcs_sync = 1;
        if (s->managed_count == 0 && !s->has_overflow_managed_write) {
            s->has_private_write = 0;
            s->has_rcs_write = 0;
        } else {
            s->has_rcs_write = 1;
            if (s->has_overflow_managed_write) {
                s->has_private_write = 1;
                retained_overflow = true;
            } else {
                s->has_private_write = 0;
                retained_other = true;
            }
        }
        s->seq = ++g_eng_seq;
    }
    os_unfair_lock_unlock(&g_eng_lock);
    if (rel_n > 0) {
        release_managed_array(to_release, rel_n);
    }
    if (retained_other) {
        __atomic_fetch_add(&g_stat_partial_sync_retained, 1ull, __ATOMIC_RELAXED);
    }
    if (retained_overflow) {
        __atomic_fetch_add(&g_stat_overflow_managed_retained, 1ull, __ATOMIC_RELAXED);
    }
}

static void clear_cb_rcs_writes_only(id cb) {
    if (!cb) return;
    void *cbp = (void *)cb;
    void *to_release[MAX_MANAGED_PER_CB];
    uint8_t rel_n = 0;
    os_unfair_lock_lock(&g_eng_lock);
    CbTrackSlot *s = find_or_alloc_cb_locked(cbp, NULL, false, NULL, NULL);
    if (s) {
        if (s->managed_count > 0) {
            rel_n = s->managed_count;
            if (rel_n > MAX_MANAGED_PER_CB) rel_n = MAX_MANAGED_PER_CB;
            for (uint8_t m = 0; m < rel_n; m++) {
                to_release[m] = s->managed_writes[m];
            }
        }
        // P1-2: keep s->engine intact so hook_cb_commit still performs SplitCB wait & reserve_q_inflight
        s->has_rcs_write = 0;
        s->has_ccs_dirty = 0;
        s->has_private_write = 0;
        s->has_overflow_managed_write = 0;
        s->managed_count = 0;
        memset(s->managed_writes, 0, sizeof(s->managed_writes));
        s->seq = ++g_eng_seq;
    }
    os_unfair_lock_unlock(&g_eng_lock);
    if (rel_n > 0) {
        release_managed_array(to_release, rel_n);
    }
}

static void note_cb_event_wait(id cb) {
    if (!cb || t_in_preinit != 0) return;
    void *cbp = (void *)cb;
    id q = fast_cb_commandQueue(cb);
    void *evicted[MAX_MANAGED_PER_CB];
    uint8_t evicted_n = 0;
    os_unfair_lock_lock(&g_eng_lock);
    CbTrackSlot *s = find_or_alloc_cb_locked(cbp, (void *)q, true, evicted, &evicted_n);
    const bool invalidate_pace = s && !s->has_ev_wait;
    if (s) {
        s->has_ev_wait = 1;
        s->has_ccs_ev_drained = 0;
        s->seq = ++g_eng_seq;
    }
    os_unfair_lock_unlock(&g_eng_lock);
    if (invalidate_pace) signal_all_pace_stripes_if_any();
    if (evicted_n > 0) {
        release_managed_array(evicted, evicted_n);
    }
}

static inline void inspect_written_tex(id wtex, CbTrackSlot *slot, bool *outHasWrite, bool retain_now) {
    *outHasWrite = true;
    NSUInteger sm = ((NSUInteger (*)(id, SEL))objc_msgSend)(wtex, g_sel_storageMode);
    // P1-1: Only IOSurface-backed Managed textures flush via [blit synchronizeResource:] on Intel UMA;
    // non-IOSurface Managed textures must take the syncTex path (has_private_write = 1).
    if (__builtin_expect(sm == MTLStorageModeManaged, 0) &&
        ((IOSurfaceRef (*)(id, SEL))objc_msgSend)(wtex, g_sel_iosurface) != NULL) {
        bool dup = false;
        for (uint8_t m = 0; m < slot->managed_count; m++) {
            if (slot->managed_writes[m] == (void *)wtex) { dup = true; break; }
        }
        if (!dup) {
            if (slot->managed_count < MAX_MANAGED_PER_CB) {
                if (retain_now) CFRetain((CFTypeRef)wtex);
                slot->managed_writes[slot->managed_count++] = (void *)wtex;
            } else {
                slot->has_overflow_managed_write = 1;
                slot->has_private_write = 1;
            }
        }
    } else {
        slot->has_private_write = 1;
    }
}

static void inspect_attachment_unretained(id att, CbTrackSlot *slot, bool *outHasWrite) {
    if (!att) return;
    NSUInteger sa = ((NSUInteger (*)(id, SEL))objc_msgSend)(att, g_sel_storeAction);
    if (sa == MTLStoreActionDontCare) return;

    id tex = ((id (*)(id, SEL))objc_msgSend)(att, g_sel_texture);
    if (tex) inspect_written_tex(tex, slot, outHasWrite, false);
    if (__builtin_expect(sa == MTLStoreActionMultisampleResolve || sa == MTLStoreActionStoreAndMultisampleResolve || sa == MTLStoreActionUnknown, 0)) {
        id rtex = ((id (*)(id, SEL))objc_msgSend)(att, g_sel_resolveTexture);
        if (rtex) inspect_written_tex(rtex, slot, outHasWrite, false);
    }
}

// Only affects optional pacing. The ticket remains visible to the original
// cross-engine dependency checks until the original completion handler runs.
static uint64_t g_recent_pace_wait_ns; // g_eng_lock
static bool request_pace_observer_locked(CbTrackSlot *s) {
    if (!g_recent_pace_wait_ns || s->pace_observer || s->has_ev_wait ||
        s->explicitly_enqueued || (s->engine_mask & ~(1u << ENGINE_RCS))) return false;
    const uint64_t now = uptime_ns();
    if (now < g_recent_pace_wait_ns || now - g_recent_pace_wait_ns > MQ_SHALLOW_WINDOW_NS) return false;
    s->pace_observer = 1;
    return true;
}
// After a single ordinary depth decrement only own depth, loss of
// the final peer, or crossing a sleeper's original floor can unblock it.
static void pace_depth_drop(void *q,void *first,bool mixed,uint32_t remaining) {
    uint32_t mask=__atomic_load_n(&pace_active_stripes,__ATOMIC_SEQ_CST);
    if (!mask) return;
    unsigned own=pace_stripe_idx(q);
    unsigned peer=(first && !mixed && first!=q)?pace_stripe_idx(first):own;
    uint64_t floor=remaining<32u?(1ull<<(remaining+1u)):0;
    while (mask) {
        unsigned i=__builtin_ctz(mask);
        mask &= mask-1;
        PaceStripe *st=&g_pace_stripes[i];
        if (i!=own && i!=peer && !(__atomic_load_n(&st->watched_depths,__ATOMIC_SEQ_CST)&floor)) continue;
        pthread_mutex_lock(&st->mtx);
        pthread_cond_broadcast(&st->cv);
        pthread_mutex_unlock(&st->mtx);
    }
}
static void pace_render_completed(void *cb) {
    void *q=NULL,*first=NULL;
    uint32_t remaining=0;
    bool mixed=false, fallback=false;
    os_unfair_lock_lock(&g_eng_lock);
    for (QueueInflightNode *n=g_q_nodes; n; n=n->next) {
        if (n->cb != cb) continue;
        if (n->eligible && !n->dependency_hazard && !n->enqueue_pending &&
            !n->pace_finished && n->engine_mask == (1u << ENGINE_RCS)) {
            n->pace_finished = 1;
            if (__atomic_load_n(&pace_active_stripes,__ATOMIC_SEQ_CST)) q=n->q;
        }
        break;
    }
    if (q) {
        unsigned budget=64;
        for (QueueInflightNode *n=g_q_nodes; n; n=n->next) {
            if (!budget--) { fallback=true; break; }
            if (n->pace_finished) continue;
            if (!first) first=n->q;
            else if (first!=n->q) mixed=true;
            if (++remaining>=32 && mixed) break;
        }
    }
    os_unfair_lock_unlock(&g_eng_lock);
    if (fallback) signal_all_pace_stripes_if_any();
    else if (q) pace_depth_drop(q,first,mixed,remaining);
}
static void observe_render_completion(id cb) {
    // The block holds no strong reference to cb. The callback argument is
    // still alive, so a recycled pointer cannot refer to a different object.
    void (^observer)(id<MTLCommandBuffer>)=^(id<MTLCommandBuffer> done) {
        if (done.status == MTLCommandBufferStatusCompleted)
            pace_render_completed((void *)done);
    };
    ((void(*)(id, SEL, void(^)(id<MTLCommandBuffer>)))objc_msgSend)(cb, g_sel_addCompletedHandler, observer);
}
static void record_render_pass_scanned(id cb, const CbTrackSlot *tmp, bool hasWrite) {
    if (__builtin_expect(!cb || t_in_preinit != 0, 0)) return;
    id q = fast_cb_commandQueue(cb);
    bool observe = false;
    bool priv_write = tmp->has_private_write != 0;
    if (!hasWrite) { hasWrite = true; priv_write = true; }
    void *evicted[MAX_MANAGED_PER_CB];
    uint8_t evicted_n = 0;
    os_unfair_lock_lock(&g_eng_lock);
    CbTrackSlot *s = find_or_alloc_cb_locked((void *)cb, (void *)q, true, evicted, &evicted_n);
    if (s) {
        s->q = (void *)q;
        s->engine = ENGINE_RCS;
        s->engine_mask |= (1u << ENGINE_RCS);
        observe = g_sel_addCompletedHandler && request_pace_observer_locked(s);
        s->has_tail_bcs_sync = 0;
        if (hasWrite) {
            s->has_rcs_write = 1;
            if (priv_write) s->has_private_write = 1;
            if (tmp->has_overflow_managed_write) s->has_overflow_managed_write = 1;
            for (uint8_t m = 0; m < tmp->managed_count; m++) {
                void *w = tmp->managed_writes[m];
                if (!w) continue;
                bool dup = false;
                for (uint8_t k = 0; k < s->managed_count; k++) {
                    if (s->managed_writes[k] == w) { dup = true; break; }
                }
                if (!dup) {
                    if (s->managed_count < MAX_MANAGED_PER_CB) {
                        CFRetain((CFTypeRef)w);
                        s->managed_writes[s->managed_count++] = w;
                    } else {
                        s->has_overflow_managed_write = 1;
                        s->has_private_write = 1;
                    }
                }
            }
        }
        s->seq = ++g_eng_seq;
    }
    os_unfair_lock_unlock(&g_eng_lock);

    if (__builtin_expect(evicted_n > 0, 0)) {
        release_managed_array(evicted, evicted_n);
    }
    if (__builtin_expect(observe, 0)) observe_render_completion(cb);
}

static void record_blit_or_compute(id cb, uint8_t eng) {
    if (__builtin_expect(!cb || t_in_preinit != 0, 0)) return;
    if (__builtin_expect(is_enginesync_disabled_live(), 0)) return;
    id q = fast_cb_commandQueue(cb);

    void *evicted[MAX_MANAGED_PER_CB];
    uint8_t evicted_n = 0;
    os_unfair_lock_lock(&g_eng_lock);
    CbTrackSlot *s = find_or_alloc_cb_locked((void *)cb, (void *)q, true, evicted, &evicted_n);
    if (s) {
        s->q = (void *)q;
        s->engine = eng;
        s->engine_mask |= (1u<<eng);
        s->has_tail_bcs_sync = 0;
        if (eng == ENGINE_RCS) {
            s->has_rcs_write = 1;
            s->has_private_write = 1;
        } else if (eng == ENGINE_CCS) {
            s->has_ccs_dirty = 1;
        }
        s->seq = ++g_eng_seq;
    }
    os_unfair_lock_unlock(&g_eng_lock);
    if (__builtin_expect(evicted_n > 0, 0)) {
        release_managed_array(evicted, evicted_n);
    }
}

static void wait_queue_inflight(void *q, uint8_t mask, bool any, uint64_t before) {
    // R2-P1-X1: avoid self-deadlock on Metal serial completion queue callbacks.
    if (t_in_preinit != 0) return;
    uint64_t deadline=uptime_ns()+SPLIT_WAIT_TIMEOUT_NS;
    bool counted=false;
    for (;;) {
        pthread_mutex_lock(&g_split_mtx);
        __atomic_fetch_add(&g_split_waiters,1,__ATOMIC_SEQ_CST);
        os_unfair_lock_lock(&g_eng_lock);
        bool conflict=queue_conflict_locked(q,mask,any,before);
        os_unfair_lock_unlock(&g_eng_lock);
        uint64_t now=uptime_ns();
        if (conflict && !counted) { counted=true; __atomic_fetch_add(&g_stat_split_waits,1,__ATOMIC_RELAXED); }
        if (!conflict || now>=deadline) {
            if (conflict) __atomic_fetch_add(&g_stat_split_timeouts,1,__ATOMIC_RELAXED);
            __atomic_fetch_sub(&g_split_waiters,1,__ATOMIC_SEQ_CST);
            pthread_mutex_unlock(&g_split_mtx); return;
        }
        uint64_t rem=deadline-now;
        struct timespec rel={(time_t)(rem/1000000000ull),(long)(rem%1000000000ull)};
        SplitLane *lane=join_split_lane(q);
        pthread_cond_timedwait_relative_np(lane?&lane->cv:&g_split_cv,&g_split_mtx,&rel);
        leave_split_lane(lane);
        __atomic_fetch_sub(&g_split_waiters,1,__ATOMIC_SEQ_CST);
        pthread_mutex_unlock(&g_split_mtx);
    }
}

static inline void decay_q_profile_locked(QueuePaceProfile *p, uint64_t now) {
    if (!p || !p->q) return;
    if (p->last_decay_ns == 0) {
        p->last_decay_ns = now;
        return;
    }
    if (now <= p->last_decay_ns) return;
    uint64_t elapsed = now - p->last_decay_ns;
    if (elapsed >= 1000000000ull) {
        p->shallow_hits = 0;
        p->burst_hits = 0;
        p->last_decay_ns = now;
    } else if (elapsed >= MQ_SHALLOW_DECAY_NS) {
        uint64_t shifts = elapsed / MQ_SHALLOW_DECAY_NS;
        if (shifts >= 16u) {
            p->shallow_hits = 0;
            p->burst_hits = 0;
        } else {
            p->shallow_hits >>= shifts;
            p->burst_hits >>= shifts;
        }
        p->last_decay_ns += shifts * MQ_SHALLOW_DECAY_NS;
    }
}

static inline bool shallow_now_locked(const QueuePaceProfile *p, uint64_t now) {
    return p->q && p->last_shallow_ns && now >= p->last_shallow_ns &&
           now - p->last_shallow_ns <= MQ_SHALLOW_WINDOW_NS &&
           p->shallow_hits >= 3u && p->shallow_hits > p->burst_hits * 2u &&
           p->ema_inflight_x100 <= 50u;
}
static QueuePaceProfile *find_q_with_change_locked(void *q, uint64_t now, bool *changed) {
    int free_idx = -1;
    int oldest_idx = 0;
    uint64_t oldest_ns = UINT64_MAX;
    for (uint32_t i = 0; i < MQ_Q_PROFILE_SLOTS; i++) {
        if (g_q_profiles[i].q == q) return &g_q_profiles[i];
        if (free_idx < 0 && g_q_profiles[i].q == NULL) free_idx = (int)i;
        if (g_q_profiles[i].last_seen_ns < oldest_ns) {
            oldest_ns = g_q_profiles[i].last_seen_ns;
            oldest_idx = (int)i;
        }
    }
    int idx = (free_idx >= 0) ? free_idx : oldest_idx;
    if (changed && shallow_now_locked(&g_q_profiles[idx], now)) *changed = true;
    memset(&g_q_profiles[idx], 0, sizeof(QueuePaceProfile));
    g_q_profiles[idx].q = q;
    g_q_profiles[idx].last_seen_ns = now;
    g_q_profiles[idx].last_decay_ns = now;
    return &g_q_profiles[idx];
}

static inline __attribute__((unused)) QueuePaceProfile *find_or_alloc_q_profile_locked(void *q, uint64_t now) {
    return find_q_with_change_locked(q, now, NULL);
}
static bool has_active_shallow_peer_locked(void *self_q, uint64_t now, uint64_t *recheck) {
    for (uint32_t i = 0; i < MQ_Q_PROFILE_SLOTS; i++) {
        QueuePaceProfile *p = &g_q_profiles[i];
        if (!p->q || p->q == self_q) continue;
        decay_q_profile_locked(p, now);
        if (shallow_now_locked(p, now)) {
            // This qualifying peer can stop qualifying without a submission or completion.
            // Only bound the next recheck, never grant permission to bypass pacing.
            if (recheck) {
                uint64_t age_out = p->last_shallow_ns + MQ_SHALLOW_WINDOW_NS + 1ull;
                uint64_t decay_at = p->last_decay_ns + MQ_SHALLOW_DECAY_NS;
                if (age_out < *recheck) *recheck = age_out;
                if (decay_at < *recheck) *recheck = decay_at;
            }
            return true;
        }
    }
    return false;
}

static bool mq_pace_should_wait_locked(void *q, uint32_t interactive_limit, uint32_t batch_limit,
                                       uint32_t total_min, uint32_t batch_total_min,
                                       bool interactive_mode, bool record_profile, uint64_t now, uint64_t *recheck, bool *peer_change) {
    uint32_t same_q = 0;
    uint32_t total_q = 0;
    bool other_q = false;
    for (QueueInflightNode *n = g_q_nodes; n; n = n->next) {
        if (n->dependency_hazard || n->enqueue_pending || !n->eligible) return false;
        if (n->pace_finished) continue;
        total_q++;
        if (n->q == q) same_q++;
        else other_q = true;
    }
    QueuePaceProfile *prof = NULL;
    if (record_profile) {
        prof = find_q_with_change_locked(q, now, peer_change);
        const bool was_shallow = shallow_now_locked(prof, now);
        decay_q_profile_locked(prof, now);
        prof->last_seen_ns = now;
        prof->ema_inflight_x100 = (prof->ema_inflight_x100 * 3u + same_q * 100u) / 4u;
        if (same_q == 0) {
            prof->last_shallow_ns = now;
            prof->shallow_hits++;
        } else {
            prof->burst_hits++;
        }
        if ((prof->shallow_hits + prof->burst_hits) >= 64u) {
            prof->shallow_hits >>= 1;
            prof->burst_hits >>= 1;
        }
        if (peer_change && was_shallow != shallow_now_locked(prof, now)) *peer_change = true;
    }
    if (!other_q || same_q == 0) return false;
    if (prof && prof->backoff_until_ns > now) {
        __atomic_fetch_add(&g_stat_mq_pace_backoffs, 1ull, __ATOMIC_RELAXED);
        return false;
    }
    const bool has_shallow = interactive_mode && has_active_shallow_peer_locked(q, now, recheck);
    const uint32_t eff_limit = (interactive_mode && !has_shallow) ? batch_limit : interactive_limit;
    if (eff_limit == 0 || same_q < eff_limit) return false;
    const uint32_t eff_total_min = (interactive_mode && !has_shallow) ? batch_total_min : total_min;
    if (eff_total_min > 0 && total_q < eff_total_min) return false;
    for (CbTrackNode *n = g_cb_nodes; n; n = n->next) {
        if (n->state.explicitly_enqueued || n->state.has_ev_wait) return false;
    }
    return true;
}

static void record_mq_wait_max_ns(uint64_t wait_ns) {
    uint64_t prev = __atomic_load_n(&g_stat_mq_pace_wait_ns_max, __ATOMIC_RELAXED);
    while (wait_ns > prev &&
           !__atomic_compare_exchange_n(&g_stat_mq_pace_wait_ns_max, &prev, wait_ns,
                                        true, __ATOMIC_RELAXED, __ATOMIC_RELAXED)) {
    }
}

static void pace_multi_queue_inflight_wait(void *q, uint32_t interactive_limit, uint32_t batch_limit,
                                           uint32_t total_min, uint32_t batch_total_min,
                                           bool interactive_mode, uint64_t start_ns);

static void pace_multi_queue_inflight(void *q, uint32_t interactive_limit) {
    if (!q || interactive_limit == 0) return;
    const bool interactive_mode = __atomic_load_n(&g_mq_pace_interactive, __ATOMIC_RELAXED) != 0;
    const uint32_t batch_limit = (uint32_t)__atomic_load_n(&g_mq_pace_batch_limit, __ATOMIC_RELAXED);
    const uint32_t total_min = (uint32_t)__atomic_load_n(&g_mq_pace_total_min, __ATOMIC_RELAXED);
    const uint32_t batch_total_min = (uint32_t)__atomic_load_n(&g_mq_pace_batch_total_min, __ATOMIC_RELAXED);
    uint64_t start_ns = uptime_ns();

    os_unfair_lock_lock(&g_eng_lock);
    bool peer_change = false;
    bool need = mq_pace_should_wait_locked(q, interactive_limit, batch_limit, total_min, batch_total_min, interactive_mode, true, start_ns, NULL, &peer_change);
    os_unfair_lock_unlock(&g_eng_lock);
    if (peer_change && interactive_mode) signal_all_pace_stripes_if_any();
    if (__builtin_expect(!need, 1)) return;
    pace_multi_queue_inflight_wait(q, interactive_limit, batch_limit, total_min, batch_total_min, interactive_mode, start_ns);
}

static void pace_multi_queue_inflight_wait(void *q, uint32_t interactive_limit, uint32_t batch_limit,
                                           uint32_t total_min, uint32_t batch_total_min,
                                           bool interactive_mode, uint64_t start_ns) {
    const uint64_t timeout_ms = (uint64_t)__atomic_load_n(&g_mq_pace_timeout_ms, __ATOMIC_RELAXED);
    uint64_t deadline = start_ns + timeout_ms * 1000000ull;
    PaceStripe *st = &g_pace_stripes[pace_stripe_idx(q)];
    bool counted = false;
    for (;;) {
        pthread_mutex_lock(&st->mtx);
        pace_enter(st,pace_stripe_idx(q),total_min,batch_total_min);
        uint64_t recheck = deadline;
        os_unfair_lock_lock(&g_eng_lock);
        uint64_t now = uptime_ns();
        bool wait_more = mq_pace_should_wait_locked(q, interactive_limit, batch_limit, total_min, batch_total_min, interactive_mode, false, now, &recheck, NULL);
        bool evicted = false;
        // Existing waiters must honor the same temporary pacing exemption
        // as new callers. Never allocate/evict a profile for this lookup.
        bool backoff = false, opened = false;
        if (wait_more) {
            for (unsigned i=0; i<MQ_Q_PROFILE_SLOTS; ++i) {
                if (g_q_profiles[i].q != q) continue;
                backoff = g_q_profiles[i].backoff_until_ns > now;
                break;
            }
        }
        if (backoff) {
            // Do not clear the shared deadline, synthesize completion or
            // touch the separate dependency ticket/condition path.
            os_unfair_lock_unlock(&g_eng_lock);
            __atomic_fetch_add(&g_stat_mq_pace_backoffs,1ull,__ATOMIC_RELAXED);
            if (counted && now >= start_ns) record_mq_wait_max_ns(now - start_ns);
            pace_leave(st,pace_stripe_idx(q));
            pthread_mutex_unlock(&st->mtx);
            return;
        }
        if (wait_more && !counted) g_recent_pace_wait_ns = now;
        if (!wait_more || now >= deadline) {
            QueuePaceProfile *prof = find_q_with_change_locked(q, now, &evicted);
            if (wait_more) {
                prof->consec_timeouts++;
                if (prof->consec_timeouts >= MQ_BACKOFF_STREAK) {
                    prof->backoff_until_ns = now + MQ_BACKOFF_NS;
                    opened = true;
                    prof->consec_timeouts = 0;
                }
            } else {
                prof->consec_timeouts = 0;
                if (now >= prof->backoff_until_ns) prof->backoff_until_ns = 0;
            }
        }
        os_unfair_lock_unlock(&g_eng_lock);
        // st->mtx is already held. A colliding queue rechecks its own
        // predicate and original absolute deadline after this broadcast.
        if (opened) pthread_cond_broadcast(&st->cv);
        if (wait_more && !counted) {
            counted = true;
            __atomic_fetch_add(&g_stat_mq_pace_waits, 1ull, __ATOMIC_RELAXED);
        }
        if (!wait_more || now >= deadline) {
            if (wait_more) {
                __atomic_fetch_add(&g_stat_mq_pace_timeouts, 1ull, __ATOMIC_RELAXED);
            } else if (counted) {
                __atomic_fetch_add(&g_stat_mq_pace_completed_wakes, 1ull, __ATOMIC_RELAXED);
            }
            if (counted && now >= start_ns) record_mq_wait_max_ns(now - start_ns);
            pace_leave(st,pace_stripe_idx(q));
            pthread_mutex_unlock(&st->mtx);
            if (evicted && interactive_mode) signal_all_pace_stripes_if_any();
            return;
        }
        uint64_t before_sleep = uptime_ns();
        if (before_sleep < recheck) {
            uint64_t rem = recheck - before_sleep;
            struct timespec rel = { (time_t)(rem / 1000000000ull), (long)(rem % 1000000000ull) };
            pthread_cond_timedwait_relative_np(&st->cv, &st->mtx, &rel);
        }
        pace_leave(st,pace_stripe_idx(q));
        pthread_mutex_unlock(&st->mtx);
    }
}

static uint64_t reserve_q_handoff(void *q, void *cb, uint8_t mask, bool can_publish, bool event_wait, bool *pending) {
    if (pending) *pending = false;
    if (!q || !cb) return 0;
    os_unfair_lock_lock(&g_eng_lock);
    QueueInflightNode *n=alloc_q_node_locked();
    if (!n) {
        os_unfair_lock_unlock(&g_eng_lock);
        __atomic_fetch_add(&g_stat_alloc_failures,1,__ATOMIC_RELAXED);
        return 0;
    }
    n->q=q; n->cb=cb; n->engine_mask=mask;
    // Only actual blockers remain hazards. Inherited hazard flags otherwise
    // perpetuate forever in a continuously occupied command queue.
    CbTrackSlot *state=find_or_alloc_cb_locked(cb,q,false,NULL,NULL);
    n->enqueue_pending=state && state->explicitly_enqueued;
    n->dependency_hazard=event_wait;
    n->eligible=can_publish;
    n->ticket=++g_q_gen; n->next=g_q_nodes; __atomic_store_n(&g_q_nodes, n, __ATOMIC_RELEASE);
    uint64_t ticket=n->ticket;
    if (pending) *pending = n->enqueue_pending;
    bool wake_pace = event_wait || n->enqueue_pending || !can_publish;
    os_unfair_lock_unlock(&g_eng_lock);
    // With an ordinary new ticket, every existing waiter has an earlier
    // cutoff. Only a new hazard can invalidate its conflict predicate.
    if (wake_pace) {
        signal_split_waiters_if_any(q);
        signal_all_pace_stripes_if_any();
    }
    return ticket;
}

static inline __attribute__((unused)) uint64_t reserve_q_inflight(void *q, void *cb, uint8_t mask, bool can_publish, bool event_wait) {
    return reserve_q_handoff(q,cb,mask,can_publish,event_wait,NULL);
}

static void publish_q_inflight(uint64_t ticket) {
    os_unfair_lock_lock(&g_eng_lock);
    for (QueueInflightNode *n=g_q_nodes; n; n=n->next)
        if (n->ticket==ticket) { n->eligible=1;n->enqueue_pending=0; break; }
    os_unfair_lock_unlock(&g_eng_lock);
}

static void complete_q_inflight(uint64_t ticket) {
    void *completed_q = NULL, *first = NULL;
    bool mixed = false, notify = false, hazard = false, has_split = false;
    uint32_t remaining = 0;
    os_unfair_lock_lock(&g_eng_lock);
    bool any_pace = (__atomic_load_n(&pace_active_stripes, __ATOMIC_SEQ_CST) != 0);
    if (__builtin_expect(!any_pace, 1)) {
        for (QueueInflightNode **p = &g_q_nodes; *p; p = &(*p)->next) {
            QueueInflightNode *n = *p;
            if (n->ticket == ticket) {
                completed_q = n->q;
                hazard = n->dependency_hazard || n->enqueue_pending || !n->eligible;
                notify = !n->pace_finished || hazard;
                __atomic_store_n(p, n->next, __ATOMIC_RELEASE);
                recycle_q_node_locked(n);
                break;
            }
        }
        if (__builtin_expect(notify && __atomic_load_n(&pace_active_stripes, __ATOMIC_SEQ_CST) != 0, 0)) {
            hazard = true; // conservative wake if a pace waiter raced in concurrently
        } else {
            notify = false;
        }
    } else {
        for (QueueInflightNode **p = &g_q_nodes; *p;) {
            QueueInflightNode *n = *p;
            if (n->ticket == ticket) {
                completed_q = n->q;
                hazard = n->dependency_hazard || n->enqueue_pending || !n->eligible;
                // A successful early callback already published this depth change.
                notify = !n->pace_finished || hazard;
                __atomic_store_n(p, n->next, __ATOMIC_RELEASE);
                recycle_q_node_locked(n);
            } else {
                if (!n->pace_finished) {
                    if (!first) first = n->q;
                    else if (first != n->q) mixed = true;
                    remaining++;
                }
                p = &n->next;
            }
        }
    }
    has_split = (__atomic_load_n(&g_split_waiters, __ATOMIC_RELAXED) > 0);
    os_unfair_lock_unlock(&g_eng_lock);
    if (__builtin_expect(notify, 0)) {
        if (hazard) signal_all_pace_stripes_if_any();
        else pace_depth_drop(completed_q, first, mixed, remaining);
    }
    // Removing the real ticket always matters for cross-engine ordering.
    if (__builtin_expect(has_split, 0)) {
        signal_split_waiters_if_any(completed_q);
    }
}

static void clear_inflight_identity(void *key, bool queue) {
    uint32_t removed_nodes = 0;
    bool removed_hazard = false;
    bool profile_cleared = false;
    void *single_q = NULL;
    bool multi_q = false;
    bool has_split = false;
    os_unfair_lock_lock(&g_eng_lock);
    for (QueueInflightNode **p = &g_q_nodes; *p;) {
        QueueInflightNode *n = *p;
        if ((queue ? n->q : n->cb) == key) {
            if (n->dependency_hazard || n->enqueue_pending || !n->eligible) removed_hazard = true;
            if (!single_q) single_q = n->q;
            else if (single_q != n->q) multi_q = true;
            __atomic_store_n(p, n->next, __ATOMIC_RELEASE);
            recycle_q_node_locked(n);
            removed_nodes++;
        } else {
            p = &n->next;
        }
    }
    if (queue) {
        for (uint32_t i = 0; i < MQ_Q_PROFILE_SLOTS; i++) {
            if (g_q_profiles[i].q == key) {
                memset(&g_q_profiles[i], 0, sizeof(QueuePaceProfile));
                profile_cleared = true;
                break;
            }
        }
    }
    if (removed_nodes > 0) {
        has_split = (__atomic_load_n(&g_split_waiters, __ATOMIC_RELAXED) > 0);
    }
    os_unfair_lock_unlock(&g_eng_lock);
    if (removed_nodes == 0 && !profile_cleared) {
        __atomic_fetch_add(&g_stat_spurious_wakes_avoided, 1ull, __ATOMIC_RELAXED);
        return;
    }
    if (removed_nodes > 0 || removed_hazard || multi_q || profile_cleared) {
        signal_all_pace_stripes_if_any();
    } else if (single_q) {
        signal_pace_stripe_if_any(single_q);
    }
    if (has_split) {
        signal_split_waiters_if_any(multi_q ? NULL : single_q);
    }
}

static void clear_queue_inflight(id q) { clear_inflight_identity((void *)q,true); }

static void log_sync_event(const char *dir, const char *via, uint64_t count) {
    if (__builtin_expect(count == 1 || (__atomic_load_n(&g_log_enabled, __ATOMIC_RELAXED) && (count <= 10 || (count % 200) == 0)), 0)) {
        const char *prog = getprogname() ? getprogname() : "?";
        if (g_oslog) {
            os_log(g_oslog, "v9mtlinitfix[%{public}s] %{public}s via=%{public}s count=%llu",
                   prog, dir, via, (unsigned long long)count);
        }
        if (__atomic_load_n(&g_log_enabled, __ATOMIC_RELAXED)) {
            fprintf(stderr, "[v9mtlinitfix:%s pid=%d] %s via=%s count=%llu\n",
                    prog, (int)getpid(), dir, via, (unsigned long long)count);
        }
    }
}

// --- SameCB Low-BCS0 Drains ---

static bool sync_failed(bool encoder) {
    __atomic_fetch_add(encoder?&g_stat_sync_encoder_failures:&g_stat_sync_resource_failures,1ull,__ATOMIC_RELAXED);
    __atomic_fetch_add(&g_stat_v416_sync_failed, 1ull, __ATOMIC_RELAXED);
    return false;
}
static bool drain_rcs_samecb(id cb, const CbTrackSlot *snap, const char *via, bool critical, bool *out_throttled) {
    if (out_throttled) *out_throttled = false;
    if (!snap || !snap->has_rcs_write) return false;
    id dev = ((id (*)(id, SEL))objc_msgSend)(cb, g_sel_device);
    if (!dev || !g_orig_blitEnc) return sync_failed(false);
    bool crit_fallback = false, crit_bypass = false;
    if (!bcs_rate_guard_allow_tiered(critical, &crit_fallback, &crit_bypass)) {
        if (out_throttled) *out_throttled = true;
        return false;
    }
    const uint64_t t_drain_start = clock_gettime_nsec_np(CLOCK_UPTIME_RAW);
    const bool use_legacy_managed =
        (__atomic_load_n(&g_legacy_managed_sync, __ATOMIC_RELAXED) != 0) &&
        !crit_fallback &&
        (snap->managed_count > 0 && snap->has_private_write == 0);
    bool encoded=false, encoder_failure=false;
    if (use_legacy_managed) {
        const int previous_preinit=t_in_preinit;
        t_in_preinit = 1;
        @try {
            id blit = g_orig_blitEnc(cb, g_sel_blitEnc);
            if (blit) {
                for (uint8_t m = 0; m < snap->managed_count; m++) {
                    id mtex = (id)snap->managed_writes[m];
                    if (mtex) {
                        ((void (*)(id, SEL, id))objc_msgSend)(blit, g_sel_syncResource, mtex);
                        encoded=true;
                    }
                }
                ((void (*)(id, SEL))objc_msgSend)(blit, g_sel_endEncoding);
            } else encoder_failure=true;
        } @finally { t_in_preinit=previous_preinit; }
    } else {
        id syncTex = get_or_create_sync_texture(dev);
        if (!syncTex || !g_orig_renderEncDesc) return sync_failed(false);
        const int previous_preinit=t_in_preinit;
        t_in_preinit = 1;
        @try {
            @autoreleasepool {
                MTLRenderPassDescriptor *rpd = [MTLRenderPassDescriptor renderPassDescriptor];
                MTLRenderPassColorAttachmentDescriptor *att = rpd.colorAttachments[0];
                att.texture = (id<MTLTexture>)syncTex;
                att.loadAction = MTLLoadActionClear;
                att.storeAction = MTLStoreActionStore;
                id re = g_orig_renderEncDesc(cb, g_sel_renderEncWithDesc, rpd);
                if (re) {
                    ((void (*)(id, SEL))objc_msgSend)(re, g_sel_endEncoding);
                    id blit = g_orig_blitEnc(cb, g_sel_blitEnc);
                    if (blit) {
                        ((void (*)(id, SEL, id))objc_msgSend)(blit, g_sel_syncResource, syncTex);
                        ((void (*)(id, SEL))objc_msgSend)(blit, g_sel_endEncoding);
                        encoded=true;
                        __atomic_fetch_add(&g_stat_synctex_drains, 1ull, __ATOMIC_RELAXED);
                    } else encoder_failure=true;
                } else encoder_failure=true;
            }
        } @finally { t_in_preinit=previous_preinit; }
    }
    if (!encoded) return sync_failed(encoder_failure);
    const uint64_t drain_ns = clock_gettime_nsec_np(CLOCK_UPTIME_RAW) - t_drain_start;
    if (crit_fallback) {
        __atomic_fetch_add(&g_stat_v416_crit_fallback_ok, 1ull, __ATOMIC_RELAXED);
        __atomic_fetch_add(&g_stat_v416_crit_fallback_ns, drain_ns, __ATOMIC_RELAXED);
    } else if (crit_bypass) {
        __atomic_fetch_add(&g_stat_v416_crit_bypass_ok, 1ull, __ATOMIC_RELAXED);
        __atomic_fetch_add(&g_stat_v417_crit_bypass_ns, drain_ns, __ATOMIC_RELAXED);
    } else {
        __atomic_fetch_add(&g_stat_v416_normal_sync_ok, 1ull, __ATOMIC_RELAXED);
        __atomic_fetch_add(&g_stat_v416_normal_sync_ns, drain_ns, __ATOMIC_RELAXED);
    }
    __atomic_fetch_add(&g_stat_bcs_drains, 1ull, __ATOMIC_RELAXED);
    uint64_t n = __atomic_fetch_add(&g_stat_rcs_to_ccs, 1ull, __ATOMIC_RELAXED) + 1;
    log_sync_event("rcs_to_ccs", via, n);
    return true;
}

static bool drain_ccs_samecb(id cb, const char *via, bool critical, bool *out_throttled) {
    if (out_throttled) *out_throttled = false;
    id dev = ((id (*)(id, SEL))objc_msgSend)(cb, g_sel_device);
    if (!dev || !g_orig_blitEnc || !g_orig_compEnc) return sync_failed(false);
    ensure_render_hw_state_initialized(cb, "drainCCS");
    id syncTex = get_or_create_sync_texture(dev);
    id syncPipe = get_or_create_sync_pipeline(dev);
    if (!syncTex || !syncPipe) return sync_failed(false);
    bool crit_fallback = false, crit_bypass = false;
    if (!bcs_rate_guard_allow_tiered(critical, &crit_fallback, &crit_bypass)) {
        if (out_throttled) *out_throttled = true;
        return false;
    }
    const uint64_t t_drain_start = clock_gettime_nsec_np(CLOCK_UPTIME_RAW);
    bool encoded=false;
    const int previous_preinit=t_in_preinit;
    t_in_preinit = 1;
    @try {
        @autoreleasepool {
            id ce = g_orig_compEnc(cb, g_sel_compEnc);
            if (ce) {
                [(id<MTLComputeCommandEncoder>)ce setComputePipelineState:(id<MTLComputePipelineState>)syncPipe];
                [(id<MTLComputeCommandEncoder>)ce setTexture:(id<MTLTexture>)syncTex atIndex:0];
                [(id<MTLComputeCommandEncoder>)ce dispatchThreadgroups:MTLSizeMake(1, 1, 1)
                                               threadsPerThreadgroup:MTLSizeMake(1, 1, 1)];
                ((void (*)(id, SEL))objc_msgSend)(ce, g_sel_endEncoding);
                id blit = g_orig_blitEnc(cb, g_sel_blitEnc);
                if (blit) {
                    ((void (*)(id, SEL, id))objc_msgSend)(blit, g_sel_syncResource, syncTex);
                    ((void (*)(id, SEL))objc_msgSend)(blit, g_sel_endEncoding);
                    encoded=true;
                }
            }
        }
    } @finally { t_in_preinit=previous_preinit; }
    if (!encoded) return sync_failed(true);
    const uint64_t drain_ns = clock_gettime_nsec_np(CLOCK_UPTIME_RAW) - t_drain_start;
    if (crit_fallback) {
        __atomic_fetch_add(&g_stat_v416_crit_fallback_ok, 1ull, __ATOMIC_RELAXED);
        __atomic_fetch_add(&g_stat_v416_crit_fallback_ns, drain_ns, __ATOMIC_RELAXED);
    } else if (crit_bypass) {
        __atomic_fetch_add(&g_stat_v416_crit_bypass_ok, 1ull, __ATOMIC_RELAXED);
        __atomic_fetch_add(&g_stat_v417_crit_bypass_ns, drain_ns, __ATOMIC_RELAXED);
    } else {
        __atomic_fetch_add(&g_stat_v416_normal_sync_ok, 1ull, __ATOMIC_RELAXED);
        __atomic_fetch_add(&g_stat_v416_normal_sync_ns, drain_ns, __ATOMIC_RELAXED);
    }
    __atomic_fetch_add(&g_stat_bcs_drains, 1ull, __ATOMIC_RELAXED);
    uint64_t n = __atomic_fetch_add(&g_stat_ccs_to_rcs, 1ull, __ATOMIC_RELAXED) + 1;
    log_sync_event("ccs_to_rcs", via, n);
    return true;
}

static void mark_cb_ev_ccs_drained(id cb) {
    if (!cb) return;
    os_unfair_lock_lock(&g_eng_lock);
    CbTrackSlot *s = find_or_alloc_cb_locked((void *)cb, NULL, false, NULL, NULL);
    if (s) {
        s->has_ccs_ev_drained = 1;
        s->seq = ++g_eng_seq;
    }
    os_unfair_lock_unlock(&g_eng_lock);
}

static bool drain_rcs_managed_fallback(id cb, const CbTrackSlot *snap, const char *via) {
    if (!cb || !snap || snap->managed_count == 0 || snap->has_private_write != 0 || !g_orig_blitEnc) return false;
    bool encoded = false;
    const int previous_preinit = t_in_preinit;
    t_in_preinit = 1;
    @try {
        id blit = g_orig_blitEnc(cb, g_sel_blitEnc);
        if (blit) {
            for (uint8_t m = 0; m < snap->managed_count; m++) {
                id mtex = (id)snap->managed_writes[m];
                if (mtex) {
                    ((void (*)(id, SEL, id))objc_msgSend)(blit, g_sel_syncResource, mtex);
                    encoded = true;
                }
            }
            ((void (*)(id, SEL))objc_msgSend)(blit, g_sel_endEncoding);
        }
    } @finally { t_in_preinit = previous_preinit; }
    if (encoded) {
        __atomic_fetch_add(&g_stat_transition_fallback_ok, 1ull, __ATOMIC_RELAXED);
        __atomic_fetch_add(&g_stat_bcs_drains, 1ull, __ATOMIC_RELAXED);
        uint64_t n = __atomic_fetch_add(&g_stat_rcs_to_ccs, 1ull, __ATOMIC_RELAXED) + 1;
        log_sync_event("rcs_to_ccs_fallback", via, n);
    }
    return encoded;
}

static bool sync_samecb_engine_transition_checked(id cb, uint8_t targetEngine, const char *via) {
    if (g_ivar_currentEncoder > 0) {
        void *cur = *(void **)((uint8_t *)cb + g_ivar_currentEncoder);
        if (cur != NULL) return true;
    }

    CbTrackSlot snap;
    uint8_t source = transition_source(cb, targetEngine, &snap);
    if (__builtin_expect(source == ENGINE_NONE, 1)) {
        // v4.44 lazy consumer-side RCS->CCS sync:
        // If this CB waited on an MTLEvent/MTLSharedEvent and is now entering CCS compute,
        // flush any upstream RCS cache via 4x4 syncTex RCS->BCS right AFTER the event wait
        // and BEFORE the compute encoder executes. Pure-CCS and SplitCB (CPU-waited) paths
        // have has_ev_wait == 0 and stay 100% zero-BCS.
        if (targetEngine == ENGINE_CCS &&
            __builtin_expect(__atomic_load_n(&g_eager_signal_rcs_drain, __ATOMIC_RELAXED) == 0, 1) &&
            __builtin_expect(__atomic_load_n(&g_cb_nodes, __ATOMIC_ACQUIRE) != NULL, 0)) {
            bool ev_need = false;
            os_unfair_lock_lock(&g_eng_lock);
            CbTrackSlot *s = find_or_alloc_cb_locked((void *)cb, NULL, false, NULL, NULL);
            if (s && s->has_ev_wait != 0 && s->has_ccs_ev_drained == 0) {
                ev_need = true;
            }
            os_unfair_lock_unlock(&g_eng_lock);
            if (ev_need) {
                CbTrackSlot synth;
                memset(&synth, 0, sizeof(synth));
                synth.has_rcs_write = 1;
                synth.has_private_write = 1;
                if (drain_rcs_samecb(cb, &synth, via, true, NULL)) {
                    mark_cb_ev_ccs_drained(cb);
                    __atomic_fetch_add(&g_stat_consumer_ccs_drains, 1ull, __ATOMIC_RELAXED);
                    return true;
                }
                return false;
            }
        }
        return true;
    }
    if (source == ENGINE_RCS) {
        bool ok = false;
        @try {
            ok = drain_rcs_samecb(cb, &snap, via, true, NULL);
            if (!ok) {
                ok = drain_rcs_managed_fallback(cb, &snap, via);
            }
        } @finally { release_cb_snapshot(&snap); }
        if (ok) {
            clear_cb_rcs_writes_only(cb);
            mark_cb_ev_ccs_drained(cb);
        }
        return ok;
    } else if (source == ENGINE_CCS) {
        bool ok = drain_ccs_samecb(cb, via, true, NULL);
        if (ok) clear_cb_rcs_writes_only(cb);
        return ok;
    }
    return true;
}

static bool sync_samecb_engine_transition(id cb, uint8_t targetEngine, const char *via) {
    if (__builtin_expect(!cb || t_in_preinit != 0, 0)) return true;
    if (__builtin_expect(is_enginesync_disabled_live(), 0)) return true;
    return sync_samecb_engine_transition_checked(cb, targetEngine, via);
}

static void drain_for_signal_event(id cb) {
    if (__builtin_expect(!cb || t_in_preinit != 0, 0)) return;
    if (__builtin_expect(is_enginesync_disabled_live(), 0)) return;

    if (g_ivar_currentEncoder > 0) {
        void *cur = *(void **)((uint8_t *)cb + g_ivar_currentEncoder);
        if (cur != NULL) return;
    }

    if (__builtin_expect(__atomic_load_n(&g_eager_signal_rcs_drain, __ATOMIC_RELAXED) == 0, 1)) {
        // v4.47 lazy RCS->CCS event sync with Managed preservation:
        // Pure-RCS Private encodeSignalEvent (e.g. Dawn/SkiaGraphite MTLSharedEvent timeline)
        // performs zero dummy RenderPasses and zero BCS submits here. Managed/overflow-managed
        // writes and any dirty CCS state (independent of current engine) still drain eagerly.
        uint8_t eng = ENGINE_NONE;
        bool ccs_dirty = false;
        bool tail_synced = false;
        bool has_rcs_write = false;
        bool need_managed_drain = false;
        bool has_slot = false;
        if (__builtin_expect(__atomic_load_n(&g_cb_nodes, __ATOMIC_ACQUIRE) != NULL, 1)) {
            os_unfair_lock_lock(&g_eng_lock);
            CbTrackSlot *s = find_or_alloc_cb_locked((void *)cb, NULL, false, NULL, NULL);
            if (s) {
                has_slot = true;
                eng = s->engine;
                ccs_dirty = (s->has_ccs_dirty != 0);
                tail_synced = (s->has_tail_bcs_sync != 0);
                has_rcs_write = (s->has_rcs_write != 0);
                need_managed_drain = has_rcs_write && (s->managed_count > 0 || s->has_overflow_managed_write != 0);
            }
            os_unfair_lock_unlock(&g_eng_lock);
        }
        if (has_slot && (eng != ENGINE_NONE || ccs_dirty || tail_synced)) {
            if (ccs_dirty) {
                if (drain_ccs_samecb(cb, "signalEvent", true, NULL)) {
                    clear_cb_rcs_writes_only(cb);
                    uint64_t n = __atomic_fetch_add(&g_stat_signal_drains, 1ull, __ATOMIC_RELAXED) + 1;
                    log_sync_event("signal_drain", "encodeSignalEvent", n);
                }
            } else if (need_managed_drain) {
                CbTrackSlot snap;
                if (get_cb_snapshot(cb, &snap)) {
                    bool drained = false;
                    @try {
                        const bool managed_signal_crit =
                            (snap.has_overflow_managed_write != 0) ||
                            (snap.managed_count > 0 && snap.has_private_write == 0);
                        drained = drain_rcs_samecb(cb, &snap, "signalEvent", managed_signal_crit, NULL);
                    } @finally { release_cb_snapshot(&snap); }
                    if (drained) {
                        clear_cb_rcs_writes_only(cb);
                        uint64_t n = __atomic_fetch_add(&g_stat_signal_drains, 1ull, __ATOMIC_RELAXED) + 1;
                        log_sync_event("signal_drain", "encodeSignalEvent", n);
                    }
                }
            } else if (eng == ENGINE_RCS && has_rcs_write) {
                __atomic_fetch_add(&g_stat_lazy_signal_skips, 1ull, __ATOMIC_RELAXED);
            } else if (tail_synced) {
                __atomic_fetch_add(&g_stat_already_synced_skips, 1ull, __ATOMIC_RELAXED);
            }
            return;
        }
        if (has_slot) return;
    } else {
        CbTrackSlot snap;
        bool has_slot = get_cb_snapshot(cb, &snap);
        if (has_slot && (snap.engine != ENGINE_NONE || snap.has_ccs_dirty || snap.has_tail_bcs_sync)) {
            bool drained = false;
            @try {
                if (snap.has_ccs_dirty) {
                    drained = drain_ccs_samecb(cb, "signalEvent", true, NULL);
                } else if (snap.engine == ENGINE_RCS && snap.has_rcs_write) {
                    const bool managed_signal_crit =
                        (snap.has_overflow_managed_write != 0) ||
                        (snap.managed_count > 0 && snap.has_private_write == 0);
                    drained = drain_rcs_samecb(cb, &snap, "signalEvent", managed_signal_crit, NULL);
                } else if (snap.has_tail_bcs_sync) {
                    __atomic_fetch_add(&g_stat_already_synced_skips, 1ull, __ATOMIC_RELAXED);
                }
            } @finally { release_cb_snapshot(&snap); }
            if (drained) {
                clear_cb_rcs_writes_only(cb);
                uint64_t n = __atomic_fetch_add(&g_stat_signal_drains, 1ull, __ATOMIC_RELAXED) + 1;
                log_sync_event("signal_drain", "encodeSignalEvent", n);
            }
            return;
        }
        if (has_slot) {
            release_cb_snapshot(&snap);
        }
    }

    // Fresh CB with no local encoders calling encodeSignalEvent:
    // mark is_signal_only so commit waits zero-BCS via CV if queue has an active CB.
    id q = fast_cb_commandQueue(cb);
    void *evicted[MAX_MANAGED_PER_CB];
    uint8_t evicted_n = 0;
    os_unfair_lock_lock(&g_eng_lock);
    CbTrackSlot *s = find_or_alloc_cb_locked((void *)cb, (void *)q, true, evicted, &evicted_n);
    if (s) {
        s->q = (void *)q;
        s->is_signal_only = 1;
        s->seq = ++g_eng_seq;
    }
    os_unfair_lock_unlock(&g_eng_lock);
    if (evicted_n > 0) {
        release_managed_array(evicted, evicted_n);
    }
}

static void drain_ccs_for_present(id cb, const char *via) {
    if (__builtin_expect(!cb || t_in_preinit != 0, 0)) return;
    if (__builtin_expect(is_enginesync_disabled_live(), 0)) return;

    if (g_ivar_currentEncoder > 0) {
        void *cur = *(void **)((uint8_t *)cb + g_ivar_currentEncoder);
        if (cur != NULL) return;
    }

    if (transition_source(cb, ENGINE_RCS, NULL) != ENGINE_CCS) return;

    if (drain_ccs_samecb(cb, via, true, NULL)) {
        clear_cb_rcs_writes_only(cb);
        uint64_t n = __atomic_fetch_add(&g_stat_present_drains, 1ull, __ATOMIC_RELAXED) + 1;
        log_sync_event("present_drain", via, n);
    }
}

static void ensure_msaa_resolve_warmed_confirmed(id cb) {
    if (__builtin_expect(!cb || t_in_preinit != 0, 0)) return;
    if (g_ivar_currentEncoder > 0) {
        void *cur = *(void **)((uint8_t *)cb + g_ivar_currentEncoder);
        if (cur != NULL) return;
    }
    id dev = ((id (*)(id, SEL))objc_msgSend)(cb, g_sel_device);
    if (!dev || !g_orig_renderEncDesc) return;
    void *key = (void *)dev;
    if (__builtin_expect(__atomic_load_n(&g_msaa_warmed_fast_dev, __ATOMIC_ACQUIRE) == key, 1)) return;

    // Normal single-sample passes never enter this function.
    // Keep the second check after allocation to reconcile concurrent warmups.
    os_unfair_lock_lock(&g_lock);
    int idx = find_or_reserve_device_slot_locked(key);
    int alreadyWarmed = (idx >= 0) ? g_devices[idx].msaaWarmed : 1;
    os_unfair_lock_unlock(&g_lock);
    if (__builtin_expect(alreadyWarmed != 0, 1)) return;

    id<MTLTexture> tMsaa = nil;
    id<MTLTexture> tRes = nil;
    @autoreleasepool {
        MTLTextureDescriptor *dm = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm
                                                                                      width:4
                                                                                     height:4
                                                                                  mipmapped:NO];
        dm.textureType = MTLTextureType2DMultisample;
        dm.sampleCount = 4;
        dm.storageMode = MTLStorageModePrivate;
        dm.usage = MTLTextureUsageRenderTarget;
        tMsaa = [(id<MTLDevice>)dev newTextureWithDescriptor:dm];

        MTLTextureDescriptor *dr = [MTLTextureDescriptor texture2DDescriptorWithPixelFormat:MTLPixelFormatBGRA8Unorm
                                                                                      width:4
                                                                                     height:4
                                                                                  mipmapped:NO];
        dr.storageMode = MTLStorageModePrivate;
        dr.usage = MTLTextureUsageRenderTarget;
        tRes = [(id<MTLDevice>)dev newTextureWithDescriptor:dr];
    }

    if (!tMsaa || !tRes) {
        if (tMsaa) [tMsaa release];
        if (tRes) [tRes release];
        return;
    }

    id<MTLTexture> keepMsaa = nil;
    id<MTLTexture> keepRes = nil;
    os_unfair_lock_lock(&g_lock);
    idx = find_or_reserve_device_slot_locked(key);
    if (idx < 0 || g_devices[idx].msaaWarmed != 0) {
        os_unfair_lock_unlock(&g_lock);
        [tMsaa release];
        [tRes release];
        return;
    }
    g_devices[idx].msaaWarmed = 2; // reserve; publish success only after encoding finishes
    if (g_devices[idx].msaaTex == NULL) {
        g_devices[idx].msaaTex = (void *)tMsaa;
        keepMsaa = tMsaa;
        tMsaa = nil;
    } else {
        keepMsaa = (id<MTLTexture>)g_devices[idx].msaaTex;
    }
    if (g_devices[idx].msaaResTex == NULL) {
        g_devices[idx].msaaResTex = (void *)tRes;
        keepRes = tRes;
        tRes = nil;
    } else {
        keepRes = (id<MTLTexture>)g_devices[idx].msaaResTex;
    }
    os_unfair_lock_unlock(&g_lock);

    if (tMsaa) [tMsaa release];
    if (tRes) [tRes release];

    bool warmupEncoded=false;
    const int previous_preinit=t_in_preinit;
    t_in_preinit = 1;
    @try {
        @autoreleasepool {
            MTLRenderPassDescriptor *rpw = [MTLRenderPassDescriptor renderPassDescriptor];
            MTLRenderPassColorAttachmentDescriptor *att = rpw.colorAttachments[0];
            att.texture = keepMsaa;
            att.resolveTexture = keepRes;
            att.loadAction = MTLLoadActionClear;
            att.storeAction = MTLStoreActionMultisampleResolve;

            id re = g_orig_renderEncDesc(cb, g_sel_renderEncWithDesc, rpw);
            if (re) {
                ((void (*)(id, SEL))objc_msgSend)(re, g_sel_endEncoding);
                warmupEncoded=true;
            }
        }
    } @finally {
        t_in_preinit=previous_preinit;
        os_unfair_lock_lock(&g_lock);
        // The cache never evicts a device slot. Release only our reservation.
        if (g_devices[idx].device==key && g_devices[idx].msaaWarmed==2) {
            g_devices[idx].msaaWarmed=warmupEncoded?1:0;
            if (warmupEncoded) __atomic_store_n(&g_msaa_warmed_fast_dev, key, __ATOMIC_RELEASE);
        }
        os_unfair_lock_unlock(&g_lock);
    }
    if (!warmupEncoded) return;

    log_sync_event("msaa_warmup", "render", 1);
}

static inline uint8_t read_wake_on_commit(id cb_obj) {
    if (g_ivar_wakeOnCommit <= 0) return 1; // safe fallback if ivar ever absent
    return *((const uint8_t *)cb_obj + g_ivar_wakeOnCommit);
}

// --- Swizzled MTLIGAccelCommandBuffer encoder creators & lifecycle ---

#define V9CLEARFIX_FAST_DISABLED() v9mtl_clearfix_disabled_fast()
#define V9CLEARFIX_PARENT_DISABLED() (is_live_disabled_slow() || __atomic_load_n(&g_proc_policy_cached, __ATOMIC_RELAXED) != 0)
#include "v9clearfix.m"

static inline id render_enc_common(id self, SEL _cmd, id desc, Encoder1ObjIMP origImp, const char *via) {
    if (__builtin_expect(t_in_preinit != 0, 0)) {
        return origImp(self, _cmd, desc);
    }
    v9mtl_maybe_refresh_live_flags();
    const bool syncDisabled = is_enginesync_disabled_cached();
    const bool clearfixDisabled = v9mtl_clearfix_disabled_cached();

    if (!syncDisabled) {
        sync_samecb_engine_transition_checked(self, ENGINE_RCS, via);
    }

    CbTrackSlot tmp;
    memset(&tmp, 0, sizeof(tmp));
    bool hasWrite = false;
    bool hasResolve = false;
    uint8_t clearfixMask = 0;

    if (__builtin_expect(desc != nil && (!syncDisabled || !clearfixDisabled), 1)) {
        const bool checkClearfix = !clearfixDisabled && (((MTLRenderPassDescriptor *)desc).renderTargetArrayLength <= 1);
        @autoreleasepool {
            id atts = ((id (*)(id, SEL))objc_msgSend)(desc, g_sel_colorAttachments);
            if (atts) {
                for (NSUInteger i = 0; i < 8; i++) {
                    id att = ((id (*)(id, SEL, NSUInteger))objc_msgSend)(atts, g_sel_objAtIdxSub, i);
                    if (!att) continue;
                    NSUInteger sa = ((NSUInteger (*)(id, SEL))objc_msgSend)(att, g_sel_storeAction);
                    if (sa == MTLStoreActionDontCare) continue;
                    id tex = ((id (*)(id, SEL))objc_msgSend)(att, g_sel_texture);
                    if (tex) {
                        if (checkClearfix && v9clearfix_needs_att_with_tex((MTLRenderPassColorAttachmentDescriptor *)att, tex, NULL, NULL)) {
                            clearfixMask |= (uint8_t)(1u << i);
                        }
                        if (!syncDisabled) {
                            inspect_written_tex(tex, &tmp, &hasWrite, false);
                        }
                    }
                    if (__builtin_expect(sa == MTLStoreActionMultisampleResolve || sa == MTLStoreActionStoreAndMultisampleResolve || sa == MTLStoreActionUnknown, 0)) {
                        id rtex = ((id (*)(id, SEL))objc_msgSend)(att, g_sel_resolveTexture);
                        if (rtex) {
                            hasResolve = true;
                            if (!syncDisabled) {
                                inspect_written_tex(rtex, &tmp, &hasWrite, false);
                            }
                        }
                    }
                }
            }
            if (!syncDisabled) {
                id datt = ((id (*)(id, SEL))objc_msgSend)(desc, g_sel_depthAttachment);
                if (datt) inspect_attachment_unretained(datt, &tmp, &hasWrite);
                id satt = ((id (*)(id, SEL))objc_msgSend)(desc, g_sel_stencilAttachment);
                if (satt) inspect_attachment_unretained(satt, &tmp, &hasWrite);
            }
        }
    }

    if (__builtin_expect(hasResolve && !syncDisabled, 0)) {
        ensure_msaa_resolve_warmed_confirmed(self);
    }
    if (__builtin_expect(clearfixMask != 0, 0)) {
        desc = v9clearfix_apply_fix(self, (MTLRenderPassDescriptor *)desc, g_orig_renderEncDesc, clearfixMask);
    }

    id enc = origImp(self, _cmd, desc);
    if (__builtin_expect(enc != nil && !syncDisabled, 1)) {
        record_render_pass_scanned(self, &tmp, hasWrite);
    }
    return enc;
}

static id hook_renderEncDesc(id self, SEL _cmd, id desc) {
    return render_enc_common(self, _cmd, desc, g_orig_renderEncDesc, "render");
}

static id hook_parallelRenderEncDesc(id self, SEL _cmd, id desc) {
    return render_enc_common(self, _cmd, desc, g_orig_parallelRenderEncDesc, "parallelRender");
}

static id hook_blitEnc(id self, SEL _cmd) {
    ensure_render_hw_state_initialized(self, "blit");
    if (__builtin_expect(t_in_preinit == 0, 1)) {
        sync_samecb_engine_transition(self, ENGINE_RCS, "blit");
    }
    id enc = g_orig_blitEnc(self, _cmd);
    if (__builtin_expect(enc != nil && t_in_preinit == 0, 1)) {
        record_blit_or_compute(self, ENGINE_RCS);
    }
    return enc;
}

static id hook_blitEncDesc(id self, SEL _cmd, id desc) {
    ensure_render_hw_state_initialized(self, "blitDesc");
    if (__builtin_expect(t_in_preinit == 0, 1)) {
        sync_samecb_engine_transition(self, ENGINE_RCS, "blitDesc");
    }
    id enc = g_orig_blitEncDesc(self, _cmd, desc);
    if (__builtin_expect(enc != nil && t_in_preinit == 0, 1)) {
        record_blit_or_compute(self, ENGINE_RCS);
    }
    return enc;
}

static inline bool abort_compute_on_sync_failure(const char *via) {
    __atomic_fetch_add(&g_stat_compute_enc_aborted_on_sync_fail, 1ull, __ATOMIC_RELAXED);
    if (getenv("V9MTL_FAIL_OPEN_SYNC") != NULL) return false;
    log_sync_event("compute_abort_sync_fail", via,
                   __atomic_load_n(&g_stat_compute_enc_aborted_on_sync_fail, __ATOMIC_RELAXED));
    return true;
}

static id hook_compEnc(id self, SEL _cmd) {
    v9mtl_maybe_refresh_live_flags();
    if (__atomic_load_n(&g_comp_preinit, __ATOMIC_RELAXED) != 0) {
        ensure_render_hw_state_initialized(self, "compute");
    }
    if (__builtin_expect(t_in_preinit == 0, 1)) {
        if (!sync_samecb_engine_transition(self, ENGINE_CCS, "compute") &&
            abort_compute_on_sync_failure("compute")) {
            return nil;
        }
    }
    id enc = g_orig_compEnc(self, _cmd);
    if (__builtin_expect(enc != nil && t_in_preinit == 0, 1)) {
        record_blit_or_compute(self, ENGINE_CCS);
    }
    return enc;
}

static id hook_compEncType(id self, SEL _cmd, NSUInteger dtype) {
    v9mtl_maybe_refresh_live_flags();
    if (__atomic_load_n(&g_comp_preinit, __ATOMIC_RELAXED) != 0) {
        ensure_render_hw_state_initialized(self, "computeType");
    }
    if (__builtin_expect(t_in_preinit == 0, 1)) {
        if (!sync_samecb_engine_transition(self, ENGINE_CCS, "computeType") &&
            abort_compute_on_sync_failure("computeType")) {
            return nil;
        }
    }
    id enc = g_orig_compEncType(self, _cmd, dtype);
    if (__builtin_expect(enc != nil && t_in_preinit == 0, 1)) {
        record_blit_or_compute(self, ENGINE_CCS);
    }
    return enc;
}

static id hook_compEncDesc(id self, SEL _cmd, id desc) {
    v9mtl_maybe_refresh_live_flags();
    if (__atomic_load_n(&g_comp_preinit, __ATOMIC_RELAXED) != 0) {
        ensure_render_hw_state_initialized(self, "computeDesc");
    }
    if (__builtin_expect(t_in_preinit == 0, 1)) {
        if (!sync_samecb_engine_transition(self, ENGINE_CCS, "computeDesc") &&
            abort_compute_on_sync_failure("computeDesc")) {
            return nil;
        }
    }
    id enc = g_orig_compEncDesc(self, _cmd, desc);
    if (__builtin_expect(enc != nil && t_in_preinit == 0, 1)) {
        record_blit_or_compute(self, ENGINE_CCS);
    }
    return enc;
}

static void hook_blit_syncResource(id self, SEL _cmd, id resource) {
    g_orig_blit_syncResource(self, _cmd, resource);
    if (__builtin_expect(t_in_preinit != 0 || !resource || !g_sel_commandBuffer, 0)) return;
    if (__builtin_expect(is_enginesync_disabled_live(), 0)) return;
    if ([resource respondsToSelector:g_sel_iosurface] &&
        ((NSUInteger (*)(id, SEL))objc_msgSend)(resource, g_sel_storageMode) == MTLStorageModeManaged &&
        ((IOSurfaceRef (*)(id, SEL))objc_msgSend)(resource, g_sel_iosurface) != NULL) {
        id cb = ((id (*)(id, SEL))objc_msgSend)(self, g_sel_commandBuffer);
        if (cb) note_cb_native_bcs_sync(cb, resource);
    }
}

static void hook_cb_waitEvent(id self, SEL _cmd, id ev, uint64_t val) {
    g_orig_cb_waitEvent(self, _cmd, ev, val);
    note_cb_event_wait(self);
}

static void hook_cb_waitEventTo(id self, SEL _cmd, id ev, uint64_t val, uint64_t timeout) {
    g_orig_cb_waitEventTo(self, _cmd, ev, val, timeout);
    note_cb_event_wait(self);
}

static bool has_opposite_flight_locked(void*q,void*self,uint8_t mask){
    for(QueueInflightNode*n=g_q_nodes;n;n=n->next)if(n->q==q&&n->cb!=self &&
        (((mask&(1u<<ENGINE_CCS))&&(n->engine_mask&(1u<<ENGINE_RCS)))||
         ((mask&(1u<<ENGINE_RCS))&&(n->engine_mask&(1u<<ENGINE_CCS)))))return true;
    for(CbTrackNode*n=g_cb_nodes;n;n=n->next)if(n->state.q==q&&n->state.cb!=self&&n->state.explicitly_enqueued &&
        (((mask&(1u<<ENGINE_CCS))&&(n->state.engine_mask&(1u<<ENGINE_RCS)))||
         ((mask&(1u<<ENGINE_RCS))&&(n->state.engine_mask&(1u<<ENGINE_CCS)))))return true;
    return false;
}
// An earlier reserved buffer can still prevent this producer from executing.
static bool has_earlier_reservation_locked(void *q, const CbTrackSlot *producer) {
    if (!producer->enqueue_order) return false;
    for (CbTrackNode *node = g_cb_nodes; node; node = node->next) {
        const CbTrackSlot *other = &node->state;
        if (other->q == q && other->enqueue_order && other->enqueue_order < producer->enqueue_order)
            return true;
    }
    return false;
}
static bool queue_has_event_blocker_locked(void*q,void*self){
    for(QueueInflightNode*n=g_q_nodes;n;n=n->next)if(n->q==q&&n->cb!=self&&n->dependency_hazard)return true;
    for(CbTrackNode*n=g_cb_nodes;n;n=n->next)if(n->state.q==q&&n->state.cb!=self&&n->state.explicitly_enqueued&&n->state.has_ev_wait)return true;
    return false;
}
static bool cb_enqueue_is_new(id cb){
    if (__builtin_expect(g_cls_cb != Nil && object_getClass(cb) == g_cls_cb && g_imp_cb_status != NULL, 1)) {
        return g_imp_cb_status(cb, g_sel_status) == MTLCommandBufferStatusNotEnqueued;
    }
    SEL status = g_sel_status ? g_sel_status : sel_registerName("status");
    return ![cb respondsToSelector:status] || ((NSUInteger(*)(id,SEL))objc_msgSend)(cb,status)==MTLCommandBufferStatusNotEnqueued;
}
static void flush_dependency_tail(id cb) {
    if(t_in_preinit || is_enginesync_disabled_live())return;
    CbTrackSlot snap;if(!get_cb_snapshot(cb,&snap))return;
    @try {
        void *q=snap.q?snap.q:(void*)fast_cb_commandQueue(cb);
        os_unfair_lock_lock(&g_eng_lock);
        bool opposite=has_opposite_flight_locked(q,(void*)cb,snap.engine_mask);
        bool heldRender = snap.engine == ENGINE_RCS && snap.has_rcs_write && has_earlier_reservation_locked(q,&snap);
        bool dependent=heldRender || snap.has_ev_wait || queue_has_event_blocker_locked(q,(void*)cb) ||
            (opposite && (snap.explicitly_enqueued || queue_has_dependency_hazard_locked(q,(void*)cb)));
        // A held CCS writer still needs visibility before later RCS consumers.
        // Pure Render enqueue/wake bookkeeping alone must not create Render+BCS work.
        if((snap.engine==ENGINE_CCS || snap.has_ccs_dirty) && read_wake_on_commit(cb)==0)dependent=true;
        os_unfair_lock_unlock(&g_eng_lock);
        bool needed=false,ok=false,throttled=false;
        if(dependent){
            if(snap.has_ccs_dirty){needed=true;ok=drain_ccs_samecb(cb,"dependency-tail",true,&throttled);}
            else if(snap.engine==ENGINE_RCS && snap.has_rcs_write){
                // P0-5 [MTL-H1] + R2-P1-M2: event-dependent and Managed-IOSurface RCS writers
                // (including mixed Managed+Private CBs) must never be silently dropped by BCS rate guard.
                const bool crit = opposite || heldRender || snap.has_ev_wait ||
                                  (snap.managed_count > 0) || snap.has_overflow_managed_write;
                needed=true;
                ok=drain_rcs_samecb(cb,&snap,"dependency-tail",crit,&throttled);
            } else if (snap.has_tail_bcs_sync) {
                __atomic_fetch_add(&g_stat_already_synced_skips,1ull,__ATOMIC_RELAXED);
            }
            if(ok){clear_cb_rcs_writes_only(cb);__atomic_fetch_add(&g_stat_dependency_drains,1ull,__ATOMIC_RELAXED);}
            else if(throttled){__atomic_fetch_add(&g_stat_dep_drain_throttled,1ull,__ATOMIC_RELAXED);}
            else if(needed){__atomic_fetch_add(&g_stat_dependency_drain_failures,1ull,__ATOMIC_RELAXED);}
        }
    } @finally { release_cb_snapshot(&snap); }
}
static void hook_cb_enqueue(id self,SEL cmd) {
    if(t_committing_cb!=(void*)self && !is_enginesync_disabled_live() && cb_enqueue_is_new(self)){
        void *q=(void*)fast_cb_commandQueue(self);
        record_cb_enqueued(self,q);
    }
    g_orig_cb_enqueue(self,cmd);
}
static void call_native_commit_preserving_tls(id self,SEL cmd) {
    void *prev=t_committing_cb;t_committing_cb=(void*)self;
    @try { g_orig_cb_commit(self,cmd); }
    @finally { t_committing_cb=prev; }
}

// For an ordinary RCS buffer with no queue barrier, the dependency-tail
// predicate cannot request a drain. Check snapshot and (when applicable) the
// non-waiting pacing fast-path under the same lock.
typedef struct {
    bool     checked;
    bool     need_wait;
    bool     peer_change;
    bool     interactive_mode;
    uint32_t interactive_limit;
    uint32_t batch_limit;
    uint32_t total_min;
    uint32_t batch_total_min;
    uint64_t start_ns;
} PlainPaceState;

static bool plain_render_commit_snap_and_pace(id cb, uint8_t wake, int mq_limit, CommitSnap *out, PlainPaceState *ps) {
    ps->checked = false;
    if (!cb || t_in_preinit || is_enginesync_disabled_live()) return false;
    if (__builtin_expect(__atomic_load_n(&g_cb_nodes, __ATOMIC_ACQUIRE) == NULL, 0)) return false;
    const bool try_pace = (mq_limit > 0 && wake != 0);
    if (try_pace) {
        ps->interactive_mode = __atomic_load_n(&g_mq_pace_interactive, __ATOMIC_RELAXED) != 0;
        ps->interactive_limit = (uint32_t)mq_limit;
        ps->batch_limit = (uint32_t)__atomic_load_n(&g_mq_pace_batch_limit, __ATOMIC_RELAXED);
        ps->total_min = (uint32_t)__atomic_load_n(&g_mq_pace_total_min, __ATOMIC_RELAXED);
        ps->batch_total_min = (uint32_t)__atomic_load_n(&g_mq_pace_batch_total_min, __ATOMIC_RELAXED);
        ps->start_ns = uptime_ns();
    }
    os_unfair_lock_lock(&g_eng_lock);
    CbTrackSlot *s = find_or_alloc_cb_locked((void *)cb, NULL, false, NULL, NULL);
    const bool plain = s && s->q && s->engine == ENGINE_RCS &&
        s->engine_mask == (1u << ENGINE_RCS) && !s->has_ccs_dirty &&
        !s->has_ev_wait && !s->explicitly_enqueued && !s->enqueue_order &&
        !s->is_signal_only && !s->has_tail_bcs_sync &&
        !s->has_overflow_managed_write && !queue_has_dependency_hazard_locked(s->q, (void *)cb);
    if (plain) {
        out->q = s->q;
        out->engine = s->engine;
        out->engine_mask = s->engine_mask;
        out->has_ev_wait = s->has_ev_wait;
        out->is_signal_only = s->is_signal_only;
        out->explicitly_enqueued = s->explicitly_enqueued;
        if (try_pace) {
            ps->peer_change = false;
            ps->need_wait = mq_pace_should_wait_locked(
                s->q, ps->interactive_limit, ps->batch_limit, ps->total_min, ps->batch_total_min,
                ps->interactive_mode, true, ps->start_ns, NULL, &ps->peer_change);
            ps->checked = true;
        }
    }
    os_unfair_lock_unlock(&g_eng_lock);
    return plain;
}

// Failure of a host operation does not tell us the GPU result. Release only
// the exact bookkeeping ticket when the command itself reports terminal Error.
// Never wait here, manufacture completion, suppress exceptions, or call user code
// under the tracking lock. Real completion and teardown may race this cleanup.
// An error already visible before the call cannot establish a transition
// on this ticket. Unknown, committed and terminal states remain untouched.
static inline bool can_track_error_transition(id cb) {
    if (__builtin_expect(g_cls_cb != Nil && object_getClass(cb) == g_cls_cb && g_imp_cb_status != NULL, 1)) {
        MTLCommandBufferStatus s = (MTLCommandBufferStatus)g_imp_cb_status(cb, g_sel_status);
        return s == MTLCommandBufferStatusNotEnqueued || s == MTLCommandBufferStatusEnqueued;
    }
    @try {
        MTLCommandBufferStatus s=[(id<MTLCommandBuffer>)cb status];
        return s==MTLCommandBufferStatusNotEnqueued || s==MTLCommandBufferStatusEnqueued;
    } @catch (id ignored) { return false; }
}
static void drop_terminal_error_ticket(id cb,uint64_t ticket) {
    if (!ticket) return;
    BOOL failed=NO;
    if (__builtin_expect(g_cls_cb != Nil && object_getClass(cb) == g_cls_cb && g_imp_cb_status != NULL, 1)) {
        failed = ((MTLCommandBufferStatus)g_imp_cb_status(cb, g_sel_status) == MTLCommandBufferStatusError);
    } else {
        @try {
            failed=([(id<MTLCommandBuffer>)cb status]==MTLCommandBufferStatusError);
        } @catch (id ignored) {
            return;
        }
    }
    if (failed) complete_q_inflight(ticket);
}
static void hook_cb_commit(id self, SEL cmd) {
    CommitSnap snap;
    PlainPaceState ps;
    uint8_t wake = read_wake_on_commit(self);
    int mq_limit = __atomic_load_n(&g_mq_pace_limit, __ATOMIC_RELAXED);
    const bool is_plain = plain_render_commit_snap_and_pace(self, wake, mq_limit, &snap, &ps);
    if (!is_plain) {
        flush_dependency_tail(self);
        if (!get_cb_commit_snap(self, &snap)) {
            call_native_commit_preserving_tls(self, cmd);
            return;
        }
        if (is_enginesync_disabled_live()) {
            finish_cb_unlink_and_check_conflict(self, NULL, 0, false, false, 0, NULL, NULL);
            call_native_commit_preserving_tls(self, cmd);
            return;
        }
        mq_limit = __atomic_load_n(&g_mq_pace_limit, __ATOMIC_RELAXED);
    }
    void *q = NULL;
    uint64_t ticket = 0;
    bool pending = false;
    uint8_t mask = snap.engine_mask ? snap.engine_mask : (uint8_t)(snap.engine ? (1u << snap.engine) : 0);
    const bool nativeCb = (g_cls_cb != Nil && object_getClass(self) == g_cls_cb);
    if (snap.q) {
        q = snap.q;
    } else if (__builtin_expect(nativeCb && g_imp_cb_commandQueue != NULL, 1)) {
        q = (void *)g_imp_cb_commandQueue(self, g_sel_commandQueue);
    } else {
        q = (void *)((id (*)(id, SEL))objc_msgSend)(self, g_sel_commandQueue);
    }
    // Adaptive multi-queue RCS in-flight pacing: runs BEFORE reserving a ticket so a paced
    // thread holds no in-flight identity and can never form a wait cycle. Skipped on single-queue
    // apps, deferred commits, explicit enqueue, or any MTLEvent dependency hazard.
    if (ps.checked) {
        if (__builtin_expect(ps.peer_change && ps.interactive_mode, 0)) signal_all_pace_stripes_if_any();
        if (__builtin_expect(ps.need_wait, 0)) {
            pace_multi_queue_inflight_wait(q, ps.interactive_limit, ps.batch_limit, ps.total_min, ps.batch_total_min, ps.interactive_mode, ps.start_ns);
        }
    } else if (mq_limit > 0 && wake != 0 && !snap.has_ev_wait && !snap.is_signal_only &&
        !snap.explicitly_enqueued && (mask & (1u << ENGINE_RCS)) != 0) {
        pace_multi_queue_inflight(q, (uint32_t)mq_limit);
    }
    // Keep explicit-enqueue state visible through allocation/reservation. The
    // in-flight record is published under the same lock before it is removed.
    ticket = reserve_q_handoff(q, (void *)self, mask, wake != 0, snap.has_ev_wait != 0, &pending);
    if (!ticket) record_cb_enqueued(self, q);
    if (ticket && g_sel_addCompletedHandler) {
        void (^handler)(id<MTLCommandBuffer>) = ^(id<MTLCommandBuffer> done){
            (void)done;
            complete_q_inflight(ticket);
        };
        // Registration precedes native submission. Preserve the CB marker until
        // successful registration. Never infer cancellation after entering commit.
        @try {
            if (__builtin_expect(nativeCb && g_imp_cb_addCompletedHandler != NULL, 1)) {
                g_imp_cb_addCompletedHandler(self, g_sel_addCompletedHandler, handler);
            } else {
                ((void (*)(id, SEL, void (^)(id<MTLCommandBuffer>)))objc_msgSend)(self, g_sel_addCompletedHandler, handler);
            }
        } @catch (id error) {
            // Cancel precisely the unsubmitted reservation, then propagate.
            complete_q_inflight(ticket);
            @throw;
        }
    } else if (g_sel_addCompletedHandler) {
        // On allocation failure retain the existing CB marker until native
        // completion/dealloc, rather than create a silent tracking hole.
        void (^cleanup)(id<MTLCommandBuffer>) = ^(id<MTLCommandBuffer> done){
            take_cb_snapshot((id)done, NULL);
            signal_split_waiters_if_any(NULL);
        };
        if (__builtin_expect(nativeCb && g_imp_cb_addCompletedHandler != NULL, 1)) {
            g_imp_cb_addCompletedHandler(self, g_sel_addCompletedHandler, cleanup);
        } else {
            ((void (*)(id, SEL, void (^)(id<MTLCommandBuffer>)))objc_msgSend)(self, g_sel_addCompletedHandler, cleanup);
        }
    }
    const bool checkConflict = (!snap.has_ev_wait && (mask || snap.is_signal_only));
    if (ticket) {
        bool hazard = false, conflict = false;
        finish_cb_unlink_and_check_conflict(
            self, q, mask, checkConflict, snap.is_signal_only, ticket, &conflict, &hazard);
        __atomic_fetch_add(&g_stat_submit_handoffs, 1ull, __ATOMIC_RELAXED);
        if (checkConflict) {
            // Contended cases still recheck under the original condition mutex.
            if (conflict) wait_queue_inflight(q, mask, snap.is_signal_only, ticket);
            else if (hazard) __atomic_fetch_add(&g_stat_dependency_skips, 1ull, __ATOMIC_RELAXED);
        }
    } else if (checkConflict) {
        __atomic_fetch_add(&g_stat_dependency_skips, 1ull, __ATOMIC_RELAXED);
    }
    const bool initial = ticket && can_track_error_transition(self);
    @try { call_native_commit_preserving_tls(self, cmd); }
    @catch (id error) {
        if (initial) drop_terminal_error_ticket(self, ticket);
        @throw;
    }
    if (wake) {
        // A normal reservation was already eligible and has no enqueue marker.
        if (pending) publish_q_inflight(ticket);
    } else if (t_deferred_submit && t_deferred_submit->owner == (void *)self) {
        t_deferred_submit->ticket = ticket;
        t_deferred_submit->initial = initial;
    }
}


// QuartzCore can suppress wakeOnCommit and publish only after commitAndWait returns.
typedef BOOL (*CommitWaitIMP)(id,SEL);
typedef BOOL (*CommitWaitDeadlineIMP)(id,SEL,uint64_t);
static CommitWaitIMP g_orig_cb_commitAndWait=NULL;
static CommitWaitDeadlineIMP g_orig_cb_commitAndWaitDeadline=NULL;
static BOOL hook_cb_commitAndWait(id self,SEL cmd) {
    DeferredQueueSubmit act={0,(void *)self,false}, *prev=t_deferred_submit; t_deferred_submit=&act;
    BOOL result;
    @try { result=g_orig_cb_commitAndWait(self,cmd); }
    @catch (id error) {
        if (act.initial) drop_terminal_error_ticket(self,act.ticket);
        @throw;
    }
    @finally { t_deferred_submit=prev; }
    if (result && act.ticket) publish_q_inflight(act.ticket);
    else if (!result && act.initial && act.ticket) drop_terminal_error_ticket(self,act.ticket);
    return result;
}
static BOOL hook_cb_commitAndWaitDeadline(id self,SEL cmd,uint64_t deadline) {
    DeferredQueueSubmit act={0,(void *)self,false}, *prev=t_deferred_submit; t_deferred_submit=&act;
    BOOL result;
    @try { result=g_orig_cb_commitAndWaitDeadline(self,cmd,deadline); }
    @catch (id error) {
        if (act.initial) drop_terminal_error_ticket(self,act.ticket);
        @throw;
    }
    @finally { t_deferred_submit=prev; }
    if (result && act.ticket) publish_q_inflight(act.ticket);
    else if (!result && act.initial && act.ticket) drop_terminal_error_ticket(self,act.ticket);
    return result;
}

static void hook_encodeSignalEvent(id self, SEL _cmd, id event, uint64_t value) {
    if (__builtin_expect(t_in_preinit == 0, 1)) {
        drain_for_signal_event(self);
    }
    if (g_orig_encodeSignalEvent) {
        g_orig_encodeSignalEvent(self, _cmd, event, value);
    }
}

static void hook_presentDrawable(id self, SEL _cmd, id drawable) {
    if (__builtin_expect(t_in_preinit == 0, 1)) {
        drain_ccs_for_present(self, "presentDrawable");
    }
    if (g_orig_presentDrawable) {
        g_orig_presentDrawable(self, _cmd, drawable);
    }
}

static void hook_presentDrawableAtTime(id self, SEL _cmd, id drawable, CFTimeInterval presentationTime) {
    if (__builtin_expect(t_in_preinit == 0, 1)) {
        drain_ccs_for_present(self, "presentDrawableAtTime");
    }
    if (g_orig_presentDrawableAtTime) {
        g_orig_presentDrawableAtTime(self, _cmd, drawable, presentationTime);
    }
}

static void hook_presentDrawableMinDur(id self, SEL _cmd, id drawable, CFTimeInterval duration) {
    if (__builtin_expect(t_in_preinit == 0, 1)) {
        drain_ccs_for_present(self, "presentDrawableMinDur");
    }
    if (g_orig_presentDrawableMinDur) {
        g_orig_presentDrawableMinDur(self, _cmd, drawable, duration);
    }
}

static void cleanup_cb_dealloc(void *cbp) {
    if (__builtin_expect(__atomic_load_n(&g_cb_nodes, __ATOMIC_ACQUIRE) == NULL &&
                         __atomic_load_n(&g_q_nodes, __ATOMIC_ACQUIRE) == NULL, 1)) {
        __atomic_fetch_add(&g_stat_spurious_wakes_avoided, 1ull, __ATOMIC_RELAXED);
        return;
    }
    CbTrackSlot saved;
    bool found_cb = false;
    uint32_t removed_nodes = 0;
    bool removed_hazard = false;
    void *single_q = NULL;
    bool multi_q = false;
    bool has_split = false;
    os_unfair_lock_lock(&g_eng_lock);
    for (CbTrackNode **p = &g_cb_nodes; *p; p = &(*p)->next) {
        if ((*p)->state.cb == cbp) {
            CbTrackNode *removed = *p;
            __atomic_store_n(p, removed->next, __ATOMIC_RELEASE);
            saved = removed->state;
            found_cb = true;
            recycle_cb_node_locked(removed);
            break;
        }
    }
    for (QueueInflightNode **p = &g_q_nodes; *p;) {
        QueueInflightNode *n = *p;
        if (n->cb == cbp) {
            if (n->dependency_hazard || n->enqueue_pending || !n->eligible) removed_hazard = true;
            if (!single_q) single_q = n->q;
            else if (single_q != n->q) multi_q = true;
            __atomic_store_n(p, n->next, __ATOMIC_RELEASE);
            recycle_q_node_locked(n);
            removed_nodes++;
        } else {
            p = &n->next;
        }
    }
    if (removed_nodes > 0) {
        has_split = (__atomic_load_n(&g_split_waiters, __ATOMIC_RELAXED) > 0);
    }
    os_unfair_lock_unlock(&g_eng_lock);
    if (found_cb) release_cb_snapshot(&saved);
    if (removed_nodes == 0) {
        __atomic_fetch_add(&g_stat_spurious_wakes_avoided, 1ull, __ATOMIC_RELAXED);
        return;
    }
    if (removed_nodes > 0 || removed_hazard || multi_q) {
        signal_all_pace_stripes_if_any();
    } else if (single_q) {
        signal_pace_stripe_if_any(single_q);
    }
    if (has_split) {
        signal_split_waiters_if_any(multi_q ? NULL : single_q);
    }
}

static void hook_cb_dealloc(id self, SEL _cmd) {
    cleanup_cb_dealloc((void *)self);
    g_orig_cb_dealloc(self, _cmd);
}

static void hook_q_dealloc(id self, SEL _cmd) {
    clear_queue_inflight(self);
    g_orig_q_dealloc(self, _cmd);
}

// --- Diagnostic stats export ---

__attribute__((visibility("default")))
void v9mtlinitfix_get_stats(uint64_t *bcs_drains, uint64_t *split_waits, uint64_t *throttled) {
    if (bcs_drains)  *bcs_drains  = __atomic_load_n(&g_stat_bcs_drains, __ATOMIC_RELAXED);
    if (split_waits) *split_waits = __atomic_load_n(&g_stat_split_waits, __ATOMIC_RELAXED);
    if (throttled)   *throttled   = __atomic_load_n(&g_stat_bcs_throttled, __ATOMIC_RELAXED);
}

// --- Swizzle helper & installation ---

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

static void try_install_hooks(void) {
    if (__atomic_load_n(&g_hooks_installed, __ATOMIC_ACQUIRE)) return;

    os_unfair_lock_lock(&g_lock);
    if (__atomic_load_n(&g_hooks_installed, __ATOMIC_ACQUIRE)) {
        os_unfair_lock_unlock(&g_lock);
        return;
    }

    Class clsCB = objc_getClass("MTLIGAccelCommandBuffer");
    if (!clsCB) {
        os_unfair_lock_unlock(&g_lock);
        return;
    }

    Ivar ivRcs = class_getInstanceVariable(clsCB, "_pRenderContextState");
    if (!ivRcs) {
        os_unfair_lock_unlock(&g_lock);
        return;
    }
    g_ivar_renderCtxState = ivar_getOffset(ivRcs);

    Class clsBaseCB = objc_getClass("_MTLCommandBuffer");
    if (clsBaseCB) {
        Ivar ivCur = class_getInstanceVariable(clsBaseCB, "_currentCommandEncoder");
        if (ivCur) g_ivar_currentEncoder = ivar_getOffset(ivCur);
        Ivar ivWake = class_getInstanceVariable(clsBaseCB, "_wakeOnCommit");
        if (ivWake) g_ivar_wakeOnCommit = ivar_getOffset(ivWake);
    }

    g_sel_device              = sel_registerName("device");
    g_sel_commandQueue        = sel_registerName("commandQueue");
    g_sel_commandBuffer       = sel_registerName("commandBuffer");
    g_sel_renderEncWithDesc   = sel_registerName("renderCommandEncoderWithDescriptor:");
    g_sel_endEncoding         = sel_registerName("endEncoding");
    g_sel_syncResource        = sel_registerName("synchronizeResource:");
    g_sel_blitEnc             = sel_registerName("blitCommandEncoder");
    g_sel_compEnc             = sel_registerName("computeCommandEncoder");
    g_sel_colorAttachments    = sel_registerName("colorAttachments");
    g_sel_depthAttachment     = sel_registerName("depthAttachment");
    g_sel_stencilAttachment   = sel_registerName("stencilAttachment");
    g_sel_objAtIdxSub         = sel_registerName("objectAtIndexedSubscript:");
    g_sel_texture             = sel_registerName("texture");
    g_sel_resolveTexture      = sel_registerName("resolveTexture");
    g_sel_storeAction         = sel_registerName("storeAction");
    g_sel_storageMode         = sel_registerName("storageMode");
    g_sel_iosurface           = sel_registerName("iosurface");
    g_sel_addCompletedHandler = sel_registerName("addCompletedHandler:");
    g_sel_status              = sel_registerName("status");
    Method mStatus = class_getInstanceMethod(clsCB, g_sel_status);
    g_imp_cb_status = mStatus ? (StatusIMP)method_getImplementation(mStatus) : NULL;
    Method mAddComp = class_getInstanceMethod(clsCB, g_sel_addCompletedHandler);
    g_imp_cb_addCompletedHandler = mAddComp ? (AddCompletedHandlerIMP)method_getImplementation(mAddComp) : NULL;
    Method mCmdQ = class_getInstanceMethod(clsCB, g_sel_commandQueue);
    g_imp_cb_commandQueue = mCmdQ ? (CommandQueueIMP)method_getImplementation(mCmdQ) : NULL;
    g_cls_cb = clsCB;

    swizzle_direct_or_override(clsCB, g_sel_renderEncWithDesc, (IMP)hook_renderEncDesc, (void **)&g_orig_renderEncDesc);
    swizzle_direct_or_override(clsCB, sel_registerName("parallelRenderCommandEncoderWithDescriptor:"), (IMP)hook_parallelRenderEncDesc, (void **)&g_orig_parallelRenderEncDesc);
    swizzle_direct_or_override(clsCB, g_sel_blitEnc, (IMP)hook_blitEnc, (void **)&g_orig_blitEnc);
    swizzle_direct_or_override(clsCB, sel_registerName("blitCommandEncoderWithDescriptor:"), (IMP)hook_blitEncDesc, (void **)&g_orig_blitEncDesc);
    swizzle_direct_or_override(clsCB, g_sel_compEnc, (IMP)hook_compEnc, (void **)&g_orig_compEnc);
    swizzle_direct_or_override(clsCB, sel_registerName("computeCommandEncoderWithDispatchType:"), (IMP)hook_compEncType, (void **)&g_orig_compEncType);
    swizzle_direct_or_override(clsCB, sel_registerName("computeCommandEncoderWithDescriptor:"), (IMP)hook_compEncDesc, (void **)&g_orig_compEncDesc);
    swizzle_direct_or_override(clsCB, sel_registerName("encodeWaitForEvent:value:"), (IMP)hook_cb_waitEvent, (void **)&g_orig_cb_waitEvent);
    swizzle_direct_or_override(clsCB, sel_registerName("encodeWaitForEvent:value:timeout:"), (IMP)hook_cb_waitEventTo, (void **)&g_orig_cb_waitEventTo);
    swizzle_direct_or_override(clsCB, sel_registerName("encodeSignalEvent:value:"), (IMP)hook_encodeSignalEvent, (void **)&g_orig_encodeSignalEvent);
    swizzle_direct_or_override(clsCB, sel_registerName("presentDrawable:"), (IMP)hook_presentDrawable, (void **)&g_orig_presentDrawable);
    swizzle_direct_or_override(clsCB, sel_registerName("presentDrawable:atTime:"), (IMP)hook_presentDrawableAtTime, (void **)&g_orig_presentDrawableAtTime);
    swizzle_direct_or_override(clsCB, sel_registerName("presentDrawable:afterMinimumDuration:"), (IMP)hook_presentDrawableMinDur, (void **)&g_orig_presentDrawableMinDur);
    swizzle_direct_or_override(clsCB, sel_registerName("commit"), (IMP)hook_cb_commit, (void **)&g_orig_cb_commit);
    swizzle_direct_or_override(clsCB, sel_registerName("enqueue"), (IMP)hook_cb_enqueue, (void **)&g_orig_cb_enqueue);
    swizzle_direct_or_override(clsCB, sel_registerName("commitAndWaitUntilSubmitted"), (IMP)hook_cb_commitAndWait, (void **)&g_orig_cb_commitAndWait);
    swizzle_direct_or_override(clsCB, sel_registerName("commitAndWaitUntilSubmittedWithDeadline:"), (IMP)hook_cb_commitAndWaitDeadline, (void **)&g_orig_cb_commitAndWaitDeadline);
    swizzle_direct_or_override(clsCB, sel_registerName("dealloc"), (IMP)hook_cb_dealloc, (void **)&g_orig_cb_dealloc);

    Class clsQ = objc_getClass("MTLIOAccelCommandQueue");
    if (clsQ) {
        swizzle_direct_or_override(clsQ, sel_registerName("dealloc"), (IMP)hook_q_dealloc, (void **)&g_orig_q_dealloc);
    }

    Class clsBlit = objc_getClass("MTLIGAccelBlitCommandEncoder");
    if (!clsBlit) clsBlit = objc_getClass("MTLIOAccelBlitCommandEncoder");
    if (clsBlit) {
        swizzle_direct_or_override(clsBlit, g_sel_syncResource, (IMP)hook_blit_syncResource, (void **)&g_orig_blit_syncResource);
    }

    __atomic_store_n(&g_hooks_installed, 1, __ATOMIC_RELEASE);
    os_unfair_lock_unlock(&g_lock);

    if (!g_oslog) {
        g_oslog = os_log_create("org.local.asus.v9mtlinitfix", "initfix");
    }
    if (__atomic_load_n(&g_log_enabled, __ATOMIC_RELAXED)) {
        fprintf(stderr, "[v9mtlinitfix %s:%s pid=%d] installed hooks (rcsOff=%td curEncOff=%td wakeOff=%td rend=%p blit=%p comp=%p sig=%p sync=%p commit=%p)\n",
                V9MTL_VERSION_STR, getprogname() ? getprogname() : "?", (int)getpid(),
                g_ivar_renderCtxState, g_ivar_currentEncoder, g_ivar_wakeOnCommit,
                (void *)g_orig_renderEncDesc, (void *)g_orig_blitEnc, (void *)g_orig_compEnc,
                (void *)g_orig_encodeSignalEvent, (void *)g_orig_blit_syncResource, (void *)g_orig_cb_commit);
    }
}

static id hook_q_init(id self, SEL _cmd, id dev, id desc) {
    if (__builtin_expect(!__atomic_load_n(&g_hooks_installed, __ATOMIC_ACQUIRE), 0)) {
        try_install_hooks();
    }
    return g_orig_q_init(self, _cmd, dev, desc);
}

// --- v2 OnDeviceModelService GPU shield ---

static id hook_odm_nil0(id self, SEL _cmd) {
    (void)self; (void)_cmd;
    return nil;
}

static id hook_odm_nil1_uint(id self, SEL _cmd, NSUInteger arg) {
    (void)self; (void)_cmd; (void)arg;
    return nil;
}

static id hook_odm_nil1_obj(id self, SEL _cmd, id arg) {
    (void)self; (void)_cmd; (void)arg;
    return nil;
}

static bool is_on_device_model_service_process(void) {
    if (getenv("V9MTL_ALLOW_ODM") != NULL ||
        access("/tmp/v9mtl-allow-odm", F_OK) == 0 ||
        access("/Library/GPUBundles/v9mtl-allow-odm", F_OK) == 0) {
        return false;
    }
    int *pargc = _NSGetArgc();
    char ***pargv = _NSGetArgv();
    if (!pargc || !pargv || !*pargv) return false;
    int argc = *pargc;
    char **argv = *pargv;
    for (int i = 1; i < argc; i++) {
        if (argv[i] && strstr(argv[i], "on_device_model.mojom.OnDeviceModelService") != NULL) {
            return true;
        }
    }
    return false;
}

typedef id (*DevInitPortIMP)(id, SEL, uint32_t);
static DevInitPortIMP g_orig_dev_initPort = NULL;

static void swizzle_odm_device_class(Class cls) {
    if (!cls) return;
    void *dummyOrig = NULL;
    swizzle_direct_or_override(cls, sel_registerName("newCommandQueue"), (IMP)hook_odm_nil0, &dummyOrig);
    swizzle_direct_or_override(cls, sel_registerName("newCommandQueueWithMaxCommandBufferCount:"), (IMP)hook_odm_nil1_uint, &dummyOrig);
    swizzle_direct_or_override(cls, sel_registerName("newCommandQueueWithDescriptor:"), (IMP)hook_odm_nil1_obj, &dummyOrig);
}

static id hook_odm_dev_initPort(id self, SEL _cmd, uint32_t port) {
    id res = g_orig_dev_initPort(self, _cmd, port);
    if (res) {
        swizzle_odm_device_class(object_getClass(res));
    }
    return res;
}

static void install_odm_gpu_shield(void) {
    Class clsIGDev = objc_getClass("MTLIGAccelDevice");
    Class clsBaseDev = objc_getClass("MTLIOAccelDevice");
    if (!clsIGDev && !clsBaseDev) return; // R2-P1-M3: retry when Metal classes load
    if (__atomic_exchange_n(&g_odm_blocked, 1, __ATOMIC_ACQ_REL)) return;
    swizzle_odm_device_class(clsIGDev);
    swizzle_odm_device_class(clsBaseDev);
    if (clsBaseDev) {
        swizzle_direct_or_override(clsBaseDev, sel_registerName("initWithAcceleratorPort:"), (IMP)hook_odm_dev_initPort, (void **)&g_orig_dev_initPort);
    }
    if (!g_oslog) g_oslog = os_log_create("org.local.asus.v9mtlinitfix", "initfix");
    os_log(g_oslog, "v9mtlinitfix %{public}s: blocked Metal newCommandQueue for OnDeviceModelService pid=%d", V9MTL_VERSION_STR, (int)getpid());
    if (__atomic_load_n(&g_log_enabled, __ATOMIC_RELAXED)) {
        fprintf(stderr, "[v9mtlinitfix %s:%s pid=%d] OnDeviceModelService GPU shield ACTIVE (newCommandQueue -> nil)\n",
                V9MTL_VERSION_STR, getprogname() ? getprogname() : "?", (int)getpid());
    }
}

__attribute__((visibility("default")))
void v9mtlinitfix_ensure_installed(void) {
    if (is_disabled_env()) return;
    const char *prog = effective_progname();
    if (is_denied_process(prog)) return;

    if (getenv("V9MTL_INITFIX_LOG") || access("/tmp/v9mtl-initfix-debug", F_OK) == 0) {
        g_log_enabled = 1;
    }
    if (is_on_device_model_service_process()) {
        install_odm_gpu_shield();
        return;
    }
    try_install_hooks();
    if (!__atomic_load_n(&g_hooks_installed, __ATOMIC_ACQUIRE)) {
        Class clsQ = objc_getClass("MTLIOAccelCommandQueue");
        if (clsQ && !__atomic_load_n(&g_orig_q_init, __ATOMIC_ACQUIRE)) {
            swizzle_direct_or_override(clsQ, sel_registerName("initWithDevice:descriptor:"), (IMP)hook_q_init, (void **)&g_orig_q_init);
        }
    }
}

__attribute__((constructor))
static void v9mtlinitfix_ctor(void) {
    v9mtlinitfix_ensure_installed();
}

__attribute__((visibility("default")))
void v9mtlinitfix_get_tracking_stats(uint64_t *cbs,uint64_t *submits,uint64_t *oom,uint64_t *timeouts) {
    uint64_t a=0,b=0;
    os_unfair_lock_lock(&g_eng_lock);
    for(CbTrackNode *n=g_cb_nodes;n;n=n->next) a++;
    for(QueueInflightNode *n=g_q_nodes;n;n=n->next) b++;
    os_unfair_lock_unlock(&g_eng_lock);
    if(cbs)*cbs=a; if(submits)*submits=b;
    if(oom)*oom=__atomic_load_n(&g_stat_alloc_failures,__ATOMIC_RELAXED);
    if(timeouts)*timeouts=__atomic_load_n(&g_stat_split_timeouts,__ATOMIC_RELAXED);
}

// Depth compatibility module: UUID-guarded allocation and mixed-clear adaptation.
#define V9DEPTH_ENTER_PREINIT() const int _v9d_prev_preinit = t_in_preinit; t_in_preinit = 1;
#define V9DEPTH_EXIT_PREINIT() t_in_preinit = _v9d_prev_preinit;
#define V9DEPTH_FAST_DISABLED() v9mtl_depth_disabled_fast()
#define V9DEPTH_PARENT_DISABLED() (is_disabled_env() || is_denied_process(effective_progname()) || is_on_device_model_service_process())
#include "v9depthfix.m"

__attribute__((visibility("default")))
void v9mtlinitfix_get_failure_stats(uint64_t *encoder,uint64_t *resource) {
    if(encoder)*encoder=__atomic_load_n(&g_stat_sync_encoder_failures,__ATOMIC_RELAXED);
    if(resource)*resource=__atomic_load_n(&g_stat_sync_resource_failures,__ATOMIC_RELAXED);
}

__attribute__((visibility("default")))
void v9mtlinitfix_get_dependency_stats(uint64_t *skips,uint64_t *handoffs){
    if(skips)*skips=__atomic_load_n(&g_stat_dependency_skips,__ATOMIC_RELAXED);
    if(handoffs)*handoffs=__atomic_load_n(&g_stat_submit_handoffs,__ATOMIC_RELAXED);
}

__attribute__((visibility("default")))
void v9mtlinitfix_get_dependency_flush_stats(uint64_t *ok,uint64_t *failed){
    if(ok)*ok=__atomic_load_n(&g_stat_dependency_drains,__ATOMIC_RELAXED);
    if(failed)*failed=__atomic_load_n(&g_stat_dependency_drain_failures,__ATOMIC_RELAXED);
}

__attribute__((visibility("default")))
void v9mtlinitfix_get_v49_stats(uint64_t *already_synced_skips, uint64_t *dep_throttled,
                                uint64_t *crit_bypass, uint64_t *mq_pace_waits, uint64_t *mq_pace_timeouts) {
    if (already_synced_skips) *already_synced_skips = __atomic_load_n(&g_stat_already_synced_skips, __ATOMIC_RELAXED);
    if (dep_throttled)        *dep_throttled        = __atomic_load_n(&g_stat_dep_drain_throttled, __ATOMIC_RELAXED);
    if (crit_bypass)          *crit_bypass          = __atomic_load_n(&g_stat_critical_sync_bypasses, __ATOMIC_RELAXED);
    if (mq_pace_waits)        *mq_pace_waits        = __atomic_load_n(&g_stat_mq_pace_waits, __ATOMIC_RELAXED);
    if (mq_pace_timeouts)     *mq_pace_timeouts     = __atomic_load_n(&g_stat_mq_pace_timeouts, __ATOMIC_RELAXED);
}

__attribute__((visibility("default")))
void v9mtlinitfix_get_v410_stats(uint64_t *partial_sync_retained) {
    if (partial_sync_retained) *partial_sync_retained = __atomic_load_n(&g_stat_partial_sync_retained, __ATOMIC_RELAXED);
}

__attribute__((visibility("default")))
void v9mtlinitfix_get_v411_stats(uint64_t *overflow_retained, uint64_t *spurious_wakes_avoided) {
    if (overflow_retained)     *overflow_retained     = __atomic_load_n(&g_stat_overflow_managed_retained, __ATOMIC_RELAXED);
    if (spurious_wakes_avoided) *spurious_wakes_avoided = __atomic_load_n(&g_stat_spurious_wakes_avoided, __ATOMIC_RELAXED);
}

__attribute__((visibility("default")))
void v9mtlinitfix_get_v413_stats(uint64_t *mq_backoffs, uint64_t *mq_wait_ns_max,
                                 uint64_t *sync_drains_crit, uint64_t *sync_drains_noncrit,
                                 uint64_t *sync_throttled_noncrit, uint64_t *sync_throttled_crit,
                                 uint64_t *sync_fallback_crit) {
    if (mq_backoffs)           *mq_backoffs           = __atomic_load_n(&g_stat_mq_pace_backoffs, __ATOMIC_RELAXED);
    if (mq_wait_ns_max)        *mq_wait_ns_max        = __atomic_load_n(&g_stat_mq_pace_wait_ns_max, __ATOMIC_RELAXED);
    if (sync_drains_crit)      *sync_drains_crit      = __atomic_load_n(&g_stat_sync_drains_critical, __ATOMIC_RELAXED);
    if (sync_drains_noncrit)   *sync_drains_noncrit   = __atomic_load_n(&g_stat_sync_drains_noncritical, __ATOMIC_RELAXED);
    if (sync_throttled_noncrit)*sync_throttled_noncrit= __atomic_load_n(&g_stat_sync_throttled_noncritical, __ATOMIC_RELAXED);
    if (sync_throttled_crit)   *sync_throttled_crit   = __atomic_load_n(&g_stat_sync_throttled_critical, __ATOMIC_RELAXED);
    if (sync_fallback_crit)    *sync_fallback_crit    = __atomic_load_n(&g_stat_sync_fallback_critical, __ATOMIC_RELAXED);
}

__attribute__((visibility("default")))
void v9mtlinitfix_get_v414_stats(uint64_t *synctex_drains, uint64_t *mq_completed_wakes) {
    if (synctex_drains)     *synctex_drains     = __atomic_load_n(&g_stat_synctex_drains, __ATOMIC_RELAXED);
    if (mq_completed_wakes) *mq_completed_wakes = __atomic_load_n(&g_stat_mq_pace_completed_wakes, __ATOMIC_RELAXED);
}

__attribute__((visibility("default")))
void v9mtlinitfix_get_v416_stats(uint64_t *normal_sync_ok, uint64_t *noncrit_throttled,
                                 uint64_t *crit_bypass_ok, uint64_t *crit_fallback_ok,
                                 uint64_t *sync_failed, uint64_t *normal_sync_ns,
                                 uint64_t *crit_fallback_ns) {
    if (normal_sync_ok)    *normal_sync_ok    = __atomic_load_n(&g_stat_v416_normal_sync_ok, __ATOMIC_RELAXED);
    if (noncrit_throttled) *noncrit_throttled = __atomic_load_n(&g_stat_v416_noncrit_throttled, __ATOMIC_RELAXED);
    if (crit_bypass_ok)    *crit_bypass_ok    = __atomic_load_n(&g_stat_v416_crit_bypass_ok, __ATOMIC_RELAXED);
    if (crit_fallback_ok)  *crit_fallback_ok  = __atomic_load_n(&g_stat_v416_crit_fallback_ok, __ATOMIC_RELAXED);
    if (sync_failed)       *sync_failed       = __atomic_load_n(&g_stat_v416_sync_failed, __ATOMIC_RELAXED);
    if (normal_sync_ns)    *normal_sync_ns    = __atomic_load_n(&g_stat_v416_normal_sync_ns, __ATOMIC_RELAXED);
    if (crit_fallback_ns)  *crit_fallback_ns  = __atomic_load_n(&g_stat_v416_crit_fallback_ns, __ATOMIC_RELAXED);
}

__attribute__((visibility("default")))
void v9mtl_get_v417_sync_stats(uint64_t *normal_ok, uint64_t *normal_ns,
                               uint64_t *crit_bypass_ok, uint64_t *crit_bypass_ns,
                               uint64_t *crit_fallback_ok, uint64_t *crit_fallback_ns,
                               uint64_t *noncrit_throttled, uint64_t *sync_failed) {
    if (normal_ok)         *normal_ok         = __atomic_load_n(&g_stat_v416_normal_sync_ok, __ATOMIC_RELAXED);
    if (normal_ns)         *normal_ns         = __atomic_load_n(&g_stat_v416_normal_sync_ns, __ATOMIC_RELAXED);
    if (crit_bypass_ok)    *crit_bypass_ok    = __atomic_load_n(&g_stat_v416_crit_bypass_ok, __ATOMIC_RELAXED);
    if (crit_bypass_ns)    *crit_bypass_ns    = __atomic_load_n(&g_stat_v417_crit_bypass_ns, __ATOMIC_RELAXED);
    if (crit_fallback_ok)  *crit_fallback_ok  = __atomic_load_n(&g_stat_v416_crit_fallback_ok, __ATOMIC_RELAXED);
    if (crit_fallback_ns)  *crit_fallback_ns  = __atomic_load_n(&g_stat_v416_crit_fallback_ns, __ATOMIC_RELAXED);
    if (noncrit_throttled) *noncrit_throttled = __atomic_load_n(&g_stat_v416_noncrit_throttled, __ATOMIC_RELAXED);
    if (sync_failed)       *sync_failed       = __atomic_load_n(&g_stat_v416_sync_failed, __ATOMIC_RELAXED);
}

__attribute__((visibility("default")))
int v9mtlinitfix_is_internal_sync_surface(uint32_t sid) {
    if (sid == 0) return 0;
    for (int i = 0; i < MAX_CACHED_DEVICES; i++) {
        if (__atomic_load_n(&g_internal_sync_sids[i], __ATOMIC_ACQUIRE) == sid) return 1;
    }
    return 0;
}

__attribute__((visibility("default")))
void v9mtlinitfix_get_transition_fail_stats(uint64_t *compute_aborts, uint64_t *fallback_ok) {
    if (compute_aborts) *compute_aborts = __atomic_load_n(&g_stat_compute_enc_aborted_on_sync_fail, __ATOMIC_RELAXED);
    if (fallback_ok)    *fallback_ok    = __atomic_load_n(&g_stat_transition_fallback_ok, __ATOMIC_RELAXED);
}

/*
 * v9av1_autoload_v6.c (v6.3) - Safe in-process registrar (v6.2 + thread-safe path & bounds checks):
 *   Retains exact ABI (v9av1_autoload_version() == 6, v9av1_ensure_registered()), keeps
 *   loginwindow excluded from libv9mtlinitfix / AV1 / encoders, allows load_hdr10_sync() in
 *   loginwindow, and retries AV1/H.264/HEVC VideoToolbox registration on subsequent
 *   v9av1_ensure_registered() calls if VideoToolbox symbols were not yet visible at ctor time.
 *   Note: WindowServer still loads libv9hdr10sync.dylib in compositor-minimal profile
 *   (texture/event/commit/dealloc hooks); it skips RenderBox/CALayer/present hooks.
 *   hdr10sync resolves libv9mtlinitfix.dylib via dlopen(..., RTLD_NOLOAD) so RTLD_LOCAL stays intact.
 */
#include <dlfcn.h>
#include <limits.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

static pthread_once_t g_base_once = PTHREAD_ONCE_INIT;
static pthread_mutex_t g_vt_mtx = PTHREAD_MUTEX_INITIALIZER;
static char g_autoload_dir[PATH_MAX];
static int g_dir_ready = 0;
static int g_av1_reg_state = 0;   // 0=pending, 1=done, 2=disabled/permanent
static int g_h264_reg_state = 0;
static int g_hevc_reg_state = 0;

__attribute__((visibility("default")))
int v9av1_autoload_version(void) { return 6; }

static int v9_env_true(const char *name) {
    const char *v = getenv(name);
    if (!v || v[0] == '\0' || (v[0] == '0' && v[1] == '\0')) return 0;
    return 1;
}

static int is_common_denied_process(const char *prog) {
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
}

static int is_hdr10_sync_allowed_loginwindow(const char *prog) {
    if (!prog || strcmp(prog, "loginwindow") != 0) return 0;
    if (v9_env_true("V9HDR10_LOGINWINDOW_DISABLE") ||
        access("/tmp/v9hdr10-loginwindow-disable", F_OK) == 0 ||
        access("/Library/GPUBundles/v9hdr10-loginwindow-disable", F_OK) == 0) {
        return 0;
    }
    return 1;
}

static int join_path(char *out, size_t out_sz, const char *dir, const char *name) {
    if (!out || out_sz == 0 || !dir || !name) return -1;
    int n = snprintf(out, out_sz, "%s/%s", dir, name);
    return (n < 0 || (size_t)n >= out_sz) ? -1 : 0;
}

static void load_hdr10_sync(const char *dir, const char *prog) {
    if (!v9_env_true("V9HDR10_V46_FORCE") && !v9_env_true("V9HDR10_SYNC_FORCE")) {
        if (v9_env_true("V9HDR10_SYNC_DISABLE") ||
            access("/tmp/hdr10-sync-disable", F_OK) == 0 ||
            access("/Library/GPUBundles/hdr10-sync-disable", F_OK) == 0) {
            return;
        }
    }
    if (is_common_denied_process(prog) && !is_hdr10_sync_allowed_loginwindow(prog)) return;
    char p[PATH_MAX];
    if (join_path(p, sizeof(p), dir, "libv9hdr10sync.dylib") != 0) return;
    if (access(p, R_OK) != 0) return;
    void *h = dlopen(p, RTLD_NOW | RTLD_LOCAL);
    if (!h) return;
    void (*fn)(void) = (void (*)(void))dlsym(h, "v9hdr10sync_ensure_installed");
    if (fn) fn();
}

static void load_mtl_initfix(const char *dir, const char *prog) {
    if (!(v9_env_true("V9MTL_V411_FORCE") || v9_env_true("V9MTL_INITFIX_FORCE"))) {
        if (v9_env_true("V9MTL_INITFIX_DISABLE") ||
            access("/tmp/v9mtl-initfix-disable", F_OK) == 0 ||
            access("/Library/GPUBundles/v9mtl-initfix-disable", F_OK) == 0) {
            return;
        }
    }
    if (prog && strcmp(prog, "WindowServer") == 0) return;
    if (is_common_denied_process(prog)) return;
    char p[PATH_MAX];
    if (join_path(p, sizeof(p), dir, "libv9mtlinitfix.dylib") != 0) return;
    if (access(p, R_OK) != 0) return;
    void *h = dlopen(p, RTLD_NOW | RTLD_LOCAL);
    if (!h) return;
    void (*fn)(void) = (void (*)(void))dlsym(h, "v9mtlinitfix_ensure_installed");
    if (fn) fn();
}

static int register_av1_vt(const char *dir, const char *prog) {
    if (v9_env_true("V9AV1_DISABLE") ||
        access("/tmp/v9av1-disable", F_OK) == 0 ||
        access("/Library/GPUBundles/v9av1-disable", F_OK) == 0) {
        return 2;
    }
    if (prog && strcmp(prog, "WindowServer") == 0) return 2;
    if (is_common_denied_process(prog)) return 2;
    if (!dlsym(RTLD_DEFAULT, "VTRegisterVideoDecoderWithInfo")) return 0; // retryable

    char vk_path[PATH_MAX], ix_path[PATH_MAX];
    int ok = (join_path(vk_path, sizeof(vk_path), dir, "libv9vulkan_av1.dylib") == 0 &&
              join_path(ix_path, sizeof(ix_path), dir, "libixdec_10bit.dylib") == 0);
    const char *dir_use = dir;
    if (!ok || access(vk_path, R_OK) != 0 || access(ix_path, R_OK) != 0) {
        dir_use = "/Library/GPUBundles/V9AV1";
        if (join_path(vk_path, sizeof(vk_path), dir_use, "libv9vulkan_av1.dylib") != 0 ||
            join_path(ix_path, sizeof(ix_path), dir_use, "libixdec_10bit.dylib") != 0) {
            return 2;
        }
    }

    void *vk_h = dlopen(vk_path, RTLD_NOW | RTLD_LOCAL);
    if (!vk_h) return 2;
    void *gipa = dlsym(vk_h, "vkGetInstanceProcAddr");
    if (!gipa) return 2;
    void *ix_h = dlopen(ix_path, RTLD_NOW | RTLD_LOCAL);
    if (!ix_h) return 2;
    int (*reg)(void *, int) = (int (*)(void *, int))dlsym(ix_h, "IXDec_Register");
    if (!reg) return 2;
    int n = reg(gipa, 1000);
    if (v9_env_true("V9AV1_LOG")) {
        fprintf(stderr, "[v9av1-v6.4:%s pid=%d] registered %d codec(s)\n", prog ? prog : "?", (int)getpid(), n);
    }
    return 1;
}

static int register_h264_enc_vt(const char *dir, const char *prog) {
    if (v9_env_true("V9H264ENC_DISABLE") ||
        access("/tmp/v9h264enc-disable", F_OK) == 0 ||
        access("/Library/GPUBundles/v9h264enc-disable", F_OK) == 0) return 2;
    if (prog && strcmp(prog, "WindowServer") == 0) return 2;
    if (is_common_denied_process(prog)) return 2;
    if (!dlsym(RTLD_DEFAULT, "VTRegisterVideoEncoderWithInfo")) return 0; // retryable
    char p[PATH_MAX];
    if (join_path(p, sizeof(p), dir, "libv9h264enc.dylib") != 0) return 2;
    if (access(p, R_OK) != 0) return 2;
    void *h = dlopen(p, RTLD_NOW | RTLD_LOCAL);
    if (!h) return 2;
    int (*reg)(int) = (int (*)(int))dlsym(h, "V9H264VT_Register");
    if (!reg) return 2;
    (void)reg(1000);
    return 1;
}

static int register_hevc_enc_vt(const char *dir, const char *prog) {
    if (v9_env_true("V9HEVCENC_DISABLE") ||
        access("/tmp/v9hevcenc-disable", F_OK) == 0 ||
        access("/Library/GPUBundles/v9hevcenc-disable", F_OK) == 0) return 2;
    if (prog && strcmp(prog, "WindowServer") == 0) return 2;
    if (is_common_denied_process(prog)) return 2;
    if (!dlsym(RTLD_DEFAULT, "VTRegisterVideoEncoderWithInfo")) return 0; // retryable
    char p[PATH_MAX];
    if (join_path(p, sizeof(p), dir, "libv9hevcenc.dylib") != 0) return 2;
    if (access(p, R_OK) != 0) return 2;
    void *h = dlopen(p, RTLD_NOW | RTLD_LOCAL);
    if (!h) return 2;
    int (*reg)(int) = (int (*)(int))dlsym(h, "V9HEVCVT_Register");
    if (!reg) return 2;
    (void)reg(1000);
    return 1;
}

static void v9av1_init_base_once(void) {
    if (v9_env_true("V9AV1_AUTOLOAD_DISABLE") && !v9_env_true("V9AV1_AUTOLOAD_V6_FORCE")) return;
    const char *prog = getprogname();
    Dl_info dli;
    memset(&dli, 0, sizeof(dli));
    if (!dladdr((void *)v9av1_init_base_once, &dli) || !dli.dli_fname) return;
    const char *slash = strrchr(dli.dli_fname, '/');
    size_t dir_len;
    if (!slash) {
        dir_len = 1;
        g_autoload_dir[0] = '.';
        g_autoload_dir[1] = '\0';
    } else if (slash == dli.dli_fname) {
        dir_len = 1;
        g_autoload_dir[0] = '/';
        g_autoload_dir[1] = '\0';
    } else {
        dir_len = (size_t)(slash - dli.dli_fname);
        if (dir_len >= sizeof(g_autoload_dir)) return;
        memcpy(g_autoload_dir, dli.dli_fname, dir_len);
        g_autoload_dir[dir_len] = '\0';
    }
    (void)dir_len;
    __atomic_store_n(&g_dir_ready, 1, __ATOMIC_RELEASE);

    load_hdr10_sync(g_autoload_dir, prog);
    load_mtl_initfix(g_autoload_dir, prog);
}

static void v9av1_try_register_vt(void) {
    if (!__atomic_load_n(&g_dir_ready, __ATOMIC_ACQUIRE)) return;
    if (__atomic_load_n(&g_av1_reg_state, __ATOMIC_ACQUIRE) != 0 &&
        __atomic_load_n(&g_h264_reg_state, __ATOMIC_ACQUIRE) != 0 &&
        __atomic_load_n(&g_hevc_reg_state, __ATOMIC_ACQUIRE) != 0) {
        return;
    }
    const char *prog = getprogname();
    pthread_mutex_lock(&g_vt_mtx);
    if (g_av1_reg_state == 0) {
        __atomic_store_n(&g_av1_reg_state, register_av1_vt(g_autoload_dir, prog), __ATOMIC_RELEASE);
    }
    if (g_h264_reg_state == 0) {
        __atomic_store_n(&g_h264_reg_state, register_h264_enc_vt(g_autoload_dir, prog), __ATOMIC_RELEASE);
    }
    if (g_hevc_reg_state == 0) {
        __atomic_store_n(&g_hevc_reg_state, register_hevc_enc_vt(g_autoload_dir, prog), __ATOMIC_RELEASE);
    }
    pthread_mutex_unlock(&g_vt_mtx);
}

__attribute__((visibility("default")))
void v9av1_ensure_registered(void) {
    pthread_once(&g_base_once, v9av1_init_base_once);
    v9av1_try_register_vt();
}

__attribute__((constructor))
static void v9av1_ctor(void) {
    v9av1_ensure_registered();
}

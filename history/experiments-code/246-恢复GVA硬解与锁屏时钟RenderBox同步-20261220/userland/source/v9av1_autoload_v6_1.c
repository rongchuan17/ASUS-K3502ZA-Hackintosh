/*
 * v9av1_autoload_v6.c (v6.1) - Safe in-process registrar (v6 + loginwindow hdr10sync allow):
 *   Retains all v6 hooks/encoders/decoders and exact ABI (v9av1_autoload_version() == 6,
 *   v9av1_ensure_registered()), keeps loginwindow excluded from libv9mtlinitfix / AV1 / encoders,
 *   and allows load_hdr10_sync() in loginwindow so macOS 26 Liquid Glass RenderBox ('l10r')
 *   IOSurface commits synchronize before WindowServer compositing.
 *   Emergency kill-switch for loginwindow only: V9HDR10_LOGINWINDOW_DISABLE or
 *   /tmp/v9hdr10-loginwindow-disable or /Library/GPUBundles/v9hdr10-loginwindow-disable.
 */
#include <dlfcn.h>
#include <libgen.h>
#include <limits.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

static pthread_once_t g_once = PTHREAD_ONCE_INIT;

__attribute__((visibility("default")))
int v9av1_autoload_version(void) { return 6; }

static int is_common_denied_process(const char *prog) {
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
}

static int is_hdr10_sync_allowed_loginwindow(const char *prog) {
    if (!prog || strcmp(prog, "loginwindow") != 0) return 0;
    if (getenv("V9HDR10_LOGINWINDOW_DISABLE") ||
        access("/tmp/v9hdr10-loginwindow-disable", F_OK) == 0 ||
        access("/Library/GPUBundles/v9hdr10-loginwindow-disable", F_OK) == 0) {
        return 0;
    }
    return 1;
}

static void load_hdr10_sync(const char *dir, const char *prog) {
    if (!getenv("V9HDR10_V46_FORCE") && !getenv("V9HDR10_SYNC_FORCE")) {
        if (getenv("V9HDR10_SYNC_DISABLE") ||
            access("/tmp/hdr10-sync-disable", F_OK) == 0 ||
            access("/Library/GPUBundles/hdr10-sync-disable", F_OK) == 0) {
            return;
        }
    }
    if (is_common_denied_process(prog) && !is_hdr10_sync_allowed_loginwindow(prog)) return;
    char p[PATH_MAX];
    snprintf(p, sizeof(p), "%s/libv9hdr10sync.dylib", dir);
    if (access(p, R_OK) != 0) return;
    void *h = dlopen(p, RTLD_NOW | RTLD_LOCAL);
    if (!h) return;
    void (*fn)(void) = (void (*)(void))dlsym(h, "v9hdr10sync_ensure_installed");
    if (fn) fn();
}

static void load_mtl_initfix(const char *dir, const char *prog) {
    if (!getenv("V9MTL_V411_FORCE")) {
        if (getenv("V9MTL_INITFIX_DISABLE") ||
            access("/tmp/v9mtl-initfix-disable", F_OK) == 0 ||
            access("/Library/GPUBundles/v9mtl-initfix-disable", F_OK) == 0) {
            return;
        }
    }
    if (prog && strcmp(prog, "WindowServer") == 0) return;
    if (is_common_denied_process(prog)) return;
    char p[PATH_MAX];
    snprintf(p, sizeof(p), "%s/libv9mtlinitfix.dylib", dir);
    if (access(p, R_OK) != 0) return;
    void *h = dlopen(p, RTLD_NOW | RTLD_LOCAL);
    if (!h) return;
    void (*fn)(void) = (void (*)(void))dlsym(h, "v9mtlinitfix_ensure_installed");
    if (fn) fn();
}

static void register_av1_vt(const char *dir, const char *prog) {
    if (getenv("V9AV1_DISABLE") ||
        access("/tmp/v9av1-disable", F_OK) == 0 ||
        access("/Library/GPUBundles/v9av1-disable", F_OK) == 0) {
        return;
    }
    if (prog && strcmp(prog, "WindowServer") == 0) return;
    if (is_common_denied_process(prog)) return;
    if (!dlsym(RTLD_DEFAULT, "VTRegisterVideoDecoderWithInfo")) return;

    char vk_path[PATH_MAX], ix_path[PATH_MAX];
    snprintf(vk_path, sizeof(vk_path), "%s/libv9vulkan_av1.dylib", dir);
    snprintf(ix_path, sizeof(ix_path), "%s/libixdec_10bit.dylib", dir);
    const char *dir_use = dir;
    if (access(vk_path, R_OK) != 0 || access(ix_path, R_OK) != 0) {
        dir_use = "/Library/GPUBundles/V9AV1";
        snprintf(vk_path, sizeof(vk_path), "%s/libv9vulkan_av1.dylib", dir_use);
        snprintf(ix_path, sizeof(ix_path), "%s/libixdec_10bit.dylib", dir_use);
    }

    void *vk_h = dlopen(vk_path, RTLD_NOW | RTLD_LOCAL);
    if (!vk_h) return;
    void *gipa = dlsym(vk_h, "vkGetInstanceProcAddr");
    if (!gipa) return;
    void *ix_h = dlopen(ix_path, RTLD_NOW | RTLD_LOCAL);
    if (!ix_h) return;
    int (*reg)(void *, int) = (int (*)(void *, int))dlsym(ix_h, "IXDec_Register");
    if (!reg) return;
    int n = reg(gipa, 1000);
    if (getenv("V9AV1_LOG")) {
        fprintf(stderr, "[v9av1-v6:%s pid=%d] registered %d codec(s)\n", prog ? prog : "?", (int)getpid(), n);
    }
}

static void register_h264_enc_vt(const char *dir, const char *prog) {
    if (getenv("V9H264ENC_DISABLE") ||
        access("/tmp/v9h264enc-disable", F_OK) == 0 ||
        access("/Library/GPUBundles/v9h264enc-disable", F_OK) == 0) return;
    if (prog && strcmp(prog, "WindowServer") == 0) return;
    if (is_common_denied_process(prog)) return;
    if (!dlsym(RTLD_DEFAULT, "VTRegisterVideoEncoderWithInfo")) return;
    char p[PATH_MAX];
    snprintf(p, sizeof(p), "%s/libv9h264enc.dylib", dir);
    if (access(p, R_OK) != 0) return;
    void *h = dlopen(p, RTLD_NOW | RTLD_LOCAL);
    if (!h) return;
    int (*reg)(int) = (int (*)(int))dlsym(h, "V9H264VT_Register");
    if (reg) (void)reg(1000);
}

static void register_hevc_enc_vt(const char *dir, const char *prog) {
    if (getenv("V9HEVCENC_DISABLE") ||
        access("/tmp/v9hevcenc-disable", F_OK) == 0 ||
        access("/Library/GPUBundles/v9hevcenc-disable", F_OK) == 0) return;
    if (prog && strcmp(prog, "WindowServer") == 0) return;
    if (is_common_denied_process(prog)) return;
    if (!dlsym(RTLD_DEFAULT, "VTRegisterVideoEncoderWithInfo")) return;
    char p[PATH_MAX];
    snprintf(p, sizeof(p), "%s/libv9hevcenc.dylib", dir);
    if (access(p, R_OK) != 0) return;
    void *h = dlopen(p, RTLD_NOW | RTLD_LOCAL);
    if (!h) return;
    int (*reg)(int) = (int (*)(int))dlsym(h, "V9HEVCVT_Register");
    if (reg) (void)reg(1000);
}

static void v9av1_register_once(void) {
    if (getenv("V9AV1_AUTOLOAD_DISABLE") && !getenv("V9AV1_AUTOLOAD_V6_FORCE")) return;
    const char *prog = getprogname();
    Dl_info dli;
    memset(&dli, 0, sizeof(dli));
    if (!dladdr((void *)v9av1_register_once, &dli) || !dli.dli_fname) return;
    char dir_buf[PATH_MAX];
    strncpy(dir_buf, dli.dli_fname, sizeof(dir_buf) - 1);
    dir_buf[sizeof(dir_buf) - 1] = '\0';
    const char *dir = dirname(dir_buf);

    load_hdr10_sync(dir, prog);
    load_mtl_initfix(dir, prog);
    register_av1_vt(dir, prog);
    register_h264_enc_vt(dir, prog);
    register_hevc_enc_vt(dir, prog);
}

__attribute__((visibility("default")))
void v9av1_ensure_registered(void) {
    pthread_once(&g_once, v9av1_register_once);
}

__attribute__((constructor))
static void v9av1_ctor(void) {
    v9av1_ensure_registered();
}

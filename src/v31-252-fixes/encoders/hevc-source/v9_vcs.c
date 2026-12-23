#include "v9_vcs.h"
#include <CoreFoundation/CoreFoundation.h>
#include <IOKit/IOKitLib.h>
#include <dlfcn.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef void *IOAccelDeviceRef;
typedef void *IOAccelSharedRef;
typedef void *IOAccelContextRef;
typedef void *IOAccelResourceRef;

struct V9VcsCtx {
    pthread_mutex_t lock;
    void *dl;
    io_service_t svc;
    IOAccelDeviceRef dev;
    IOAccelSharedRef shared;
    IOAccelContextRef ctx;
    uint32_t *sb;
    uint64_t sbsz;
    uint32_t next_fence;

    IOAccelDeviceRef (*devCreate)(io_service_t, const char *);
    IOAccelSharedRef (*sharedCreate)(IOAccelDeviceRef);
    IOAccelContextRef (*ctxCreate)(IOAccelSharedRef, uint32_t);
    IOAccelResourceRef (*resCreate)(IOAccelSharedRef, void *, size_t);
    void *(*resGetData)(IOAccelResourceRef);
    uint64_t (*resGetSize)(IOAccelResourceRef);
    void *(*resGetClientShared)(IOAccelResourceRef, void **);
    IOAccelResourceRef (*vcGetBufRes)(IOAccelContextRef, uint32_t);
    int (*vcGetSideband)(IOAccelContextRef, void **, uint64_t *);
    int (*vcGetFence)(IOAccelContextRef, void **, uint64_t *, void **, uint64_t *);
    void (*vcSetUsed)(IOAccelContextRef, uint32_t, uint32_t);
    int (*vcSubmit)(IOAccelContextRef, uint32_t, uint32_t *, uint32_t *);
    int (*vcFinishFence)(IOAccelContextRef, uint32_t);
    void (*resRelease)(IOAccelResourceRef);
    void (*ctxRelease)(IOAccelContextRef);
    void (*sharedRelease)(IOAccelSharedRef);
    void (*devRelease)(IOAccelDeviceRef);
};

V9VcsCtx *v9_vcs_open(void) {
    V9VcsCtx *c = (V9VcsCtx *)calloc(1, sizeof(*c));
    if (!c) return NULL;
    pthread_mutex_init(&c->lock, NULL);

    c->dl = dlopen("/System/Library/PrivateFrameworks/IOAccelerator.framework/IOAccelerator", RTLD_NOW);
    if (!c->dl) { pthread_mutex_destroy(&c->lock); free(c); return NULL; }

#define LOAD(field, name) do { c->field = dlsym(c->dl, name); if (!c->field) { v9_vcs_close(c); return NULL; } } while (0)
    LOAD(devCreate, "IOAccelDeviceCreateWithAPIProperty");
    LOAD(sharedCreate, "IOAccelSharedCreate");
    LOAD(ctxCreate, "IOAccelContextCreate");
    LOAD(resCreate, "IOAccelResourceCreate");
    LOAD(resGetData, "IOAccelResourceGetDataBytes");
    LOAD(resGetSize, "IOAccelResourceGetDataSize");
    LOAD(resGetClientShared, "IOAccelResourceGetClientShared");
    LOAD(vcGetBufRes, "IOAccelVideoContextGetDataBufferResource");
    LOAD(vcGetSideband, "IOAccelVideoContextGetSidebandBuffer");
    LOAD(vcGetFence, "IOAccelVideoContextGetFenceBuffer");
    LOAD(vcSetUsed, "IOAccelVideoContextSetDataBufferClassUsedBytes");
    LOAD(vcSubmit, "IOAccelVideoContextSubmitDataBuffers");
    LOAD(vcFinishFence, "IOAccelVideoContextFinishFenceEvent");
    LOAD(resRelease, "IOAccelResourceRelease");
    c->ctxRelease = dlsym(c->dl, "IOAccelContextRelease");
    if (!c->ctxRelease) c->ctxRelease = dlsym(c->dl, "IOAccelVideoContextRelease");
    LOAD(sharedRelease, "IOAccelSharedRelease");
    LOAD(devRelease, "IOAccelDeviceRelease");
#undef LOAD

    c->svc = IOServiceGetMatchingService(kIOMainPortDefault, IOServiceMatching("IntelAccelerator"));
    if (!c->svc) c->svc = IOServiceGetMatchingService(kIOMainPortDefault, IOServiceMatching("IOAccelerator"));
    if (!c->svc) { v9_vcs_close(c); return NULL; }

    c->dev = c->devCreate(c->svc, "GVA");
    if (!c->dev) { v9_vcs_close(c); return NULL; }
    c->shared = c->sharedCreate(c->dev);
    if (!c->shared) { v9_vcs_close(c); return NULL; }
    c->ctx = c->ctxCreate(c->shared, 0x101); // VCS0 Media/AVP
    if (!c->ctx) { v9_vcs_close(c); return NULL; }

    if (c->vcGetSideband(c->ctx, (void **)&c->sb, &c->sbsz) != 0 || !c->sb) {
        v9_vcs_close(c); return NULL;
    }
    void *fb = NULL, *fres = NULL; uint64_t fsz1 = 0, fsz2 = 0;
    if (c->vcGetFence(c->ctx, &fb, &fsz1, &fres, &fsz2) != 0) {
        v9_vcs_close(c); return NULL;
    }

    // Initial submit to acquire class[0] command buffer
    uint32_t outFlags = 0, outStatus = 0;
    if (c->vcSubmit(c->ctx, 0, &outFlags, &outStatus) != 0) {
        v9_vcs_close(c); return NULL;
    }
    c->next_fence = 1;
    return c;
}

void v9_vcs_close(V9VcsCtx *c) {
    if (!c) return;
    if (c->ctx && c->ctxRelease) c->ctxRelease(c->ctx);
    if (c->shared && c->sharedRelease) c->sharedRelease(c->shared);
    if (c->dev && c->devRelease) c->devRelease(c->dev);
    if (c->svc) IOObjectRelease(c->svc);
    pthread_mutex_destroy(&c->lock);
    free(c);
}

int v9_vcs_alloc(V9VcsCtx *c, uint64_t size, V9VcsBuf *out) {
    if (!c || !out || size == 0 || size > UINT64_MAX - 4095ULL) return -1;
    uint64_t aligned = (size + 4095ULL) & ~4095ULL;
    uint8_t args[0xec0];
    memset(args, 0, sizeof(args));
    // Linear GPU buffer creation args matching AppleIntelTGLGraphicsVADriver @ 0x9642
    *(uint32_t *)(args + 0x00) = 0;
    *(uint32_t *)(args + 0x04) = 0;
    *(uint16_t *)(args + 0x08) = (uint16_t)(aligned > 0xffff ? 0xffff : aligned);
    *(uint32_t *)(args + 0x0a) = 0x10001;
    *(uint64_t *)(args + 0x18) = aligned;
    *(uint16_t *)(args + 0x20) = 0x101;
    *(uint8_t  *)(args + 0x23) = 1;
    *(uint64_t *)(args + 0x58) = aligned;

    pthread_mutex_lock(&c->lock);
    IOAccelResourceRef res = c->resCreate(c->shared, args, sizeof(args));
    pthread_mutex_unlock(&c->lock);
    if (!res) return -1;

    void *cs2 = NULL;
    uint8_t *cs1 = (uint8_t *)c->resGetClientShared(res, &cs2);
    if (!cs1) {
        pthread_mutex_lock(&c->lock);
        c->resRelease(res);
        pthread_mutex_unlock(&c->lock);
        return -1;
    }
    if (cs2) *((uint8_t *)cs2 + 0x1c) = 1;

    out->res = res;
    out->cpu = c->resGetData(res);
    out->size = c->resGetSize(res);
    out->res_id = *(uint32_t *)(cs1 + 0x100);
    if (!out->cpu || out->res_id == 0) {
        pthread_mutex_lock(&c->lock);
        c->resRelease(res);
        pthread_mutex_unlock(&c->lock);
        memset(out, 0, sizeof(*out));
        return -1;
    }
    return 0;
}

void v9_vcs_free(V9VcsCtx *c, V9VcsBuf *buf) {
    if (!c || !buf || !buf->res) return;
    pthread_mutex_lock(&c->lock);
    c->resRelease(buf->res);
    pthread_mutex_unlock(&c->lock);
    memset(buf, 0, sizeof(*buf));
}

int v9_vcs_submit_ex(V9VcsCtx *c,
                     const uint32_t *dwords, uint32_t n_dwords,
                     const V9VcsPatch *patches, uint32_t n_patches,
                     int wait_fence) {
    if (!c || !dwords || n_dwords == 0 || (n_patches > 0 && !patches)) return -1;
    if (n_dwords > UINT32_MAX - 3u) return -2;
    pthread_mutex_lock(&c->lock);

    IOAccelResourceRef c0 = c->vcGetBufRes(c->ctx, 0);
    if (!c0) { pthread_mutex_unlock(&c->lock); return -1; }
    uint32_t *cmd = (uint32_t *)c->resGetData(c0);
    uint64_t cmd_cap = c->resGetSize(c0);
    void *ccs2 = NULL;
    uint8_t *ccs1 = (uint8_t *)c->resGetClientShared(c0, &ccs2);
    if (!cmd || !ccs1 || cmd_cap < 16ULL) { pthread_mutex_unlock(&c->lock); return -1; }
    uint32_t cmdRid = *(uint32_t *)(ccs1 + 0x100);
    if (cmdRid == 0) { pthread_mutex_unlock(&c->lock); return -1; }

    uint32_t n = n_dwords;
    if ((n & 1u) != 0) n++; // align to 8 bytes
    if ((uint64_t)n + 2ULL > cmd_cap / 4ULL) {
        pthread_mutex_unlock(&c->lock);
        return -2;
    }
    memcpy(cmd, dwords, (size_t)n_dwords * 4);
    if (n > n_dwords) cmd[n_dwords] = 0;
    uint32_t fence_off = n;
    cmd[n++] = 0; // 8-byte zero terminator
    cmd[n++] = 0;

    uint32_t fence_id = c->next_fence++;
    if (c->next_fence > 60) c->next_fence = 1;

    // Safety validation before touching kernel sideband / 0x8200 patcher.
    // AppleIntelTGLGraphics IGAccelVideoContext::set_current_resource has an
    // unchecked 128-entry fixed array (flags[128] at +0x10f0..+0x12ef, right
    // before cmdBuf ptr at +0x1348). Cap n_patches <= 100 to prevent overflow!
    if (n_patches > 100u) {
        fprintf(stderr, "v9_vcs_submit: patch count %u exceeds kernel-safe cap 100\n", n_patches);
        pthread_mutex_unlock(&c->lock);
        return -6;
    }
    uint32_t tok_dwords = (n_patches > 0) ? (2u + 1u + 5u * n_patches + 1u) : 0u;
    uint64_t need_sb_bytes = (uint64_t)(4u + 2u + 3u + tok_dwords + 5u) * 4ULL;
    if (need_sb_bytes > c->sbsz || tok_dwords > 0xffffu) {
        fprintf(stderr, "v9_vcs_submit: sideband overflow need=%llu cap=%llu n_patches=%u\n",
                (unsigned long long)need_sb_bytes, (unsigned long long)c->sbsz, n_patches);
        pthread_mutex_unlock(&c->lock);
        return -4;
    }
    for (uint32_t i = 0; i < n_patches; i++) {
        if (patches[i].res_id == 0 || n_dwords < 2u ||
            patches[i].cmd_dw_off > n_dwords - 2u ||
            patches[i].cmd_dw_off > 0xfffffu) {
            fprintf(stderr, "v9_vcs_submit: invalid patch[%u] dw=%u/%u rid=%u\n",
                    i, patches[i].cmd_dw_off, n_dwords, patches[i].res_id);
            pthread_mutex_unlock(&c->lock);
            return -5;
        }
    }

    uint32_t *sb = c->sb;
    uint32_t sbi = 4; // offset 0x10
    sb[sbi++] = 0x00020100;
    sb[sbi++] = 0x00000000;
    // Class 0 cmd buffer descriptor
    sb[sbi++] = (3u << 16) | 0u;
    sb[sbi++] = 0;
    sb[sbi++] = cmdRid;

    // Emit 0x8200 CodecHAL patch token if we have patches
    if (n_patches > 0) {
        sb[sbi++] = (tok_dwords << 16) | 0x8200u;
        sb[sbi++] = 0;
        sb[sbi++] = 0; // inline class[0]
        for (uint32_t i = 0; i < n_patches; i++) {
            sb[sbi++] = ((patches[i].cmd_dw_off & 0xfffffu) << 5) |
                        ((patches[i].is_write ? 1u : 0u) << 4) | 1u;
            sb[sbi++] = patches[i].res_id;
            sb[sbi++] = patches[i].byte_off;
            sb[sbi++] = 0;
            sb[sbi++] = 0;
        }
        sb[sbi++] = 0; // terminator (valid=0)
    }

    // Fence token 0x8000
    sb[sbi++] = 0x00038000;
    sb[sbi++] = fence_off;
    sb[sbi++] = fence_id;
    // End-of-segment token 0x0200
    sb[sbi++] = 0x00000200;
    sb[sbi++] = n;
    sb[2] = sbi - 4;

    c->vcSetUsed(c->ctx, 0, n * 4);
    uint32_t outFlags = 0, outStatus = 0;
    int r = c->vcSubmit(c->ctx, 0, &outFlags, &outStatus);
    int fr = (r == 0) ? (wait_fence ? c->vcFinishFence(c->ctx, fence_id) : 0) : -1;
    pthread_mutex_unlock(&c->lock);

    if (r != 0 || fr != 0 || (outFlags & 0x20000000u) || outStatus != 0) {
        fprintf(stderr, "v9_vcs_submit failed: r=%d fr=%d flags=0x%x status=0x%x\n",
                r, fr, outFlags, outStatus);
        return -3;
    }
    return 0;
}

int v9_vcs_submit(V9VcsCtx *c,
                  const uint32_t *dwords, uint32_t n_dwords,
                  const V9VcsPatch *patches, uint32_t n_patches) {
    return v9_vcs_submit_ex(c, dwords, n_dwords, patches, n_patches, 1);
}

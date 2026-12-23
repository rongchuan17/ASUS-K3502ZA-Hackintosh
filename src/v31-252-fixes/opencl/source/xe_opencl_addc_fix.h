// xe_opencl_addc_fix.h — Pure-C Gen12 (Alder Lake / Tiger Lake Xe-LP) ADDC/SUBB
// subregister carry fix & iOpenCL Program Binary walker.
//
// Reuses the exact IGA 0.15.17-verified instruction rewrite logic proven in
// 238-TGL-Compute-ADDC与首派发刷新修复-20261218/source/xe_compute_fix.h,
// applied at OpenCL compile time directly to each kernel's KernelHeap inside
// `iOpenCL::SProgramBinaryHeader` before returning to AppleIntelTGLGraphicsGLDriver.

#ifndef XE_OPENCL_ADDC_FIX_H
#define XE_OPENCL_ADDC_FIX_H

#include <stdint.h>
#include <stddef.h>
#include <string.h>
#include <stdio.h>

#ifdef __cplusplus
extern "C" {
#endif

static inline uint32_t xe_ocl_load_u32(const uint8_t *p) {
    uint32_t v;
    memcpy(&v, p, sizeof(v));
    return v;
}

static inline void xe_ocl_store_u32(uint8_t *p, uint32_t v) {
    memcpy(p, &v, sizeof(v));
}

// Exact IGA 0.15.17 (Gen12 TGL 0xc0001) compacted mov low-byte mapping:
// `(W) mov (1|M0) rY.M<1>:f rD.N<0;1,0>:f {Compacted}` -> `rY.M<1>:f rS.0<0;1,0>:f`
#include "../../xedrv/source/xe_addc_common.h"

typedef struct XeOclAddcLogCtx {
    const char *kernelName;
} XeOclAddcLogCtx;

static void xe_ocl_addc_log_cb(const char *msg, void *ctx) {
    const XeOclAddcLogCtx *c = (const XeOclAddcLogCtx *)ctx;
    fprintf(stderr, "[xe-opencl] kernel=%s %s\n", (c && c->kernelName) ? c->kernelName : "?", msg);
}

static int xe_ocl_patch_gen12_addc_subreg(uint8_t *code, uint32_t codeSz,
                                          int *outSkipped, int verbose,
                                          const char *kernelName) {
    XeOclAddcLogCtx ctx;
    ctx.kernelName = kernelName;
    return xe_addc_patch_gen12_common(code, codeSz, outSkipped, verbose,
                                      kernelName, 0u, xe_ocl_addc_log_cb, &ctx);
}

typedef struct XeOclPatchStats {
    uint32_t kernels_scanned;
    uint32_t addc_patched;
    uint32_t addc_skipped;
} XeOclPatchStats;

// Walk an iOpenCL::SProgramBinaryHeader buffer returned by libigc.dylib and
// patch every kernel's Gen12 ISA KernelHeap in-place.
// Layout verified against AppleIntelTGLGraphicsGLDriver::validateProgramBinaryHeader
// and glrInitializeKernel (0x19bc10).
static int xe_ocl_patch_program_binary(uint8_t *buf, size_t bufLen,
                                       XeOclPatchStats *stats, int verbose) {
    if (stats) memset(stats, 0, sizeof(*stats));
    if (!buf || bufLen < 0x1cu) return 0;

    uint32_t magic = xe_ocl_load_u32(buf + 0x00u);
    uint32_t version = xe_ocl_load_u32(buf + 0x04u);
    uint32_t device = xe_ocl_load_u32(buf + 0x08u);
    uint32_t numKernels = xe_ocl_load_u32(buf + 0x10u);
    uint32_t progPatchListSz = xe_ocl_load_u32(buf + 0x18u);

    if (magic != 0x494E5443u) return 0; // "CTNI"
    if (version != 0x426u) return 0;    // 1062
    if (device != 0x11u && device != 0x12u) return 0; // IGFX_GEN12_CORE / GEN12LP
    if (numKernels == 0u || numKernels > 4096u) return 0;

    size_t pos = 0x1cu;
    if ((size_t)progPatchListSz > bufLen - pos) return 0;
    pos += (size_t)progPatchListSz;

    for (uint32_t k = 0; k < numKernels; ++k) {
        if (pos + 0x28u > bufLen) break;
        const uint8_t *khdr = buf + pos;
        uint32_t nameSz    = xe_ocl_load_u32(khdr + 0x0cu);
        uint32_t patchSz   = xe_ocl_load_u32(khdr + 0x10u);
        uint32_t kheapSz   = xe_ocl_load_u32(khdr + 0x14u);
        uint32_t gsheapSz  = xe_ocl_load_u32(khdr + 0x18u);
        uint32_t dsheapSz  = xe_ocl_load_u32(khdr + 0x1cu);
        uint32_t ssheapSz  = xe_ocl_load_u32(khdr + 0x20u);

        uint64_t bodySz = (uint64_t)nameSz + (uint64_t)patchSz + (uint64_t)kheapSz +
                          (uint64_t)gsheapSz + (uint64_t)dsheapSz + (uint64_t)ssheapSz;
        if (bodySz > (uint64_t)(bufLen - (pos + 0x28u))) break;

        size_t nameOff = pos + 0x28u;
        size_t kheapOff = nameOff + (size_t)nameSz;

        char knameBuf[128];
        knameBuf[0] = '\0';
        if (nameSz > 0u) {
            size_t copyLen = nameSz < sizeof(knameBuf) - 1u ? nameSz : sizeof(knameBuf) - 1u;
            memcpy(knameBuf, buf + nameOff, copyLen);
            knameBuf[copyLen] = '\0';
        }

        if (kheapSz >= 32u) {
            int skipped = 0;
            int patched = xe_ocl_patch_gen12_addc_subreg(
                buf + kheapOff, kheapSz, &skipped, verbose, knameBuf);
            if (stats) {
                stats->kernels_scanned++;
                stats->addc_patched += (uint32_t)patched;
                stats->addc_skipped += (uint32_t)skipped;
            }
        } else if (stats) {
            stats->kernels_scanned++;
        }

        pos += 0x28u + (size_t)bodySz;
    }

    return 1;
}

#ifdef __cplusplus
}
#endif

#endif // XE_OPENCL_ADDC_FIX_H

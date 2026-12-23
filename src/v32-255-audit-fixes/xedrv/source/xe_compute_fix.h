// xe_compute_fix.h — Gen12 (Alder Lake / Tiger Lake Xe-LP) Compute Correctness Fixes for libxedrv v29
//
// Fix 1 (ADDC/SUBB Dst.SubRegNum != 0 hardware/IGC bug):
//   Apple's 2020 libigc.dylib emits uncompacted `addc (1|M0) rD.N<1>:ud, rS.0, rX {AccWrEn}`
//   with non-zero dword subregister N (1..7), followed by `mov (1|M0) rT.0:ud, acc0.0:ud`.
//   On Alder Lake Xe-LP EUs, `addc {AccWrEn}` with N != 0 fails to write the carry bit into
//   acc0.0, leaving stale `mach` bits in acc0.0 and corrupting 64-bit unsigned division
//   (e.g. MPSNDArray ndArrayConvolution2D non-power-of-two KW in both SIMD8 and bias-fused SIMD16).
//   At `-[MTLIGComputePipelineState storeCompilerOutput:]`, we safely rewrite the dead `mach`
//   temporary rS.0 as the `addc` destination (aligned to subreg .0) and redirect the single
//   downstream `mov` from rD.N -> rS.0. Zero code-size change, zero branch-offset change,
//   SIMD8/16/32 all retained at full speed.
//
// Fix 2 (Serial Compute disp #0 missing post-walker PIPE_CONTROL + Gen12 HDC Pipeline Flush):
//   In AppleIntelTGLGraphicsMTLDriver v16.0.0 (`2B849E57-AC6A-3216-A67B-38E080603585`),
//   ChalExecuteKernel overwrites packet->flushMode from 3 (post-flush) to 2 (pre-flush only)
//   on disp #0 (or after sampleCountersInBuffer), causing disp #0 and disp #1 on serial
//   compute encoders to run back-to-back with zero PIPE_CONTROL between them. In addition,
//   CHAL's PIPE_CONTROL templates (0x001044a0 / 0x001010a0 / 0x00000480) omit Gen12 Bit 9
//   (HDC Pipeline Flush = 0x200) needed to flush send.dc1 writes before subsequent reads.
//   At compute dispatch return, we upgrade newly emitted CHAL PIPE_CONTROL DW1 flags in-place
//   and append the missing 6-dword post-walker PIPE_CONTROL (DW1=0x001046a0) on serial encoders.
//
// Env kill-switches & logging:
//   XE_DISABLE_ADDC_FIX=1        Disable Fix 1
//   XE_DISABLE_COMPUTE_PC_FIX=1  Disable Fix 2
//   XE_COMPUTE_FIX_LOG=1         Verbose per-patch logging (also enabled by XE_LOG=1)

#ifndef XE_COMPUTE_FIX_H
#define XE_COMPUTE_FIX_H

#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#import <objc/runtime.h>
#import <dlfcn.h>
#include <mach-o/loader.h>
#include <stdint.h>
#include <string.h>
#include <stdio.h>
#include <stdlib.h>

#ifndef XE_CFIX_LOG
#ifdef LOG
#define XE_CFIX_LOG(...) LOG(__VA_ARGS__)
#else
#define XE_CFIX_LOG(fmt, ...) fprintf(stderr, "[xe-cfix] " fmt "\n", ##__VA_ARGS__)
#endif
#endif

// Expected LC_UUID of AppleIntelTGLGraphicsMTLDriver v16.0.0:
// 2B849E57-AC6A-3216-A67B-38E080603585
static const uint8_t kXeTglDriverUuid[16] = {
    0x2b, 0x84, 0x9e, 0x57, 0xac, 0x6a, 0x32, 0x16,
    0xa6, 0x7b, 0x38, 0xe0, 0x80, 0x60, 0x35, 0x85
};

static IMP g_cfix_orig_store = NULL;
static IMP g_cfix_orig_dispTG = NULL;
static IMP g_cfix_orig_dispThreads = NULL;
static IMP g_cfix_orig_dispTGIndirect = NULL;

static ptrdiff_t g_cfix_ivar_bins = -1;
static ptrdiff_t g_cfix_ivar_igenc = -1;
static int g_cfix_installed = 0;
static int g_cfix_uuid_ok = 0;
static int g_cfix_addc_off = 0;
static int g_cfix_pc_off = 0;
static int g_cfix_verbose = 0;

static uint64_t g_stat_addc_patched = 0;
static uint64_t g_stat_addc_skipped = 0;
static uint64_t g_stat_pc_upgraded = 0;
static uint64_t g_stat_pc_appended = 0;

__attribute__((visibility("default")))
void xedrv_get_compute_fix_stats(uint64_t *addc_patched, uint64_t *addc_skipped,
                                 uint64_t *pc_upgraded, uint64_t *pc_appended) {
    if (addc_patched) *addc_patched = __atomic_load_n(&g_stat_addc_patched, __ATOMIC_RELAXED);
    if (addc_skipped) *addc_skipped = __atomic_load_n(&g_stat_addc_skipped, __ATOMIC_RELAXED);
    if (pc_upgraded)  *pc_upgraded  = __atomic_load_n(&g_stat_pc_upgraded, __ATOMIC_RELAXED);
    if (pc_appended)  *pc_appended  = __atomic_load_n(&g_stat_pc_appended, __ATOMIC_RELAXED);
}

static inline uint32_t xe_load_u32(const uint8_t *p) {
    uint32_t v;
    memcpy(&v, p, sizeof(v));
    return v;
}

static inline void xe_store_u32(uint8_t *p, uint32_t v) {
    memcpy(p, &v, sizeof(v));
}

static inline uint64_t xe_load_u64(const uint8_t *p) {
    uint64_t v;
    memcpy(&v, p, sizeof(v));
    return v;
}

static inline void *xe_load_ptr(const uint8_t *p) {
    void *v;
    memcpy(&v, p, sizeof(v));
    return v;
}

static inline void xe_store_ptr(uint8_t *p, void *v) {
    memcpy(p, &v, sizeof(v));
}

static int xe_cfix_verify_macho_uuid(const void *imageBase) {
    if (!imageBase) return 0;
    const struct mach_header_64 *mh = (const struct mach_header_64 *)imageBase;
    if (mh->magic != MH_MAGIC_64 || mh->sizeofcmds > (64u << 20)) return 0;
    const uint8_t *lc_ptr = (const uint8_t *)(mh + 1);
    const uint8_t *lc_end = lc_ptr + mh->sizeofcmds;
    for (uint32_t i = 0; i < mh->ncmds; ++i) {
        if ((size_t)(lc_end - lc_ptr) < sizeof(struct load_command)) break;
        const struct load_command *lc = (const struct load_command *)lc_ptr;
        if (lc->cmdsize < sizeof(struct load_command) || lc->cmdsize > (size_t)(lc_end - lc_ptr)) break;
        if (lc->cmd == LC_UUID && lc->cmdsize >= sizeof(struct uuid_command)) {
            const struct uuid_command *uc = (const struct uuid_command *)lc;
            return memcmp(uc->uuid, kXeTglDriverUuid, 16) == 0 ? 1 : 0;
        }
        lc_ptr += lc->cmdsize;
    }
    return 0;
}

#include "xe_addc_common.h"

static void xe_cfix_addc_log_cb(const char *msg, void *ctx) {
    (void)ctx;
    XE_CFIX_LOG("%s", msg);
}

static int xe_patch_gen12_addc_subreg(uint8_t *code, uint32_t codeSz,
                                      const char *label, uint32_t simd,
                                      int *outSkipped) {
    return xe_addc_patch_gen12_common(code, codeSz, outSkipped, g_cfix_verbose,
                                      label, simd, xe_cfix_addc_log_cb, NULL);
}

static void xe_cfix_hook_storeCompilerOutput(id self, SEL _cmd, id compilerOutput) {
    ((void (*)(id, SEL, id))g_cfix_orig_store)(self, _cmd, compilerOutput);
    if (__builtin_expect(g_cfix_addc_off || !g_cfix_uuid_ok || !self || g_cfix_ivar_bins < 0, 0)) {
        return;
    }
    uint8_t *obj = (uint8_t *)(void *)self;
    void **bins = (void **)(obj + g_cfix_ivar_bins);
    const char *lblStr = NULL;
    if (g_cfix_verbose && [self respondsToSelector:@selector(label)]) {
        NSString *lbl = [self label];
        if (lbl) lblStr = [lbl UTF8String];
    }
    for (int i = 0; i < 3; ++i) {
        uint8_t *b = (uint8_t *)bins[i];
        if (!b) continue;
        uint8_t *codePtr = (uint8_t *)xe_load_ptr(b + 0x0);
        uint32_t codeSz  = xe_load_u32(b + 0xc);
        uint32_t simd    = xe_load_u32(b + 0x268);
        if (!codePtr || codeSz < 32u || codeSz > (4u << 20) || simd == 0u) continue;
        int skipped = 0;
        int patched = xe_patch_gen12_addc_subreg(codePtr, codeSz, lblStr, simd, &skipped);
        if (patched > 0) __atomic_fetch_add(&g_stat_addc_patched, (uint64_t)patched, __ATOMIC_RELAXED);
        if (skipped > 0) __atomic_fetch_add(&g_stat_addc_skipped, (uint64_t)skipped, __ATOMIC_RELAXED);
    }
}

// Pure C entry point for Fix 2 (directly unit-testable under -O2 and ASan+UBSan).
// Upgrades newly emitted CHAL PIPE_CONTROL packets in [lo, end) to include Gen12 HDC Pipeline Flush,
// and if serial (!isConcurrent) with a GPGPU_WALKER lacking a trailing PIPE_CONTROL, appends
// the 6-dword AddPipeFlushCmd (DW1=0x001046a0) into [end, end+24) if within limit.
// Returns new `end` pointer (either `end` or `end + 24`).
static uint8_t *xe_fix_compute_pipe_controls_buf(uint8_t *lo, uint8_t *end, uint8_t *limit,
                                                 int isConcurrent, uint64_t scratchAddr,
                                                 int *outUpgraded, int *outAppended) {
    if (outUpgraded) *outUpgraded = 0;
    if (outAppended) *outAppended = 0;
    if (!lo || !end || end <= lo) return end;
    size_t span = (size_t)(end - lo);
    if (span > 0x10000u || (span & 3u) != 0u) return end;

    int upgraded = 0;
    int sawWalker = 0;
    int endsWithPC = 0;

    uint8_t *p = lo;
    while (p + 4u <= end) {
        uint32_t dw0 = xe_load_u32(p);
        if (dw0 == 0x7a000004u && p + 24u <= end) {
            uint32_t dw1 = xe_load_u32(p + 4u);
            uint32_t dw4 = xe_load_u32(p + 16u);
            uint32_t dw5 = xe_load_u32(p + 20u);
            uint32_t newDw1 = dw1;
            if (dw4 == 0u && dw5 == 0u) {
                if (dw1 == 0x00000480u) {
                    // g_cInitGfxPipeControlFlushReadCaches:
                    // Add CS_STALL(20) | HDC_FLUSH(9) | DC_FLUSH(5) | CONST_INV(3) | STATE_INV(2)
                    newDw1 = 0x001006acu;
                } else if (dw1 == 0x001044a0u) {
                    // AddPipeFlushCmd: add Gen12 HDC Pipeline Flush (bit 9)
                    newDw1 = 0x001046a0u;
                } else if (dw1 == 0x001010a0u) {
                    // g_cInitGfxPipeControlFlushWriteCaches: add Gen12 HDC Pipeline Flush (bit 9)
                    newDw1 = 0x001012a0u;
                }
            }
            if (newDw1 != dw1) {
                xe_store_u32(p + 4u, newDw1);
                ++upgraded;
            }
            if (p + 24u == end) endsWithPC = 1;
            p += 24u;
            continue;
        }
        if ((dw0 & 0xffff0000u) == 0x71050000u) {
            sawWalker = 1;
            size_t lenBytes = (size_t)((dw0 & 0xffu) + 2u) * 4u;
            if (lenBytes < 8u || lenBytes > (size_t)(end - p)) break;
            p += lenBytes;
            continue;
        }
        if (dw0 == 0x11000001u && p + 12u <= end) {
            p += 12u;
            continue;
        }
        if ((dw0 & 0xffff0000u) == 0x70040000u && p + 8u <= end) {
            p += 8u;
            continue;
        }
        // Known safe Gen12 MI/3D command lengths; stop scanning on unknown opcode
        // instead of blindly stepping +4 into payload dwords.
        uint32_t cmdType = (dw0 >> 29) & 0x7u;
        if (dw0 == 0x00000000u) { // MI_NOOP
            p += 4u;
            continue;
        }
        if (cmdType == 0u) { // MI command
            uint32_t miOp = (dw0 >> 23) & 0x3fu;
            size_t lenBytes = 0u;
            if (miOp == 0x22u) { // MI_LOAD_REGISTER_IMM
                lenBytes = (size_t)((dw0 & 0xffu) + 2u) * 4u;
            } else if (miOp == 0x26u || miOp == 0x24u || miOp == 0x29u) { // MI_FLUSH_DW / MI_STORE_REGISTER_MEM / MI_LOAD_REGISTER_MEM
                lenBytes = (size_t)((dw0 & 0xffu) + 2u) * 4u;
            } else if (miOp == 0x0au) { // MI_BATCH_BUFFER_END — stop scanning!
                break;
            } else if (miOp == 0x08u) { // MI_ARB_ON_OFF
                lenBytes = 4u;
            } else if (miOp == 0x31u) { // MI_BATCH_BUFFER_START
                lenBytes = (size_t)((dw0 & 0xffu) + 2u) * 4u;
            } else {
                break;
            }
            if (lenBytes < 4u || lenBytes > (size_t)(end - p)) break;
            p += lenBytes;
            continue;
        }
        if (cmdType == 3u) { // 3D/MEDIA/GPGPU command
            // R2-P1-G2: 1-DW commands PIPELINE_SELECT (0x6904xxxx) & 3DSTATE_VF_STATISTICS (0x780bxxxx).
            uint32_t op16 = (dw0 >> 16) & 0xffffu;
            if (op16 == 0x6904u || op16 == 0x780bu) {
                p += 4u;
                continue;
            }
            size_t lenBytes = (size_t)((dw0 & 0xffu) + 2u) * 4u;
            if (lenBytes < 8u || lenBytes > (size_t)(end - p)) break;
            p += lenBytes;
            continue;
        }
        break;
    }

    uint8_t *newEnd = end;
    if (!isConcurrent && sawWalker && !endsWithPC &&
        limit && end + 24u <= limit &&
        scratchAddr != 0ull && (scratchAddr & 0xfffu) == 0ull) {
        uint64_t addr = scratchAddr + 0x10ull;
        xe_store_u32(end + 0u,  0x7a000004u);
        xe_store_u32(end + 4u,  0x001046a0u);
        xe_store_u32(end + 8u,  (uint32_t)(addr & ~3ull));
        xe_store_u32(end + 12u, (uint32_t)(addr >> 32));
        xe_store_u32(end + 16u, 0u);
        xe_store_u32(end + 20u, 0u);
        newEnd = end + 24u;
        if (outAppended) *outAppended = 1;
    }

    if (outUpgraded) *outUpgraded = upgraded;
    return newEnd;
}

static inline uint8_t *xe_cfix_get_chal(id enc) {
    if (!enc || g_cfix_ivar_igenc < 0) return NULL;
    uint8_t *pIG = (uint8_t *)xe_load_ptr((const uint8_t *)(void *)enc + g_cfix_ivar_igenc);
    if (!pIG) return NULL;
    return (uint8_t *)xe_load_ptr(pIG + 0x1158);
}

static inline uint8_t *xe_cfix_get_cmdcur(uint8_t *chal, uint8_t **outBase, uint8_t **outLimit) {
    if (outBase) *outBase = NULL;
    if (outLimit) *outLimit = NULL;
    if (!chal) return NULL;
    uint8_t *cmdStream = (uint8_t *)xe_load_ptr(chal + 0xc28 + 0xc8);
    if (!cmdStream) return NULL;
    uint8_t *base  = (uint8_t *)xe_load_ptr(cmdStream + 0x40);
    uint8_t *cur   = (uint8_t *)xe_load_ptr(cmdStream + 0x48);
    uint8_t *limit = (uint8_t *)xe_load_ptr(cmdStream + 0x50);
    if (!base || !cur || !limit || cur < base || limit < cur) return NULL;
    if (outBase)  *outBase  = base;
    if (outLimit) *outLimit = limit;
    return cur;
}

static void xe_cfix_post_dispatch(uint8_t *chal, uint8_t *base0, uint8_t *cur0, uint8_t *base1, uint8_t *cur1, uint8_t *lim1) {
    if (__builtin_expect(g_cfix_pc_off || !g_cfix_uuid_ok || !chal || !cur1 || !base1 || !lim1, 0)) {
        return;
    }
    uint8_t *lo = cur0;
    if (!lo || !base0 || base1 != base0 || cur1 < lo || (size_t)(cur1 - lo) > 0x10000u) {
        // Segment rolled over (or mismatched base) during dispatch; scan from new segment base
        lo = base1;
    }
    uint8_t *cmdTransport = chal + 0xc28;
    uint64_t scratchAddr = xe_load_u64(cmdTransport + 0x98);
    int isConcurrent = (int)(*(const uint8_t *)(chal + 0x7ac8));

    int upgraded = 0, appended = 0;
    uint8_t *newCur = xe_fix_compute_pipe_controls_buf(lo, cur1, lim1, isConcurrent, scratchAddr,
                                                       &upgraded, &appended);
    if (appended && newCur == cur1 + 24u) {
        uint8_t *cmdStream = (uint8_t *)xe_load_ptr(cmdTransport + 0xc8);
        if (cmdStream) {
            xe_store_ptr(cmdStream + 0x48, newCur);
            *(uint8_t *)(cmdTransport + 0xc1) = 1u;
            uint64_t n = __atomic_fetch_add(&g_stat_pc_appended, 1ull, __ATOMIC_RELAXED) + 1ull;
            if (g_cfix_verbose && n <= 16ull) {
                XE_CFIX_LOG("pc-append: post-walker PIPE_CONTROL 0x001046a0 (scratch=0x%llx #%llu)",
                            (unsigned long long)scratchAddr, (unsigned long long)n);
            }
        }
    }
    if (upgraded > 0) {
        uint64_t n = __atomic_fetch_add(&g_stat_pc_upgraded, (uint64_t)upgraded, __ATOMIC_RELAXED) + (uint64_t)upgraded;
        if (g_cfix_verbose && n <= 16ull) {
            XE_CFIX_LOG("pc-upgrade: +%d HDC flush (total=%llu)", upgraded, (unsigned long long)n);
        }
    }
}

static void xe_cfix_hook_dispTG(id self, SEL _cmd, MTLSize g, MTLSize t) {
    uint8_t *chal = xe_cfix_get_chal(self);
    uint8_t *b0 = NULL, *l0 = NULL, *c0 = xe_cfix_get_cmdcur(chal, &b0, &l0);
    ((void (*)(id, SEL, MTLSize, MTLSize))g_cfix_orig_dispTG)(self, _cmd, g, t);
    uint8_t *b1 = NULL, *l1 = NULL, *c1 = xe_cfix_get_cmdcur(chal, &b1, &l1);
    xe_cfix_post_dispatch(chal, b0, c0, b1, c1, l1);
}

static void xe_cfix_hook_dispThreads(id self, SEL _cmd, MTLSize th, MTLSize t) {
    uint8_t *chal = xe_cfix_get_chal(self);
    uint8_t *b0 = NULL, *l0 = NULL, *c0 = xe_cfix_get_cmdcur(chal, &b0, &l0);
    ((void (*)(id, SEL, MTLSize, MTLSize))g_cfix_orig_dispThreads)(self, _cmd, th, t);
    uint8_t *b1 = NULL, *l1 = NULL, *c1 = xe_cfix_get_cmdcur(chal, &b1, &l1);
    xe_cfix_post_dispatch(chal, b0, c0, b1, c1, l1);
}

static void xe_cfix_hook_dispTGIndirect(id self, SEL _cmd, id buf, NSUInteger off, MTLSize t) {
    uint8_t *chal = xe_cfix_get_chal(self);
    uint8_t *b0 = NULL, *l0 = NULL, *c0 = xe_cfix_get_cmdcur(chal, &b0, &l0);
    ((void (*)(id, SEL, id, NSUInteger, MTLSize))g_cfix_orig_dispTGIndirect)(self, _cmd, buf, off, t);
    uint8_t *b1 = NULL, *l1 = NULL, *c1 = xe_cfix_get_cmdcur(chal, &b1, &l1);
    xe_cfix_post_dispatch(chal, b0, c0, b1, c1, l1);
}

enum {
    XE_CFIX_STATE_NOT_ATTEMPTED   = 0,
    XE_CFIX_STATE_INSTALLED_OK    = 1,
    XE_CFIX_STATE_UUID_MISMATCH   = 2,
    XE_CFIX_STATE_ENV_DISABLED    = 3,
    XE_CFIX_STATE_MISSING_SYMBOLS = 4,
    XE_CFIX_STATE_NOT_APPLICABLE  = 5,
};
static int g_cfix_state = XE_CFIX_STATE_NOT_ATTEMPTED;

__attribute__((visibility("default")))
int xedrv_get_compute_fix_state(void) {
    return __atomic_load_n(&g_cfix_state, __ATOMIC_ACQUIRE);
}

static int install_computefix(void) {
    int prevState = __atomic_load_n(&g_cfix_state, __ATOMIC_ACQUIRE);
    if (prevState != XE_CFIX_STATE_NOT_ATTEMPTED) return prevState;
    Class clsPSO = objc_getClass("MTLIGComputePipelineState");
    Class clsEnc = objc_getClass("MTLIGAccelComputeCommandEncoder");
    if (!clsPSO || !clsEnc) return XE_CFIX_STATE_NOT_ATTEMPTED;

    Ivar ivBins = class_getInstanceVariable(clsPSO, "chalDecodedKernelBinaries");
    Ivar ivEnc  = class_getInstanceVariable(clsEnc, "_pIGComputeEncoder");
    Method mStore = class_getInstanceMethod(clsPSO, sel_registerName("storeCompilerOutput:"));
    Method mTG    = class_getInstanceMethod(clsEnc, sel_registerName("dispatchThreadgroups:threadsPerThreadgroup:"));
    if (!ivBins || !ivEnc || !mStore || !mTG) {
        __atomic_store_n(&g_cfix_state, XE_CFIX_STATE_MISSING_SYMBOLS, __ATOMIC_RELEASE);
        return XE_CFIX_STATE_MISSING_SYMBOLS;
    }

    int expected = XE_CFIX_STATE_NOT_ATTEMPTED;
    if (!__atomic_compare_exchange_n(&g_cfix_state, &expected, XE_CFIX_STATE_NOT_APPLICABLE, false, __ATOMIC_ACQ_REL, __ATOMIC_ACQUIRE)) {
        return expected;
    }

    g_cfix_addc_off = (getenv("XE_DISABLE_ADDC_FIX") != NULL);
    g_cfix_pc_off   = (getenv("XE_DISABLE_COMPUTE_PC_FIX") != NULL);
    g_cfix_verbose  = (getenv("XE_COMPUTE_FIX_LOG") != NULL || getenv("XE_LOG") != NULL);

    if (g_cfix_addc_off && g_cfix_pc_off) {
        __atomic_store_n(&g_cfix_installed, 0, __ATOMIC_RELEASE);
        __atomic_store_n(&g_cfix_state, XE_CFIX_STATE_ENV_DISABLED, __ATOMIC_RELEASE);
        return XE_CFIX_STATE_ENV_DISABLED;
    }

    // Fingerprint AppleIntelTGLGraphicsMTLDriver LC_UUID before touching driver internal offsets
    IMP storeImp = method_getImplementation(mStore);
    Dl_info di;
    if (dladdr((const void *)storeImp, &di) && di.dli_fbase) {
        g_cfix_uuid_ok = xe_cfix_verify_macho_uuid(di.dli_fbase);
    }
    if (!g_cfix_uuid_ok) {
        XE_CFIX_LOG("computefix: driver LC_UUID mismatch; hooks skipped safely");
        __atomic_store_n(&g_cfix_installed, 0, __ATOMIC_RELEASE);
        __atomic_store_n(&g_cfix_state, XE_CFIX_STATE_UUID_MISMATCH, __ATOMIC_RELEASE);
        return XE_CFIX_STATE_UUID_MISMATCH;
    }

    g_cfix_ivar_bins  = ivar_getOffset(ivBins);
    g_cfix_ivar_igenc = ivar_getOffset(ivEnc);

    if (!g_cfix_addc_off) {
        g_cfix_orig_store = method_getImplementation(mStore);
        __atomic_thread_fence(__ATOMIC_RELEASE);
        method_setImplementation(mStore, (IMP)xe_cfix_hook_storeCompilerOutput);
    }
    if (!g_cfix_pc_off) {
        g_cfix_orig_dispTG = method_getImplementation(mTG);
        Method mTh = class_getInstanceMethod(clsEnc, sel_registerName("dispatchThreads:threadsPerThreadgroup:"));
        if (mTh) g_cfix_orig_dispThreads = method_getImplementation(mTh);
        Method mInd = class_getInstanceMethod(clsEnc, sel_registerName("dispatchThreadgroupsWithIndirectBuffer:indirectBufferOffset:threadsPerThreadgroup:"));
        if (mInd) g_cfix_orig_dispTGIndirect = method_getImplementation(mInd);
        __atomic_thread_fence(__ATOMIC_RELEASE);
        method_setImplementation(mTG, (IMP)xe_cfix_hook_dispTG);
        if (mTh) method_setImplementation(mTh, (IMP)xe_cfix_hook_dispThreads);
        if (mInd) method_setImplementation(mInd, (IMP)xe_cfix_hook_dispTGIndirect);
    }

    __atomic_store_n(&g_cfix_installed, 1, __ATOMIC_RELEASE);
    __atomic_store_n(&g_cfix_state, XE_CFIX_STATE_INSTALLED_OK, __ATOMIC_RELEASE);
    if (g_cfix_verbose) {
        XE_CFIX_LOG("computefix installed: state=%d uuid_ok=%d addc_on=%d pc_on=%d ivBins=%td ivEnc=%td",
                    XE_CFIX_STATE_INSTALLED_OK, g_cfix_uuid_ok, !g_cfix_addc_off, !g_cfix_pc_off, g_cfix_ivar_bins, g_cfix_ivar_igenc);
    }
    return XE_CFIX_STATE_INSTALLED_OK;
}

#endif // XE_COMPUTE_FIX_H

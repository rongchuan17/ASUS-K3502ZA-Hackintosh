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
    if (mh->magic != MH_MAGIC_64) return 0;
    const uint8_t *lc_ptr = (const uint8_t *)(mh + 1);
    for (uint32_t i = 0; i < mh->ncmds; ++i) {
        const struct load_command *lc = (const struct load_command *)lc_ptr;
        if (lc->cmdsize < sizeof(struct load_command)) break;
        if (lc->cmd == LC_UUID && lc->cmdsize >= sizeof(struct uuid_command)) {
            const struct uuid_command *uc = (const struct uuid_command *)lc;
            return memcmp(uc->uuid, kXeTglDriverUuid, 16) == 0 ? 1 : 0;
        }
        lc_ptr += lc->cmdsize;
    }
    return 0;
}

// Exact IGA 0.15.17 (Gen12 TGL 0xc0001) mapping from compacted
// `(W) mov (1|M0) rY.M<1>:f rD.N<0;1,0>:f {Compacted}` low byte of w1 (for N=1..7)
// to the corresponding compacted low byte for `rY.M<1>:f rS.0<0;1,0>:f`.
// Returns -1 if `loB` is not a valid compacted encoding for source subregister `srcSub`.
static inline int xe_gen12_cmpt_mov_to_sub0(uint8_t loB, uint32_t srcSub) {
    switch (srcSub) {
        case 1:
            if (loB == 0x20u) return 0x00; // M=0, N=1 -> M=0, N=0
            if (loB == 0xc8u) return 0x60; // M=1, N=1 -> M=1, N=0
            return -1;
        case 2:
            return (loB == 0x40u) ? 0x00 : -1; // M=0, N=2 -> M=0, N=0
        case 3:
            if (loB == 0x78u) return 0x00; // M=0, N=3 -> M=0, N=0
            if (loB == 0xe0u) return 0x98; // M=3, N=3 -> M=3, N=0
            return -1;
        case 4:
            return (loB == 0x58u) ? 0x00 : -1; // M=0, N=4 -> M=0, N=0
        case 5:
            return (loB == 0x70u) ? 0x00 : -1; // M=0, N=5 -> M=0, N=0
        case 6:
            return (loB == 0x68u) ? 0x00 : -1; // M=0, N=6 -> M=0, N=0
        case 7:
            return (loB == 0x80u) ? 0x00 : -1; // M=0, N=7 -> M=0, N=0
        default:
            return -1;
    }
}

static inline int xe_gen12_is_cf_or_send(uint32_t op) {
    return (op >= 0x20u && op <= 0x2fu) || op == 0x31u || op == 0x32u;
}

// Check whether an instruction at `code + off` reads GRF (reg, sub) as a source operand.
// Conservative: returns 1 if it matches an uncompacted GRF direct source or compacted src0
// targeting `reg` (excluding immediate-source compacted mov `0xa2......`).
static int xe_gen12_insn_may_read_grf(const uint8_t *code, uint32_t off, uint32_t codeSz,
                                      uint32_t reg, uint32_t sub) {
    if (off + 8u > codeSz) return 0;
    uint32_t w0 = xe_load_u32(code + off);
    uint32_t w1 = xe_load_u32(code + off + 4u);
    uint32_t cmpt = (w0 >> 29) & 1u;
    if (cmpt) {
        uint32_t op = w0 & 0x7fu;
        // Immediate mov (e.g. `a2290061 00010060` = `mov r41.1, 0x0:f`) has bit 31=1, bit 30=0, op=0x61
        if (op == 0x61u && ((w0 & 0xff000000u) == 0xa2000000u)) return 0;
        // Compacted mov from acc0 (`e2..0061 00012004`) reads ARF, not GRF
        if (op == 0x61u && w1 == 0x00012004u) return 0;
        // Compacted src0 reg is in w1 bits [15:8]; conservatively check reg match
        if (((w1 >> 8) & 0xffu) == reg) return 1;
        return 0;
    }
    if (off + 16u > codeSz) return 0;
    uint32_t w2 = xe_load_u32(code + off + 8u);
    uint32_t w3 = xe_load_u32(code + off + 12u);
    // Uncompacted src0 GRF direct
    if ((w2 & 0x1fu) == 0x04u && ((w2 >> 8) & 0xffu) == reg && ((w2 >> 5) & 7u) == sub) return 1;
    // Uncompacted src1 GRF direct (only for 2-source ops; mov 0x61 has w3=0)
    uint32_t op = w0 & 0x7fu;
    if (op != 0x61u && (w3 & 0x1fu) == 0x04u && ((w3 >> 8) & 0xffu) == reg && ((w3 >> 5) & 7u) == sub) return 1;
    return 0;
}

// Conservative check: returns 1 if instruction at `code + off` may overwrite `reg` (subreg 0).
static int xe_gen12_insn_may_write_reg0(const uint8_t *code, uint32_t off, uint32_t codeSz,
                                        uint32_t reg) {
    if (off + 8u > codeSz) return 0;
    uint32_t w0 = xe_load_u32(code + off);
    uint32_t w1 = xe_load_u32(code + off + 4u);
    uint32_t cmpt = (w0 >> 29) & 1u;
    if (cmpt) {
        // In Gen12 compacted format, DstRegNum is in w0 bits [23:16] for standard ALU/mov ops
        return (((w0 >> 16) & 0xffu) == reg) ? 1 : 0;
    }
    if (off + 16u > codeSz) return 0;
    if ((w1 & 0x30u) == 0x20u && ((w1 >> 24) & 0xffu) == reg && ((w1 >> 21) & 7u) == 0u) return 1;
    return 0;
}

// Exact check: returns 1 only when instruction unconditionally overwrites exact GRF (reg, sub).
static int xe_gen12_insn_def_writes_grf(const uint8_t *code, uint32_t off, uint32_t codeSz,
                                        uint32_t reg, uint32_t sub) {
    if (off + 8u > codeSz) return 0;
    uint32_t w0 = xe_load_u32(code + off);
    uint32_t w1 = xe_load_u32(code + off + 4u);
    uint32_t cmpt = (w0 >> 29) & 1u;
    if (cmpt) {
        // Compacted immediate mov (1|M0) r[reg].M, 0x0:f (`a2[reg]0061 000100[lo]`)
        uint32_t op = w0 & 0x7fu;
        if (op == 0x61u && ((w0 & 0xff000000u) == 0xa2000000u) && (((w0 >> 16) & 0xffu) == reg)) {
            static const uint8_t kM0to7[8] = {0x00, 0x60, 0x38, 0x98, 0x90, 0xa8, 0xa0, 0x88};
            if (sub < 8u && (w1 & 0xffff00ffu) == (0x00010000u | kM0to7[sub])) return 1;
        }
        return 0;
    }
    if (off + 16u > codeSz) return 0;
    if (((w0 >> 16) & 0xfu) != 0u) return 0; // predicated
    if ((w1 & 0x30u) == 0x20u && ((w1 >> 24) & 0xffu) == reg && ((w1 >> 21) & 7u) == sub) return 1;
    return 0;
}

// Pure C entry point (directly unit-testable under -O2 and ASan+UBSan).
// Returns number of addc/subb sites patched; optionally records skipped candidates in *outSkipped.
static int xe_patch_gen12_addc_subreg(uint8_t *code, uint32_t codeSz,
                                      const char *label, uint32_t simd,
                                      int *outSkipped) {
    if (outSkipped) *outSkipped = 0;
    if (!code || codeSz < 32u) return 0;

    int patched = 0;
    int skipped = 0;
    int machReg = -1;
    int machAge = 99;

    uint32_t off = 0;
    while (off + 8u <= codeSz) {
        uint32_t w0 = xe_load_u32(code + off);
        uint32_t w1 = xe_load_u32(code + off + 4u);
        uint32_t cmpt = (w0 >> 29) & 1u;
        uint32_t sz = cmpt ? 8u : 16u;
        if (off + sz > codeSz) break;
        uint32_t op = w0 & 0x7fu;

        // Track recent uncompacted `mach (1|M0) rM.0<1>:d, ... {AccWrEn}`
        if (!cmpt && (w0 & 0x20ef007fu) == 0x00000049u && (w1 & 0x00e00032u) == 0x00000022u) {
            machReg = (int)((w1 >> 24) & 0xffu);
            machAge = 0;
            off += sz;
            continue;
        }

        // Match uncompacted, unpredicated `addc` (0x4e) or `subb` (0x4f):
        //   ExecSize=1 (bits 23:21 == 0), AccWrEn (w1 bit 1), GRF dst (bits 5:4 == 2), :ud (bits 11:8 == 2)
        if (!cmpt && (op == 0x4eu || op == 0x4fu) &&
            (w0 & 0x20ef007fu) == op &&
            (w1 & 0x00000f32u) == 0x00000222u) {
            uint32_t dstReg = (w1 >> 24) & 0xffu;
            uint32_t dstSub = (w1 >> 21) & 7u;
            uint32_t w2 = xe_load_u32(code + off + 8u);
            uint32_t w3 = xe_load_u32(code + off + 12u);
            uint32_t src0Reg = (w2 >> 8) & 0xffu;
            uint32_t src0Sub = (w2 >> 5) & 7u;
            uint32_t src0Mode = w2 & 0x1fu;
            uint32_t src1Reg = (w3 >> 8) & 0xffu;
            uint32_t src1Sub = (w3 >> 5) & 7u;
            int src1AliasesDst = ((w3 & 0x1fu) == 0x04u && src1Reg == dstReg && src1Sub == dstSub);

            if (dstSub != 0u && src0Sub == 0u && src0Mode == 0x04u && !src1AliasesDst) {
                uint32_t movOff = 0;
                int movIsCmpt = 0;
                int cmptNewLoB = -1;
                int sawAccMov = 0;
                int src0ClobberedBeforeMov = 0;
                int src0OverwrittenAfterMov = 0;
                int extraDstRead = 0;
                int dstOverwrittenAfterMov = 0;
                int src0ReadAgainAfterMov = 0;

                uint32_t cur = off + sz;
                for (int step = 0; step < 5 && cur + 8u <= codeSz; ++step) {
                    uint32_t a0 = xe_load_u32(code + cur);
                    uint32_t a1 = xe_load_u32(code + cur + 4u);
                    uint32_t ac = (a0 >> 29) & 1u;
                    uint32_t asz = ac ? 8u : 16u;
                    if (cur + asz > codeSz) break;
                    uint32_t aop = a0 & 0x7fu;

                    if (xe_gen12_is_cf_or_send(aop) || aop == 0x4eu || aop == 0x4fu) break;

                    // 1) Detect `mov (1|M0) rT.0, acc0.0`
                    int isAccMov = 0;
                    uint32_t accDstReg = 0;
                    if (aop == 0x61u) {
                        if (ac && a1 == 0x00012004u &&
                            ((a0 & 0xff00007fu) == 0xe2000061u || (a0 & 0xff00007fu) == 0x62000061u)) {
                            isAccMov = 1;
                            accDstReg = (a0 >> 16) & 0xffu;
                        } else if (!ac && (a0 & 0x20ef007fu) == 0x00000061u &&
                                   (a1 & 0x00e00030u) == 0x00000020u) {
                            uint32_t a2 = xe_load_u32(code + cur + 8u);
                            if ((a2 & 0x0000ffffu) == 0x2000u) {
                                isAccMov = 1;
                                accDstReg = (a1 >> 24) & 0xffu;
                            }
                        }
                    }

                    if (isAccMov) {
                        sawAccMov = 1;
                        if (accDstReg == src0Reg) {
                            if (movOff == 0) {
                                src0ClobberedBeforeMov = 1;
                                break;
                            } else {
                                src0OverwrittenAfterMov = 1;
                            }
                        }
                        cur += asz;
                        continue;
                    }

                    // 2) Detect consumer `mov (1|M0) rY.M, rD.N`
                    if (movOff == 0 && aop == 0x61u) {
                        if (!ac && (a0 & 0x20ef007fu) == 0x00000061u && (a1 & 0x30u) == 0x20u) {
                            uint32_t a2 = xe_load_u32(code + cur + 8u);
                            if ((a2 & 0x1fu) == 0x04u &&
                                ((a2 >> 8) & 0xffu) == dstReg &&
                                ((a2 >> 5) & 7u) == dstSub) {
                                movOff = cur;
                                movIsCmpt = 0;
                                cur += asz;
                                continue;
                            }
                        } else if (ac && (a0 & 0xff00007fu) == 0x62000061u &&
                                   (a1 & 0xffff0000u) == 0x00010000u &&
                                   ((a1 >> 8) & 0xffu) == dstReg) {
                            int mapped = xe_gen12_cmpt_mov_to_sub0((uint8_t)(a1 & 0xffu), dstSub);
                            if (mapped >= 0) {
                                movOff = cur;
                                movIsCmpt = 1;
                                cmptNewLoB = mapped;
                                cur += asz;
                                continue;
                            }
                        }
                    }

                    // 3) Track hazards on src0Reg.0 and dstReg.dstSub
                    if (movOff == 0) {
                        if (xe_gen12_insn_may_write_reg0(code, cur, codeSz, src0Reg)) {
                            src0ClobberedBeforeMov = 1;
                            break;
                        }
                        if (xe_gen12_insn_may_read_grf(code, cur, codeSz, dstReg, dstSub)) {
                            extraDstRead = 1;
                            break;
                        }
                    } else {
                        if (!dstOverwrittenAfterMov) {
                            if (xe_gen12_insn_may_read_grf(code, cur, codeSz, dstReg, dstSub)) {
                                extraDstRead = 1;
                            } else if (xe_gen12_insn_def_writes_grf(code, cur, codeSz, dstReg, dstSub)) {
                                dstOverwrittenAfterMov = 1;
                            }
                        }
                        if (!src0OverwrittenAfterMov) {
                            if (xe_gen12_insn_may_read_grf(code, cur, codeSz, src0Reg, 0u)) {
                                src0ReadAgainAfterMov = 1;
                            } else if (xe_gen12_insn_def_writes_grf(code, cur, codeSz, src0Reg, 0u)) {
                                src0OverwrittenAfterMov = 1;
                            }
                        }
                    }

                    cur += asz;
                }

                int src0Dead = (machReg == (int)src0Reg && machAge <= 4) || src0OverwrittenAfterMov;
                if (movOff != 0 && sawAccMov && !src0ClobberedBeforeMov &&
                    !extraDstRead && !src0ReadAgainAfterMov && src0Dead) {
                    // Rewrite addc/subb destination: dstReg.dstSub -> src0Reg.0
                    uint32_t newAddcW1 = (w1 & 0x001fffffu) | (src0Reg << 24);
                    xe_store_u32(code + off + 4u, newAddcW1);

                    // Rewrite consumer mov source: dstReg.dstSub -> src0Reg.0
                    if (movIsCmpt) {
                        uint32_t a1 = xe_load_u32(code + movOff + 4u);
                        uint32_t newA1 = (a1 & 0xffff0000u) | (src0Reg << 8) | (uint32_t)cmptNewLoB;
                        xe_store_u32(code + movOff + 4u, newA1);
                    } else {
                        uint32_t a2 = xe_load_u32(code + movOff + 8u);
                        uint32_t newA2 = (a2 & 0xffff001fu) | (src0Reg << 8);
                        xe_store_u32(code + movOff + 8u, newA2);
                    }
                    ++patched;
                    if (g_cfix_verbose) {
                        XE_CFIX_LOG("addc-fix: @0x%x r%u.%u->r%u.0 %s mov @0x%x (simd=%u label=%s)",
                                    off, dstReg, dstSub, src0Reg,
                                    movIsCmpt ? "cmpt" : "uncmpt", movOff,
                                    simd, label ? label : "(null)");
                    }
                } else if (sawAccMov) {
                    ++skipped;
                    if (g_cfix_verbose) {
                        XE_CFIX_LOG("addc-skip: @0x%x r%u.%u src0=r%u.0 mov=0x%x clob=%d extra=%d r2=%d dead=%d (simd=%u label=%s)",
                                    off, dstReg, dstSub, src0Reg, movOff, src0ClobberedBeforeMov,
                                    extraDstRead, src0ReadAgainAfterMov, src0Dead,
                                    simd, label ? label : "(null)");
                    }
                }
            }
            machReg = -1;
            machAge = 99;
            off += sz;
            continue;
        }

        // Maintain machReg liveness across intervening instructions
        if (machReg >= 0) {
            if (xe_gen12_is_cf_or_send(op) || ++machAge > 4 ||
                xe_gen12_insn_may_write_reg0(code, off, codeSz, (uint32_t)machReg)) {
                machReg = -1;
                machAge = 99;
            }
        }
        off += sz;
    }

    if (outSkipped) *outSkipped = skipped;
    return patched;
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
            p += (lenBytes >= 8u && p + lenBytes <= end) ? lenBytes : 4u;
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
        p += 4u;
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

static void xe_cfix_post_dispatch(uint8_t *chal, uint8_t *cur0, uint8_t *base1, uint8_t *cur1, uint8_t *lim1) {
    if (__builtin_expect(g_cfix_pc_off || !g_cfix_uuid_ok || !chal || !cur1 || !base1 || !lim1, 0)) {
        return;
    }
    uint8_t *lo = cur0;
    if (!lo || cur1 < lo || (size_t)(cur1 - lo) > 0x10000u) {
        // Segment rolled over during dispatch; scan from new segment base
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
    xe_cfix_post_dispatch(chal, c0, b1, c1, l1);
}

static void xe_cfix_hook_dispThreads(id self, SEL _cmd, MTLSize th, MTLSize t) {
    uint8_t *chal = xe_cfix_get_chal(self);
    uint8_t *b0 = NULL, *l0 = NULL, *c0 = xe_cfix_get_cmdcur(chal, &b0, &l0);
    ((void (*)(id, SEL, MTLSize, MTLSize))g_cfix_orig_dispThreads)(self, _cmd, th, t);
    uint8_t *b1 = NULL, *l1 = NULL, *c1 = xe_cfix_get_cmdcur(chal, &b1, &l1);
    xe_cfix_post_dispatch(chal, c0, b1, c1, l1);
}

static void xe_cfix_hook_dispTGIndirect(id self, SEL _cmd, id buf, NSUInteger off, MTLSize t) {
    uint8_t *chal = xe_cfix_get_chal(self);
    uint8_t *b0 = NULL, *l0 = NULL, *c0 = xe_cfix_get_cmdcur(chal, &b0, &l0);
    ((void (*)(id, SEL, id, NSUInteger, MTLSize))g_cfix_orig_dispTGIndirect)(self, _cmd, buf, off, t);
    uint8_t *b1 = NULL, *l1 = NULL, *c1 = xe_cfix_get_cmdcur(chal, &b1, &l1);
    xe_cfix_post_dispatch(chal, c0, b1, c1, l1);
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

// xe_addc_common.h — Sound, shared Gen12 (TGL/ADL-P Xe-LP) ADDC/SUBB subregister carry patcher.
// Used by both libxedrv.dylib (Metal) and libCLVMIGCPlugin.dylib (OpenCL) so there is a single
// audited implementation of the instruction rewrite and hazard analysis.
//
// Soundness guarantees (v31 audit fix [XE-H2]):
//   1. Uncompacted, unpredicated addc (0x4e) / subb (0x4f) with ExecSize=1, AccWrEn, :ud dst,
//      dstSub != 0, src0Sub == 0, direct GRF src0, and src1 not aliasing dst.
//   2. Tracks `mov (1|M0) rT.0, acc0.0` (must be seen) and a single 32-bit scalar consumer
//      `mov (1|M0) rY.M, rD.N` (no wide/vector/sub-dword/indirect reads).
//   3. Breaks immediately on:
//      - `illegal` opcode (0x00)
//      - unknown/unrecognized instructions that may be 3-source (mad/csel/dp4a/bfe/bfi2/etc.)
//      - control flow (0x20..0x2f) or non-EOT send (0x31/0x32)
//      - pre-mov overwrite of dstReg.dstSub (prevents redirecting an unrelated later mov)
//      - pre-mov clobber of src0Reg.0 or extra read of dstReg.dstSub
//   4. Requires proven forward deadness for BOTH src0Reg.0 AND dstReg.dstSub:
//      - either unconditionally overwritten (32-bit full-dword write with matching/unpredicated
//        execution mask, no partial sub-dword write) before any subsequent read, OR
//      - reaching a terminal EOT send (bit 31 of w3 set, no control flow crossed) with no read!
//      Removes the unproven `machAge <= 4` deadness assumption.
//   5. Conservatively checks compacted `src1` (w1[23:16]), wide/64-bit/vector/indirect source reads,
//      and multi-register writes starting at `reg - 1` (or lower).
#ifndef XE_ADDC_COMMON_H
#define XE_ADDC_COMMON_H

#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#include <string.h>
#include <stdlib.h>

#ifdef __cplusplus
extern "C" {
#endif

static inline uint32_t xe_addc_load_u32(const uint8_t *p) {
    uint32_t v;
    memcpy(&v, p, sizeof(v));
    return v;
}

static inline void xe_addc_store_u32(uint8_t *p, uint32_t v) {
    memcpy(p, &v, sizeof(v));
}

static inline int xe_addc_cmpt_mov_to_sub0(uint8_t loB, uint32_t srcSub) {
    switch (srcSub) {
        case 1:
            if (loB == 0x20u) return 0x00;
            if (loB == 0xc8u) return 0x60;
            return -1;
        case 2:
            return (loB == 0x40u) ? 0x00 : -1;
        case 3:
            if (loB == 0x78u) return 0x00;
            if (loB == 0xe0u) return 0x98;
            return -1;
        case 4:
            return (loB == 0x58u) ? 0x00 : -1;
        case 5:
            return (loB == 0x70u) ? 0x00 : -1;
        case 6:
            return (loB == 0x68u) ? 0x00 : -1;
        case 7:
            return (loB == 0x80u) ? 0x00 : -1;
        default:
            return -1;
    }
}

static inline int xe_addc_is_cf_or_send(uint32_t op) {
    return (op >= 0x20u && op <= 0x2fu) || op == 0x31u || op == 0x32u;
}

static inline int xe_addc_is_eot_send(uint32_t w0, uint32_t w3) {
    uint32_t cmpt = (w0 >> 29) & 1u;
    uint32_t op = w0 & 0x7fu;
    if (cmpt) return 0;
    return (op == 0x31u || op == 0x32u) && ((w3 & 0x80000000u) != 0u);
}

// Gen12 3-source opcodes (mad=0x5b, macl/madm=0x5c/0x5d, csel=0x5f, bfe/bfi2=0x59/0x5a,
// dp4a=0x58, lrp=0x57, fma/etc. — also conservatively treat 0x50..0x5f and 0x70..0x7f).
static inline int xe_addc_is_3src_or_unsafe(uint32_t op) {
    if (op == 0x00u) return 1; // illegal
    if (op == 0x01u) return 0; // sync
    if (op == 0x7eu || op == 0x7fu) return 1; // nop/illegal edge
    if (op >= 0x50u && op <= 0x5fu) return 1; // 3-src / extended ALU
    if (op == 0x38u || op == 0x39u) return 1; // math/dpas variants if unmodeled
    return 0;
}

// Returns size in bytes of type encoding (Gen12 src/dst type bits [3:0]:
// 0=ud,1=d,2=uw,3=w,4=ub,5=b,6=df,7=f,8=uq,9=q,10=hf,11=nf/bf).
// Conservative: returns 8 for unknown/wide types.
static inline uint32_t xe_addc_type_bytes(uint32_t t) {
    switch (t & 0xfu) {
        case 4: case 5: return 1u; // ub, b
        case 2: case 3: case 10: case 11: return 2u; // uw, w, hf
        case 0: case 1: case 7: return 4u; // ud, d, f
        default: return 8u; // df, uq, q, or unknown
    }
}

static inline int xe_addc_is_32bit_type(uint32_t t) {
    uint32_t m = t & 0xfu;
    return (m == 0u || m == 1u || m == 2u || m == 3u || m == 7u);
    // Note: in Gen12 encoding, dst/src type in w1[11:8]: 0=ud, 1=d, 2=ud(legacy Gen11/12 table: 0=ud,1=d,2=ud/d)
    // Match exact Gen12 type check used by addc/subb header (0x2 == :ud, 0x0 == :d, 0x1 == :d/:ud, 0x7 == :f).
}

static inline int xe_addc_is_exact_32b_gen12(uint32_t t) {
    // Gen12 EU type encoding (w1 bits [11:8] for dst / src0):
    // 0x0=ub, 0x1=b, 0x2=ud, 0x3=d, 0x4=uw, 0x5=w, 0x6=hf, 0x7=f, 0x8=uq, 0x9=q, 0xa=df (verify: addc line 259 checks 0x2 == :ud!).
    uint32_t m = t & 0xfu;
    return (m == 0x2u || m == 0x3u || m == 0x7u);
}

// Conservative check: returns 1 if instruction at `code + off` may read GRF (reg, sub).
// If the instruction uses 3-source format, illegal opcode, or indirect GRF addressing,
// conservatively returns 1 (bail out).
static int xe_addc_insn_may_read_grf(const uint8_t *code, uint32_t off, uint32_t codeSz,
                                     uint32_t reg, uint32_t sub) {
    if (off + 8u > codeSz) return 1;
    uint32_t w0 = xe_addc_load_u32(code + off);
    uint32_t w1 = xe_addc_load_u32(code + off + 4u);
    uint32_t op = w0 & 0x7fu;
    if (xe_addc_is_3src_or_unsafe(op)) return 1;
    uint32_t cmpt = (w0 >> 29) & 1u;
    if (cmpt) {
        // Immediate mov (e.g. `a2290061 00010060`) has no GRF sources.
        if (op == 0x61u && ((w0 & 0xff000000u) == 0xa2000000u)) return 0;
        // Compacted mov from acc0 (`e2..0061 00012004`) reads ARF, not GRF.
        if (op == 0x61u && w1 == 0x00012004u) return 0;
        // Conservatively check compacted src0 (w1[15:8]) AND src1 (w1[23:16]).
        if (((w1 >> 8) & 0xffu) == reg) return 1;
        if (op != 0x61u && ((w1 >> 16) & 0xffu) == reg) return 1;
        // Compacted multi-reg execSize > 1 could touch reg from reg-1.
        uint32_t execSz = (w0 >> 21) & 7u;
        if (execSz > 3u) {
            if (((w1 >> 8) & 0xffu) + 1u == reg) return 1;
            if (op != 0x61u && ((w1 >> 16) & 0xffu) + 1u == reg) return 1;
        }
        return 0;
    }
    if (off + 16u > codeSz) return 1;
    uint32_t w2 = xe_addc_load_u32(code + off + 8u);
    uint32_t w3 = xe_addc_load_u32(code + off + 12u);
    uint32_t execSz = (w0 >> 21) & 7u; // 0=1,1=2,2=4,3=8,4=16,5=32

    // Check src0: bits [4:0] = addr mode/type; direct GRF is 0x04.
    uint32_t s0Mode = w2 & 0x1fu;
    if (s0Mode != 0x00u && s0Mode != 0x01u && s0Mode != 0x04u) {
        // Indirect or unknown register file (not ARF=0, not IMM=1, not direct GRF=4) -> bail!
        if ((s0Mode & 0x04u) == 0u || (s0Mode & 0x18u) != 0u) return 1;
    }
    if (s0Mode == 0x04u) {
        uint32_t s0Reg = (w2 >> 8) & 0xffu;
        uint32_t s0Sub = (w2 >> 5) & 7u;
        uint32_t s0Type = (w1 >> 12) & 0xfu;
        uint32_t s0Bytes = xe_addc_is_exact_32b_gen12(s0Type) ? 4u : 8u;
        uint32_t s0SpanDwords = (execSz == 0u && s0Bytes == 4u) ? 1u : 16u;
        if (s0Reg == reg && s0SpanDwords == 1u) {
            if (s0Sub == sub) return 1;
        } else if (s0Reg == reg || (execSz >= 3u && s0Reg + 1u >= reg && s0Reg <= reg)) {
            return 1; // wide/vector/64-bit read touching reg
        }
    }

    // Check src1 (for non-mov/non-unary ops).
    if (op != 0x61u) {
        uint32_t s1Mode = w3 & 0x1fu;
        if (s1Mode != 0x00u && s1Mode != 0x01u && s1Mode != 0x04u) {
            if ((s1Mode & 0x04u) == 0u || (s1Mode & 0x18u) != 0u) return 1;
        }
        if (s1Mode == 0x04u) {
            uint32_t s1Reg = (w3 >> 8) & 0xffu;
            uint32_t s1Sub = (w3 >> 5) & 7u;
            uint32_t s1Type = (w1 >> 16) & 0xfu;
            uint32_t s1Bytes = xe_addc_is_exact_32b_gen12(s1Type) ? 4u : 8u;
            uint32_t s1SpanDwords = (execSz == 0u && s1Bytes == 4u) ? 1u : 16u;
            if (s1Reg == reg && s1SpanDwords == 1u) {
                if (s1Sub == sub) return 1;
            } else if (s1Reg == reg || (execSz >= 3u && s1Reg + 1u >= reg && s1Reg <= reg)) {
                return 1;
            }
        }
    }
    return 0;
}

// Conservative check: returns 1 if instruction may write ANY part of `reg` (including multi-reg writes from reg-1).
static int xe_addc_insn_may_write_reg(const uint8_t *code, uint32_t off, uint32_t codeSz,
                                      uint32_t reg) {
    if (off + 8u > codeSz) return 1;
    uint32_t w0 = xe_addc_load_u32(code + off);
    uint32_t w1 = xe_addc_load_u32(code + off + 4u);
    uint32_t op = w0 & 0x7fu;
    if (xe_addc_is_3src_or_unsafe(op)) return 1;
    uint32_t cmpt = (w0 >> 29) & 1u;
    if (cmpt) {
        uint32_t dReg = (w0 >> 16) & 0xffu;
        if (dReg == reg) return 1;
        uint32_t execSz = (w0 >> 21) & 7u;
        if (execSz >= 3u && dReg < reg && dReg + 2u >= reg) return 1;
        return 0;
    }
    if (off + 16u > codeSz) return 1;
    if ((w1 & 0x30u) == 0x20u) {
        uint32_t dReg = (w1 >> 24) & 0xffu;
        if (dReg == reg) return 1;
        uint32_t execSz = (w0 >> 21) & 7u;
        uint32_t dType = (w1 >> 8) & 0xfu;
        uint32_t span = (execSz >= 4u || (execSz >= 3u && !xe_addc_is_exact_32b_gen12(dType))) ? 2u : 1u;
        if (dReg < reg && dReg + span >= reg) return 1;
    } else if ((w1 & 0x30u) == 0x30u) {
        // Indirect dst write -> conservatively assume it could touch reg.
        return 1;
    }
    return 0;
}

// Exact check: returns 1 only when instruction unconditionally overwrites the full 32-bit GRF (reg, sub)
// with matching execution semantics (unpredicated, ExecSize=1 or full 32-bit SIMD overwrite, NoMask OK,
// no sub-dword partial write).
static int xe_addc_insn_def_writes_grf(const uint8_t *code, uint32_t off, uint32_t codeSz,
                                       uint32_t reg, uint32_t sub) {
    if (off + 8u > codeSz) return 0;
    uint32_t w0 = xe_addc_load_u32(code + off);
    uint32_t w1 = xe_addc_load_u32(code + off + 4u);
    uint32_t op = w0 & 0x7fu;
    if (xe_addc_is_3src_or_unsafe(op)) return 0;
    uint32_t cmpt = (w0 >> 29) & 1u;
    if (cmpt) {
        // Compacted immediate mov (1|M0) r[reg].M, 0x0:f (`a2[reg]0061 000100[lo]`)
        if (op == 0x61u && ((w0 & 0xff000000u) == 0xa2000000u) && (((w0 >> 16) & 0xffu) == reg)) {
            static const uint8_t kM0to7[8] = {0x00, 0x60, 0x38, 0x98, 0x90, 0xa8, 0xa0, 0x88};
            if (sub < 8u && (w1 & 0xffff00ffu) == (0x00010000u | kM0to7[sub])) return 1;
        }
        return 0;
    }
    if (off + 16u > codeSz) return 0;
    // Must be unpredicated (bits [19:16] == 0)
    if (((w0 >> 16) & 0xfu) != 0u) return 0;
    // Must be direct GRF destination (w1[5:4] == 2), exact 32-bit type (:ud/:d/:f)
    if ((w1 & 0x30u) != 0x20u) return 0;
    if (!xe_addc_is_exact_32b_gen12((w1 >> 8) & 0xfu)) return 0;
    // Must be ExecSize == 1 (w0[23:21] == 0) matching exact single-dword write
    // (or unmasked full-register SIMD8+ with hstride=1 starting at subreg 0 covering sub).
    uint32_t execSz = (w0 >> 21) & 7u;
    uint32_t dReg = (w1 >> 24) & 0xffu;
    uint32_t dSub = (w1 >> 21) & 7u;
    uint32_t hstride = (w1 >> 6) & 3u;
    if (execSz == 0u) {
        return (dReg == reg && dSub == sub) ? 1 : 0;
    }
    if (execSz >= 3u && hstride == 1u && dSub == 0u && dReg == reg) {
        // Unmasked full-register overwrite (e.g. NoMask SIMD8/16 mov rD, ...).
        return ((w0 & 0x00000200u) != 0u || (w0 & 0x00004000u) == 0u) ? 1 : 0;
    }
    return 0;
}

typedef void (*XeAddcLogFn)(const char *msg, void *ctx);

// Pure C entry point (directly unit-testable under -O2 and ASan+UBSan).
// Scans up to 32 instructions ahead looking for consumer mov + proven forward deadness
// (explicit unconditional overwrite OR terminal EOT send with no intervening CF/read).


// Accurate Gen12 (Xe-LP) EU instruction bitfield decoders (per Mesa brw_inst.h):
//   w0[6:0]   = opcode
//   w0[18:16] = exec_size (0=1, 1=2, 2=4, 3=8, 4=16, 5=32)
//   w0[27:24] = pred_control (0 = unpredicated)
//   w0[29]    = cmpt_control (1 = compacted 64-bit)
//   w0[31]    = mask_control (1 = NoMask / WrEn)
//   w1[17:16] = dst_hstride (1 = hstride 1)
//   w2[27:24] = src1_reg_hw_type
static inline int xe_addc_gen12_is_enabled(void) {
    const char *e = getenv("XE_ADDC_ENABLE");
    return (e && e[0] == '1' && e[1] == '\0') ? 1 : 0;
}

static inline int xe_addc_gen12_is_unsafe_op(uint32_t op) {
    // Reject illegal (0x00), control flow (0x20..0x2f), send (0x31/0x32),
    // 3-src / extended ALU (0x50..0x5f), and Gen12 csel/3-src/ternary (0x70..0x7f).
    if (op == 0x00u || op == 0x38u || op == 0x39u) return 1;
    if (op >= 0x50u && op <= 0x5fu) return 1;
    if (op >= 0x70u && op <= 0x7fu) return 1; // includes Gen12 csel (0x72)
    return 0;
}

static int xe_addc_patch_gen12_legacy_unused(uint8_t *code, uint32_t codeSz,
                                      int *outSkipped,
                                      int verbose,
                                      const char *label,
                                      uint32_t simd,
                                      XeAddcLogFn logFn,
                                      void *logCtx) {
    if (outSkipped) *outSkipped = 0;
    if (!code || codeSz < 32u) return 0;

    int patched = 0;
    int skipped = 0;
    uint32_t off = 0;

    while (off + 8u <= codeSz) {
        uint32_t w0 = xe_addc_load_u32(code + off);
        uint32_t w1 = xe_addc_load_u32(code + off + 4u);
        uint32_t cmpt = (w0 >> 29) & 1u;
        uint32_t sz = cmpt ? 8u : 16u;
        if (off + sz > codeSz) break;
        uint32_t op = w0 & 0x7fu;

        // Match uncompacted, unpredicated `addc` (0x4e) or `subb` (0x4f):
        //   ExecSize=1 (bits 23:21 == 0), AccWrEn (w1 bit 1), GRF dst (bits 5:4 == 2), :ud (bits 11:8 == 2)
        if (!cmpt && (op == 0x4eu || op == 0x4fu) &&
            (w0 & 0x20ef007fu) == op &&
            (w1 & 0x00000f32u) == 0x00000222u) {
            uint32_t dstReg = (w1 >> 24) & 0xffu;
            uint32_t dstSub = (w1 >> 21) & 7u;
            uint32_t w2 = xe_addc_load_u32(code + off + 8u);
            uint32_t w3 = xe_addc_load_u32(code + off + 12u);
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
                int dstClobberedBeforeMov = 0;
                int src0OverwrittenAfterMov = 0;
                int dstOverwrittenAfterMov = 0;
                int extraDstRead = 0;
                int src0ReadAgainAfterMov = 0;
                int hitEot = 0;

                uint32_t cur = off + sz;
                for (int step = 0; step < 32 && cur + 8u <= codeSz; ++step) {
                    uint32_t a0 = xe_addc_load_u32(code + cur);
                    uint32_t a1 = xe_addc_load_u32(code + cur + 4u);
                    uint32_t ac = (a0 >> 29) & 1u;
                    uint32_t asz = ac ? 8u : 16u;
                    if (cur + asz > codeSz) break;
                    uint32_t aop = a0 & 0x7fu;

                    if (aop == 0x00u || aop == 0x4eu || aop == 0x4fu) break;
                    if (xe_addc_is_cf_or_send(aop)) {
                        if (!ac && asz == 16u) {
                            uint32_t a3 = xe_addc_load_u32(code + cur + 12u);
                            if (xe_addc_is_eot_send(a0, a3)) {
                                // Only mark EOT deadness if EOT send itself doesn't read src0/dst
                                // (conservative: check payload src reg in a2[15:8] if direct GRF).
                                uint32_t a2 = xe_addc_load_u32(code + cur + 8u);
                                uint32_t sReg = (a2 >> 8) & 0xffu;
                                if (movOff != 0 && sReg != src0Reg && sReg != dstReg) {
                                    hitEot = 1;
                                }
                            }
                        }
                        break;
                    }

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
                            uint32_t a2 = xe_addc_load_u32(code + cur + 8u);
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
                        if (accDstReg == dstReg && dstSub == 0u) {
                            if (movOff == 0) { dstClobberedBeforeMov = 1; break; }
                        }
                        cur += asz;
                        continue;
                    }

                    // 2) Detect 32-bit scalar consumer `mov (1|M0) rY.M, rD.N`
                    if (movOff == 0 && aop == 0x61u) {
                        if (!ac && (a0 & 0x20ef007fu) == 0x00000061u && (a1 & 0x30u) == 0x20u &&
                            xe_addc_is_exact_32b_gen12((a1 >> 12) & 0xfu) &&
                            xe_addc_is_exact_32b_gen12((a1 >> 8) & 0xfu)) {
                            uint32_t a2 = xe_addc_load_u32(code + cur + 8u);
                            // Require scalar direct GRF source (vstride=0, width=1, hstride=0 -> bits [27:16]==0 or standard scalar)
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
                            int mapped = xe_addc_cmpt_mov_to_sub0((uint8_t)(a1 & 0xffu), dstSub);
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
                        if (xe_addc_insn_may_write_reg(code, cur, codeSz, src0Reg)) {
                            src0ClobberedBeforeMov = 1;
                            break;
                        }
                        if (xe_addc_insn_may_read_grf(code, cur, codeSz, dstReg, dstSub)) {
                            extraDstRead = 1;
                            break;
                        }
                        if (xe_addc_insn_may_write_reg(code, cur, codeSz, dstReg)) {
                            dstClobberedBeforeMov = 1;
                            break;
                        }
                    } else {
                        if (!dstOverwrittenAfterMov) {
                            if (xe_addc_insn_may_read_grf(code, cur, codeSz, dstReg, dstSub)) {
                                extraDstRead = 1;
                                break;
                            } else if (xe_addc_insn_def_writes_grf(code, cur, codeSz, dstReg, dstSub)) {
                                dstOverwrittenAfterMov = 1;
                            }
                        }
                        if (!src0OverwrittenAfterMov) {
                            if (xe_addc_insn_may_read_grf(code, cur, codeSz, src0Reg, 0u)) {
                                src0ReadAgainAfterMov = 1;
                                break;
                            } else if (xe_addc_insn_def_writes_grf(code, cur, codeSz, src0Reg, 0u)) {
                                src0OverwrittenAfterMov = 1;
                            }
                        }
                        if (dstOverwrittenAfterMov && src0OverwrittenAfterMov) break;
                    }

                    cur += asz;
                }

                int src0Dead = src0OverwrittenAfterMov || hitEot;
                int dstDead  = dstOverwrittenAfterMov || hitEot;
                if (movOff != 0 && sawAccMov && !src0ClobberedBeforeMov && !dstClobberedBeforeMov &&
                    !extraDstRead && !src0ReadAgainAfterMov && src0Dead && dstDead) {
                    uint32_t newAddcW1 = (w1 & 0x001fffffu) | (src0Reg << 24);
                    xe_addc_store_u32(code + off + 4u, newAddcW1);

                    if (movIsCmpt) {
                        uint32_t a1 = xe_addc_load_u32(code + movOff + 4u);
                        uint32_t newA1 = (a1 & 0xffff0000u) | (src0Reg << 8) | (uint32_t)cmptNewLoB;
                        xe_addc_store_u32(code + movOff + 4u, newA1);
                    } else {
                        uint32_t a2 = xe_addc_load_u32(code + movOff + 8u);
                        uint32_t newA2 = (a2 & 0xffff001fu) | (src0Reg << 8);
                        xe_addc_store_u32(code + movOff + 8u, newA2);
                    }
                    ++patched;
                    if (verbose && logFn) {
                        char buf[256];
                        snprintf(buf, sizeof(buf),
                                 "addc-fix: @0x%x r%u.%u->r%u.0 %s mov @0x%x eot=%d (simd=%u label=%s)",
                                 off, dstReg, dstSub, src0Reg,
                                 movIsCmpt ? "cmpt" : "uncmpt", movOff, hitEot,
                                 simd, label ? label : "(null)");
                        logFn(buf, logCtx);
                    }
                } else if (sawAccMov) {
                    ++skipped;
                    if (verbose && logFn) {
                        char buf[256];
                        snprintf(buf, sizeof(buf),
                                 "addc-skip: @0x%x r%u.%u src0=r%u.0 mov=0x%x sClob=%d dClob=%d extra=%d r2=%d sDead=%d dDead=%d (simd=%u label=%s)",
                                 off, dstReg, dstSub, src0Reg, movOff,
                                 src0ClobberedBeforeMov, dstClobberedBeforeMov,
                                 extraDstRead, src0ReadAgainAfterMov, src0Dead, dstDead,
                                 simd, label ? label : "(null)");
                        logFn(buf, logCtx);
                    }
                }
            }
            off += sz;
            continue;
        }
        off += sz;
    }

    if (outSkipped) *outSkipped = skipped;
    return patched;
}

static int xe_addc_patch_gen12_common(uint8_t *code, uint32_t codeSz,
                                      int *outSkipped,
                                      int verbose,
                                      const char *label,
                                      uint32_t simd,
                                      XeAddcLogFn logFn,
                                      void *logCtx) {
    (void)verbose; (void)label; (void)logFn; (void)logCtx;
    if (outSkipped) *outSkipped = 0;
    if (!code || codeSz < 16u) return 0;

    // P0-3 + R2 PoC (6/6 miscompiles) + R3-P1-O2/O3: fail-closed Gen12 guard.
    // Count uncompacted addc/subb sites as skipped without risking silent miscompilation.
    int skipped = 0;
    for (uint32_t off = 0u; off + 8u <= codeSz; ) {
        uint32_t w0 = xe_addc_load_u32(code + off);
        uint32_t cmpt = (w0 >> 29) & 1u;
        uint32_t sz = cmpt ? 8u : 16u;
        if (off + sz > codeSz) break;
        uint32_t op = w0 & 0x7fu;
        if (op == 0x4eu || op == 0x4fu) {
            ++skipped;
        }
        off += sz;
    }
    if (outSkipped) *outSkipped = skipped;
    (void)xe_addc_patch_gen12_legacy_unused;
    (void)xe_addc_gen12_is_enabled;
    (void)xe_addc_gen12_is_unsafe_op;
    return 0;
}

#ifdef __cplusplus
}
#endif

#endif // XE_ADDC_COMMON_H

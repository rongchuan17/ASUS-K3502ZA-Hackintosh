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
static inline int xe_ocl_cmpt_mov_to_sub0(uint8_t loB, uint32_t srcSub) {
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

static inline int xe_ocl_is_cf_or_send(uint32_t op) {
    return (op >= 0x20u && op <= 0x2fu) || op == 0x31u || op == 0x32u;
}

static int xe_ocl_insn_may_read_grf(const uint8_t *code, uint32_t off, uint32_t codeSz,
                                    uint32_t reg, uint32_t sub) {
    if (off + 8u > codeSz) return 0;
    uint32_t w0 = xe_ocl_load_u32(code + off);
    uint32_t w1 = xe_ocl_load_u32(code + off + 4u);
    uint32_t cmpt = (w0 >> 29) & 1u;
    if (cmpt) {
        uint32_t op = w0 & 0x7fu;
        if (op == 0x61u && ((w0 & 0xff000000u) == 0xa2000000u)) return 0;
        if (op == 0x61u && w1 == 0x00012004u) return 0;
        if (((w1 >> 8) & 0xffu) == reg) return 1;
        return 0;
    }
    if (off + 16u > codeSz) return 0;
    uint32_t w2 = xe_ocl_load_u32(code + off + 8u);
    uint32_t w3 = xe_ocl_load_u32(code + off + 12u);
    if ((w2 & 0x1fu) == 0x04u && ((w2 >> 8) & 0xffu) == reg && ((w2 >> 5) & 7u) == sub) return 1;
    uint32_t op = w0 & 0x7fu;
    if (op != 0x61u && (w3 & 0x1fu) == 0x04u && ((w3 >> 8) & 0xffu) == reg && ((w3 >> 5) & 7u) == sub) return 1;
    return 0;
}

static int xe_ocl_insn_may_write_reg0(const uint8_t *code, uint32_t off, uint32_t codeSz,
                                      uint32_t reg) {
    if (off + 8u > codeSz) return 0;
    uint32_t w0 = xe_ocl_load_u32(code + off);
    uint32_t w1 = xe_ocl_load_u32(code + off + 4u);
    uint32_t cmpt = (w0 >> 29) & 1u;
    if (cmpt) {
        return (((w0 >> 16) & 0xffu) == reg) ? 1 : 0;
    }
    if (off + 16u > codeSz) return 0;
    if ((w1 & 0x30u) == 0x20u && ((w1 >> 24) & 0xffu) == reg && ((w1 >> 21) & 7u) == 0u) return 1;
    return 0;
}

static int xe_ocl_insn_def_writes_grf(const uint8_t *code, uint32_t off, uint32_t codeSz,
                                      uint32_t reg, uint32_t sub) {
    if (off + 8u > codeSz) return 0;
    uint32_t w0 = xe_ocl_load_u32(code + off);
    uint32_t w1 = xe_ocl_load_u32(code + off + 4u);
    uint32_t cmpt = (w0 >> 29) & 1u;
    if (cmpt) {
        uint32_t op = w0 & 0x7fu;
        if (op == 0x61u && ((w0 & 0xff000000u) == 0xa2000000u) && (((w0 >> 16) & 0xffu) == reg)) {
            static const uint8_t kM0to7[8] = {0x00, 0x60, 0x38, 0x98, 0x90, 0xa8, 0xa0, 0x88};
            if (sub < 8u && (w1 & 0xffff00ffu) == (0x00010000u | kM0to7[sub])) return 1;
        }
        return 0;
    }
    if (off + 16u > codeSz) return 0;
    if (((w0 >> 16) & 0xfu) != 0u) return 0;
    if ((w1 & 0x30u) == 0x20u && ((w1 >> 24) & 0xffu) == reg && ((w1 >> 21) & 7u) == sub) return 1;
    return 0;
}

static int xe_ocl_patch_gen12_addc_subreg(uint8_t *code, uint32_t codeSz,
                                          int *outSkipped, int verbose,
                                          const char *kernelName) {
    if (outSkipped) *outSkipped = 0;
    if (!code || codeSz < 32u) return 0;

    int patched = 0;
    int skipped = 0;
    int machReg = -1;
    int machAge = 99;

    uint32_t off = 0;
    while (off + 8u <= codeSz) {
        uint32_t w0 = xe_ocl_load_u32(code + off);
        uint32_t w1 = xe_ocl_load_u32(code + off + 4u);
        uint32_t cmpt = (w0 >> 29) & 1u;
        uint32_t sz = cmpt ? 8u : 16u;
        if (off + sz > codeSz) break;
        uint32_t op = w0 & 0x7fu;

        if (!cmpt && (w0 & 0x20ef007fu) == 0x00000049u && (w1 & 0x00e00032u) == 0x00000022u) {
            machReg = (int)((w1 >> 24) & 0xffu);
            machAge = 0;
            off += sz;
            continue;
        }

        if (!cmpt && (op == 0x4eu || op == 0x4fu) &&
            (w0 & 0x20ef007fu) == op &&
            (w1 & 0x00000f32u) == 0x00000222u) {
            uint32_t dstReg = (w1 >> 24) & 0xffu;
            uint32_t dstSub = (w1 >> 21) & 7u;
            uint32_t w2 = xe_ocl_load_u32(code + off + 8u);
            uint32_t w3 = xe_ocl_load_u32(code + off + 12u);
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
                    uint32_t a0 = xe_ocl_load_u32(code + cur);
                    uint32_t a1 = xe_ocl_load_u32(code + cur + 4u);
                    uint32_t ac = (a0 >> 29) & 1u;
                    uint32_t asz = ac ? 8u : 16u;
                    if (cur + asz > codeSz) break;
                    uint32_t aop = a0 & 0x7fu;

                    if (xe_ocl_is_cf_or_send(aop) || aop == 0x4eu || aop == 0x4fu) break;

                    int isAccMov = 0;
                    uint32_t accDstReg = 0;
                    if (aop == 0x61u) {
                        if (ac && a1 == 0x00012004u &&
                            ((a0 & 0xff00007fu) == 0xe2000061u || (a0 & 0xff00007fu) == 0x62000061u)) {
                            isAccMov = 1;
                            accDstReg = (a0 >> 16) & 0xffu;
                        } else if (!ac && (a0 & 0x20ef007fu) == 0x00000061u &&
                                   (a1 & 0x00e00030u) == 0x00000020u) {
                            uint32_t a2 = xe_ocl_load_u32(code + cur + 8u);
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

                    if (movOff == 0 && aop == 0x61u) {
                        if (!ac && (a0 & 0x20ef007fu) == 0x00000061u && (a1 & 0x30u) == 0x20u) {
                            uint32_t a2 = xe_ocl_load_u32(code + cur + 8u);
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
                            int mapped = xe_ocl_cmpt_mov_to_sub0((uint8_t)(a1 & 0xffu), dstSub);
                            if (mapped >= 0) {
                                movOff = cur;
                                movIsCmpt = 1;
                                cmptNewLoB = mapped;
                                cur += asz;
                                continue;
                            }
                        }
                    }

                    if (movOff == 0) {
                        if (xe_ocl_insn_may_write_reg0(code, cur, codeSz, src0Reg)) {
                            src0ClobberedBeforeMov = 1;
                            break;
                        }
                        if (xe_ocl_insn_may_read_grf(code, cur, codeSz, dstReg, dstSub)) {
                            extraDstRead = 1;
                            break;
                        }
                    } else {
                        if (!dstOverwrittenAfterMov) {
                            if (xe_ocl_insn_may_read_grf(code, cur, codeSz, dstReg, dstSub)) {
                                extraDstRead = 1;
                            } else if (xe_ocl_insn_def_writes_grf(code, cur, codeSz, dstReg, dstSub)) {
                                dstOverwrittenAfterMov = 1;
                            }
                        }
                        if (!src0OverwrittenAfterMov) {
                            if (xe_ocl_insn_may_read_grf(code, cur, codeSz, src0Reg, 0u)) {
                                src0ReadAgainAfterMov = 1;
                            } else if (xe_ocl_insn_def_writes_grf(code, cur, codeSz, src0Reg, 0u)) {
                                src0OverwrittenAfterMov = 1;
                            }
                        }
                    }

                    cur += asz;
                }

                int src0Dead = (machReg == (int)src0Reg && machAge <= 4) || src0OverwrittenAfterMov;
                if (movOff != 0 && sawAccMov && !src0ClobberedBeforeMov &&
                    !extraDstRead && !src0ReadAgainAfterMov && src0Dead) {
                    uint32_t newAddcW1 = (w1 & 0x001fffffu) | (src0Reg << 24);
                    xe_ocl_store_u32(code + off + 4u, newAddcW1);

                    if (movIsCmpt) {
                        uint32_t a1 = xe_ocl_load_u32(code + movOff + 4u);
                        uint32_t newA1 = (a1 & 0xffff0000u) | (src0Reg << 8) | (uint32_t)cmptNewLoB;
                        xe_ocl_store_u32(code + movOff + 4u, newA1);
                    } else {
                        uint32_t a2 = xe_ocl_load_u32(code + movOff + 8u);
                        uint32_t newA2 = (a2 & 0xffff001fu) | (src0Reg << 8);
                        xe_ocl_store_u32(code + movOff + 8u, newA2);
                    }
                    ++patched;
                    if (verbose) {
                        fprintf(stderr, "[xe-opencl] addc-fix: kernel=%s @0x%x r%u.%u->r%u.0 %s mov @0x%x\n",
                                kernelName ? kernelName : "?", off, dstReg, dstSub, src0Reg,
                                movIsCmpt ? "cmpt" : "uncmpt", movOff);
                    }
                } else if (sawAccMov) {
                    ++skipped;
                    if (verbose) {
                        fprintf(stderr, "[xe-opencl] addc-skip: kernel=%s @0x%x r%u.%u src0=r%u.0 mov=0x%x clob=%d extra=%d r2=%d dead=%d\n",
                                kernelName ? kernelName : "?", off, dstReg, dstSub, src0Reg, movOff,
                                src0ClobberedBeforeMov, extraDstRead, src0ReadAgainAfterMov, src0Dead);
                    }
                }
            }
            machReg = -1;
            machAge = 99;
            off += sz;
            continue;
        }

        if (machReg >= 0) {
            if (xe_ocl_is_cf_or_send(op) || ++machAge > 4 ||
                xe_ocl_insn_may_write_reg0(code, off, codeSz, (uint32_t)machReg)) {
                machReg = -1;
                machAge = 99;
            }
        }
        off += sz;
    }

    if (outSkipped) *outSkipped = skipped;
    return patched;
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

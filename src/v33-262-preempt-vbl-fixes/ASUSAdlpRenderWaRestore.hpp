#ifndef ASUS_ADLP_RENDER_WA_RESTORE_HPP
#define ASUS_ADLP_RENDER_WA_RESTORE_HPP

#include <stdint.h>

// Re-applies all Gen12 / ADL-P render-domain & shared-GT hardware workarounds
// with explicit per-register applicability, forcewake/fuse gating, satisfaction,
// write attempt, readback verification, and exact failure reason reporting (v9bc).
namespace ASUSAdlpRenderWaRestore {
struct Config {
    bool rowChkEnabled;    // !checkKernelArgument("-ngreennorowchk")
    bool rcsWaEnabled;     // !checkKernelArgument("-ngreennorcswa")
    bool ccsPsmiEnabled;   // !checkKernelArgument("-ngreennoccspsmi")
    bool ffMode2Enabled;   // !checkKernelArgument("-ngreennoffmode2")
    bool gpgpuCmdPreempt;  // default-on in 261 unless -ngreennogpgpucmd
    bool ccsEnabled;       // (RCU_MODE & 1) != 0
    bool objPreemptOff = false; // default-on in 261 unless -ngreenkeepobjp
};

enum class TargetReason : uint8_t {
    NotRun = 0,
    AlreadySatisfied = 1,
    WriteVerified = 2,
    PreUnreadable = 3,
    PostUnreadable = 4,
    ReadbackMismatch = 5,
    FusedOff = 6,
    FwDomainUnacked = 7,
};

// ForceWake ACK bitmask passed into applySharedGtWAsDetailed / applyDetailed
static constexpr uint32_t kFwRenderAcked = 1u << 0;
static constexpr uint32_t kFwGtAcked     = 1u << 1;
static constexpr uint32_t kFwVdbox0Acked = 1u << 2;
static constexpr uint32_t kFwVdbox2Acked = 1u << 3;
static constexpr uint32_t kFwAllAcked    = 0x0Fu;

struct WaGroupReport {
    uint32_t applicableMask;
    uint32_t alreadySatisfiedMask;
    uint32_t attemptedMask;
    uint32_t readbackVerifiedMask;
    uint32_t unverifiableMask;
    uint32_t cgBanksApplicable;
    uint32_t cgBanksSatisfied;
    uint32_t cgBanksVerified;
    uint8_t reasonB9;
    uint8_t reasonB10;
    uint8_t reasonB11;
    uint8_t reasonB12;
    uint8_t cgBankReason[3];
    uint8_t _padReason;
    uint32_t reg9424Pre;
    uint32_t reg9424Post;
    uint32_t cgPost[3];
    uint32_t reg9550Post;
    uint32_t reg7304Post;
    uint32_t vdboxFuse;
    uint32_t fwAckMask;
};

static inline uint32_t packReasons(const WaGroupReport &rep) {
    return static_cast<uint32_t>(rep.reasonB9 & 0xfu)
         | (static_cast<uint32_t>(rep.reasonB10 & 0xfu) << 4)
         | (static_cast<uint32_t>(rep.reasonB11 & 0xfu) << 8)
         | (static_cast<uint32_t>(rep.reasonB12 & 0xfu) << 12)
         | (static_cast<uint32_t>(rep.cgBankReason[0] & 0xfu) << 16)
         | (static_cast<uint32_t>(rep.cgBankReason[1] & 0xfu) << 20)
         | (static_cast<uint32_t>(rep.cgBankReason[2] & 0xfu) << 24);
}

template <typename ReadFn, typename WriteFn>
static inline uint32_t applySharedGtWAsDetailed(
    ReadFn rd,
    WriteFn wr,
    WaGroupReport *outRep,
    uint32_t fwAckMask = kFwAllAcked) {
    WaGroupReport rep{};
    rep.fwAckMask = fwAckMask;
    rep.vdboxFuse = 0xffffffffu;
    const uint32_t b9 = (1u << 9);
    const uint32_t b10 = (1u << 10);
    const uint32_t b11 = (1u << 11);
    const uint32_t b12 = (1u << 12);

    // 9. Wa_14015795083: GEN7_MISCCPCTL (0x9424, in 0x8d00..0x94cf -> FORCEWAKE_GT) clear bit 1 (0x2)
    if ((fwAckMask & kFwGtAcked) == 0u) {
        rep.unverifiableMask |= b9;
        rep.reasonB9 = static_cast<uint8_t>(TargetReason::FwDomainUnacked);
        rep.reg9424Pre = 0xffffffffu;
        rep.reg9424Post = 0xffffffffu;
    } else {
        uint32_t miscPre = rd(0x9424u);
        rep.reg9424Pre = miscPre;
        rep.reg9424Post = miscPre;
        if (miscPre == 0xffffffffu) {
            rep.unverifiableMask |= b9;
            rep.reasonB9 = static_cast<uint8_t>(TargetReason::PreUnreadable);
        } else {
            rep.applicableMask |= b9;
            if ((miscPre & 0x00000002u) == 0u) {
                rep.alreadySatisfiedMask |= b9;
                rep.reasonB9 = static_cast<uint8_t>(TargetReason::AlreadySatisfied);
            } else {
                rep.attemptedMask |= b9;
                wr(0x9424u, miscPre & ~0x00000002u);
                uint32_t miscPost = rd(0x9424u);
                rep.reg9424Post = miscPost;
                if (miscPost != 0xffffffffu && (miscPost & 0x00000002u) == 0u) {
                    rep.readbackVerifiedMask |= b9;
                    rep.reasonB9 = static_cast<uint8_t>(TargetReason::WriteVerified);
                } else {
                    rep.unverifiableMask |= b9;
                    rep.reasonB9 = static_cast<uint8_t>(
                        (miscPost == 0xffffffffu) ? TargetReason::PostUnreadable : TargetReason::ReadbackMismatch);
                }
            }
        }
    }

    // 10. Wa_14011060649: VDBOX_CGCTL3F10 on even VIDEO_DECODE_CLASS instances (VCS0=0x1c3f10, VCS2=0x1d3f10) |= 0x00400000
    // Gated by GEN11_GT_VEBOX_VDBOX_DISABLE (0x9140, under FORCEWAKE_GT) and per-VDBOX forcewake domains.
    if ((fwAckMask & kFwGtAcked) != 0u) {
        rep.vdboxFuse = rd(0x9140u);
    }
    struct VdboxTarget {
        uint32_t reg;
        uint32_t fuseDisableMask;
        uint32_t fwReqMask;
    };
    const VdboxTarget vdTargets[2] = {
        {0x1c3f10u, 1u << 0, kFwVdbox0Acked}, // VCS0 (GEN11_BSD_RING_BASE + 0x3f10)
        {0x1d3f10u, 1u << 2, kFwVdbox2Acked}, // VCS2 (GEN11_BSD3_RING_BASE + 0x3f10)
    };
    bool cgAttemptedAny = false;
    bool cgAllApplicableSatisfied = true;
    bool cgAllApplicableVerified = true;
    uint8_t firstCgFailReason = static_cast<uint8_t>(TargetReason::NotRun);

    for (int i = 0; i < 2; ++i) {
        const uint32_t bit = (1u << i);
        const VdboxTarget &vt = vdTargets[i];
        if (rep.vdboxFuse != 0xffffffffu && (rep.vdboxFuse & vt.fuseDisableMask) != 0u) {
            rep.cgBankReason[i] = static_cast<uint8_t>(TargetReason::FusedOff);
            rep.cgPost[i] = 0u;
            continue;
        }
        rep.cgBanksApplicable |= bit;
        if ((fwAckMask & vt.fwReqMask) == 0u) {
            cgAllApplicableSatisfied = false;
            cgAllApplicableVerified = false;
            rep.cgPost[i] = 0xffffffffu;
            rep.cgBankReason[i] = static_cast<uint8_t>(TargetReason::FwDomainUnacked);
            if (firstCgFailReason == 0u) firstCgFailReason = rep.cgBankReason[i];
            continue;
        }
        uint32_t cgPre = rd(vt.reg);
        rep.cgPost[i] = cgPre;
        if (cgPre == 0xffffffffu) {
            cgAllApplicableSatisfied = false;
            cgAllApplicableVerified = false;
            rep.cgBankReason[i] = static_cast<uint8_t>(TargetReason::PreUnreadable);
            if (firstCgFailReason == 0u) firstCgFailReason = rep.cgBankReason[i];
            continue;
        }
        if ((cgPre & 0x00400000u) != 0u) {
            rep.cgBanksSatisfied |= bit;
            rep.cgBanksVerified |= bit;
            rep.cgBankReason[i] = static_cast<uint8_t>(TargetReason::AlreadySatisfied);
        } else {
            cgAllApplicableSatisfied = false;
            cgAttemptedAny = true;
            wr(vt.reg, cgPre | 0x00400000u);
            uint32_t cgPost = rd(vt.reg);
            rep.cgPost[i] = cgPost;
            if (cgPost != 0xffffffffu && (cgPost & 0x00400000u) != 0u) {
                rep.cgBanksVerified |= bit;
                rep.cgBankReason[i] = static_cast<uint8_t>(TargetReason::WriteVerified);
            } else {
                cgAllApplicableVerified = false;
                rep.cgBankReason[i] = static_cast<uint8_t>(
                    (cgPost == 0xffffffffu) ? TargetReason::PostUnreadable : TargetReason::ReadbackMismatch);
                if (firstCgFailReason == 0u) {
                    firstCgFailReason = rep.cgBankReason[i];
                }
            }
        }
    }
    rep.cgBankReason[2] = static_cast<uint8_t>(TargetReason::NotRun);
    rep.cgPost[2] = 0u;
    if (cgAttemptedAny) rep.attemptedMask |= b10;
    if (rep.cgBanksApplicable != 0u) {
        rep.applicableMask |= b10;
        if (cgAllApplicableVerified) {
            if (cgAllApplicableSatisfied) {
                rep.alreadySatisfiedMask |= b10;
                rep.reasonB10 = static_cast<uint8_t>(TargetReason::AlreadySatisfied);
            } else {
                rep.readbackVerifiedMask |= b10;
                rep.reasonB10 = static_cast<uint8_t>(TargetReason::WriteVerified);
            }
        } else {
            rep.unverifiableMask |= b10;
            rep.reasonB10 = (firstCgFailReason != 0u) ? firstCgFailReason : static_cast<uint8_t>(TargetReason::PreUnreadable);
        }
    } else {
        rep.reasonB10 = static_cast<uint8_t>(TargetReason::FusedOff);
    }

    // 11. Wa_14011059788: GEN10_DFR_RATIO_EN_AND_CHICKEN (0x9550, FORCEWAKE_RENDER) |= 0x0200
    if ((fwAckMask & kFwRenderAcked) == 0u) {
        rep.unverifiableMask |= b11;
        rep.reasonB11 = static_cast<uint8_t>(TargetReason::FwDomainUnacked);
        rep.reg9550Post = 0xffffffffu;
    } else {
        uint32_t dfrPre = rd(0x9550u);
        rep.reg9550Post = dfrPre;
        if (dfrPre == 0xffffffffu) {
            rep.unverifiableMask |= b11;
            rep.reasonB11 = static_cast<uint8_t>(TargetReason::PreUnreadable);
        } else {
            rep.applicableMask |= b11;
            if ((dfrPre & 0x00000200u) != 0u) {
                rep.alreadySatisfiedMask |= b11;
                rep.reasonB11 = static_cast<uint8_t>(TargetReason::AlreadySatisfied);
            } else {
                rep.attemptedMask |= b11;
                wr(0x9550u, dfrPre | 0x00000200u);
                uint32_t dfrPost = rd(0x9550u);
                rep.reg9550Post = dfrPost;
                if (dfrPost != 0xffffffffu && (dfrPost & 0x00000200u) != 0u) {
                    rep.readbackVerifiedMask |= b11;
                    rep.reasonB11 = static_cast<uint8_t>(TargetReason::WriteVerified);
                } else {
                    rep.unverifiableMask |= b11;
                    rep.reasonB11 = static_cast<uint8_t>(
                        (dfrPost == 0xffffffffu) ? TargetReason::PostUnreadable : TargetReason::ReadbackMismatch);
                }
            }
        }
    }

    // 12. Wa_1409142259: GEN11_COMMON_SLICE_CHICKEN3 (0x7304, FORCEWAKE_RENDER, masked) |= 0x0200
    if ((fwAckMask & kFwRenderAcked) == 0u) {
        rep.unverifiableMask |= b12;
        rep.reasonB12 = static_cast<uint8_t>(TargetReason::FwDomainUnacked);
        rep.reg7304Post = 0xffffffffu;
    } else {
        uint32_t cscPre = rd(0x7304u);
        rep.reg7304Post = cscPre;
        if (cscPre == 0xffffffffu) {
            rep.unverifiableMask |= b12;
            rep.reasonB12 = static_cast<uint8_t>(TargetReason::PreUnreadable);
        } else if ((cscPre & 0x00000200u) != 0u) {
            rep.applicableMask |= b12;
            rep.alreadySatisfiedMask |= b12;
            rep.reasonB12 = static_cast<uint8_t>(TargetReason::AlreadySatisfied);
        } else {
            rep.attemptedMask |= b12;
            wr(0x7304u, (0x0200u << 16) | 0x0200u);
            uint32_t cscPost = rd(0x7304u);
            rep.reg7304Post = cscPost;
            if (cscPost != 0xffffffffu) {
                rep.applicableMask |= b12;
                if ((cscPost & 0x00000200u) != 0u) {
                    rep.readbackVerifiedMask |= b12;
                    rep.reasonB12 = static_cast<uint8_t>(TargetReason::WriteVerified);
                } else {
                    rep.unverifiableMask |= b12;
                    rep.reasonB12 = static_cast<uint8_t>(TargetReason::ReadbackMismatch);
                }
            } else {
                rep.unverifiableMask |= b12;
                rep.reasonB12 = static_cast<uint8_t>(TargetReason::PostUnreadable);
            }
        }
    }

    if (outRep) *outRep = rep;
    return rep.alreadySatisfiedMask | rep.readbackVerifiedMask;
}

template <typename ReadFn, typename WriteFn>
static inline uint32_t applySharedGtWAs(ReadFn rd, WriteFn wr, uint32_t fwAckMask = kFwAllAcked) {
    return applySharedGtWAsDetailed(rd, wr, nullptr, fwAckMask);
}

template <typename ReadFn, typename WriteFn>
static inline uint32_t applyDetailed(
    const Config &cfg,
    ReadFn rd,
    WriteFn wr,
    WaGroupReport *outSharedRep,
    uint32_t fwAckMask = kFwAllAcked) {
    if (!cfg.rowChkEnabled) {
        if (outSharedRep) *outSharedRep = WaGroupReport{};
        return 0;
    }
    uint32_t mask = 0;
    const uint32_t rc2Bits = cfg.rcsWaEnabled ? 0xC100u : 0xC000u;
    wr(0xe4f4u, (rc2Bits << 16) | rc2Bits);
    mask |= (1u << 0);

    if (!cfg.rcsWaEnabled) {
        if (outSharedRep) *outSharedRep = WaGroupReport{};
        return mask;
    }

    wr(0x2050u, (0x1080u << 16) | 0x1080u);
    mask |= (1u << 1);

    if (cfg.ccsEnabled && cfg.ccsPsmiEnabled) {
        wr(0x1a050u, (0x1080u << 16) | 0x1080u);
        mask |= (1u << 2);
    }

    wr(0xe48cu, (0x0200u << 16) | 0x0200u);
    mask |= (1u << 3);

    uint32_t gwPre = rd(0x9524u);
    if (gwPre != 0xffffffffu) {
        wr(0x9524u, gwPre | 0x00010000u);
        mask |= (1u << 4);
    }

    if (cfg.ffMode2Enabled) {
        wr(0x6604u, 0xE0040000u);
        mask |= (1u << 5);
    }

    const uint32_t csDbgMask = cfg.objPreemptOff ? 0x0003u : 0x0002u;
    wr(0x20ecu, (csDbgMask << 16) | 0x0002u);
    mask |= (1u << 6);

    wr(0xe18cu, (0x8000u << 16) | 0x8000u);
    mask |= (1u << 7);

    if (cfg.gpgpuCmdPreempt || cfg.objPreemptOff) {
        const uint32_t m2580 = (cfg.gpgpuCmdPreempt ? 0x0006u : 0x0000u)
                             | (cfg.objPreemptOff ? 0x0001u : 0x0000u);
        const uint32_t v2580 = cfg.gpgpuCmdPreempt ? 0x0004u : 0x0000u;
        wr(0x2580u, (m2580 << 16) | v2580); // command-level and/or bit 0 off
        mask |= (1u << 8);
    }

    mask |= applySharedGtWAsDetailed(rd, wr, outSharedRep, fwAckMask);

    (void)rd(0x2050u); // posting read
    return mask;
}

template <typename ReadFn, typename WriteFn>
static inline uint32_t apply(const Config &cfg, ReadFn rd, WriteFn wr, uint32_t fwAckMask = kFwAllAcked) {
    return applyDetailed(cfg, rd, wr, nullptr, fwAckMask);
}
} // namespace ASUSAdlpRenderWaRestore
#endif

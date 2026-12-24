#ifndef ASUS_PREEMPT_POLICY_HPP
#define ASUS_PREEMPT_POLICY_HPP

#include <stdint.h>

// Centralizes ADL-P / Gen12 RCS preemption policy across:
//   1. AppleIntelTGLGraphics::startGraphicsEngine (0x25166, 17-byte f_preempt window)
//   2. startGraphicsEngine post-start MMIO enforcement (0x20ec / 0x2580)
//   3. populateResetRegisterList (V504 IGVector entries for 0x20ec / 0x2580)
//   4. ASUSAdlpRenderWaRestore::applyDetailed (post-GDRST recovery)
//
// Background (25 .gpuRestart dumps, 2026-12-17 .. 2026-12-24):
//   - Live hardware & 24/25 dumps ran with 0x20ec=0x13 (bit 0=1) and
//     0x2580=0x03 (GEN9_PREEMPT_3D_OBJECT_LEVEL=1, GPGPU_THREAD_GROUP_LEVEL=01),
//     and 1/25 (2026-12-17-223825, Class A 0x61040001) ran with 0x2580=0x01
//     (GPGPU_MID_THREAD_LEVEL=00) because 0x2580 is whitelisted in FORCE_TO_NONPRIV4.
//   - 13/25 dumps stall RCS on 0x61040001 (GPGPU_CSR_BASE_ADDRESS) at ACTHD=0x0a000140
//     with INSTDONE_CS=0xffffffff and DSS0..4=0xffffffff (command streamer stalled
//     on GPGPU preemption CSR state while the 3D/compute pipeline is idle).
//   - Previously V504 wrote 0x2580=0x02 (bit 0=0) while startGraphicsEngine left
//     0x2580=0x03 (bit 0=1) and 0x20ec bit 0=1.
//
// Kill-switches (always take precedence):
//   -ngreenkeepobjp   : keep 3D object-level preemption bit 0 enabled
//   -ngreennogpgpucmd : keep GPGPU thread-group level (0x2) instead of command-level (0x4)
//   -ngreennorcswa    : disable default RCS WA / preemption overrides
// Existing opt-in flags (-ngreenffdop, -ngreenobjpoff, -ngreengpgpucmd) remain honored.
namespace ASUSPreemptPolicy {

static constexpr uint8_t kStartPreemptFind[17] = {
    0x8b, 0x90, 0xec, 0x20, 0x00, 0x00, // mov edx, [rax+0x20ec]
    0xba, 0x01, 0x00, 0x01, 0x00,       // mov edx, 0x10001
    0x89, 0x90, 0xec, 0x20, 0x00, 0x00  // mov [rax+0x20ec], edx
};

struct Flags {
    bool xeFix;
    bool rcsWa;
    bool explicitFfDop;
    bool explicitObjPOff;
    bool explicitKeepObjP;
    bool explicitGpgpuCmd;
    bool explicitNoGpgpuCmd;
};

struct Decision {
    bool ffDop;
    bool objOff;
    bool gpgpuCmd;
    bool shouldPatchStart;
    uint32_t csDebugMode1Write;    // masked write for 0x20ec (post-start & recovery)
    uint32_t csChicken1PostWrite;  // masked write for 0x2580 (post-start & recovery; 0 = skip)
    uint8_t startM20ec;
    uint8_t startV20ec;
    uint8_t startV2580Bit0;
};

static inline Decision evaluate(const Flags &f) {
    Decision d{};
    d.ffDop = f.explicitFfDop || (f.xeFix && f.rcsWa);
    d.objOff = f.explicitKeepObjP ? false : (f.explicitObjPOff || (f.xeFix && f.rcsWa));
    d.gpgpuCmd = f.explicitNoGpgpuCmd ? false : (f.explicitGpgpuCmd || (f.xeFix && f.rcsWa));
    d.shouldPatchStart = d.ffDop || d.objOff;

    // 0x20ec (GEN9_CS_DEBUG_MODE1): bit 0 = object-level preempt, bit 1 = FF_DOP_CLOCK_GATE_DISABLE
    d.startM20ec = static_cast<uint8_t>(0x01u | (d.ffDop ? 0x02u : 0x00u));
    d.startV20ec = static_cast<uint8_t>((d.ffDop ? 0x02u : 0x00u) | (d.objOff ? 0x00u : 0x01u));
    // Note: in startGraphicsEngine (0x25199: orl %edx, %ecx; mov %ecx, 0x2580(%rax)),
    // %ecx holds 0x00060002 or 0x00060000. %edx MUST only carry bit 0 (mask=0x0001)
    // so (ecx | edx) never produces reserved bits 2:1 == 11 (0x06).
    d.startV2580Bit0 = d.objOff ? 0x00u : 0x01u;

    const uint32_t mask20ec = (d.ffDop ? 0x02u : 0x00u) | (d.objOff ? 0x01u : 0x00u);
    const uint32_t val20ec = d.ffDop ? 0x02u : 0x00u;
    d.csDebugMode1Write = mask20ec ? ((mask20ec << 16) | val20ec) : 0u;

    const uint32_t mask2580 = (d.gpgpuCmd ? 0x06u : 0x00u) | (d.objOff ? 0x01u : 0x00u);
    const uint32_t val2580 = d.gpgpuCmd ? 0x04u : 0x00u;
    d.csChicken1PostWrite = mask2580 ? ((mask2580 << 16) | val2580) : 0u;
    return d;
}

static inline void buildStartPatch(const Decision &d, uint8_t out[17]) {
    // mov edx, (startM20ec << 16) | startV20ec
    out[0] = 0xba;
    out[1] = d.startV20ec;
    out[2] = 0x00;
    out[3] = d.startM20ec;
    out[4] = 0x00;
    // mov [rax+0x20ec], edx
    out[5] = 0x89;
    out[6] = 0x90;
    out[7] = 0xec;
    out[8] = 0x20;
    out[9] = 0x00;
    out[10] = 0x00;
    // mov edx, (0x0001 << 16) | startV2580Bit0
    out[11] = 0xba;
    out[12] = d.startV2580Bit0;
    out[13] = 0x00;
    out[14] = 0x01;
    out[15] = 0x00;
    // nop
    out[16] = 0x90;
}

static inline uint32_t patchV504Reg20ec(const Decision &d, uint32_t curVal) {
    uint32_t v = curVal;
    if (d.ffDop) v |= 0x00000002u;
    if (d.objOff) v &= ~0x00000001u;
    return v;
}

static inline uint32_t patchV504Reg2580(const Decision &d, uint32_t curVal) {
    if (d.gpgpuCmd && d.objOff) return 0x00000004u;
    if (d.gpgpuCmd) return (curVal & 0x00000001u) | 0x00000004u;
    // Preserve legacy 260 V504 behavior (0x02: thread-group, bit 0=0) when gpgpuCmd is off.
    return 0x00000002u;
}

} // namespace ASUSPreemptPolicy

#endif // ASUS_PREEMPT_POLICY_HPP

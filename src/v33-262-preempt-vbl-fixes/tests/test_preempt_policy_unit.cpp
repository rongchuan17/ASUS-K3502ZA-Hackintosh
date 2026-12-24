#include <assert.h>
#include <initializer_list>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/mman.h>

#include "../kernel/source/ASUSPreemptPolicy.hpp"
#include "../kernel/source/ASUSAdlpRenderWaRestore.hpp"

// Executes the exact 17-byte startGraphicsEngine patch followed by the real
// instruction sequence at 0x25199 (orl %edx, %ecx; mov %ecx, 0x2580(%rax)) + ret.
struct ExecResult {
    uint32_t wrote20ec;
    uint32_t wrote2580;
    uint32_t outEdx;
};

static ExecResult runStartPatchBytes(const uint8_t patch[17], uint32_t ecxIn) {
    // Allocate a mock MMIO buffer covering offsets 0x20ec and 0x2580.
    uint8_t *mmio = static_cast<uint8_t *>(mmap(nullptr, 0x4000, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0));
    assert(mmio != MAP_FAILED);
    uint32_t sentinel20ec = 0xDEADBEEFu;
    uint32_t sentinel2580 = 0xCAFEBABEu;
    memcpy(mmio + 0x20ec, &sentinel20ec, 4);
    memcpy(mmio + 0x2580, &sentinel2580, 4);

    // Code buffer: mov rax, rdi; mov ecx, esi; <17 patch bytes>; orl edx, ecx; mov [rax+0x2580], ecx; mov eax, edx; ret
    uint8_t code[64];
    size_t n = 0;
    code[n++] = 0x48; code[n++] = 0x89; code[n++] = 0xf8; // mov rax, rdi
    code[n++] = 0x89; code[n++] = 0xf1;                   // mov ecx, esi
    memcpy(code + n, patch, 17);
    n += 17;
    code[n++] = 0x09; code[n++] = 0xd1;                   // orl %edx, %ecx (0x25199)
    code[n++] = 0x89; code[n++] = 0x88; code[n++] = 0x80; code[n++] = 0x25; code[n++] = 0x00; code[n++] = 0x00; // mov [rax+0x2580], ecx (0x2519b)
    code[n++] = 0x89; code[n++] = 0xd0;                   // mov eax, edx
    code[n++] = 0xc3;                                     // ret

    void *execMem = mmap(nullptr, 4096, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    assert(execMem != MAP_FAILED);
    memcpy(execMem, code, n);
    assert(mprotect(execMem, 4096, PROT_READ | PROT_EXEC) == 0);

    using Fn = uint32_t (*)(uint8_t *, uint32_t);
    uint32_t outEdx = reinterpret_cast<Fn>(execMem)(mmio, ecxIn);

    ExecResult r{};
    memcpy(&r.wrote20ec, mmio + 0x20ec, 4);
    memcpy(&r.wrote2580, mmio + 0x2580, 4);
    r.outEdx = outEdx;

    munmap(execMem, 4096);
    munmap(mmio, 0x4000);
    return r;
}

static uint32_t applyMasked(uint32_t cur, uint32_t maskedWrite) {
    uint32_t mask = (maskedWrite >> 16) & 0xffffu;
    uint32_t val = maskedWrite & 0xffffu;
    return (cur & ~mask) | (val & mask);
}

int main() {
    using namespace ASUSPreemptPolicy;

    // 1. Default policy (xeFix=1, rcsWa=1, no override flags)
    {
        Flags f{true, true, false, false, false, false, false};
        Decision d = evaluate(f);
        assert(d.ffDop && d.objOff && d.gpgpuCmd && d.shouldPatchStart);
        assert(d.csDebugMode1Write == 0x00030002u);
        assert(d.csChicken1PostWrite == 0x00070004u);

        uint8_t patch[17];
        buildStartPatch(d, patch);
        // Verify both startGraphicsEngine ecx paths (0x60002 and 0x60000) never yield bits 2:1 == 11 (0x06).
        for (uint32_t ecx : {0x00060002u, 0x00060000u}) {
            ExecResult er = runStartPatchBytes(patch, ecx);
            assert(er.wrote20ec == 0x00030002u);
            assert(er.outEdx == 0x00010000u);
            assert(((er.wrote2580 & 0x6u) != 0x6u));
            assert((er.wrote2580 & 0x1u) == 0u);
            // Simulate hardware masked state from Apple default (0x20ec=0x13, 0x2580=0x03)
            uint32_t hw20ec = applyMasked(0x13u, er.wrote20ec);
            uint32_t hw2580 = applyMasked(0x03u, er.wrote2580);
            hw2580 = applyMasked(hw2580, d.csChicken1PostWrite);
            assert(hw20ec == 0x12u); // bit 0 cleared, bit 1 set, bit 4 preserved
            assert(hw2580 == 0x04u); // bit 0 cleared, bits 2:1 = 10 (COMMAND_LEVEL)
        }
        // Verify mid-thread rogue write (223825: 0x2580=0x01) is also corrected cleanly.
        assert(applyMasked(0x01u, d.csChicken1PostWrite) == 0x04u);
        assert(patchV504Reg20ec(d, 0x13u) == 0x12u);
        assert(patchV504Reg2580(d, 0x03u) == 0x04u);
        printf("PASS: default policy + real x86-64 start patch execution\n");
    }

    // 2. Kill-switch -ngreenkeepobjp (even if -ngreenobjpoff was also set)
    {
        Flags f{true, true, false, true, true, false, false};
        Decision d = evaluate(f);
        assert(d.ffDop && !d.objOff && d.gpgpuCmd);
        assert(d.csDebugMode1Write == 0x00020002u);
        assert(d.csChicken1PostWrite == 0x00060004u);
        uint8_t patch[17];
        buildStartPatch(d, patch);
        ExecResult er = runStartPatchBytes(patch, 0x00060002u);
        assert(er.wrote20ec == 0x00030003u);
        assert(er.outEdx == 0x00010001u);
        assert(er.wrote2580 == 0x00070003u);
        uint32_t hw2580 = applyMasked(applyMasked(0x03u, er.wrote2580), d.csChicken1PostWrite);
        assert(hw2580 == 0x05u); // bit 0 kept, command-level set
        assert(patchV504Reg20ec(d, 0x11u) == 0x13u);
        assert(patchV504Reg2580(d, 0x03u) == 0x05u);
        printf("PASS: -ngreenkeepobjp kill-switch precedence\n");
    }

    // 3. Kill-switch -ngreennogpgpucmd (even if -ngreengpgpucmd was also set)
    {
        Flags f{true, true, false, false, false, true, true};
        Decision d = evaluate(f);
        assert(d.ffDop && d.objOff && !d.gpgpuCmd);
        assert(d.csChicken1PostWrite == 0x00010000u);
        assert(applyMasked(0x03u, d.csChicken1PostWrite) == 0x02u);
        assert(patchV504Reg2580(d, 0x03u) == 0x02u);
        printf("PASS: -ngreennogpgpucmd kill-switch precedence\n");
    }

    // 4. Both kill-switches
    {
        Flags f{true, true, false, false, true, false, true};
        Decision d = evaluate(f);
        assert(d.ffDop && !d.objOff && !d.gpgpuCmd);
        assert(d.csChicken1PostWrite == 0u);
        assert(patchV504Reg2580(d, 0x03u) == 0x02u);
        printf("PASS: both kill-switches active\n");
    }

    // 5. -ngreennorcswa disables default overrides unless explicit opt-ins set
    {
        Flags f{true, false, false, false, false, false, false};
        Decision d = evaluate(f);
        assert(!d.ffDop && !d.objOff && !d.gpgpuCmd && !d.shouldPatchStart);
        assert(d.csDebugMode1Write == 0u && d.csChicken1PostWrite == 0u);
        printf("PASS: -ngreennorcswa leaves stock behavior\n");
    }

    // 6. Negative control: xeFix=false leaves stock untouched
    {
        Flags f{false, true, false, false, false, false, false};
        Decision d = evaluate(f);
        assert(!d.shouldPatchStart && !d.ffDop && !d.objOff && !d.gpgpuCmd);
        assert(patchV504Reg20ec(d, 0x11u) == 0x11u);
        printf("PASS: xeFix=false negative control\n");
    }

    // 7. Recovery path ASUSAdlpRenderWaRestore::applyDetailed (261 bug fix: clears bit 0 on BOTH 0x20ec and 0x2580)
    {
        uint32_t regs20ec = 0x13u;
        uint32_t regs2580 = 0x03u;
        uint32_t regs7304 = 0x0800u;
        uint32_t regs9424 = 0xfffffffeu;
        uint32_t regs9524 = 0x0u;
        uint32_t regs9550 = 0x0200u;
        auto rd = [&](uint32_t r) -> uint32_t {
            switch (r) {
                case 0x20ecu: return regs20ec;
                case 0x2580u: return regs2580;
                case 0x7304u: return regs7304;
                case 0x9424u: return regs9424;
                case 0x9524u: return regs9524;
                case 0x9550u: return regs9550;
                case 0x9140u: return 0x000e00fau;
                case 0x1c3f10u: case 0x1d3f10u: return 0x00400000u;
                default: return 0u;
            }
        };
        auto wr = [&](uint32_t r, uint32_t v) {
            if (r == 0x20ecu) regs20ec = applyMasked(regs20ec, v);
            if (r == 0x2580u) regs2580 = applyMasked(regs2580, v);
            if (r == 0x7304u) regs7304 = applyMasked(regs7304, v);
            if (r == 0x9524u) regs9524 = v;
        };
        ASUSAdlpRenderWaRestore::WaGroupReport rep{};
        // 6-arg default-initialized aggregate compatibility check (objPreemptOff defaults false)
        ASUSAdlpRenderWaRestore::Config legacyCfg{true, true, false, true, true, false};
        assert(!legacyCfg.objPreemptOff);
        ASUSAdlpRenderWaRestore::applyDetailed(legacyCfg, rd, wr, &rep, ASUSAdlpRenderWaRestore::kFwAllAcked);
        assert(regs20ec == 0x13u && regs2580 == 0x05u);
        assert(rep.reasonB12 == static_cast<uint8_t>(ASUSAdlpRenderWaRestore::TargetReason::WriteVerified));

        // 261 full default config (gpgpuCmd=true, objPreemptOff=true)
        regs20ec = 0x13u;
        regs2580 = 0x03u;
        regs7304 = 0x0800u;
        ASUSAdlpRenderWaRestore::Config cfg261{true, true, false, true, true, false, true};
        uint32_t m = ASUSAdlpRenderWaRestore::applyDetailed(cfg261, rd, wr, &rep, ASUSAdlpRenderWaRestore::kFwAllAcked);
        assert(regs20ec == 0x12u);
        assert(regs2580 == 0x04u);
        assert(regs7304 == 0x0a00u);
        assert((m & (1u << 6)) && (m & (1u << 8)));
        assert(rep.reg7304Post == 0x0a00u);
        assert(rep.reasonB12 == static_cast<uint8_t>(ASUSAdlpRenderWaRestore::TargetReason::WriteVerified));
        printf("PASS: ASUSAdlpRenderWaRestore::applyDetailed 261 recovery enforcement\n");
    }

    // 8. Negative control: ensure original 0x25166 bytes match expected x86-64 encoding
    {
        static const uint8_t expected[17] = {
            0x8b, 0x90, 0xec, 0x20, 0x00, 0x00,
            0xba, 0x01, 0x00, 0x01, 0x00,
            0x89, 0x90, 0xec, 0x20, 0x00, 0x00
        };
        assert(memcmp(kStartPreemptFind, expected, 17) == 0);
        printf("PASS: kStartPreemptFind byte exact match\n");
    }

    printf("ALL PREEMPT POLICY UNIT TESTS PASSED\n");
    return 0;
}

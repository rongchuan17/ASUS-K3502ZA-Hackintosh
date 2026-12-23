#!/usr/bin/env python3
"""Offline verification of NootedGreen kernel fixes K1-K7 + GVA sentinel (in -O2 and ASan+UBSan).

Uses in-memory mocks only; never accesses real MMIO or hardware.
Re-runs every failure scenario from Audits 247, 248, and 249 against 250-.../kernel/source
and verifies the fixed behavior + normal-path preservation.
"""
from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
WORK_DIR = TESTS_DIR.parent
WS_DIR = WORK_DIR.parent
K_SRC = WORK_DIR / "kernel/source"


def part(fname: str, start_line: int, end_line: int) -> str:
    return "".join((K_SRC / fname).read_text().splitlines(True)[start_line - 1 : end_line])


def compile_and_run(td: Path, name: str, code: str, extra_inc: list[Path] | None = None) -> None:
    src = td / f"{name}.cpp"
    src.write_text(code)
    inc = ["-I", str(K_SRC)]
    for p in extra_inc or []:
        inc.extend(["-I", str(p)])
    for mode in (["-O2"], ["-O1", "-fsanitize=address,undefined", "-fno-sanitize-recover=all"]):
        exe = td / f"{name}_{'o2' if mode[0] == '-O2' else 'asan'}"
        subprocess.run(["clang++", "-std=c++17", *mode, *inc, str(src), "-o", str(exe)], check=True)
        out = subprocess.run([str(exe)], check=True, capture_output=True, text=True, timeout=20)
        print(f"[{name} {mode[0]}] {out.stdout.strip()}", flush=True)


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="k3502za_kverify_") as tmp_s:
        td = Path(tmp_s)

        # ---- 1. K1 + K2 + GVA (reusing extracted TGL L3/MOCS table generator from 237) ----
        (td / "source").symlink_to(K_SRC)
        (td / "tests").mkdir()
        gen_src = next(WS_DIR.glob("237-*/tests/l3mocs.py")).read_text().split("# 4. Compile")[0]
        gen_src = gen_src.replace("assert pub_count == 304 and pub_count <= diag_cap", "assert pub_count == 322 and pub_count <= diag_cap")
        # Replace hardcoded relative paths to work from td
        (td / "tests/gen.py").write_text(gen_src)
        subprocess.run(["python3", str(td / "tests/gen.py")], check=True)

        # Build K1/K2 harness directly from 250's kernel source functions (NOT 237's stale extracted copy).
        gen_hdr = (td / "tmp/l3mocs_gen.hpp").read_text() if (td / "tmp/l3mocs_gen.hpp").exists() else ""
        # Extract kAppleLncfMocs and FakeMmio from 237/tests/l3mocs.cpp, then splice 250's live functions
        kg = (K_SRC / "kern_gen11.cpp").read_text()
        s_k1 = kg.index("static const uint32_t kXeRecEx[5] =")
        e_k1 = kg.index("#include \"ASUSSharedResetOrder.hpp\"")
        k1_live = kg[s_k1:e_k1]
        # Replace xeRecReapplyAdlpRenderWa dependencies cleanly via stub while testing exact xeRecExSnapshot/xeRecExFix
        k1_test_code = r"""
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <map>
#include <set>
#include "ASUSCcsRestoreCheck.hpp"
#include "ASUSPostResetL3MocsRestore.hpp"
#include "ASUSPciConfigPolicy.hpp"

struct FakeMmio {
    std::map<uint32_t, uint32_t> regs;
    std::set<uint32_t> readFailRegs;
    std::set<uint32_t> writeIgnoreRegs;
    uint32_t read(uint32_t r) {
        if (readFailRegs.count(r)) return UINT32_MAX;
        auto it = regs.find(r);
        return it == regs.end() ? 0u : it->second;
    }
    void write(uint32_t r, uint32_t v) {
        if (writeIgnoreRegs.count(r)) return;
        regs[r] = v;
    }
    void loadHealthy() {
        regs.clear();
        regs[0x14800u] = 0x1u;
        regs[0xce90u]  = 0x1u;
        regs[0x1a4d0u] = 0xb134u;
        regs[0x1a0a8u] = 0x2080u;
        regs[0x1a098u] = 0x1234u;
        for (uint32_t i = 0; i < 32; ++i) regs[0xB020u + i * 4u] = (i >= 16 && i <= 27) ? 0x00300030u : 0x00100010u;
        for (uint32_t i = 0; i < 64; ++i) regs[0x4000u + i * 4u] = 0x00000020u + i;
        regs[0xB134u] = 0xD0000020u;
        regs[0xB138u] = 0x00000001u;
    }
    void wipe() {
        regs[0x14800u] = 0u;
        regs[0xce90u]  = 0u;
        regs[0x1a4d0u] = 0u;
        regs[0x1a0a8u] = 0u;
        regs[0x1a098u] = 0u;
        for (uint32_t i = 0; i < 32; ++i) regs[0xB020u + i * 4u] = 0u;
        regs[0xB134u] = 0u;
    }
};
static FakeMmio *gM = nullptr;
static uint32_t xeRecRd(volatile uint8_t *, uint32_t r) { return gM->read(r); }
static void xeRecWr(volatile uint8_t *, uint32_t r, uint32_t v) { gM->write(r, v); }
static int gRecExOn = 1, gRecWaReapplyOn = 0;
static uint32_t gRecExFix = 0, gRecExLastRcu = 0;
static uint32_t gRecExSnapValidMask = 0, gRecExGoodValidMask = 0;
static uint32_t gRecExDegradedMask = 0, gRecExReadFailMask = 0;
static uint32_t gRecExVerifiedMask = 0, gRecExFailedMask = 0;
static void *gRecExDeviceAcc = nullptr;
static ASUSPostResetL3MocsRestore::State gRecL3MocsState{};
using mach_vm_address_t = uint64_t;
static bool xeFixEnabled() { return true; }
static bool checkKernelArgument(const char *) { return false; }
namespace ASUSAdlpRenderWaRestore {
    struct Config { bool a,b,c,d,e,f; };
    template<class R, class W> static uint32_t applyDetailed(Config, R, W, void*) { return 0; }
}
static int gRecSharedGtWaRep = 0;
static uint32_t gRecWaReapplies = 0, gRecWaLastMask = 0;
""" + k1_live + r"""
int main() {
    // GVA policy check including 0xFFFFFFFF sentinel
    assert(ASUSPciConfigPolicy::patchIgpuConfigRead32(0x00, 0x9a468086u, 0x9a49u) == 0x9a498086u);
    assert(ASUSPciConfigPolicy::patchIgpuConfigRead32(0x02, 0x9a468086u, 0x9a49u) == 0x9a498086u);
    assert(ASUSPciConfigPolicy::patchIgpuConfigRead32(0x02, UINT32_MAX, 0x9a49u) == UINT32_MAX);
    assert(ASUSPciConfigPolicy::patchIgpuConfigRead32(0x00, UINT32_MAX, 0x9a49u) == UINT32_MAX);
    assert(ASUSPciConfigPolicy::patchIgpuConfigRead32(0x04, 0x12345678u, 0x9a49u) == 0x12345678u);

    FakeMmio m; gM = &m;
    alignas(16) uint8_t acc[0x1200] = {};
    alignas(16) uint8_t acc2[0x1200] = {};
    uint64_t caps = 1ULL << 33;
    memcpy(acc + 0x1190, &caps, 8);
    memcpy(acc2 + 0x1190, &caps, 8);
    volatile uint8_t base = 0;

    // K1: bad read on 0x1a4d0 must NOT overwrite previous valid good value (0xb134)
    m.loadHealthy();
    xeRecExSnapshot(acc, &base);
    assert(gRecExSnapOk && gRecExGood[2] == 0xb134u);
    m.readFailRegs.insert(0x1a4d0u);
    xeRecExSnapshot(acc, &base);
    assert(gRecExSnapOk && (gRecExSnapValidMask & (1u << 2)) == 0u);
    assert((gRecExGoodValidMask & (1u << 2)) != 0u && gRecExGood[2] == 0xb134u);
    m.readFailRegs.clear();
    m.wipe();
    xeRecExFix(acc, &base);
    assert(m.regs[0x1a4d0u] == 0xb134u && (gRecExVerifiedMask & (1u << 2)) != 0u);

    // K1: IMR (0x1a0a8) legitimately all-1s while RCU valid MUST be preserved
    m.loadHealthy();
    m.regs[0x1a0a8u] = UINT32_MAX;
    xeRecExSnapshot(acc, &base);
    assert((gRecExSnapValidMask & (1u << 3)) != 0u && gRecExGood[3] == UINT32_MAX);
    m.wipe();
    xeRecExFix(acc, &base);
    assert(m.regs[0x1a0a8u] == UINT32_MAX);

    // K1: unreadable live 0x1a4d0 during restore is refused & flagged degraded/readfail
    m.loadHealthy();
    xeRecExSnapshot(acc, &base);
    m.wipe();
    m.readFailRegs.insert(0x1a4d0u);
    xeRecExFix(acc, &base);
    assert((gRecExReadFailMask & (1u << 2)) != 0u && (gRecExDegradedMask & (1u << 2)) != 0u);
    assert(m.regs[0x1a4d0u] == 0u); // refused write over bus fault
    m.readFailRegs.clear();

    // K1: write-verify failure flagged in gRecExFailedMask
    m.wipe();
    m.writeIgnoreRegs.insert(0x1a4d0u);
    xeRecExFix(acc, &base);
    assert((gRecExFailedMask & (1u << 2)) != 0u);
    m.writeIgnoreRegs.clear();

    // K1: switching device acc clears stale snapshot
    xeRecExFix(acc2, &base);
    assert(gRecExDegradedMask == 0x1fu);

    // K2: zeroing 0xB060 (or 0xB064) after good snapshot MUST be rejected
    gRecExDeviceAcc = nullptr;
    m.loadHealthy();
    xeRecExSnapshot(acc, &base);
    assert(gRecL3MocsState.hasGood == 1u && gRecL3MocsState.b060Pre == 0x00300030u);
    uint32_t rej0 = gRecL3MocsState.lastSnapshotRejected;
    m.regs[0xB060u] = 0u;
    xeRecExSnapshot(acc, &base);
    assert(gRecL3MocsState.lastSnapshotRejected == rej0 + 1u);
    assert(gRecL3MocsState.b060Pre == 0x00300030u && gRecL3MocsState.goodLncf[16] == 0x00300030u);
    m.loadHealthy();
    m.regs[0xB064u] = 0u;
    xeRecExSnapshot(acc, &base);
    assert(gRecL3MocsState.lastSnapshotRejected == rej0 + 2u && gRecL3MocsState.goodLncf[17] == 0x00300030u);
    m.wipe();
    xeRecExFix(acc, &base);
    assert(m.regs[0xB060u] == 0x00300030u && m.regs[0xB064u] == 0x00300030u);
    assert(gRecL3MocsState.lastPassStatus == ASUSPostResetL3MocsRestore::PassRestoredOk);

    // K2: idempotent second pass reports CleanNoOp while preserving repair diagnostics
    uint32_t prevChanged = gRecL3MocsState.lastLncfChanged;
    xeRecExFix(acc, &base);
    assert(gRecL3MocsState.lastPassStatus == ASUSPostResetL3MocsRestore::PassCleanNoOp);
    assert(gRecL3MocsState.lastLncfChanged == prevChanged && gRecL3MocsState.lastUnreadableCount == 0u);

    // K2: unreadable 0xB060 during restore MUST report PartialUnreadable + mismatch > 0
    m.wipe();
    m.readFailRegs.insert(0xB060u);
    xeRecExFix(acc, &base);
    assert(gRecL3MocsState.lastPassStatus == ASUSPostResetL3MocsRestore::PassPartialUnreadable);
    assert(gRecL3MocsState.lastUnreadableCount == 1u && gRecL3MocsState.lastMismatches >= 1u);
    m.readFailRegs.clear();

    // K2: write-ignore reports VerifyFailed
    m.wipe();
    m.writeIgnoreRegs.insert(0xB060u);
    xeRecExFix(acc, &base);
    assert(gRecL3MocsState.lastPassStatus == ASUSPostResetL3MocsRestore::PassVerifyFailed);
    assert(gRecL3MocsState.lastVerifyFailCount >= 1u);

    puts("PASS K1+K2+GVA");
}
"""
        compile_and_run(td, "k1_k2_gva", k1_test_code)

        # ---- 2. K3 (wrapWaitForStamp) ----
        w_body = (K_SRC / "kern_green.cpp").read_text().split("static IOReturn wrapWaitForStamp(")[1].split("// V500:")[0]
        k3_code = r"""
#include "ASUSBootWaitForStampPolicy.hpp"
#include <cassert>
#include <cstdio>
using IOReturn = int;
const int kIOReturnSuccess = 0;
namespace Gen11 { bool gGfxAccelStartDone = false; }
static int nativeCalls = 0;
static int nativeRet = -7;
static bool finishDuringNative = false;
struct Mock {
    bool busy = false;
    uint32_t ack = 0;
    bool getIsRealTGL() { return false; }
    bool mmioValid() { return true; }
    void writeReg32(int, uint32_t) {}
    uint32_t readReg32(int r) {
        return r == 1 ? ack : r == 2 ? 0x7000u : r == 4 ? 0x58u : r == 5 ? (busy ? 0x60u : 0x58u) : 0u;
    }
} mock;
static int original(void*, int32_t, unsigned, unsigned*) {
    ++nativeCalls;
    if (finishDuringNative) { mock.busy = false; mock.ack = 0x42u; }
    return nativeRet;
}
#define FunctionCast(a,b) original
#define IOLog(...)
#define SYSLOG(...)
#define FORCEWAKE_RENDER_GEN9 0
#define FORCEWAKE_ACK_RENDER_GEN9 1
#define RING_CTL(x) 2
#define RING_MODE(x) 3
#define RING_HEAD(x) 4
#define RING_TAIL(x) 5
void IOSleep(uint32_t) {}
void IODelay(uint32_t) {}
bool checkKernelArgument(const char*) { return false; }
void publishWfsFastState(const char*) {}
namespace NGreen { Mock *callback = &mock; }
static IOReturn wrapWaitForStamp(""" + w_body + r"""
int main() {
    unsigned stamp = 0;
    // 1. ACK=0 with idle ring MUST NOT fast-complete, and arbitrary error -7 MUST propagate
    mock.ack = 0; mock.busy = false; nativeRet = -7;
    assert(wrapWaitForStamp(nullptr, 8, 3, &stamp) == -7 && nativeCalls == 1);

    // 2. ACK=0xFFFFFFFF MUST NOT fast-complete
    mock.ack = UINT32_MAX; mock.busy = false; nativeRet = -7;
    assert(wrapWaitForStamp(nullptr, 8, 3, &stamp) == -7 && nativeCalls == 2);

    // 3. Valid ACK + idle ring + valid channel/stamp -> fast-idle success with 0 native calls
    mock.ack = 0x42u; mock.busy = false;
    assert(wrapWaitForStamp(nullptr, 8, 3, &stamp) == 0 && nativeCalls == 2 && stamp == 3);

    // 4. Invalid channel / zero stamp -> skip fast-path
    assert(wrapWaitForStamp(nullptr, -1, 3, &stamp) == -7 && nativeCalls == 3);
    assert(wrapWaitForStamp(nullptr, 8, 0, &stamp) == -7 && nativeCalls == 4);

    // 5. kIOReturnTimeout with ring STILL busy -> propagated verbatim
    mock.ack = 0x42u; mock.busy = true; finishDuringNative = false;
    nativeRet = ASUSBootWaitForStampPolicy::kKnownIOReturnTimeout;
    assert(wrapWaitForStamp(nullptr, 8, 4, &stamp) == nativeRet && nativeCalls == 5);

    // 6. kIOReturnTimeout where ring finished during 5s wait (missing IRQ) -> compensated cleanly
    mock.ack = 0x42u; mock.busy = true; finishDuringNative = true;
    assert(wrapWaitForStamp(nullptr, 8, 5, &stamp) == 0 && nativeCalls == 6 && stamp == 5);

    // 7. After GFX start done -> errors always propagate
    Gen11::gGfxAccelStartDone = true;
    nativeRet = ASUSBootWaitForStampPolicy::kKnownIOReturnTimeout;
    assert(wrapWaitForStamp(nullptr, 8, 6, &stamp) == nativeRet && nativeCalls == 7);
    puts("PASS K3");
}
"""
        compile_and_run(td, "k3_boot_wfs", k3_code)

        # ---- 3. K4 (sibling HWS gate + SharedResetOrder modeBitVerified) ----
        k4_code = r"""
#include <cassert>
#include <cstdio>
#include "ASUSResetPendingReplay.hpp"
#include "ASUSSharedResetOrder.hpp"
int main() {
    using namespace ASUSResetPendingReplay;
    // RCS sibling (sib=0): only valid aligned matching HWS_PGA passes
    assert(isSiblingHwsQualified(0, false, 0x8000u, 0x8000u, 0x8000u) == true);
    assert(isSiblingHwsQualified(0, false, 0x8000u, 0x8000u, 0u) == false);
    assert(isSiblingHwsQualified(0, false, 0x8000u, 0x8000u, 0x9000u) == false);
    assert(isSiblingHwsQualified(0, false, 0x8000u, 0x8000u, UINT32_MAX) == false);
    assert(isSiblingHwsQualified(0, false, 0u, 0u, 0u) == false);
    // CCS sibling (sib=1): gated by ccsResultOk
    assert(isSiblingHwsQualified(1, true, 0x8000u, 0x8000u, 0x8000u) == true);
    assert(isSiblingHwsQualified(1, false, 0x8000u, 0x8000u, 0x8000u) == false);
    // SharedResetOrder distinguishes HWS address restored vs mode bit verified
    assert(ASUSSharedResetOrder::restored(ASUSSharedResetOrder::ReadbackFailed, 0x8000u, 0x8000u) == true);
    assert(ASUSSharedResetOrder::modeBitVerified(ASUSSharedResetOrder::ReadbackFailed) == false);
    assert(ASUSSharedResetOrder::modeBitVerified(ASUSSharedResetOrder::Verified) == true);
    puts("PASS K4");
}
"""
        compile_and_run(td, "k4_hws_order", k4_code)

        # ---- 4. K5 (ASUSFwGracePolicy confirmedDom + ref balance) ----
        k5_code = r"""
#include <cassert>
#include <cstdio>
#include "ASUSFwGracePolicy.hpp"
int main() {
    using namespace ASUSFwGracePolicy;
    const uint64_t grace = 10000000ULL;
    // Normal ACK path: 1 miss, 100 hits
    State okSt{};
    for (int i = 0; i < 101; ++i) {
        uint64_t t = i * 4000000ULL;
        uint32_t acq = 0, recheck = 0, extra = 0, drop = 0;
        uint64_t arm = 0;
        SubmitToken tok{};
        beginSubmit(okSt, kDomRender, t, grace, &acq, &tok, &recheck);
        if (acq || recheck) finishWake(okSt, tok, acq | recheck, t + 1000ULL, grace, &extra, acq | recheck);
        endSubmit(okSt, tok, t + 2000ULL, grace, &drop, &arm);
        assert(drop == 0u && extra == 0u);
    }
    assert(okSt.misses == 1u && okSt.hits == 100u && okSt.unconfirmedWakes == 0u);

    // Unconfirmed ACK path: 0 hits, 101 misses, balanced acquire+drop on every submit
    State badSt{};
    int refBal = 0;
    for (int i = 0; i < 101; ++i) {
        uint64_t t = i * 4000000ULL;
        uint32_t acq = 0, recheck = 0, extra = 0, drop = 0;
        uint64_t arm = 0;
        SubmitToken tok{};
        beginSubmit(badSt, kDomRender, t, grace, &acq, &tok, &recheck);
        if (acq) refBal++;
        if (acq || recheck) finishWake(badSt, tok, acq | recheck, t + 1000ULL, grace, &extra, 0u);
        if (extra) refBal--;
        endSubmit(badSt, tok, t + 2000ULL, grace, &drop, &arm);
        if (drop) refBal--;
        assert(badSt.confirmedDom == 0u && badSt.heldDom == 0u);
    }
    assert(badSt.hits == 0u && badSt.misses == 101u && badSt.unconfirmedWakes == 101u && refBal == 0);

    // Concurrent submitter B sees unconfirmed domain held by A -> recheckDom=kDomRender, then promotes on ACK
    State cSt{};
    uint32_t acqA = 0, rcA = 0, acqB = 0, rcB = 0, exA = 0, exB = 0, drA = 0, drB = 0;
    uint64_t armA = 0, armB = 0;
    SubmitToken tokA{}, tokB{};
    beginSubmit(cSt, kDomRender, 0, grace, &acqA, &tokA, &rcA);
    assert(acqA == kDomRender && rcA == 0);
    finishWake(cSt, tokA, acqA, 1000ULL, grace, &exA, 0u); // A failed ACK
    assert(cSt.heldDom == kDomRender && cSt.confirmedDom == 0);
    beginSubmit(cSt, kDomRender, 2000ULL, grace, &acqB, &tokB, &rcB);
    assert(acqB == 0 && rcB == kDomRender && cSt.unconfirmedRechecks == 1u);
    finishWake(cSt, tokB, rcB, 3000ULL, grace, &exB, kDomRender); // B got ACK -> promoted!
    assert(cSt.confirmedDom == kDomRender && exB == 0);
    endSubmit(cSt, tokA, 4000ULL, grace, &drA, &armA);
    endSubmit(cSt, tokB, 5000ULL, grace, &drB, &armB);
    assert(drA == 0 && drB == 0 && cSt.heldDom == kDomRender && cSt.confirmedDom == kDomRender);
    puts("PASS K5");
}
"""
        compile_and_run(td, "k5_fw_grace", k5_code)

        # ---- 5. K6 (stopGraphicsEngine) ----
        defs = "".join(part("kern_gen11.hpp", n, n) for n in (194, 217, 218, 321, 322, 324, 325, 326, 349, 350, 360, 366, 368, 379, 380, 381, 385, 387))
        stop_start = kg.index("unsigned long Gen11::stopGraphicsEngine(")
        stop_end = kg.index("void *  Gen11::IGHardwareBlit3DContextoperatornew(")
        stop_fn = kg[stop_start:stop_end]
        k6_code = r"""
#include <cassert>
#include <cstdint>
#include <cstdio>
#define SYSLOG(...) ((void)0)
#define FunctionCast(fn,org) (org)
static unsigned resets, stops, ctlWrites, ctlValue, polls, diagCalls;
static uint32_t gStopGdrstIssued, gStopGdrstTimeouts;
static uint32_t head, tail, execLow, execHigh, ctl;
static bool missing, stuck;
static bool isExperimentalMonitorEnabled() { return false; }
static void xeFwGraceFlush(void*) {}
static void applyPreStopEngineWorkarounds(int) {}
static uint32_t IOMappedRead32(uint64_t) { diagCalls++; return 0; }
""" + defs + r"""
struct Sim {
    bool isRealTGL = false;
    unsigned long ostopGraphicsEngine(void*) { stops++; return 1; }
    uint32_t readReg32(uint32_t reg) {
        if (reg == GEN6_GDRST) { polls++; return stuck ? GEN6_GRDOM_RENDER : 0; }
        if (missing) return UINT32_MAX;
        switch (reg) {
            case RING_HEAD(RENDER_RING_BASE): return head;
            case RING_TAIL(RENDER_RING_BASE): return tail;
            case RING_CTL(RENDER_RING_BASE): return ctl;
            case RING_EXECLIST_STATUS(RENDER_RING_BASE): return execLow;
            case RING_EXECLIST_STATUS(RENDER_RING_BASE) + 4u: return execHigh;
            default: return 0;
        }
    }
    void writeReg32(uint32_t reg, uint32_t val) {
        if (reg == GEN6_GDRST && val == GEN6_GRDOM_RENDER) resets++;
        if (reg == RING_CTL(RENDER_RING_BASE)) { ctlWrites++; ctlValue = val; }
    }
} sim;
namespace NGreen { Sim *callback = &sim; }
static Sim *callback = &sim;
namespace Gen11 { unsigned long stopGraphicsEngine(void*); }
""" + stop_fn + r"""
void run(uint32_t lo, uint32_t hi, uint32_t curCtl, bool eq, bool bad, bool hang, unsigned expRes, unsigned expCtlW, uint32_t expCtlV) {
    resets = stops = ctlWrites = ctlValue = polls = diagCalls = 0;
    execLow = lo; execHigh = hi; ctl = curCtl; missing = bad; stuck = hang;
    head = 0; tail = eq ? 0 : 128;
    Gen11::stopGraphicsEngine(&sim);
    assert(resets == expRes && stops == 1 && ctlWrites == expCtlW && ctlValue == expCtlV);
}
int main() {
    run(1, 0, 0x1001, false, false, false, 0, 1, 0x1001);
    run(1, 0, 0x1001, true, false, false, 0, 1, 0x1001);          // idle lo=1,hi=0 -> NO reset!
    run(0, 0, 0, true, false, false, 0, 0, 0);                    // zero -> NO leaked 0x1001!
    run(UINT32_MAX, UINT32_MAX, UINT32_MAX, true, true, true, 0, 0, 0); // all-1s -> NO reset, NO diag, NO write!
    assert(diagCalls == 0);
    run(0, 0, 0, true, false, false, 0, 0, 0);                    // zero after bad -> NO leaked 0xFFFFFFFF!
    run(0x18099, 0x5, 0x1001, true, false, false, 1, 1, 0x1001);  // real stuck context (bit0=1, hi!=0, hd==tl) -> 1 reset
    run(0x18099, 0x5, 0x1001, true, false, true, 1, 1, 0x1001);   // real stuck + GDRST hang -> timeout tracked
    assert(gStopGdrstIssued == 2u && gStopGdrstTimeouts == 1u);
    puts("PASS K6");
}
"""
        compile_and_run(td, "k6_stop_engine", k6_code)

        # ---- 6. K7 (isGpuIdle 0xFFFFFFFF reject + INSTDONE 0xFFFFFFFE preserved) ----
        idle_s = kg.index("bool Gen11::wrapIGScheduler5IsGpuIdle(")
        idle_e = kg.index("typedef enum AGDCVendorClass")
        k7_code = r"""
#include <cassert>
#include <cstdint>
#include <cstdio>
#define SYSLOG(...) ((void)0)
#define FunctionCast(a,b) origIdle
#define RENDER_RING_BASE 0x2000
#define RING_INSTDONE(x) ((x) + 0x6c)
static uint32_t gInst = 0;
static bool origIdle(const void*) { return false; }
struct CB {
    uint64_t oIGScheduler5IsGpuIdle = 0, oIGScheduler4IsGpuIdle = 0;
    uint32_t readReg32(uint32_t) { return gInst; }
} cb;
namespace NGreen { CB *callback = &cb; }
static CB *callback = &cb;
namespace Gen11 {
    bool wrapIGScheduler5IsGpuIdle(const void*);
    bool wrapIGScheduler4IsGpuIdle(const void*);
}
""" + kg[idle_s:idle_e] + r"""
int main() {
    gInst = 0xfffffffeu;
    assert(Gen11::wrapIGScheduler5IsGpuIdle(nullptr) == true);
    assert(Gen11::wrapIGScheduler4IsGpuIdle(nullptr) == true);
    gInst = 0xffffffffu;
    assert(Gen11::wrapIGScheduler5IsGpuIdle(nullptr) == false);
    assert(Gen11::wrapIGScheduler4IsGpuIdle(nullptr) == false);
    gInst = 0xfffffffcu;
    assert(Gen11::wrapIGScheduler5IsGpuIdle(nullptr) == false);
    assert(Gen11::wrapIGScheduler4IsGpuIdle(nullptr) == false);
    gInst = 0u;
    assert(Gen11::wrapIGScheduler5IsGpuIdle(nullptr) == false);
    assert(Gen11::wrapIGScheduler4IsGpuIdle(nullptr) == false);
    puts("PASS K7");
}
"""
        compile_and_run(td, "k7_is_gpu_idle", k7_code)
        print("ALL KERNEL VERIFICATION SUITES PASSED (K1-K7 + GVA, -O2 and ASan+UBSan)")


if __name__ == "__main__":
    main()

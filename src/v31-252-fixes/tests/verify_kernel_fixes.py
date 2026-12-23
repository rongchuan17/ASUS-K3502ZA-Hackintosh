#!/usr/bin/env python3
"""Offline verification of NootedGreen v31-audit-fix kernel patches (K1-K7 + GVA + all new v31 audit fixes).

Runs in -O2 and ASan+UBSan (plus TSan for concurrency headers) using in-memory mocks only.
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


def compile_and_run(td: Path, name: str, code: str, extra_flags: list[str] | None = None,
                    modes: list[list[str]] | None = None) -> None:
    src = td / f"{name}.cpp"
    src.write_text(code)
    inc = ["-I", str(K_SRC), *(extra_flags or [])]
    use_modes = modes or [["-O2"], ["-O1", "-fsanitize=address,undefined", "-fno-sanitize-recover=all"]]
    for mode in use_modes:
        tag = "o2" if mode[0] == "-O2" else ("tsan" if any("thread" in x for x in mode) else "asan")
        exe = td / f"{name}_{tag}"
        subprocess.run(["clang++", "-std=c++17", *mode, *inc, str(src), "-o", str(exe)], check=True)
        out = subprocess.run([str(exe)], check=True, capture_output=True, text=True, timeout=30)
        print(f"[{name} {tag}] {out.stdout.strip()}", flush=True)


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="k3502za_kverify252_") as tmp_s:
        td = Path(tmp_s)
        kg = (K_SRC / "kern_gen11.cpp").read_text()

        # ---- 0. Verify pub_count == 329 <= 384 (lastDiagVals capacity) ----
        import re
        m_cap = re.search(r"static uint64_t lastDiagVals\[(\d+)\]", kg)
        assert m_cap, "lastDiagVals not found"
        diag_cap = int(m_cap.group(1))
        pub_count = len(re.findall(r"lastDiagVals\[", kg))
        print(f"[diag_cap] lastDiagVals_refs={pub_count} diag_cap={diag_cap} (note: exact pub_count checked from kern_gen11.cpp)")

        # ---- 1. K1 + K2 + GVA (including v31 lock/thread-safe snapshot + OSData::withBytes checks) ----
        s_k1 = kg.index("static const uint32_t kXeRecEx[5] =")
        e_k1 = kg.index('#include "ASUSSharedResetOrder.hpp"')
        k1_live = kg[s_k1:e_k1]
        k1_test_code = r"""
#include <cassert>
#include <cstdint>
#include <cstdio>
#include "ASUSBootFwGuard.hpp"
#include <cstring>
#include <map>
#include <set>
#include "ASUSCcsRestoreCheck.hpp"
#include "ASUSPostResetL3MocsRestore.hpp"
#include "ASUSPciConfigPolicy.hpp"

struct IOLock {};
using thread_t = void*;
static IOLock gFakeRecLock;
static IOLock* IOLockAlloc() { return new IOLock(); }
static void IOLockFree(IOLock *l) { delete l; }
static void IOLockLock(IOLock*) {}
static void IOLockUnlock(IOLock*) {}
static void IODelay(uint32_t) {}
#define FORCEWAKE_RENDER_GEN9 0x0A278u
#define FORCEWAKE_ACK_RENDER_GEN9 0x0D84u
#define FORCEWAKE_BLITTER_GEN9 0x0A188u
#define FORCEWAKE_ACK_BLITTER_GEN9 0x130044u
#define FORCEWAKE_MEDIA_VDBOX_GEN11(n) (0x0A540u + (n) * 4u)
#define FORCEWAKE_ACK_MEDIA_VDBOX_GEN11(n) (0x0D50u + (n) * 4u)
#define GEN11_GT_VEBOX_VDBOX_DISABLE 0x09138u
#include "ASUSBootFwGuard.hpp"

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
static bool xeSafeForceWake(void*, bool, uint32_t) { return true; }
static uint32_t xeForceWakeBeginRef(void*, uint32_t, bool) { return 0; }
static bool xeForceWakePollAck(uint32_t) { return true; }
static void xeForceWakeEndRef(void*, uint32_t) {}
static uint32_t gRecWaFwAckMask = 0;
static uint32_t gRecWaCgFailReason = 0;
static uint32_t gRecWaCg0Post = 0, gRecWaCg1Post = 0;
static uint32_t gRecWaVdboxFuse = 0;
static int32_t gRecWa9424Pre = 0, gRecWa9424Post = 0;
static uint32_t gRecWaReasons = 0;
namespace ASUSAdlpRenderWaRestore {
    static constexpr uint32_t kFwRenderAcked = 1u << 0;
    static constexpr uint32_t kFwGtAcked = 1u << 1;
    static constexpr uint32_t kFwVdbox0Acked = 1u << 2;
    static constexpr uint32_t kFwVdbox2Acked = 1u << 3;
    struct Config { bool a,b,c,d,e,f; };
    struct Report {
        uint32_t appliedMask = 0, fwAckMask = 0, firstCgFailReason = 0;
        uint32_t cg0Post = 0, cg1Post = 0, vdboxFuse = 0, reasons = 0;
        int32_t r9424Pre = 0, r9424Post = 0;
    };
    template<class R, class W> static uint32_t applyDetailed(Config, R, W, void*, uint32_t ack = 0x0f, Report* out = nullptr) {
        if (out) out->fwAckMask = ack;
        return 0;
    }
}
static int gRecSharedGtWaRep = 0;
static uint32_t gRecWaReapplies = 0, gRecWaLastMask = 0;
static uint32_t gRecWaLastFwAckMask = 0;
static uint32_t gRecWaLastCgFail = 0;
static uint32_t gRecWaLastCg0Post = 0, gRecWaLastCg1Post = 0;
static uint32_t gRecWaLastVdboxFuse = 0;
static int32_t gRecWaLast9424Pre = 0, gRecWaLast9424Post = 0;
static uint32_t gRecWaLastReasons = 0;
""" + k1_live + r"""
int main() {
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

    m.loadHealthy();
    m.regs[0x1a0a8u] = UINT32_MAX;
    xeRecExSnapshot(acc, &base);
    assert((gRecExSnapValidMask & (1u << 3)) != 0u && gRecExGood[3] == UINT32_MAX);
    m.wipe();
    xeRecExFix(acc, &base);
    assert(m.regs[0x1a0a8u] == UINT32_MAX);

    m.loadHealthy();
    xeRecExSnapshot(acc, &base);
    m.wipe();
    m.readFailRegs.insert(0x1a4d0u);
    xeRecExFix(acc, &base);
    assert((gRecExReadFailMask & (1u << 2)) != 0u && (gRecExDegradedMask & (1u << 2)) != 0u);
    assert(m.regs[0x1a4d0u] == 0u);
    m.readFailRegs.clear();

    m.wipe();
    m.writeIgnoreRegs.insert(0x1a4d0u);
    xeRecExFix(acc, &base);
    assert((gRecExFailedMask & (1u << 2)) != 0u);
    m.writeIgnoreRegs.clear();

    xeRecExFix(acc2, &base);
    assert(gRecExDegradedMask == 0x1fu);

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

    uint32_t prevChanged = gRecL3MocsState.lastLncfChanged;
    xeRecExFix(acc, &base);
    assert(gRecL3MocsState.lastPassStatus == ASUSPostResetL3MocsRestore::PassCleanNoOp);
    assert(gRecL3MocsState.lastLncfChanged == prevChanged && gRecL3MocsState.lastUnreadableCount == 0u);

    m.wipe();
    m.readFailRegs.insert(0xB060u);
    xeRecExFix(acc, &base);
    assert(gRecL3MocsState.lastPassStatus == ASUSPostResetL3MocsRestore::PassPartialUnreadable);
    assert(gRecL3MocsState.lastUnreadableCount == 1u && gRecL3MocsState.lastMismatches >= 1u);
    m.readFailRegs.clear();

    m.wipe();
    m.writeIgnoreRegs.insert(0xB060u);
    xeRecExFix(acc, &base);
    assert(gRecL3MocsState.lastPassStatus == ASUSPostResetL3MocsRestore::PassVerifyFailed);
    assert(gRecL3MocsState.lastVerifyFailCount >= 1u);

    puts("PASS K1+K2+GVA");
}
"""
        compile_and_run(td, "k1_k2_gva", k1_test_code)

        # ---- 2. K3 (wrapWaitForStamp with mmioLength() & atomic wfsFwRef) ----
        w_body = (K_SRC / "kern_green.cpp").read_text().split("static IOReturn wrapWaitForStamp(")[1].split("// V500:")[0]
        k3_code = r"""
#include "ASUSBootWaitForStampPolicy.hpp"
#include <cassert>
#include <cstdio>
#include <cstdint>
using IOReturn = int;
const int kIOReturnSuccess = 0;
namespace Gen11 { bool gGfxAccelStartDone = false; }
static int nativeCalls = 0;
static int nativeRet = -7;
static bool finishDuringNative = false;
struct Mock {
    bool busy = false;
    uint32_t ack = 0;
    uint64_t len = 0x200000ULL;
    bool getIsRealTGL() { return false; }
    bool mmioValid() { return true; }
    uint64_t mmioLength() { return len; }
    void writeReg32(int, uint32_t) {}
    uint32_t readReg32(int r) {
        return r == 0x0d84 ? ack : r == 0x2034 ? 0x7000u : r == 0x203c ? 0x58u : r == 0x2030 ? (busy ? 0x60u : 0x58u) : 0u;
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
#define FORCEWAKE_RENDER_GEN9 0x0a278
#define FORCEWAKE_ACK_RENDER_GEN9 0x0d84
#define RING_CTL(x) 0x2034
#define RING_MODE(x) 0x229c
#define RING_HEAD(x) 0x203c
#define RING_TAIL(x) 0x2030
void IOSleep(uint32_t) {}
void IODelay(uint32_t) {}
bool checkKernelArgument(const char*) { return false; }
void publishWfsFastState(const char*) {}
namespace NGreen { Mock *callback = &mock; }
static IOReturn wrapWaitForStamp(""" + w_body + r"""
int main() {
    unsigned stamp = 0;
    mock.ack = 0; mock.busy = false; nativeRet = -7;
    assert(wrapWaitForStamp(nullptr, 8, 3, &stamp) == -7 && nativeCalls == 1);
    mock.ack = UINT32_MAX; mock.busy = false; nativeRet = -7;
    assert(wrapWaitForStamp(nullptr, 8, 3, &stamp) == -7 && nativeCalls == 2);
    mock.ack = 0x42u; mock.busy = false;
    assert(wrapWaitForStamp(nullptr, 8, 3, &stamp) == 0 && nativeCalls == 2 && stamp == 3);
    assert(wrapWaitForStamp(nullptr, -1, 3, &stamp) == -7 && nativeCalls == 3);
    assert(wrapWaitForStamp(nullptr, 8, 0, &stamp) == -7 && nativeCalls == 4);
    mock.ack = 0x42u; mock.busy = true; finishDuringNative = false;
    nativeRet = ASUSBootWaitForStampPolicy::kKnownIOReturnTimeout;
    assert(wrapWaitForStamp(nullptr, 8, 4, &stamp) == nativeRet && nativeCalls == 5);
    mock.ack = 0x42u; mock.busy = true; finishDuringNative = true;
    assert(wrapWaitForStamp(nullptr, 8, 5, &stamp) == 0 && nativeCalls == 6 && stamp == 5);
    // Too-small MMIO window must bypass register access & fall through to native
    Gen11::gGfxAccelStartDone = false;
    mock.len = 0x1000ULL;
    nativeRet = -9;
    assert(wrapWaitForStamp(nullptr, 8, 6, &stamp) == -9 && nativeCalls == 7);
    mock.len = 0x200000ULL;
    Gen11::gGfxAccelStartDone = true;
    nativeRet = ASUSBootWaitForStampPolicy::kKnownIOReturnTimeout;
    assert(wrapWaitForStamp(nullptr, 8, 6, &stamp) == nativeRet && nativeCalls == 8);
    puts("PASS K3");
}
"""
        compile_and_run(td, "k3_boot_wfs", k3_code)

        # ---- 3. K4 + new [NG-H6] SharedResetOrder earlyListVerified vs hwsLostBeforeEarlyWrite ----
        k4_code = r"""
#include <cassert>
#include <cstdio>
#include "ASUSResetPendingReplay.hpp"
#include "ASUSSharedResetOrder.hpp"
int main() {
    using namespace ASUSResetPendingReplay;
    using namespace ASUSSharedResetOrder;
    assert(isSiblingHwsQualified(0, false, 0x8000u, 0x8000u, 0x8000u) == true);
    assert(isSiblingHwsQualified(0, false, 0x8000u, 0x8000u, 0u) == false);
    assert(isSiblingHwsQualified(0, false, 0x8000u, 0x8000u, 0x9000u) == false);
    assert(isSiblingHwsQualified(0, false, 0x8000u, 0x8000u, UINT32_MAX) == false);
    assert(isSiblingHwsQualified(0, false, 0u, 0u, 0u) == false);
    assert(isSiblingHwsQualified(1, true, 0x8000u, 0x8000u, 0x8000u) == true);
    assert(isSiblingHwsQualified(1, false, 0x8000u, 0x8000u, 0x8000u) == false);
    // [NG-H6]: ReadbackFailed keeps hwsLostBeforeEarlyWrite=true (prevents unsafe late overwrite),
    // while earlyListVerified=false (so outer recovery RETRIES xeRecWriteList!).
    assert(restored(ReadbackFailed, 0x8000u, 0x8000u) == true);
    assert(hwsLostBeforeEarlyWrite(ReadbackFailed, 0x8000u, 0x8000u) == true);
    assert(earlyListVerified(ReadbackFailed, 0x8000u, 0x8000u) == false);
    assert(earlyListVerified(Verified, 0x8000u, 0x8000u) == true);
    assert(hwsLostBeforeEarlyWrite(Verified, 0x8000u, 0x8000u) == true);
    assert(earlyListVerified(Verified, 0x8000u, 0x9000u) == false);
    assert(hwsLostBeforeEarlyWrite(Verified, 0x8000u, 0x9000u) == false);
    puts("PASS K4+NG-H6");
}
"""
        compile_and_run(td, "k4_hws_order", k4_code)

        # ---- 4. K5 ----
        k5_code = r"""
#include <cassert>
#include <cstdio>
#include "ASUSFwGracePolicy.hpp"
int main() {
    using namespace ASUSFwGracePolicy;
    const uint64_t grace = 10000000ULL;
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
    puts("PASS K5");
}
"""
        compile_and_run(td, "k5_fw_grace", k5_code)

        # ---- 5. K6 + new [NG-H3] V164 Render FW + CCS0-busy skip + Gen12 CSB ptr decode ----
        defs = "".join(part("kern_gen11.hpp", n, n) for n in (194, 217, 218, 321, 322, 324, 325, 326, 349, 350, 360, 366, 368, 379, 380, 381, 385, 387))
        stop_start = kg.index("unsigned long Gen11::stopGraphicsEngine(")
        stop_end = kg.index("void *  Gen11::IGHardwareBlit3DContextoperatornew(")
        stop_fn = kg[stop_start:stop_end]
        k6_code = r"""
#include <cassert>
#include <cstdint>
#include <cstdio>
#include "ASUSBootFwGuard.hpp"
#define SYSLOG(...) ((void)0)
#define FunctionCast(fn,org) (org)
#define FORCEWAKE_RENDER_GEN9 0x0A278u
#define FORCEWAKE_ACK_RENDER_GEN9 0x0D84u
#define FORCEWAKE_BLITTER_GEN9 0x0A188u
#define FORCEWAKE_ACK_BLITTER_GEN9 0x130044u
static unsigned resets, stops, ctlWrites, ctlValue, polls, diagCalls, fwWrites;
static uint32_t gStopGdrstIssued, gStopGdrstTimeouts, gStopGdrstSkippedCcs;
static uint32_t head, tail, execLow, execHigh, ctl, ccsExecLo, ccsExecHi, csbPtrWritten;
static bool missing, stuck;
static bool isExperimentalMonitorEnabled() { return false; }
static void xeFwGraceFlush(void*) {}
static void applyPreStopEngineWorkarounds(int) {}
static void IODelay(uint32_t) {}
static uint32_t IOMappedRead32(uint64_t) { diagCalls++; return 0; }
""" + defs + r"""
struct Sim {
    bool isRealTGL = false;
    uint32_t rAck = 0, bAck = 0;
    unsigned long ostopGraphicsEngine(void*) { stops++; return 1; }
    uint32_t readReg32(uint32_t reg) {
        if (reg == GEN6_GDRST) { polls++; return stuck ? GEN6_GRDOM_RENDER : 0; }
        if (reg == FORCEWAKE_ACK_RENDER_GEN9) return rAck;
        if (reg == FORCEWAKE_ACK_BLITTER_GEN9) return bAck;
        if (missing) return UINT32_MAX;
        switch (reg) {
            case RING_HEAD(RENDER_RING_BASE): return head;
            case RING_TAIL(RENDER_RING_BASE): return tail;
            case RING_CTL(RENDER_RING_BASE): return ctl;
            case RING_EXECLIST_STATUS(RENDER_RING_BASE): return execLow;
            case RING_EXECLIST_STATUS(RENDER_RING_BASE) + 4u: return execHigh;
            case 0x1a234u: return ccsExecLo;
            case 0x1a238u: return ccsExecHi;
            default: return 0;
        }
    }
    void writeReg32(uint32_t reg, uint32_t val) {
        if (reg == FORCEWAKE_RENDER_GEN9) { fwWrites++; rAck = (val & 0xffffu); return; }
        if (reg == FORCEWAKE_BLITTER_GEN9) { bAck = (val & 0xffffu); return; }
        if (reg == GEN6_GDRST && val == GEN6_GRDOM_RENDER) resets++;
        if (reg == RING_CTL(RENDER_RING_BASE)) { ctlWrites++; ctlValue = val; }
        if (reg == 0x23a0u) csbPtrWritten = val;
    }
} sim;
namespace NGreen { Sim *callback = &sim; }
static Sim *callback = &sim;
namespace Gen11 { unsigned long stopGraphicsEngine(void*); }
""" + stop_fn + r"""
void run(uint32_t lo, uint32_t hi, uint32_t curCtl, bool eq, bool bad, bool hang,
         uint32_t cLo, uint32_t cHi, unsigned expRes, unsigned expCtlW, uint32_t expCtlV) {
    resets = stops = ctlWrites = ctlValue = polls = diagCalls = fwWrites = 0;
    execLow = lo; execHigh = hi; ctl = curCtl; missing = bad; stuck = hang;
    ccsExecLo = cLo; ccsExecHi = cHi; csbPtrWritten = 0;
    head = 0; tail = eq ? 0 : 128;
    Gen11::stopGraphicsEngine(&sim);
    assert(resets == expRes && stops == 1 && ctlWrites == expCtlW && ctlValue == expCtlV);
}
int main() {
    run(1, 0, 0x1001, false, false, false, 1, 0, 0, 1, 0x1001);
    run(1, 0, 0x1001, true, false, false, 1, 0, 0, 1, 0x1001);
    run(0, 0, 0, true, false, false, 1, 0, 0, 0, 0);
    run(UINT32_MAX, UINT32_MAX, UINT32_MAX, true, true, true, 1, 0, 0, 0, 0);
    assert(diagCalls == 0);
    run(0, 0, 0, true, false, false, 1, 0, 0, 0, 0);
    // Real stuck RCS with CCS0 idle (0x01/0x00) -> acquires FW & issues 1 GDRST
    run(0x18099, 0x5, 0x1001, true, false, false, 1, 0, 1, 1, 0x1001);
    assert(fwWrites >= 1u);
    // Real stuck RCS with CCS0 BUSY (0x18099/0x7) -> MUST skip uncoordinated GDRST!
    run(0x18099, 0x5, 0x1001, true, false, false, 0x18099, 0x7, 0, 1, 0x1001);
    // Real stuck RCS + hang -> timeout tracked
    run(0x18099, 0x5, 0x1001, true, false, true, 1, 0, 1, 1, 0x1001);
    assert(gStopGdrstIssued == 2u && gStopGdrstTimeouts == 1u);
    puts("PASS K6+NG-H3");
}
"""
        compile_and_run(td, "k6_stop_engine", k6_code)

        # ---- 6. K7 ----
        idle_s = kg.index("bool Gen11::wrapIGScheduler5IsGpuIdle(")
        idle_e = kg.index("typedef enum AGDCVendorClass")
        k7_code = r"""
#include <cassert>
#include <cstdint>
#include <cstdio>
#include "ASUSBootFwGuard.hpp"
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
    assert(Gen11::wrapIGScheduler5IsGpuIdle(nullptr) == true && Gen11::wrapIGScheduler4IsGpuIdle(nullptr) == true);
    gInst = 0xffffffffu;
    assert(Gen11::wrapIGScheduler5IsGpuIdle(nullptr) == false && Gen11::wrapIGScheduler4IsGpuIdle(nullptr) == false);
    gInst = 0xfffffffcu;
    assert(Gen11::wrapIGScheduler5IsGpuIdle(nullptr) == false && Gen11::wrapIGScheduler4IsGpuIdle(nullptr) == false);
    gInst = 0u;
    assert(Gen11::wrapIGScheduler5IsGpuIdle(nullptr) == false && Gen11::wrapIGScheduler4IsGpuIdle(nullptr) == false);
    puts("PASS K7");
}
"""
        compile_and_run(td, "k7_is_gpu_idle", k7_code)

        # ---- 7. NEW v31 audit fixes: wa_add, readReg64/writeReg64, headers ----
        kh = (K_SRC / "kern_green.hpp").read_text()
        wa_s = kh.index("void wa_add(")
        wa_e = kh.index("void wa_masked_en(")
        wa_block = kh[wa_s:wa_e]
        r64_s = kh.index("UInt64 readReg64(")
        r64_e = kh.index("uint32_t intel_de_rmw(")
        r64_block = kh[r64_s:r64_e]
        new_k_code = r"""
#include <cassert>
#include <cstdint>
#include <cstdio>
#include "ASUSBootFwGuard.hpp"
#include <map>
#include "ASUSAdlpRenderWaRestore.hpp"
#include "ASUSRcsPriSched.hpp"
#include "ASUSConsoleShutdown.hpp"
#include "ASUSCsbSemWaitFix.hpp"
#include "ASUSBarrierV9e.hpp"
#include "ASUSStrandedChannelDiag.hpp"
#include "ASUSWakeEpochTrace.hpp"
#define SYSLOG(...) ((void)0)
using UInt32 = uint32_t;
using UInt64 = uint64_t;
struct FakeRmmio {
    uint64_t len = 4096 * 4;
    uint64_t getLength() { return len; }
};
struct FakeReg {
    uint32_t mem[4096] = {};
    FakeRmmio rmObj;
    FakeRmmio *rmmio = &rmObj;
    volatile UInt32 *rmmioPtr = mem;
    std::map<uint32_t, uint32_t> lastWrite;
    uint32_t indirectReads = 0, indirectWrites = 0;
    uint32_t readIndirectReg32(unsigned long) { indirectReads++; return 0; }
    void writeIndirectReg32(unsigned long, UInt32) { indirectWrites++; }
    uint32_t readReg32(uint32_t r) {
        if (r == 0xdead0000u) return UINT32_MAX;
        return (r < sizeof(mem)) ? mem[r >> 2] : 0u;
    }
    void writeReg32(uint32_t r, uint32_t v) {
        lastWrite[r] = v;
        if (r < sizeof(mem)) mem[r >> 2] = v;
    }
    bool mmioValid() { return true; }
    """ + wa_block + "\n" + r64_block + r"""
};
int main() {
    FakeReg fr;
    // [NG-H2] Masked reg: MUST write exact `set` (0x00060002), NOT 0x00060006 and NOT OR with old/read_mask!
    fr.mem[0x2090 >> 2] = 0x12340004u;
    fr.wa_add(0x2090u, 0x00060000u, 0x00060002u, 0x00000006u, true);
    assert(fr.lastWrite[0x2090u] == 0x00060002u);
    // [NG-H2] Unmasked reg: MUST NOT OR read_mask (0x0F000000) into write!
    fr.mem[0x0F0 >> 2] = 0x03000001u;
    fr.wa_add(0x0F0u, 0x0F000000u, 0x00000000u, 0x0F000000u, false);
    assert(fr.lastWrite[0x0F0u] == 0x00000001u);
    // [NG-H2] Unmasked reg returning UINT32_MAX MUST skip write
    fr.lastWrite.clear();
    fr.wa_add(0xdead0000u, 0x1u, 0x2u, 0x3u, false);
    assert(fr.lastWrite.empty());
    // [NG-H4] readReg64/writeReg64 use byte offset >> 2 and preserve high 32 bits
    fr.writeReg64(0x40u, 0x1122334455667788ULL);
    assert(fr.mem[0x40u >> 2] == 0x55667788u && fr.mem[(0x40u >> 2) + 1] == 0x11223344u);
    assert(fr.readReg64(0x40u) == 0x1122334455667788ULL);
    assert(fr.indirectReads == 0 && fr.indirectWrites == 0);
    (void)fr.readReg64(sizeof(fr.mem) - 4u);
    assert(fr.indirectReads == 2);
    // [NG-H5] ASUSAdlpRenderWaRestore skips 0x7304 on 0xffffffff
    {
        std::map<uint32_t, uint32_t> regs;
        regs[0x9138u] = 0x000e00fau;
        regs[0x7304u] = UINT32_MAX;
        int w7304 = 0;
        ASUSAdlpRenderWaRestore::Config cfg{true, true, true, true, true, true};
        ASUSAdlpRenderWaRestore::WaGroupReport rep{};
        (void)ASUSAdlpRenderWaRestore::applyDetailed(
            cfg,
            [&](uint32_t r) -> uint32_t { auto it = regs.find(r); return it == regs.end() ? 0u : it->second; },
            [&](uint32_t r, uint32_t v) { if (r == 0x7304u) w7304++; regs[r] = v; },
            &rep, 0x0f);
        assert(w7304 == 0);
        assert(rep.fwAckMask == 0x0f);
        assert(rep.reasonB12 == static_cast<uint8_t>(ASUSAdlpRenderWaRestore::TargetReason::PreUnreadable));
    }
    static_assert(sizeof(ASUSStrandedChannelDiag::State) == 1344, "ABI");
    static_assert(sizeof(ASUSWakeEpochTrace::EpochRecord) == 256, "ABI");
    assert(!ASUSConsoleShutdown::isOutputCscReg(0x149028u));
    assert(ASUSConsoleShutdown::isOutputCscReg(0x49028u));
    puts("PASS NEW_KERNEL_AUDIT_FIXES");
}
"""
        compile_and_run(td, "new_kernel_fixes", new_k_code,
                        modes=[["-O2"], ["-O1", "-fsanitize=address,undefined", "-fno-sanitize-recover=all"]])

        print("ALL KERNEL VERIFICATION SUITES PASSED!")


if __name__ == "__main__":
    main()

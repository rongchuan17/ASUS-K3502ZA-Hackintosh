"""Comprehensive ASan+UBSan verification for kernel-v9av (all v9au suites + cross-engine timeout BCS freeze, first/fault CSB separation, plane-hold decision)."""
from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib, json, re, subprocess, sys

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "source"
WORKSPACE = ROOT.parents[2]
DIAG = WORKSPACE / "07-增量诊断"


def pick(pattern):
    matches = list(DIAG.glob(pattern))
    assert len(matches) == 1, f"Expected 1 match for {pattern}, got {matches}"
    return matches[0]


def segment(pattern, begin, end):
    return pick(pattern).read_text().split(begin, 1)[1].split(end, 1)[0]


def body(src_text, start):
    i = src_text.index(start)
    return src_text[i:src_text.index("\n}\n", i) + 3]


def block(src_text, mark, end):
    i = src_text.index(mark)
    return src_text[i:src_text.index(end, i) + len(end)]


def run_cpp(label, code, include_inc=""):
    with TemporaryDirectory() as name:
        tmp = Path(name)
        if include_inc:
            (tmp / "bcs-body.inc").write_text(include_inc)
        f = tmp / "main.cpp"
        f.write_text(code)
        exe = tmp / "test"
        subprocess.run(
            [
                "clang++", "-std=c++17", "-O1", "-g",
                "-fsanitize=address,undefined", "-fno-sanitize-recover=all",
                "-Wno-multichar",
                "-I", str(SRC),
                "-I", str(pick("20261213-*黑场保持修复-v2")),
                str(f), "-o", str(exe),
            ],
            check=True,
        )
        p = subprocess.run([str(exe)], capture_output=True, text=True)
        print(f"=== {label} (exit={p.returncode}) ===", flush=True)
        if p.stdout:
            print(p.stdout, end="", flush=True)
        if p.stderr:
            print(p.stderr, end="", file=sys.stderr, flush=True)
        assert p.returncode == 0 and not p.stderr, f"{label} failed (rc={p.returncode})"
        return p.stdout


k = (SRC / "kern_gen11.cpp").read_text()
kh = (SRC / "kern_gen11.hpp").read_text()
old_prefix = (
    pick("20261211-1446-*/test_v9al_fixes.cpp")
    .read_text()
    .replace('"source/ASUS', '"ASUS')
    .split("int main() {")[0]
)

passed = []

# 1-5. Inherited core suites
run_cpp("v9av preserves v24 shutdown console fix V2",
        pick("20261213-*黑场保持修复-v2/test_shutdown_console_fix_v2.cpp").read_text())
passed.append("v24_shutdown_v2")

bcs_body = "static volatile uint32_t gRecUnknownSkips = 0;\n" + body(
    k, "static bool asusBcsOriginalReset(void *ring, void *ctx) {"
)
run_cpp("v9av reset and boot ACK (19/19)",
        pick("20261212-1218*/boundaries.cpp").read_text(), include_inc=bcs_body)
passed.append("reset_and_boot_ack_19")

edge_fixture = (
    segment("20261212-v9ar-四*/edge_checks.py", "harness+=r'''", "'''\nwith TemporaryDirectory")
    .replace("'''+idle+r'''", body(k, "static inline bool xeEngIdle("))
)
run_cpp("v9av scheduling and idle", old_prefix + edge_fixture)
passed.append("scheduling_and_idle")

wait_id_fixture = segment("20261212-v9ar-四*/verify_wait_identity.py", "source+=r'''", "'''\nreport=")
run_cpp("v9av CSB wait identity", old_prefix + wait_id_fixture)
passed.append("csb_wait_identity")

csb_script = "20261212-v9ao后*/check_csb.py"
csb_code = (
    segment(csb_script, "prefix=r'''", "'''\nsuffix=")
    + "\nstatic uint32_t gRecPostResetAwaitKind = 0;\nstatic inline void xeRecNoteRcsCsbComplete(void *) {}\n"
    + k[k.index("static bool xeCsbEventoInvalido("):k.index("// v9k (XE-SINGLE-EL)")].replace("extern uint32_t gRecPostResetAwaitKind;\n", "").replace("static inline void xeRecNoteRcsCsbComplete(void *that);\n", "")
    + segment(csb_script, "suffix=r'''", "'''\nwith TemporaryDirectory")
)
run_cpp("v9av CSB trace freeze", csb_code)
passed.append("csb_trace_freeze")

# 6. Multi-domain ForceWake budget
constants = "\n".join(re.findall(r"constexpr (?:uint32_t|unsigned) FORCEWAKE_[A-Z0-9_]+ = .*?;", kh))
domains_code = (
    r"""
#include <cstdint>
#include <cstdio>
#include <cassert>
#include "ASUSBootFwGuard.hpp"
static uint32_t gFwAckInvalidReads = 0, gFwAckPending = 0, gFwAckFallbacks = 0;
static uint32_t gFwAckMaxWaitUs = 0, gFwAckTimeouts = 0;
static uint32_t gFwAckReqMaxWaitUs = 0, gFwAckReqTimeouts = 0, gFwAckUnconfirmedTargets = 0;
static uint64_t simNowMs = 0;
static unsigned kMillisecondScale = 1;
static int simMode = 1;
static unsigned fastAckMask = 0;
struct C {
    int framecont = 0;
    uint32_t readReg32(uint32_t reg) {
        if (simMode == 2 && (fastAckMask & (1u << reg))) return 2u;
        return UINT32_MAX;
    }
} c, *callback = &c;
namespace NGreen { static C *callback = &c; }
void clock_interval_to_deadline(unsigned n, unsigned, uint64_t *d) { *d = simNowMs + n; }
void clock_get_uptime(uint64_t *t) { *t = simNowMs; }
void absolutetime_to_nanoseconds(uint64_t t, uint64_t *n) { *n = t * 1000000ull; }
void IOPause(unsigned) {}
void IODelay(unsigned) {}
uint32_t wrapReadRegister32(int, unsigned) { simNowMs += 1; return UINT32_MAX; }
void wrapWriteRegister32(int, unsigned, unsigned) {}
unsigned fw_set(unsigned v) { return v; }
unsigned fw_clear(unsigned v) { return v << 16; }
#define asusWakeSourceEvent(...) ((void)0)
#define xeEv(...) ((void)0)
"""
    + constants + "\n"
    + block(kh, "enum FORCEWAKE_DOM_BITS", "\n};") + "\n"
    + body(k, "bool Gen11::pollRegisterDeadline(").replace("Gen11::", "")
    + body(k, "bool Gen11::forceWakeWaitAckFallbackDeadline(").replace("Gen11::", "")
    + r"""
struct Eng { unsigned req, ack; };
static const Eng fwMediaEngines[] = {{10, 1}, {11, 2}};
static unsigned fwReqReg(unsigned d) { return d == DOM_RENDER ? 20 : 21; }
static unsigned fwAckReg(unsigned d) { return d == DOM_RENDER ? 0 : 3; }
static void dispatch(unsigned dom) {
    uint32_t ctx = 1, mask = 2, ack_exp = 2, wr = 0, fwAckReused = 0;
    bool fwJaEscrito = true;
"""
    + block(k, "// Request-level shared deadline across ALL requested domains", "// V61: silenced")
    + r"""
}
int main() {
    simMode = 1;
    for (unsigned d = 1; d <= 7; d++) {
        simNowMs = 0; gFwAckTimeouts = 0; gFwAckUnconfirmedTargets = 0;
        gFwAckReqTimeouts = 0; gFwAckMaxWaitUs = 0; gFwAckReqMaxWaitUs = 0;
        dispatch(d);
        unsigned expectedTargets = (d & 1u) + ((d & 2u) ? 2u : 0u) + ((d & 4u) ? 1u : 0u);
        assert(gFwAckTimeouts == expectedTargets && gFwAckUnconfirmedTargets == expectedTargets);
        assert(gFwAckReqTimeouts == 1 && simNowMs >= 50 && simNowMs <= 53);
    }
    simMode = 2; fastAckMask = (1u << 3);
    simNowMs = 0; gFwAckTimeouts = 0; gFwAckUnconfirmedTargets = 0; gFwAckReqTimeouts = 0;
    dispatch(DOM_RENDER | DOM_BLITTER);
    assert(gFwAckTimeouts == 1 && gFwAckUnconfirmedTargets == 1 && gFwAckReqTimeouts == 1 && simNowMs <= 53);
    printf("PASS multi-domain request-level ForceWake budget (7 masks + mixed)\n");
    return 0;
}
"""
)
run_cpp("v9av multi-domain ForceWake budget", domains_code)
passed.append("multi_domain_fw_request_budget")

# 7. Cross-engine RCS timeout (idx=1 waiting on pending BCS idx=32) + first/fault/latest CSB separation + plane hold decision
v9av_cross_engine_code = r"""
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include "ASUSBcsBatchTrace.hpp"
#include "ASUSWakeEpochTrace.hpp"
#include "ASUSWakeSourceTrace.hpp"

struct KernelPatcher {};
static uint64_t gAlias = 0xffffff8000000000ull;
static uint8_t gMachineBuf[0x800];
static uint8_t gAccelBuf[0x2000];
static uint8_t gSchedBuf[0x1000];
static uint64_t gRetArr[64];
static uint32_t gRetVals[64];

static uint64_t mappedCopy(uint64_t kaddr, uint64_t dst, uint64_t len) {
    uint64_t off = kaddr - gAlias;
    const uint8_t *src = nullptr;
    if (off < 0x800) src = gMachineBuf + off;
    else if (off >= 0x1000 && off < 0x3000) src = gAccelBuf + (off - 0x1000);
    else if (off >= 0x4000 && off < 0x5000) src = gSchedBuf + (off - 0x4000);
    else if (off >= 0x6000 && off < 0x6200) src = reinterpret_cast<const uint8_t *>(gRetArr) + (off - 0x6000);
    else if (off >= 0x7000 && off < 0x7100) src = reinterpret_cast<const uint8_t *>(gRetVals) + (off - 0x7000);
    else return 0;
    std::memcpy(reinterpret_cast<void *>(dst), src, len);
    return len;
}
static void *gAsusBcsNofaultCopy = reinterpret_cast<void *>(&mappedCopy);
static uint64_t gSimNs = 1000000000ull;
static uint64_t mach_absolute_time() { return gSimNs; }
static void absolutetime_to_nanoseconds(uint64_t t, uint64_t *out) { *out = t; }
static uint64_t gThread = 0x1111;
static void *current_thread() { return reinterpret_cast<void *>(gThread); }
using mach_vm_address_t = uint64_t;
#include "ASUSUiTimeoutDiag.hpp"

static unsigned gNativeTimeoutCalls = 0;
static void *fakeNativeTimeout(void *, int32_t) {
    ++gNativeTimeoutCalls;
    gSimNs += 3000000000ull; // +3s native timeout wait
    return reinterpret_cast<void *>(0xbeef);
}

int main() {
    static_assert(sizeof(ASUSWakeEpochTrace::EpochRecord) == 256, "v3 ABI");
    std::memset(gMachineBuf, 0, sizeof(gMachineBuf));
    std::memset(gAccelBuf, 0, sizeof(gAccelBuf));
    std::memset(gSchedBuf, 0, sizeof(gSchedBuf));
    std::memset(gRetArr, 0, sizeof(gRetArr));
    std::memset(gRetVals, 0, sizeof(gRetVals));

    // Setup machine with RCS idx=1 pending (18582 vs 18562) AND BCS idx=32 pending (19906 vs 19905)
    *reinterpret_cast<uint64_t *>(gMachineBuf + 0x10) = gAlias + 0x1000;
    *reinterpret_cast<uint32_t *>(gMachineBuf + 0x30) = 64;
    *reinterpret_cast<uint64_t *>(gMachineBuf + 0x28) = gAlias + 0x6000;
    *reinterpret_cast<uint64_t *>(gAccelBuf + 0x1250) = gAlias + 0x4000;
    for (uint32_t ch = 0; ch < 64; ch++) {
        gRetArr[ch] = gAlias + 0x7000 + ch * 4;
    }
    *reinterpret_cast<uint32_t *>(gMachineBuf + 0x104 + 1 * 24) = 18582;
    *reinterpret_cast<uint32_t *>(gMachineBuf + 0x100 + 1 * 24) = 18562;
    gRetVals[1] = 18562;
    *reinterpret_cast<uint32_t *>(gMachineBuf + 0x104 + 32 * 24) = 19906;
    *reinterpret_cast<uint32_t *>(gMachineBuf + 0x100 + 32 * 24) = 19905;
    gRetVals[32] = 19905;

    // Seed wake epoch + CSB events + BCS recent batches
    ASUSWakeEpochTrace::state = {};
    ASUSWakeSourceTrace::published = true;
    ASUSWakeSourceTrace::buffer.frozen = 0;
    ASUSWakeSourceTrace::bcsRecentPublished = true;
    ASUSWakeSourceTrace::bcsRecent.frozen = 0;
    ASUSWakeSourceTrace::bcsRecentBatches = {};
    {
        ASUSBcsBatchTrace::Record r{};
        r.index = 32; r.stamp = 19906; r.status = ASUSBcsBatchTrace::Complete;
        assert(ASUSWakeSourceTrace::bcsRecentBatches.beginWrite());
        ASUSWakeSourceTrace::bcsRecentBatches.append(r);
        ASUSWakeSourceTrace::bcsRecentBatches.endWrite();
    }

    uint32_t ep = ASUSWakeEpochTrace::onWakeStart(1, 2, 1000000000ull);
    assert(ep == 1);
    ASUSWakeEpochTrace::onWakeEnd(ep, 1, 2, 0, 1356000000ull);
    // Test plane hold decision: armed clears prior skip
    ASUSWakeEpochTrace::onPlaneHoldDecision(false, ASUSWakeEpochTrace::SkipProgMismatch);
    assert(ASUSWakeEpochTrace::state.lastPlaneHoldArmed == 0 && ASUSWakeEpochTrace::state.lastPlaneHoldSkipReason == ASUSWakeEpochTrace::SkipProgMismatch);
    ASUSWakeEpochTrace::onPlaneHoldDecision(true, 0u);
    assert(ASUSWakeEpochTrace::state.lastPlaneHoldArmed == 1 && ASUSWakeEpochTrace::state.lastPlaneHoldSkipReason == 0);

    // First CSB event after wake (idx=4, lo=0x18, tipo=1) MUST be latched permanently in firstBcsCsb*
    ASUSWakeEpochTrace::onBcsCsbObserve(4, 0x00000018u, 1u, 1362000000ull);
    // 50 later CSBs ending with the fault-instant semaphore wait CSB (idx=9, lo=0x03ff801c, tipo=0x888)
    for (uint32_t k = 0; k < 50; k++) {
        ASUSWakeEpochTrace::onBcsCsbObserve(4 + (k % 6), 0x100u + k, 1u, 1400000000ull + k * 1000000ull);
    }
    ASUSWakeEpochTrace::onBcsCsbObserve(9, 0x03ff801cu, 0x888u, 1785000000ull);

    ASUSUiTimeoutDiag::originalTimeout = reinterpret_cast<uint64_t>(&fakeNativeTimeout);
    ASUSUiTimeoutDiag::ready = true;
    ASUSUiTimeoutDiag::owner = 0;
    gSimNs = 6550000000ull;

    // Trigger Report-14 exact cross-engine timeout on RCS idx=1!
    void *res = ASUSUiTimeoutDiag::timeout(reinterpret_cast<void *>(gAlias), 1);
    assert(res == reinterpret_cast<void *>(0xbeef));

    // Even if more CSBs arrive AFTER timeout, firstBcsCsb* and faultBcsCsb* MUST NOT be overwritten!
    ASUSWakeEpochTrace::onBcsCsbObserve(10, 0xdeadbeefu, 0x123u, 9999000000ull);

    const auto &st = ASUSWakeEpochTrace::state;
    const auto &rec = st.records[0];
    assert(st.wakeTimeoutCount == 1 && st.bcsTimeoutCount == 0 && st.nonBcsTimeoutCount == 1);
    assert(st.lastTimeoutIdx == 1 && st.lastTimeoutSubmitted == 18582 && st.lastTimeoutReturned == 18562);
    assert(st.lastPendingBcsIdx == 32 && st.lastPendingBcsSubmitted == 19906 && st.lastPendingBcsReturned == 19905);
    assert(st.firstBcsCsbIdx == 4 && st.firstBcsCsbLo == 0x18u && st.firstBcsCsbTipo == 1u && st.firstBcsCsbNs == 1362000000ull);
    assert(st.faultBcsCsbIdx == 9 && st.faultBcsCsbLo == 0x03ff801cu && st.faultBcsCsbTipo == 0x888u && st.faultBcsCsbNs == 1785000000ull);
    assert(st.lastBcsCsbLo == 0xdeadbeefu);
    assert(rec.firstBcsCsbLo == 0x18u && rec.faultBcsCsbLo == 0x03ff801cu && rec.pendingBcsIdx == 32 && rec.pendingBcsSubmitted == 19906);
    assert(ASUSWakeSourceTrace::buffer.frozen == 1 && ASUSWakeSourceTrace::buffer.faultIndex == 1);
    assert(ASUSWakeSourceTrace::bcsRecent.frozen == 1 && ASUSWakeSourceTrace::bcsRecent.faultIndex == 32);
    assert(ASUSWakeSourceTrace::bcsRecentBatches.frozen == 1 && ASUSWakeSourceTrace::bcsRecentBatches.faultIndex == 32 &&
           ASUSWakeSourceTrace::bcsRecentBatches.faultStamp == 19906 && ASUSWakeSourceTrace::bcsRecentBatches.reserved == 1);

    // Busy-owner cross-engine timeout path also freezes BCS on idx=32!
    ASUSWakeSourceTrace::bcsRecent.frozen = 0;
    ASUSWakeSourceTrace::bcsRecentBatches.frozen = 0;
    ASUSUiTimeoutDiag::owner = 0x7777;
    ASUSUiTimeoutDiag::timeout(reinterpret_cast<void *>(gAlias), 1);
    assert(ASUSWakeEpochTrace::state.wakeTimeoutCount == 2 && ASUSWakeEpochTrace::state.nonBcsTimeoutCount == 2);
    assert(ASUSWakeSourceTrace::bcsRecent.frozen == 1 && ASUSWakeSourceTrace::bcsRecentBatches.frozen == 1);

    printf("PASS v9aw cross-engine idx=1 timeout -> bcs freeze(idx=32,hit=1) + first/fault CSB separation\n");
    return 0;
}
"""
run_cpp("v9aw cross-engine BCS freeze + first/fault CSB + plane hold telemetry", v9av_cross_engine_code)
passed.append("cross_engine_bcs_freeze_and_csb_split")

v9aw_scenarios_ag_code = r"""
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include "ASUSBcsBatchTrace.hpp"
#include "ASUSWakeEpochTrace.hpp"
#include "ASUSWakeSourceTrace.hpp"

struct KernelPatcher {};
static uint64_t gAlias = 0xffffff8000000000ull;
static uint8_t gMachineBuf[0x800];
static uint8_t gAccelBuf[0x2000];
static uint8_t gSchedBuf[0x1000];
static uint64_t gRetArr[64];
static uint32_t gRetVals[64];

static uint64_t mappedCopy(uint64_t kaddr, uint64_t dst, uint64_t len) {
    uint64_t off = kaddr - gAlias;
    const uint8_t *src = nullptr;
    if (off < 0x800) src = gMachineBuf + off;
    else if (off >= 0x1000 && off < 0x3000) src = gAccelBuf + (off - 0x1000);
    else if (off >= 0x4000 && off < 0x5000) src = gSchedBuf + (off - 0x4000);
    else if (off >= 0x6000 && off < 0x6200) src = reinterpret_cast<const uint8_t *>(gRetArr) + (off - 0x6000);
    else if (off >= 0x7000 && off < 0x7100) src = reinterpret_cast<const uint8_t *>(gRetVals) + (off - 0x7000);
    else return 0;
    std::memcpy(reinterpret_cast<void *>(dst), src, len);
    return len;
}
static void *gAsusBcsNofaultCopy = reinterpret_cast<void *>(&mappedCopy);
static uint64_t gSimNs = 1000000000ull;
static uint64_t mach_absolute_time() { return gSimNs; }
static void absolutetime_to_nanoseconds(uint64_t t, uint64_t *out) { *out = t; }
static uint64_t gThread = 0x2222;
static void *current_thread() { return reinterpret_cast<void *>(gThread); }
using mach_vm_address_t = uint64_t;
#include "ASUSUiTimeoutDiag.hpp"

enum SimMode { MODE_NORMAL = 0, MODE_MID_CSB = 1, MODE_MID_NEW_WAKE = 2 };
static SimMode gSimMode = MODE_NORMAL;

static void *fakeNativeTimeoutAg(void *, int32_t) {
    gSimNs += 50000000ull;
    if (gSimMode == MODE_MID_CSB) {
        // Scenario A/B: CSB arrives DURING native timeout wait (must not enter faultBcsCsb*)
        ASUSWakeEpochTrace::onBcsCsbObserve(11, 0xaaaaaaaaau & 0xffffffffu, 0x777u, gSimNs);
    } else if (gSimMode == MODE_MID_NEW_WAKE) {
        // Scenario C: a rapid sleep/wake starts DURING previous epoch's native timeout
        uint32_t nextEp = ASUSWakeEpochTrace::onWakeStart(1, 2, gSimNs);
        assert(nextEp == 2);
        // Stale plane timer from epoch 1 must be ignored by epoch 2
        ASUSWakeEpochTrace::onPlaneRelease(2u, 0xdead0000u, gSimNs + 1000ull, 1u);
    }
    gSimNs += 2950000000ull;
    return reinterpret_cast<void *>(0xcafe);
}

static void initMachine() {
    std::memset(gMachineBuf, 0, sizeof(gMachineBuf));
    std::memset(gAccelBuf, 0, sizeof(gAccelBuf));
    std::memset(gSchedBuf, 0, sizeof(gSchedBuf));
    std::memset(gRetArr, 0, sizeof(gRetArr));
    std::memset(gRetVals, 0, sizeof(gRetVals));
    *reinterpret_cast<uint64_t *>(gMachineBuf + 0x10) = gAlias + 0x1000;
    *reinterpret_cast<uint32_t *>(gMachineBuf + 0x30) = 64;
    *reinterpret_cast<uint64_t *>(gMachineBuf + 0x28) = gAlias + 0x6000;
    *reinterpret_cast<uint64_t *>(gAccelBuf + 0x1250) = gAlias + 0x4000;
    for (uint32_t ch = 0; ch < 64; ch++) {
        gRetArr[ch] = gAlias + 0x7000 + ch * 4;
    }
}

static void setChannel(uint32_t ch, uint32_t sub, uint32_t ret) {
    *reinterpret_cast<uint32_t *>(gMachineBuf + 0x104 + ch * 24) = sub;
    *reinterpret_cast<uint32_t *>(gMachineBuf + 0x100 + ch * 24) = ret;
    gRetVals[ch] = ret;
}

int main() {
    initMachine();
    ASUSWakeEpochTrace::state = {};
    ASUSWakeSourceTrace::published = true;
    ASUSWakeSourceTrace::bcsRecentPublished = true;
    ASUSUiTimeoutDiag::originalTimeout = reinterpret_cast<uint64_t>(&fakeNativeTimeoutAg);
    ASUSUiTimeoutDiag::ready = true;
    ASUSUiTimeoutDiag::owner = 0;

    // Epoch 1: Scenarios A, B, C, D
    gSimNs = 1000000000ull;
    uint32_t ep1 = ASUSWakeEpochTrace::onWakeStart(1, 2, gSimNs);
    assert(ep1 == 1);
    ASUSWakeEpochTrace::onBcsCsbObserve(4, 0x1111u, 1u, 1200000000ull);
    ASUSWakeEpochTrace::onBcsCsbObserve(5, 0x2222u, 2u, 1500000000ull);

    // Scenario D: channels 32, 33, 35 simultaneously pending; idx=1 stalled on them
    setChannel(1, 50, 40);
    setChannel(32, 200, 199);
    setChannel(33, 300, 295);
    setChannel(35, 400, 398);

    // Trigger Scenario A/B + D on first timeout in epoch 1
    gSimNs = 2000000000ull;
    gSimMode = MODE_MID_CSB;
    ASUSUiTimeoutDiag::timeout(reinterpret_cast<void *>(gAlias), 1);

    const auto &st = ASUSWakeEpochTrace::state;
    assert(st.records[0].firstFaultBcsCsbLo == 0x2222u); // pre-timeout CSB, NOT mid-timeout 0xaaaaaaaa
    assert(st.records[0].firstFaultBcsCsbNs == 1500000000ull);
    assert(st.records[0].firstPendingBcsMask == ((1u << 0) | (1u << 1) | (1u << 3))); // ch 32, 33, 35

    // Scenario C: start a second timeout in epoch 1 whose original() triggers rapid wake -> epoch 2
    gSimNs = 6000000000ull;
    ASUSWakeEpochTrace::onBcsCsbObserve(6, 0x3333u, 3u, 5900000000ull);
    gSimMode = MODE_MID_NEW_WAKE;
    ASUSUiTimeoutDiag::timeout(reinterpret_cast<void *>(gAlias), 1);
    assert(st.currentEpoch == 2);
    assert(st.crossEpochTimeoutCount == 1);
    assert(st.records[0].epochTimeoutCount == 2);
    assert(st.records[0].firstFaultBcsCsbLo == 0x2222u); // first summary preserved!
    assert(st.records[0].faultBcsCsbLo == 0x3333u);      // last summary in epoch 1 updated
    // Epoch 2 must remain clean: no timeout from epoch 1, no stale timer release from epoch 1
    assert(st.records[1].epoch == 2);
    assert(st.records[1].epochTimeoutCount == 0);
    assert(st.records[1].timeoutIdx == 0xffffffffu);
    assert(st.records[1].planeReleaseReason == 0u);

    // Scenario F: Epoch 2 has NO CSB yet (only stale Epoch 1 CSB occurred before ep2, cleared onWakeStart).
    // Note: in Scenario F also simulate a timeout immediately at t = 6100000000 inside ep2 BEFORE any ep2 CSB.
    setChannel(32, 200, 200); // ch 32 now idle/complete
    setChannel(33, 300, 300); // ch 33 idle
    setChannel(35, 400, 400); // ch 35 idle
    setChannel(34, 900, 895); // ONLY sibling BCS ch 34 pending!

    // Scenario E: Busy owner held elsewhere while timeout hits idle BCS ch 32 -> must detect sibling ch 34!
    ASUSWakeSourceTrace::bcsRecent.frozen = 0;
    ASUSUiTimeoutDiag::owner = 0x9999; // force busy path
    gSimNs = 6200000000ull;
    gSimMode = MODE_NORMAL;
    ASUSUiTimeoutDiag::timeout(reinterpret_cast<void *>(gAlias), 32);
    ASUSUiTimeoutDiag::owner = 0;

    assert(st.busyTimeoutCount == 1);
    assert(st.records[1].epochTimeoutCount == 1);
    assert(st.records[1].lastTimeoutBusyPath == 1);
    assert(st.records[1].firstPendingBcsIdx == 34); // sibling ch 34 caught even though idx==32!
    assert(st.records[1].firstPendingBcsMask == (1u << 2));
    assert(ASUSWakeSourceTrace::bcsRecent.frozen == 1 && ASUSWakeSourceTrace::bcsRecent.faultIndex == 34);
    // Scenario F check: Epoch 2 had zero CSBs, so faultBcsCsb* must be empty (NOT 0x3333 from Epoch 1!)
    assert(st.records[1].firstFaultBcsCsbIdx == 0xffffffffu);
    assert(st.records[1].firstFaultBcsCsbEpoch == 0u);
    assert(st.records[1].firstFaultBcsCsbNs == 0ull);

    // Scenario G: Epoch 3 multiple timeouts - 1st vs 2nd never overwrite first summary
    gSimNs = 10000000000ull;
    uint32_t ep3 = ASUSWakeEpochTrace::onWakeStart(1, 2, gSimNs);
    assert(ep3 == 3);
    ASUSWakeEpochTrace::onBcsCsbObserve(4, 0x1001u, 1u, 10100000000ull);
    setChannel(32, 1000, 999);
    setChannel(34, 900, 900);
    gSimNs = 10200000000ull;
    ASUSUiTimeoutDiag::timeout(reinterpret_cast<void *>(gAlias), 1);

    // Second CSB and second timeout in Epoch 3
    ASUSWakeEpochTrace::onBcsCsbObserve(7, 0x2002u, 2u, 10400000000ull);
    setChannel(33, 1200, 1190);
    gSimNs = 10500000000ull;
    ASUSUiTimeoutDiag::timeout(reinterpret_cast<void *>(gAlias), 33);

    const auto &rec3 = st.records[2];
    assert(rec3.epoch == 3 && rec3.epochTimeoutCount == 2);
    assert(rec3.firstTimeoutIdx == 1 && rec3.firstFaultBcsCsbLo == 0x1001u && rec3.firstPendingBcsIdx == 32);
    assert(rec3.timeoutIdx == 33 && rec3.faultBcsCsbLo == 0x2002u && rec3.pendingBcsIdx == 33);
    assert(rec3.pendingBcsMask == ((1u << 0) | (1u << 1)));

    printf("PASS v9aw P1-02 Scenarios A-G + rapid-wake timer isolation (ASan+UBSan)\n");
    return 0;
}
"""
run_cpp("v9aw P1-02 Scenarios A-G + rapid-wake timer isolation", v9aw_scenarios_ag_code)
passed.append("p1_02_scenarios_a_g_and_timer_isolation")

# 8. #02 resubmit pending split test
resubmit_fn = body(k, "static bool xeRecResubmitPendingIfDropped(void *acc, uint32_t engine) {")
v9av_02_code = r"""
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include "ASUSBcsBatchTrace.hpp"
#include "ASUSResetPendingReplay.hpp"
struct KernelPatcher {};
static uint64_t gFakeCopy(uint64_t src, uint64_t dst, uint64_t len) {
    std::memcpy(reinterpret_cast<void *>(dst), reinterpret_cast<const void *>(src), len);
    return len;
}
static void *gAsusBcsNofaultCopy = reinterpret_cast<void *>(&gFakeCopy);
using mach_vm_address_t = uint64_t;
static int gRecPendFixOn = 1;
static volatile uint32_t gRecPendResubmits = 0, gRecPendUnstableSkips = 0, gRecPendReadFailSkips = 0, gRecPendCompletedSkips = 0;
static uint32_t gCs5SubmitCalls = 0, gCs5SubmitFlags = 0;
static void fakeCs5Submit(void *, uint32_t fl) { gCs5SubmitCalls++; gCs5SubmitFlags = fl; }
static uint64_t gOrgCs5Submit = reinterpret_cast<uint64_t>(&fakeCs5Submit);
static uint64_t gAlias = 0xffffff8000000000ull;
static uint8_t gAcc[0x2000], gSched[0x1000], gCs[0x2000], gDesc[0x40], gWork1[0x40], gCtx1[0x100], gCtx2[0x100];
static int gTestMode = 0;
static uint32_t gReadCount0x30 = 0;
static uint64_t testCopy(uint64_t kaddr, uint64_t dst, uint64_t len) {
    uint64_t off = kaddr - gAlias;
    const uint8_t *src = nullptr;
    if (off < 0x2000) src = gAcc + off;
    else if (off >= 0x10000 && off < 0x11000) src = gSched + (off - 0x10000);
    else if (off >= 0x20000 && off < 0x22000) {
        uint64_t csOff = off - 0x20000;
        if (csOff == 0x30 && len == 32) {
            gReadCount0x30++;
            if (gReadCount0x30 == 2) {
                if (gTestMode == 1) *reinterpret_cast<uint64_t *>(gCs + 0x30 + 1 * 16) = 0;
                else if (gTestMode == 2) return 0;
            }
        } else if (csOff == 0x50 && len == 4 && gTestMode == 4 && gReadCount0x30 >= 1) {
            uint32_t badBank = 7; std::memcpy(reinterpret_cast<void *>(dst), &badBank, 4); return 4;
        }
        src = gCs + csOff;
    } else if (off >= 0x30000 && off < 0x30040) src = gDesc + (off - 0x30000);
    else if (off >= 0x40000 && off < 0x40040) {
        if (gTestMode == 3 && gReadCount0x30 >= 2) {
            uint64_t changedCtx = gAlias + 0x60000; std::memcpy(reinterpret_cast<void *>(dst), &changedCtx, 8); return 8;
        }
        src = gWork1 + (off - 0x40000);
    }
    else if (kaddr >= reinterpret_cast<uint64_t>(gCtx1) && kaddr < reinterpret_cast<uint64_t>(gCtx1) + sizeof(gCtx1)) src = reinterpret_cast<const uint8_t *>(kaddr);
    else if (off >= 0x50000 && off < 0x50100) src = gCtx1 + (off - 0x50000);
    else if (off >= 0x60000 && off < 0x60100) src = gCtx2 + (off - 0x60000);
    else return 0;
    std::memcpy(reinterpret_cast<void *>(dst), src, len);
    return len;
}
namespace ASUSUiTimeoutDiag {
template<class T> static bool read(uint64_t p, uint64_t offset, T &v) {
    if (p > UINT64_MAX - offset) return false;
    return testCopy(p + offset, reinterpret_cast<uint64_t>(&v), sizeof(v)) == sizeof(v);
}
}
""" + resubmit_fn + r"""
static void resetEnv(int mode) {
    gTestMode = mode; gReadCount0x30 = 0;
    std::memset(gAcc, 0, sizeof(gAcc)); std::memset(gSched, 0, sizeof(gSched));
    std::memset(gCs, 0, sizeof(gCs)); std::memset(gDesc, 0, sizeof(gDesc));
    std::memset(gWork1, 0, sizeof(gWork1)); std::memset(gCtx1, 0, sizeof(gCtx1)); std::memset(gCtx2, 0, sizeof(gCtx2));
    *reinterpret_cast<uint64_t *>(gAcc + 0x1250) = gAlias + 0x10000;
    *reinterpret_cast<uint64_t *>(gSched + 0xca0 + 2 * 8) = gAlias + 0x20000;
    *reinterpret_cast<uint64_t *>(gCs + 0x28) = gAlias + 0x30000;
    gDesc[0] = 2; *reinterpret_cast<uint32_t *>(gCs + 0x50) = 0; gCs[0x1c3c] = 0;
    *reinterpret_cast<uint64_t *>(gCs + 0x30 + 1 * 16) = gAlias + 0x40000;
    *reinterpret_cast<uint64_t *>(gWork1) = gAlias + 0x50000;
}
int main() {
    resetEnv(1); assert(!xeRecResubmitPendingIfDropped(reinterpret_cast<void *>(gAlias), 2)); assert(gRecPendCompletedSkips == 1);
    resetEnv(2); assert(!xeRecResubmitPendingIfDropped(reinterpret_cast<void *>(gAlias), 2)); assert(gRecPendReadFailSkips == 1);
    resetEnv(3); assert(!xeRecResubmitPendingIfDropped(reinterpret_cast<void *>(gAlias), 2)); assert(gRecPendUnstableSkips == 1);
    resetEnv(4); assert(!xeRecResubmitPendingIfDropped(reinterpret_cast<void *>(gAlias), 2)); assert(gRecPendReadFailSkips == 2);
    resetEnv(0); *reinterpret_cast<uint64_t *>(gWork1) = reinterpret_cast<uint64_t>(gCtx1);
    assert(xeRecResubmitPendingIfDropped(reinterpret_cast<void *>(gAlias), 2));
    assert(gRecPendResubmits == 1 && gCs5SubmitCalls == 1 && gCtx1[0xc9] == 1);
    printf("PASS #02 split (ASan+UBSan)\n");
    return 0;
}
"""
run_cpp("v9av #02 xeRecResubmitPendingIfDropped split", v9av_02_code)
passed.append("resubmit_pending_skip_split")

# 9. v9ba ASUSFwGracePolicy per-domain grace + flushEpoch ASan+UBSan suite
v9ba_fw_grace_code = r"""
#include <cassert>
#include <cstdint>
#include <cstdio>
#include "ASUSFwGracePolicy.hpp"

static uint32_t gFwRef[3];

static void applyWake(uint32_t wakeDom) {
    for (int d = 0; d < 3; d++) {
        if (wakeDom & (1u << d)) gFwRef[d]++;
    }
}

static void applyDrop(uint32_t dropDom) {
    for (int d = 0; d < 3; d++) {
        if (dropDom & (1u << d)) {
            assert(gFwRef[d] > 0);
            gFwRef[d]--;
        }
    }
}

static void assertInvariant(const ASUSFwGracePolicy::State &st) {
    for (int d = 0; d < 3; d++) {
        assert(gFwRef[d] == ((st.heldDom >> d) & 1u));
    }
}

int main() {
    using namespace ASUSFwGracePolicy;

    // 1. Domain isolation
    uint32_t isoCnt = 0;
    assert(selectSubmitDomains(0, true, false, &isoCnt) == kDomRender && isoCnt == 0);
    assert(selectSubmitDomains(1, true, false, &isoCnt) == kDomRender && isoCnt == 0);
    assert(selectSubmitDomains(2, true, false, &isoCnt) == kDomBlitter && isoCnt == 1);
    assert(selectSubmitDomains(2, true, true, &isoCnt) == (kDomRender | kDomBlitter));
    assert(selectSubmitDomains(2, false, false, &isoCnt) == (kDomRender | kDomBlitter));
    assert(selectSubmitDomains(3, true, false, &isoCnt) == (kDomRender | kDomMedia | kDomBlitter));

    // 2. Cold wake -> finishWake -> grace hit -> 15ms timer expiry release
    State st{};
    gFwRef[0] = gFwRef[1] = gFwRef[2] = 0;
    uint32_t needWake = 0;
    SubmitToken tok{};
    const uint64_t grace = 15000000ULL;
    uint32_t miss = beginSubmit(st, kDomRender, 1000000000ULL, grace, &needWake, &tok);
    assert(miss == kDomRender && needWake == kDomRender && st.misses == 1 && st.hits == 0);
    applyWake(miss);
    uint32_t extraDrop = 0;
    finishWake(st, tok, miss, 1001000000ULL, grace, &extraDrop);
    assert(extraDrop == 0 && st.heldDom == kDomRender);
    assertInvariant(st);

    uint32_t dropNow = 0;
    uint64_t armDead = 0;
    endSubmit(st, tok, 1002000000ULL, grace, &dropNow, &armDead);
    assert(dropNow == 0 && st.timerArmed && armDead == 1017000000ULL);
    assertInvariant(st);

    SubmitToken tokHit{};
    miss = beginSubmit(st, kDomRender, 1005000000ULL, grace, &needWake, &tokHit);
    assert(miss == 0 && st.hits == 1 && st.misses == 1);
    endSubmit(st, tokHit, 1006000000ULL, grace, &dropNow, &armDead);
    assert(dropNow == 0);
    assertInvariant(st);

    uint32_t tDrop = 0;
    uint64_t tRearm = 0;
    onTimerTick(st, 1018000000ULL, &tDrop, &tRearm);
    assert(tDrop == 0 && st.timerArmed && tRearm == 1021000000ULL);
    assertInvariant(st);

    onTimerTick(st, 1025000000ULL, &tDrop, &tRearm);
    assert(tDrop == kDomRender && !st.timerArmed && tRearm == 0 && st.releases == 1);
    applyDrop(tDrop);
    assertInvariant(st);

    // 3. Report 18 P2-01 #1: Media submit at t=0 followed by 8.333ms Render submits for 1s
    // Media + Blitter MUST release at 15.0ms (NOT 1015ms!), and mask@1s == kDomRender (1)!
    {
        State s2{};
        gFwRef[0] = gFwRef[1] = gFwRef[2] = 0;
        uint64_t timer = 0, mediaReleaseMs = 0;
        const uint64_t ms = 1000000ULL, period = 8333333ULL;
        auto tick = [&](uint64_t t) {
            while (timer && timer <= t) {
                uint64_t cur = timer;
                uint32_t d = 0; uint64_t r = 0;
                onTimerTick(s2, cur, &d, &r);
                applyDrop(d);
                if (d & kDomMedia) mediaReleaseMs = cur / ms;
                timer = r;
            }
        };
        auto sub = [&](uint8_t eng, uint64_t t) {
            tick(t);
            uint32_t dm = selectSubmitDomains(eng, true, false);
            SubmitToken tk{}; uint32_t nw = 0;
            beginSubmit(s2, dm, t, grace, &nw, &tk);
            if (nw) {
                applyWake(nw);
                uint32_t ed = 0;
                finishWake(s2, tk, nw, t, grace, &ed);
                applyDrop(ed);
            }
            uint32_t dn = 0; uint64_t arm = 0;
            endSubmit(s2, tk, t, grace, &dn, &arm);
            applyDrop(dn);
            if (arm) timer = arm;
        };
        sub(3, 0);
        uint64_t last = 0;
        for (uint64_t t = period; t <= 1000 * ms; t += period) {
            sub(0, t);
            last = t;
        }
        tick(1000 * ms);
        assert(s2.heldDom == kDomRender); // Media (2) and Blitter (4) already released!
        assert(mediaReleaseMs == 15ULL);
        tick(last + 20 * ms);
        assert(s2.heldDom == 0u);
        assertInvariant(s2);
        assert(s2.domHoldTotalNs[1] == 15 * ms);
        assert(s2.domHoldTotalNs[0] >= 1000 * ms);
    }

    // 4. Report 18 P2-01 #2: begin -> flush -> finishWake -> endSubmit never leaks or corrupts mask!
    {
        State s3{};
        gFwRef[0] = gFwRef[1] = gFwRef[2] = 0;
        SubmitToken tk{}; uint32_t nw = 0;
        uint32_t m = beginSubmit(s3, kDomRender, 0ULL, grace, &nw, &tk);
        assert(m == kDomRender);
        applyWake(m);
        uint32_t fDrop = flushNow(s3, 500000ULL);
        assert(fDrop == 0 && s3.inFlightBeforeFlush == 1 && s3.flushEpoch == 1);
        uint32_t ed = 0;
        finishWake(s3, tk, m, 1000000ULL, grace, &ed);
        assert(ed == kDomRender && s3.staleWakeDrops == 1 && s3.heldDom == 0);
        applyDrop(ed);
        uint32_t dn = 0; uint64_t arm = 0;
        endSubmit(s3, tk, 1000000ULL, grace, &dn, &arm);
        assert(s3.heldDom == 0 && s3.activeSubmitters == 0 && !s3.timerArmed && dn == 0 && arm == 0);
        assertInvariant(s3);
    }

    // 5. Concurrent cold-wake race
    gFwRef[0] = gFwRef[1] = gFwRef[2] = 0;
    st = State{};
    SubmitToken tkA{}, tkB{};
    uint32_t wakeA = beginSubmit(st, kDomRender, 2000000000ULL, grace, nullptr, &tkA);
    uint32_t wakeB = beginSubmit(st, kDomRender, 2000100000ULL, grace, nullptr, &tkB);
    assert(wakeA == kDomRender && wakeB == kDomRender);
    applyWake(wakeA);
    applyWake(wakeB);
    uint32_t dropA = 0, dropB = 0;
    finishWake(st, tkA, wakeA, 2000200000ULL, grace, &dropA);
    assert(dropA == 0);
    finishWake(st, tkB, wakeB, 2000300000ULL, grace, &dropB);
    assert(dropB == kDomRender);
    applyDrop(dropA);
    applyDrop(dropB);
    assertInvariant(st);
    endSubmit(st, tkA, 2000400000ULL, grace, &dropNow, &armDead);
    endSubmit(st, tkB, 2000500000ULL, grace, &dropNow, &armDead);
    assert(st.activeSubmitters == 0);
    uint32_t fDrop = flushNow(st, 2000600000ULL);
    assert(fDrop == kDomRender && !st.timerArmed && st.flushes == 1);
    applyDrop(fDrop);
    assertInvariant(st);

    // 6. graceNs=0 disables grace delay cleanly
    uint32_t w0 = beginSubmit(st, kDomBlitter, 3000000000ULL, 0ULL, nullptr, &tkA);
    assert(w0 == kDomBlitter);
    applyWake(w0);
    finishWake(st, tkA, w0, 3000010000ULL, 0ULL, &dropA);
    assert(dropA == 0);
    endSubmit(st, tkA, 3000020000ULL, 0ULL, &dropNow, &armDead);
    assert(dropNow == kDomBlitter && armDead == 0 && !st.timerArmed);
    applyDrop(dropNow);
    assertInvariant(st);

    printf("PASS v9bb ASUSFwGracePolicy per-domain + expired-arm clamp (ASan+UBSan)\n");
    return 0;
}
"""
v9bb_fw_grace_extra = r"""
#include <cassert>
#include <cstdint>
#include <cstdio>
#include "ASUSFwGracePolicy.hpp"

int main() {
    using namespace ASUSFwGracePolicy;
    constexpr uint64_t ms = 1000000ULL, grace = 15ULL * ms;

    // 7. Report 19 P1-01 exact reproduction across delay=14..20ms (all MUST release cleanly!)
    struct Sim {
        State s{};
        uint64_t next = 0;
        uint32_t drop = 0;
        void tick(uint64_t now) {
            while (next && next <= now) {
                uint64_t t = next;
                onTimerTick(s, t, &drop, &next);
            }
        }
        SubmitToken start(uint32_t dom, uint64_t now) {
            tick(now);
            SubmitToken tok{};
            uint32_t extra = 0;
            uint32_t need = beginSubmit(s, dom, now, grace, nullptr, &tok);
            if (need) finishWake(s, tok, need, now, grace, &extra);
            return tok;
        }
        uint64_t finish(SubmitToken tok, uint64_t now) {
            uint64_t arm = 0;
            endSubmit(s, tok, now, grace, &drop, &arm);
            // Model exact kern_gen11.cpp v9bb check: schedule whenever arm != 0
            if (!drop && arm != 0) next = (arm > now + kMinTimerRearmNs) ? arm : (now + kMinTimerRearmNs);
            return arm;
        }
    };
    for (int delay = 14; delay <= 20; ++delay) {
        Sim m;
        auto render = m.start(kDomRender, 0ULL);
        auto b = m.start(kDomBlitter, (uint64_t)delay * ms);
        auto arm = m.finish(b, (uint64_t)delay * ms);
        assert(arm >= (uint64_t)delay * ms + kMinTimerRearmNs);
        if (delay >= 15) assert(m.s.expiredArmClamps >= 1u);
        assert(m.s.timerArmed && m.next != 0ULL);
        m.tick(((uint64_t)delay + 1ULL) * ms);
        m.finish(render, ((uint64_t)delay + 1ULL) * ms);
        m.tick(1000ULL * ms);
        assert(m.s.activeSubmitters == 0u);
        assert(!m.s.timerArmed && m.next == 0ULL);
        assert(m.s.heldDom == 0u);
    }

    // 8. Same-domain repeat + oldestHeldAgeNs + flush vs timer interleaving + rapid sleep/wake + shutdown flush
    {
        Sim sm;
        auto r1 = sm.start(kDomRender, 100ULL * ms);
        auto r2 = sm.start(kDomRender, 105ULL * ms);
        assert(sm.s.activeSubmitters == 2u && sm.s.domActive[0] == 2u);
        assert(oldestHeldAgeNs(sm.s, 112ULL * ms) == 12ULL * ms);
        sm.finish(r1, 110ULL * ms);
        assert(sm.s.activeSubmitters == 1u);
        assert(sm.s.timerArmed && sm.next == 125ULL * ms);
        sm.finish(r2, 112ULL * ms);
        assert(sm.s.timerArmed && sm.next == 125ULL * ms);
        sm.tick(125ULL * ms);
        assert(sm.s.heldDom == kDomRender && sm.s.timerArmed && sm.next == 127ULL * ms);
        // Rapid sleep flush right while timer is armed at 127ms, followed by wake cycle & shutdown flush
        uint32_t fd = flushNow(sm.s, 126ULL * ms);
        assert(fd == kDomRender && !sm.s.timerArmed && sm.s.heldDom == 0u);
        // Simulate stale timer firing at 127ms after flush
        sm.tick(127ULL * ms);
        assert(sm.s.heldDom == 0u && !sm.s.timerArmed);
        // Rapid sleep/wake cycle after flush
        auto r3 = sm.start(kDomRender, 140ULL * ms);
        sm.finish(r3, 141ULL * ms);
        assert(sm.s.heldDom == kDomRender && sm.s.timerArmed && sm.next == 156ULL * ms);
        sm.tick(156ULL * ms);
        assert(sm.s.heldDom == 0u && !sm.s.timerArmed);
        // Media single submit (dom=7): activeSubmitters=1 vs domRefs=3
        State mt{};
        auto tok7 = beginSubmit(mt, kDomRender | kDomMedia | kDomBlitter, 200ULL * ms, grace, nullptr, nullptr);
        (void)tok7;
        assert(mt.activeSubmitters == 1u);
        flushNow(mt, 201ULL * ms);
        assert(mt.inFlightBeforeFlush == 1u && mt.inFlightDomRefsBeforeFlush == 3u);
    }

    printf("PASS v9bb ASUSFwGracePolicy cross-domain clamp + submitters vs domRefs (ASan+UBSan)\n");
    return 0;
}
"""
run_cpp("v9bb ASUSFwGracePolicy per-domain grace and flushEpoch", v9ba_fw_grace_code.replace('    printf("PASS v9ba ASUSFwGracePolicy per-domain + flushEpoch (ASan+UBSan)\\n");', '    printf("PASS v9ba base grace checks (ASan+UBSan)\\n");'))
run_cpp("v9bb ASUSFwGracePolicy P1-01 + P2-01c extensions", v9bb_fw_grace_extra)
passed.append("fw_grace_policy_v3")

# 10. v9bc ASUSRcsResetWa v4 strict 801 outcome separation
v9bc_rcs801_code = r"""
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <unordered_map>
#include "ASUSRcsResetWa.hpp"

int main() {
    using namespace ASUSRcsResetWa;
    static_assert(sizeof(Diag801Record) == 168, "v4 ABI");
    std::unordered_map<uint32_t, uint32_t> regs;
    auto resetSig801Regs = [&]() {
        regs[0x2034u] = 0x120u; regs[0x2030u] = 0x120u;
        regs[0x2068u] = 0x03800000u; regs[0x206cu] = 0x0u;
        regs[0x2200u] = 0x00000010u; regs[0x2204u] = 0x0u;
        regs[0x2184u] = 0x0u; regs[0x22a4u] = 0x0u;
        regs[0x20d0u] = 0x00000001u; regs[0x209cu] = 0x00000000u;
        regs[0x229cu] = 0x00000000u; regs[0x0d84u] = 0x00000001u;
    };
    uint32_t stopWrites = 0;
    auto makeWr = [&](uint32_t miIdleVal) {
        return [&, miIdleVal](uint32_t reg, uint32_t val) {
            if (reg == 0x209cu && val == ((0x0100u << 16) | 0x0100u)) {
                stopWrites++;
                regs[0x209cu] = miIdleVal;
                if (miIdleVal & 0x0200u) regs[0x20d0u] = 0x2u;
            } else if (reg == 0x229cu && val == ((0x0400u << 16) | 0x0400u)) {
                regs[0x229cu] = 0x0400u;
            }
        };
    };
    auto rd = [&](uint32_t reg) -> uint32_t {
        auto it = regs.find(reg);
        return it == regs.end() ? 0xffffffffu : it->second;
    };
    auto delayUs = [](uint32_t) {};

    resetSig801Regs();
    Diag801Record rec{};
    bool is801 = false, appliedWa = false, idleOk = false;
    MatchKind kind = MatchKind::None;
    assert(inspectAndPrepareReset(rd, makeWr(0x0300u), delayUs, 12345ULL, true, rec, &is801, &appliedWa, &idleOk, &kind));
    assert(is801 && appliedWa && idleOk && kind == MatchKind::FullSignature801AndBlocked);
    recordResetOutcome(rec, is801, true, true, false, true);
    assert(rec.genericResetSucceededCount == 1 && rec.sig801ResetSucceededCount == 1);
    assert(rec.postResetWorkResubmittedCount == 1 && rec.sig801PostResetWorkResubmittedCount == 1);
    assert(rec.genericPostCbCompletedCount == 0 && rec.sig801PostCbCompletedCount == 0);

    // Non-801 RCS reset
    regs.clear();
    regs[0x2034u] = 0x0u; regs[0x2030u] = 0x4u; regs[0x2068u] = 0u; regs[0x2200u] = 0u;
    regs[0x20d0u] = 0x1u; regs[0x209cu] = 0x0200u;
    assert(!inspectAndPrepareReset(rd, makeWr(0x0300u), delayUs, 23456ULL, true, rec, &is801, &appliedWa, &idleOk, &kind));
    assert(!is801 && kind == MatchKind::BlockedResetOnly);
    recordResetOutcome(rec, is801, true, true, false, true);
    assert(rec.genericResetSucceededCount == 2 && rec.sig801ResetSucceededCount == 1);

    uint32_t prevStop = stopWrites;
    resetSig801Regs();
    assert(inspectAndPrepareReset(rd, makeWr(0x0300u), delayUs, 34567ULL, false, rec, &is801, &appliedWa, &idleOk, &kind));
    assert(is801 && !appliedWa && stopWrites == prevStop);
    printf("PASS v9bc ASUSRcsResetWa v4 strict 801 outcome separation (ASan+UBSan)\n");
    return 0;
}
"""
run_cpp("v9bc ASUSRcsResetWa v4 strict 801 outcome separation", v9bc_rcs801_code)
passed.append("rcs_reset_wa_801_v4")

# 11. v9bc ASUSAdlpRenderWaRestore fuse & forcewake gating (Report 20 P2)
v9bc_wa_code = r"""
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <unordered_map>
#include <vector>
#include "ASUSAdlpRenderWaRestore.hpp"

int main() {
    using namespace ASUSAdlpRenderWaRestore;

    // A. Report 20 P2: 0x9140 fuse skips VCS2 (bit 2 set), VDBOX0 (0x1c3f10) + 0x9424 write & verify when GT+VDBOX0 acked,
    // NEVER touches legacy invalid offsets 0x5f10 / 0x25f10 / 0x1cbf10!
    {
        std::unordered_map<uint32_t, uint32_t> regs;
        std::vector<uint32_t> writes;
        regs[0x9140u] = 0x00000004u; // VCS2 fused off (disable bit 2), VCS0 enabled (bit 0 = 0)
        regs[0x9424u] = 0x00000002u; // bit 1 set -> clear bit 1
        regs[0x1c3f10u] = 0x0u;      // VCS0 VDBOX_CGCTL3F10 writable under VDBOX0 FW
        regs[0x9550u] = 0x0200u;     // AlreadySatisfied
        regs[0x7304u] = 0x0u;        // WriteVerified
        regs[0x9524u] = 0x0u;
        auto rd = [&](uint32_t r) -> uint32_t {
            assert(r != 0x5f10u && r != 0x25f10u && r != 0x1cbf10u);
            auto it = regs.find(r);
            return it == regs.end() ? 0u : it->second;
        };
        auto wr = [&](uint32_t r, uint32_t v) {
            assert(r != 0x5f10u && r != 0x25f10u && r != 0x1cbf10u);
            writes.push_back(r);
            regs[r] = v;
        };
        Config cfg{true, true, true, true, true, true};
        WaGroupReport rep{};
        uint32_t mask = applyDetailed(cfg, rd, wr, &rep, kFwRenderAcked | kFwGtAcked | kFwVdbox0Acked);
        assert((mask & (0xfu << 9)) == (0xfu << 9));
        assert(rep.unverifiableMask == 0u);
        assert(rep.vdboxFuse == 0x4u);
        assert(rep.cgBanksApplicable == 0x1u && rep.cgBanksVerified == 0x1u);
        assert(rep.reasonB9 == static_cast<uint8_t>(TargetReason::WriteVerified));
        assert(rep.reasonB10 == static_cast<uint8_t>(TargetReason::WriteVerified));
        assert(rep.reasonB11 == static_cast<uint8_t>(TargetReason::AlreadySatisfied));
        assert(rep.reasonB12 == static_cast<uint8_t>(TargetReason::WriteVerified));
        assert(rep.cgBankReason[0] == static_cast<uint8_t>(TargetReason::WriteVerified));
        assert(rep.cgBankReason[1] == static_cast<uint8_t>(TargetReason::FusedOff));
    }

    // B. Missing GT FW -> 0x9424 tagged FwDomainUnacked and VDBOX0 without kFwVdbox0Acked tagged FwDomainUnacked
    {
        auto rd = [](uint32_t r) -> uint32_t {
            if (r == 0x9550u) return 0x200u;
            if (r == 0x7304u) return 0x200u;
            return 0u;
        };
        auto wr = [](uint32_t, uint32_t) {};
        WaGroupReport rep{};
        uint32_t m = applySharedGtWAsDetailed(rd, wr, &rep, kFwRenderAcked);
        assert(m == ((1u << 11) | (1u << 12)));
        assert(rep.reasonB9 == static_cast<uint8_t>(TargetReason::FwDomainUnacked));
        assert(rep.reasonB10 == static_cast<uint8_t>(TargetReason::FwDomainUnacked));
        assert((rep.unverifiableMask & ((1u << 9) | (1u << 10))) == ((1u << 9) | (1u << 10)));
    }

    // C. BIOS-locked 0x9424 still reports ReadbackMismatch honestly (never faked as verified)
    {
        std::unordered_map<uint32_t, uint32_t> regs;
        regs[0x9140u] = 0x4u;
        regs[0x9424u] = 0xfffffffeu; // bit 1 stuck set on silicon
        regs[0x1c3f10u] = 0u;
        regs[0x9550u] = 0x200u;
        regs[0x7304u] = 0x200u;
        auto rd = [&](uint32_t r) -> uint32_t {
            auto it = regs.find(r);
            return it == regs.end() ? 0u : it->second;
        };
        auto wr = [&](uint32_t r, uint32_t v) {
            if (r == 0x9424u) return; // locked by firmware
            regs[r] = v;
        };
        WaGroupReport rep{};
        uint32_t m = applySharedGtWAsDetailed(rd, wr, &rep, kFwRenderAcked | kFwGtAcked | kFwVdbox0Acked);
        assert(rep.reasonB9 == static_cast<uint8_t>(TargetReason::ReadbackMismatch));
        assert(rep.reasonB10 == static_cast<uint8_t>(TargetReason::WriteVerified));
        assert((rep.unverifiableMask & (1u << 9)) != 0u);
        assert((rep.unverifiableMask & (1u << 10)) == 0u);
        assert((m & (1u << 10)) != 0u && (m & (1u << 9)) == 0u);
    }

    printf("PASS v9bc ASUSAdlpRenderWaRestore fuse+FW gating (ASan+UBSan)\n");
    return 0;
}
"""
run_cpp("v9bc ASUSAdlpRenderWaRestore fuse+FW gating", v9bc_wa_code)
passed.append("adlp_render_wa_restore_v4_fw_fuse")

# 12. v9bc post-reset real RCS first-CB CSB completion suite (Report 20 P2)
v9bc_postcb_code = r"""
#include <cassert>
#include <cstdint>
#include <cstdio>
#include "ASUSRcsResetWa.hpp"

int main() {
    using namespace ASUSRcsResetWa;
    Diag801Record rec{};
    rec.magic = kMagicR801;
    rec.version = kVersion;

    // 1. Reset succeeds + pending work resubmitted: postCbCompleted MUST STILL BE 0 until real RCS CSB arrives
    recordResetOutcome(rec, true, true, true, false, true);
    armPostResetAwait(rec, true, 1000000ULL);
    assert(rec.sig801PostResetWorkResubmittedCount == 1);
    assert(rec.sig801PostCbCompletedCount == 0);
    assert(rec.genericPostCbCompletedCount == 0);
    assert(rec.postResetAwaitKind == 2u && rec.lastPostCbCompleted == 0u);

    // 2. Real RCS CSB Active->Idle completes at +2500 us -> clears awaitKind and records latency
    assert(recordPostResetRcsCbComplete(rec, 3500000ULL));
    assert(rec.postResetAwaitKind == 0u && rec.lastPostCbCompleted == 1u);
    assert(rec.genericPostCbCompletedCount == 1u && rec.sig801PostCbCompletedCount == 1u);
    assert(rec.lastPostCbLatencyUs == 2500ULL);

    // 3. Duplicate/subsequent RCS CSB completion while idle must NOT double-count
    assert(!recordPostResetRcsCbComplete(rec, 5000000ULL));
    assert(rec.genericPostCbCompletedCount == 1u && rec.sig801PostCbCompletedCount == 1u);

    // 4. Generic non-801 RCS reset only increments genericPostCbCompletedCount
    recordResetOutcome(rec, false, true, true, false, false);
    armPostResetAwait(rec, false, 10000000ULL);
    assert(rec.postResetAwaitKind == 1u);
    assert(recordPostResetRcsCbComplete(rec, 11200000ULL));
    assert(rec.genericPostCbCompletedCount == 2u && rec.sig801PostCbCompletedCount == 1u);
    assert(rec.lastPostCbLatencyUs == 1200ULL);

    printf("PASS v9bc post-reset real RCS first-CB CSB completion (ASan+UBSan)\n");
    return 0;
}
"""
run_cpp("v9bc post-reset real RCS first-CB CSB completion", v9bc_postcb_code)
passed.append("post_reset_first_cb_completion")

# 13. Verify kern_gen11.cpp applyPreStopEngineWorkarounds uses fuse-gated BSD bases, not RENDER/BLT/VEBOX 0x3f10
prestop_seg = block(k, "void Gen11::applyPreStopEngineWorkarounds(int callCount)", "NGreen::callback->wa_mcr_write_or")
assert "GEN11_BSD_RING_BASE" in prestop_seg and "GEN11_BSD3_RING_BASE" in prestop_seg
assert "VDBOX_CGCTL3F10(RENDER_RING_BASE)" not in prestop_seg
assert "VDBOX_CGCTL3F10(BLT_RING_BASE)" not in prestop_seg
assert "VDBOX_CGCTL3F10(GEN11_VEBOX_RING_BASE)" not in prestop_seg
# Verify lastDiagVals capacity strictly exceeds total pub32/pub64 calls in xeFwIdleWorker
fw_idle_seg = block(k, "static void xeFwIdleWorker(", "if (allPublished) diagPublishedOnce = true;")
m_cap = re.search(r"lastDiagVals\[(\d+)\]", fw_idle_seg)
pub_count = len(re.findall(r'\bpub(?:32|64)\("', fw_idle_seg))
assert m_cap and pub_count < int(m_cap.group(1)), f"pub_count={pub_count} >= capacity={m_cap.group(1) if m_cap else None}"
passed.append("prestop_vdbox_offsets_and_diag_cap_fixed")

# 14. Offline binary audit
build_res = json.loads((ROOT / "candidate-build/result.json").read_text())
kext_path = Path(build_res["kext"])
bin_path = kext_path / "Contents/MacOS/NootedGreen"
actual_sha = hashlib.sha256(bin_path.read_bytes()).hexdigest()
assert actual_sha == build_res["sha256"]
subprocess.run(["/usr/bin/codesign", "--verify", "--deep", "--strict", str(kext_path)], check=True)
strings_out = subprocess.check_output(["/usr/bin/strings", str(bin_path)], text=True)
nm_out = subprocess.check_output(["/usr/bin/nm", str(bin_path)], text=True)

required = [
    "v9be2-rcs-bounded-restore",
    "asus-rcs-801-diag-v4",
    "xe-fw-grace-ms",
    "xe-fw-hold-render-ms",
    "xe-fw-hold-media-ms",
    "xe-fw-hold-blitter-ms",
    "xe-fw-stale-wake-drops",
    "xe-fw-inflight-before-flush",
    "xe-fw-inflight-submitters-before-flush",
    "xe-fw-inflight-domrefs-before-flush",
    "xe-fw-expired-arm-clamps",
    "xe-fw-timer-armed",
    "xe-fw-active-submitters",
    "xe-fw-oldest-held-ms",
    "xe-rec-801-seen",
    "xe-rec-801-full-seen",
    "xe-rec-801-blocked-only",
    "xe-rec-wa22011802037-applied",
    "xe-rec-wa22011802037-idle-ok",
    "xe-rec-rcs-reset-ok",
    "xe-rec-rcs-reset-fail",
    "xe-rec-801-recover-ok",
    "xe-rec-801-recover-fail",
    "xe-rec-801-post-resubmit-ok",
    "xe-rec-rcs-post-cb-ok",
    "xe-rec-801-post-cb-ok",
    "xe-rec-801-post-cb-pending",
    "xe-rec-801-post-cb-latency-us",
    "xe-rec-801-post-work-ok",
    "xe-wa-boot-applicable",
    "xe-wa-boot-satisfied",
    "xe-wa-boot-attempted",
    "xe-wa-boot-verified",
    "xe-wa-boot-unverifiable",
    "xe-wa-boot-cg-banks",
    "xe-wa-boot-reasons",
    "xe-wa-boot-9424-pre",
    "xe-wa-boot-9424-post",
    "xe-wa-boot-cg0-post",
    "xe-wa-boot-cg1-post",
    "xe-wa-boot-cg2-post",
    "xe-wa-boot-vdbox-fuse",
    "xe-wa-boot-fw-ack-mask",
    "xe-wa-rec-reasons",
    "asus-wake-epoch-v1",
    "asus-console-output-black",
    "armed-v2-csc-hold",
]
for s in required:
    assert s in strings_out, f"Missing string: {s}"
assert "v9bb-fwclamp-wareason-801split" not in strings_out, "Stale v9bb build tag still present!"
assert "asusWillShutdown" not in nm_out
assert "v9bc-vdboxwa-postcb-ambdiag" not in strings_out

audit = {
    "status": "PASS",
    "kext": str(kext_path),
    "module_uuid": build_res["module_uuid"],
    "sha256": actual_sha,
    "codesign_strict": True,
    "v24_shutdown_fix_preserved": True,
    "required_strings_verified": required,
    "host_test_suites_passed": passed,
}
(ROOT / "offline-binary-audit.json").write_text(json.dumps(audit, indent=2) + "\n")
evidence_dir = ROOT.parent / "evidence" / "kernel-v9be"
evidence_dir.mkdir(parents=True, exist_ok=True)
(evidence_dir / "verify_v9be_host.json").write_text(json.dumps(audit, indent=2) + "\n")
print("=== V9BE OFFLINE BINARY AUDIT PASS ===")
print(json.dumps(audit, indent=2))

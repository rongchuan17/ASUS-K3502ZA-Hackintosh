"""Comprehensive ASan+UBSan host verification & offline binary audit for kernel-v9as."""
from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib, json, re, subprocess, sys

ROOT = Path(__file__).resolve().parents[2]/'07-增量诊断/20261213-v24-四项核心与性能修复候选/kernel-v9as'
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
                "-I", str(ROOT),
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

results = {}

# 1. v24 Shutdown console fix V2 regression
results["v24_shutdown_v2"] = run_cpp(
    "v9as preserves v24 shutdown console fix V2",
    pick("20261213-*黑场保持修复-v2/test_shutdown_console_fix_v2.cpp").read_text(),
)

# 2. Original 19/19 reset and boot ACK boundary tests
bcs_body = "static volatile uint32_t gRecUnknownSkips = 0;\n" + body(
    k, "static bool asusBcsOriginalReset(void *ring, void *ctx) {"
)
results["reset_and_boot_ack_19"] = run_cpp(
    "v9as reset and boot ACK (19/19)",
    pick("20261212-1218*/boundaries.cpp").read_text(),
    include_inc=bcs_body,
)

# 3. Original scheduling + idle + CSB wait identity tests
edge_fixture = (
    segment("20261212-v9ar-四*/edge_checks.py", "harness+=r'''", "'''\nwith TemporaryDirectory")
    .replace("'''+idle+r'''", body(k, "static inline bool xeEngIdle("))
)
results["scheduling_and_idle"] = run_cpp("v9as scheduling and idle", old_prefix + edge_fixture)

wait_id_fixture = segment("20261212-v9ar-四*/verify_wait_identity.py", "source+=r'''", "'''\nreport=")
results["csb_wait_identity"] = run_cpp("v9as CSB wait identity", old_prefix + wait_id_fixture)

# 4. CSB trace freeze test (must NOT freeze on resynced A2I)
csb_script = "20261212-v9ao后*/check_csb.py"
csb_code = (
    segment(csb_script, "prefix=r'''", "'''\nsuffix=")
    + k[k.index("static bool xeCsbEventoInvalido("):k.index("// v9k (XE-SINGLE-EL)")]
    + segment(csb_script, "suffix=r'''", "'''\nwith TemporaryDirectory")
)
results["csb_trace_freeze"] = run_cpp("v9as CSB trace freeze", csb_code)

# 5. NEW P1-#01 Runtime ForceWake ACK: all-ones rejection + transient recovery + bounded total deadline (<=50 ms)
poll_dl = body(k, "bool Gen11::pollRegisterDeadline(").replace("Gen11::", "")
poll_fn = body(k, "bool Gen11::pollRegister(").replace("Gen11::", "")
fb_dl = body(k, "bool Gen11::forceWakeWaitAckFallbackDeadline(").replace("Gen11::", "")
fb_fn = body(k, "bool Gen11::forceWakeWaitAckFallback(").replace("Gen11::", "")
constants = "\n".join(
    re.findall(
        r"constexpr (?:uint32_t|unsigned) FORCEWAKE_[A-Z0-9_]+ = .*?;",
        kh,
    )
)
runtime_ack_code = (
    r"""
#include <cstdint>
#include <cstdio>
#include <cassert>
#include "ASUSBootFwGuard.hpp"
struct C { int framecont = 0; } c, *callback = &c;
static uint32_t gFwAckInvalidReads = 0;
static uint64_t simNowMs = 0;
static unsigned kMillisecondScale = 1, delayUsTotal = 0, readCount = 0;
static int fallbackWrites = 0;
static int mode = 0;
void clock_interval_to_deadline(unsigned n, unsigned, uint64_t *d) { *d = simNowMs + n; }
void clock_get_uptime(uint64_t *t) { *t = simNowMs; }
uint32_t wrapReadRegister32(int, unsigned) {
    ++readCount;
    simNowMs += 1; // 1 ms per simulated MMIO poll step
    if (mode == 1) return UINT32_MAX; // persistent all-ones
    if (mode == 2) return (readCount <= 3) ? UINT32_MAX : 2u; // transient all-ones then valid ACK
    if (mode == 3) return (readCount % 2) ? 0u : 32768u; // alternating fallback-bit opposite to poll
    if (mode == 4) return (readCount <= 5) ? 0u : 2u; // slow valid ACK during fallback
    return 0u;
}
void wrapWriteRegister32(int, unsigned, unsigned val) {
    if (val == 0x8000u) fallbackWrites++;
    if (val == 0x80000000u) fallbackWrites--;
}
unsigned fw_set(unsigned v) { return v; }
unsigned fw_clear(unsigned v) { return v << 16; }
void IODelay(unsigned d) { delayUsTotal += d; }
"""
    + constants
    + "\n"
    + poll_dl
    + poll_fn
    + fb_dl
    + fb_fn
    + r"""
int main() {
    // Test 1: All-ones MUST be rejected in both pollRegister and forceWakeWaitAckFallback
    mode = 1; simNowMs = 0; readCount = 0; gFwAckInvalidReads = 0; fallbackWrites = 0;
    bool p1 = pollRegister(0, 2, 2, 50);
    assert(!p1 && gFwAckInvalidReads > 0 && simNowMs <= 55);
    uint64_t t0 = simNowMs;
    bool f1 = forceWakeWaitAckFallback(0, 0, 2, 2);
    uint64_t elapsed1 = simNowMs - t0;
    assert(!f1 && fallbackWrites == 0 && elapsed1 <= FORCEWAKE_ACK_TIMEOUT_MS + 4);
    printf("PASS runtime all-ones rejected: poll=%d fallback=%d invalid_reads=%u fallback_elapsed_ms=%llu\n",
           p1, f1, gFwAckInvalidReads, (unsigned long long)elapsed1);

    // Test 2: Transient all-ones followed by valid ACK succeeds cleanly
    mode = 2; simNowMs = 0; readCount = 0; gFwAckInvalidReads = 0;
    bool p2 = pollRegister(0, 2, 2, 50);
    assert(p2 && gFwAckInvalidReads == 3);
    printf("PASS runtime transient all-ones -> valid ACK: poll=%d invalid_reads=%u\n", p2, gFwAckInvalidReads);

    // Test 3: Worst-case alternating fallback respects shared 50ms total budget (vs old 1000ms)
    mode = 3; simNowMs = 0; readCount = 0; delayUsTotal = 0; fallbackWrites = 0;
    bool f3 = forceWakeWaitAckFallback(0, 0, 2, 2);
    assert(!f3 && fallbackWrites == 0 && simNowMs <= FORCEWAKE_ACK_TIMEOUT_MS + 4);
    printf("PASS runtime fallback bounded budget: ack=%d elapsed_ms=%llu (cap=%u ms) delays_us=%u balanced_writes=%d\n",
           f3, (unsigned long long)simNowMs, FORCEWAKE_ACK_TIMEOUT_MS, delayUsTotal, fallbackWrites == 0);

    // Test 4: Valid ACK during fallback succeeds and clears fallback bit
    mode = 4; simNowMs = 0; readCount = 0; fallbackWrites = 0;
    bool f4 = forceWakeWaitAckFallback(0, 0, 2, 2);
    assert(f4 && fallbackWrites == 0);
    printf("PASS runtime fallback recovers valid ACK: ack=%d elapsed_ms=%llu balanced_writes=%d\n",
           f4, (unsigned long long)simNowMs, fallbackWrites == 0);

    // Test 5: Boot encodePostWriteAck rejects all-ones raw or all-ones ack
    assert((ASUSBootFwGuard::encodePostWriteAck(0x1234, 0x20, 0x20) & 0x80000000u) != 0);
    assert((ASUSBootFwGuard::encodePostWriteAck(UINT32_MAX, 0x20, 0x20) & 0x80000000u) == 0);
    assert((ASUSBootFwGuard::encodePostWriteAck(0x1234, UINT32_MAX, 0x20) & 0x80000000u) == 0);
    assert((ASUSBootFwGuard::encodePostWriteAck(0x1234, 0x0, 0x20) & 0x80000000u) == 0);
    printf("PASS boot encodePostWriteAck rejects 0xFFFFFFFF raw/ack\n");
    return 0;
}
"""
)
results["runtime_fw_ack_and_budget"] = run_cpp("v9as runtime ForceWake ACK & total budget", runtime_ack_code)

# 6. NEW P1-#02 RCS/CCS shared-domain reset + double-read stability + P1-#03 A/B stagnation + P2-#05 VCS2 idle
vcs2_idle_fn = body(k, "static inline bool xeVcs2Idle(")
extended_code = (
    old_prefix
    + r"""
#include "ASUSResetPendingReplay.hpp"
struct MockMmio2 {
    uint32_t value = 0;
    uint32_t mmioLength() { return 0x200000; }
    uint32_t readReg32(uint32_t) { return value; }
};
namespace NGreen { static MockMmio2 *callback = nullptr; }
"""
    + vcs2_idle_fn
    + r"""
int main() {
    // --- P1-#02: RCS/CCS shared-domain reset classification & double-read stability ---
    using namespace ASUSResetPendingReplay;
    assert(classifyReset(false, 0x1000, true, 0) == ResetClass::Unknown);
    assert(classifyReset(true, 0, true, 0) == ResetClass::Unknown);
    assert(classifyReset(true, 0x1000, false, 0) == ResetClass::Unknown);
    assert(classifyReset(true, 0x1000, true, 0x4) == ResetClass::KickOnly);
    assert(classifyReset(true, 0x1000, true, 0x8) == ResetClass::KickOnly);
    assert(classifyReset(true, 0x1000, true, 0x0) == ResetClass::ConfirmedReset);

    // Unknown + invalid pre-snap (0 or 0xFFFFFFFF): MUST NOT assume GDRST or sibLost!
    auto d1 = evaluateSharedDomainReset(ResetClass::Unknown, 0u, 0u);
    assert(!d1.preSnapValid && !d1.sibLost && !d1.confirmedGdrst);
    auto d2 = evaluateSharedDomainReset(ResetClass::Unknown, UINT32_MAX, 0u);
    assert(!d2.preSnapValid && !d2.sibLost && !d2.confirmedGdrst);
    // Unknown + valid pre-snap preserved: MUST NOT assume GDRST!
    auto d3 = evaluateSharedDomainReset(ResetClass::Unknown, 0x1234000u, 0x1234000u);
    assert(d3.preSnapValid && !d3.sibLost && !d3.confirmedGdrst);
    // KickOnly + valid pre-snap dropped to 0: genuine GDRST observed!
    auto d4 = evaluateSharedDomainReset(ResetClass::KickOnly, 0x1234000u, 0u);
    assert(d4.preSnapValid && d4.sibLost && d4.confirmedGdrst);
    // KickOnly + valid pre-snap preserved: pure kick, no GDRST!
    auto d5 = evaluateSharedDomainReset(ResetClass::KickOnly, 0x1234000u, 0x1234000u);
    assert(d5.preSnapValid && !d5.sibLost && !d5.confirmedGdrst);
    // ConfirmedReset + valid pre-snap preserved: confirmed reset on own, sibling not lost
    auto d6 = evaluateSharedDomainReset(ResetClass::ConfirmedReset, 0x1234000u, 0x1234000u);
    assert(d6.preSnapValid && !d6.sibLost && d6.confirmedGdrst);
    printf("PASS P1-02 RCS/CCS shared-domain 3-state reset decisions (6/6)\n");

    // Double-read pending-bank stability
    State s1{0, 0, {0, 0, 0x100, 0}, 0x100, 0x200};
    State s2 = s1;
    assert(shouldResubmitStable(s1, s2));
    State sBankFlip = s1; sBankFlip.currentBank = 1; sBankFlip.slots[0] = 0x100; sBankFlip.slots[2] = 0;
    assert(!shouldResubmitStable(s1, sBankFlip));
    State sItemChanged = s1; sItemChanged.slots[2] = 0x300; sItemChanged.pendingWorkItem = 0x300;
    assert(!shouldResubmitStable(s1, sItemChanged));
    State sActiveFilled = s1; sActiveFilled.slots[0] = 0x555;
    assert(!shouldResubmitStable(s1, sActiveFilled));
    State sFlagSet = s1; sFlagSet.flag1c3c = 1;
    assert(!shouldResubmitStable(s1, sFlagSet));
    State sCtxChanged = s1; sCtxChanged.pendingCtx = 0x400;
    assert(!shouldResubmitStable(s1, sCtxChanged));
    printf("PASS P1-02 pending-bank double-read stability (6/6)\n");

    // --- P1-#03: CSB A/B alternation without progress vs with ring progress ---
    {
        using namespace ASUSCsbSemWaitFix;
        auto env = std::make_unique<FakeCsbEnv>();
        env->init(2, 32, 6, 0x2080, 0x2200, 0x2200, 4, 100, 100);
        ASUSCsbSemWaitFix::State st{};
        uint32_t event[2] = {0x18, 0x600000c0}, patched[2] = {};
        auto setWait = [&](uint16_t slot, uint32_t stamp) {
            auto *desc = env->stampBase + (0x40 + 32) * 64;
            *reinterpret_cast<uint32_t *>(desc) = stamp;
            *reinterpret_cast<uint16_t *>(desc + 4) = slot;
            *reinterpret_cast<uint32_t *>(env->stampBase + slot * 64) = stamp;
        };
        auto call = [&] {
            return inspectAndPatchActiveToIdle(env->cs, event, patched, st,
                                               [](uint64_t p) { return p != 0; }, [](uint32_t) {});
        };
        // Alternate A (4, 100) and B (5, 200) with ZERO head progress: must cap at kMaxStagnantAlreadySignaled (12)
        uint32_t patchedCount = 0;
        for (int i = 0; i < 20; ++i) {
            if (i % 2 == 0) setWait(4, 100); else setWait(5, 200);
            if (call() == Action::PatchWaitOnSemaphore) patchedCount++;
        }
        assert(patchedCount == kMaxStagnantAlreadySignaled);
        assert(st.stats.stagnantAbortCount == 8);
        printf("PASS P1-03 CSB A/B ping-pong without progress capped at %u (stagnantAborts=%u)\n",
               patchedCount, st.stats.stagnantAbortCount);

        // Now advance imgHead on each step: must NEVER false-abort across 24 steps
        ASUSCsbSemWaitFix::State stProg{};
        uint32_t progPatched = 0;
        for (int i = 0; i < 24; ++i) {
            uint32_t head = 0x2000u + static_cast<uint32_t>(i * 0x10);
            *reinterpret_cast<uint32_t *>(env->img + 0x1014) = head;
            if (i % 2 == 0) setWait(4, 100 + i); else setWait(5, 200 + i);
            if (inspectAndPatchActiveToIdle(env->cs, event, patched, stProg,
                                            [](uint64_t p) { return p != 0; }, [](uint32_t) {}) ==
                Action::PatchWaitOnSemaphore) {
                progPatched++;
            }
        }
        assert(progPatched == 24 && stProg.stats.stagnantAbortCount == 0 && stProg.stats.abortCount == 0);
        printf("PASS P1-03 CSB forward progress resets stagnation (24/24 patched, 0 aborts)\n");
    }

    // --- P2-#05: VCS2 idle hysteresis ---
    {
        MockMmio2 mmio;
        NGreen::callback = &mmio;
        uint8_t streak = 0;
        mmio.value = UINT32_MAX; assert(!xeVcs2Idle(0x1d0000, streak) && streak == 0);
        mmio.value = 0u; assert(!xeVcs2Idle(0x1d0000, streak) && streak == 1); // single zero rejected
        mmio.value = 0u; assert(xeVcs2Idle(0x1d0000, streak) && streak == 2);  // confirmed 2nd zero accepted
        mmio.value = 1u; assert(!xeVcs2Idle(0x1d0000, streak) && streak == 0); // busy resets streak
        mmio.value = 0u; assert(!xeVcs2Idle(0x1d0000, streak) && streak == 1);
        mmio.value = 0x200u; assert(xeVcs2Idle(0x1d0000, streak) && streak == 0); // MODE_IDLE accepted immediately
        printf("PASS P2-05 VCS2 idle hysteresis & all-ones rejection (6/6)\n");
    }
    return 0;
}
"""
)
results["extended_p1_p2_checks"] = run_cpp("v9as extended P1-02/P1-03/P2-05 checks", extended_code)

# 7. Offline binary audit
build_res = json.loads((ROOT / "candidate-build/result.json").read_text())
kext_path = Path(build_res["kext"])
bin_path = kext_path / "Contents/MacOS/NootedGreen"
bin_bytes = bin_path.read_bytes()
actual_sha = hashlib.sha256(bin_bytes).hexdigest()
assert actual_sha == build_res["sha256"], "Binary SHA mismatch"

subprocess.run(["/usr/bin/codesign", "--verify", "--strict", str(kext_path)], check=True)
strings_out = subprocess.check_output(["/usr/bin/strings", str(bin_path)], text=True)
nm_out = subprocess.check_output(["/usr/bin/nm", str(bin_path)], text=True)

required_strings = [
    "v9as-v24-audit-4p1-perf-fix",
    "xe-boot-fw-ack-invalid",
    "xe-fwack-invalid",
    "xe-fwack-fallbacks",
    "xe-fwack-max-wait-us",
    "xe-fw-idle-veto-mask",
    "xe-rec-unknown-skips",
    "xe-rec-pend-unstable-skips",
    "xe-csb-sem-fix-stagnant-abort",
    "asus-console-output-black",
    "armed-v2-csc-hold",
]
for s in required_strings:
    assert s in strings_out, f"Missing required string in binary: {s}"

# Ensure old v23 early-blank shutdown hook remains completely absent
assert "asusWillShutdown" not in nm_out, "Regression: old asusWillShutdown symbol reappeared!"
assert "pollRegisterDeadline" in nm_out and "forceWakeWaitAckFallbackDeadline" in nm_out

audit = {
    "status": "PASS",
    "kext": str(kext_path),
    "module_uuid": build_res["module_uuid"],
    "sha256": actual_sha,
    "codesign_strict": True,
    "v24_shutdown_fix_preserved": True,
    "old_asusWillShutdown_absent": True,
    "required_strings_verified": required_strings,
    "host_test_suites_passed": list(results.keys()),
}
(Path(__file__).resolve().parent.parent / "证据/binary.json").write_text(json.dumps(audit, indent=2) + "\n")
print("=== OFFLINE BINARY AUDIT PASS ===")
print(json.dumps(audit, indent=2))

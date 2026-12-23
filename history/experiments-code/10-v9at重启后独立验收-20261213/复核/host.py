"""Comprehensive ASan+UBSan verification for kernel-v9at (all v9as suites + #01 multi-domain request budget + #09 rolling BCS ring & busy-owner freeze)."""
from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib, json, re, subprocess, sys

ROOT = Path(__file__).resolve().parents[2] / '07-增量诊断/20261213-v9at-独立验收深化修复候选/kernel-v9at'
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

passed = []

# 1-5. All inherited v9as suites
run_cpp("v9at preserves v24 shutdown console fix V2",
        pick("20261213-*黑场保持修复-v2/test_shutdown_console_fix_v2.cpp").read_text())
passed.append("v24_shutdown_v2")

bcs_body = "static volatile uint32_t gRecUnknownSkips = 0;\n" + body(
    k, "static bool asusBcsOriginalReset(void *ring, void *ctx) {"
)
run_cpp("v9at reset and boot ACK (19/19)",
        pick("20261212-1218*/boundaries.cpp").read_text(), include_inc=bcs_body)
passed.append("reset_and_boot_ack_19")

edge_fixture = (
    segment("20261212-v9ar-四*/edge_checks.py", "harness+=r'''", "'''\nwith TemporaryDirectory")
    .replace("'''+idle+r'''", body(k, "static inline bool xeEngIdle("))
)
run_cpp("v9at scheduling and idle", old_prefix + edge_fixture)
passed.append("scheduling_and_idle")

wait_id_fixture = segment("20261212-v9ar-四*/verify_wait_identity.py", "source+=r'''", "'''\nreport=")
run_cpp("v9at CSB wait identity", old_prefix + wait_id_fixture)
passed.append("csb_wait_identity")

csb_script = "20261212-v9ao后*/check_csb.py"
csb_code = (
    segment(csb_script, "prefix=r'''", "'''\nsuffix=")
    + k[k.index("static bool xeCsbEventoInvalido("):k.index("// v9k (XE-SINGLE-EL)")]
    + segment(csb_script, "suffix=r'''", "'''\nwith TemporaryDirectory")
)
run_cpp("v9at CSB trace freeze", csb_code)
passed.append("csb_trace_freeze")

# 6. NEW #01 Multi-Domain Request-Level ForceWake Budget Test (all 7 masks <= 50ms total + unconfirmed targets explicitly counted!)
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
    // Mode 1: persistent all-ones across all 7 domain masks (1..4 targets)
    // EVERY mask must finish within <= 52 ms total AND count EVERY unconfirmed target as timed out!
    simMode = 1;
    for (unsigned d = 1; d <= 7; d++) {
        simNowMs = 0; gFwAckTimeouts = 0; gFwAckUnconfirmedTargets = 0;
        gFwAckReqTimeouts = 0; gFwAckMaxWaitUs = 0; gFwAckReqMaxWaitUs = 0;
        dispatch(d);
        unsigned expectedTargets = (d & 1u) + ((d & 2u) ? 2u : 0u) + ((d & 4u) ? 1u : 0u);
        printf("mask=%u targets=%u timeouts=%u unconfirmed=%u req_timeouts=%u total_ms=%llu req_max_us=%u\n",
               d, expectedTargets, gFwAckTimeouts, gFwAckUnconfirmedTargets, gFwAckReqTimeouts,
               (unsigned long long)simNowMs, gFwAckReqMaxWaitUs);
        assert(gFwAckTimeouts == expectedTargets);
        assert(gFwAckUnconfirmedTargets == expectedTargets);
        assert(gFwAckReqTimeouts == 1);
        assert(simNowMs >= 50 && simNowMs <= 53);
        assert(gFwAckReqMaxWaitUs >= 50000 && gFwAckReqMaxWaitUs <= 53000);
    }
    // Mode 2: Target 0 times out (consumes 50ms budget), Target 3 is ALREADY acked on fast check!
    // Must report 1 timeout (Target 0) and accept Target 3 cleanly without extra wait.
    simMode = 2; fastAckMask = (1u << 3);
    simNowMs = 0; gFwAckTimeouts = 0; gFwAckUnconfirmedTargets = 0; gFwAckReqTimeouts = 0;
    dispatch(DOM_RENDER | DOM_BLITTER);
    assert(gFwAckTimeouts == 1 && gFwAckUnconfirmedTargets == 1 && gFwAckReqTimeouts == 1 && simNowMs <= 53);
    printf("PASS mixed mask (target0 timeout + target3 fast-acked): timeouts=%u total_ms=%llu\n",
           gFwAckTimeouts, (unsigned long long)simNowMs);
    return 0;
}
"""
)
run_cpp("v9at multi-domain request-level ForceWake budget (all 7 masks <=50ms)", domains_code)
passed.append("multi_domain_fw_request_budget")

# 7. NEW #09 Rolling BCS Recent Batch Ring (Complete vs TruncatedPrefix, wraparound) + Busy-Owner-Independent Freeze
bcs_diag_code = r"""
#include <cassert>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include "ASUSBcsBatchTrace.hpp"
#include "ASUSWakeSourceTrace.hpp"

// Stubs for ASUSUiTimeoutDiag.hpp
struct KernelPatcher {};
static uint64_t gFakeCopy(uint64_t src, uint64_t dst, uint64_t len) {
    std::memcpy(reinterpret_cast<void *>(dst), reinterpret_cast<const void *>(src), len);
    return len;
}
static void *gAsusBcsNofaultCopy = reinterpret_cast<void *>(&gFakeCopy);
static uint64_t gSimNs = 1000000ull;
static uint64_t mach_absolute_time() { return ++gSimNs; }
static void absolutetime_to_nanoseconds(uint64_t t, uint64_t *out) { *out = t; }
static uint64_t gCurThread = 0x1111;
static void *current_thread() { return reinterpret_cast<void *>(gCurThread); }
using mach_vm_address_t = uint64_t;
#include "ASUSUiTimeoutDiag.hpp"

static unsigned gNativeTimeoutCalls = 0;
static void *fakeNativeTimeout(void *, int32_t) {
    ++gNativeTimeoutCalls;
    return reinterpret_cast<void *>(0xdeadbeef);
}

// Helper for testing capture() with synthetic high-half kernel pointers
static uint8_t gRingBuf[0x1000];
static uint8_t gCtxBuf[0x200];
static uint32_t gPayloadBuf[256];
static uint64_t gBaseAlias = 0xffffff8000000000ull;
static uint64_t mappedCopy(uint64_t kaddr, uint64_t dst, uint64_t len) {
    uint64_t off = kaddr - gBaseAlias;
    const uint8_t *src = nullptr;
    if (off < 0x1000) src = gRingBuf + off;
    else if (off >= 0x2000 && off < 0x2200) src = gCtxBuf + (off - 0x2000);
    else if (off >= 0x4000 && off < 0x4400) src = reinterpret_cast<const uint8_t *>(gPayloadBuf) + (off - 0x4000);
    else return 0;
    std::memcpy(reinterpret_cast<void *>(dst), src, len);
    return len;
}

int main() {
    // A. ASUSBcsBatchTrace Complete vs TruncatedPrefix + RecentBuffer wraparound
    std::memset(gRingBuf, 0, sizeof(gRingBuf));
    std::memset(gCtxBuf, 0, sizeof(gCtxBuf));
    for (uint32_t i = 0; i < 256; i++) gPayloadBuf[i] = 0xCAFE0000u + i;
    gRingBuf[0x40] = 2; // BCS
    *reinterpret_cast<uint32_t *>(gRingBuf + 0x38) = 32;
    *reinterpret_cast<uint64_t *>(gRingBuf + 0x20) = gBaseAlias + 0x2000;
    *reinterpret_cast<uint32_t *>(gRingBuf + 0x64) = 0x120;
    *reinterpret_cast<uint32_t *>(gRingBuf + 0x8a0) = 1;
    gCtxBuf[0x6c] = 2;
    *reinterpret_cast<uint32_t *>(gCtxBuf + 0x7c) = 6;

    auto *ne = reinterpret_cast<ASUSBcsBatchTrace::NativeEntry *>(gRingBuf + 0xa0);
    ne->stamp = 42; ne->gpu = 0x100000; ne->cpu = gBaseAlias + 0x4000; ne->words = 12;

    ASUSBcsBatchTrace::Record rSmall{};
    assert(ASUSBcsBatchTrace::capture(rSmall, gBaseAlias, &mappedCopy, 42) == ASUSBcsBatchTrace::Complete);
    assert(rSmall.copiedBytes == 48 && rSmall.payload[11] == 0xCAFE000Bu);

    ne->words = 128; // exceeds maxWords (64) -> MUST return TruncatedPrefix (not Complete!)
    ASUSBcsBatchTrace::Record rBig{};
    assert(ASUSBcsBatchTrace::capture(rBig, gBaseAlias, &mappedCopy, 42) == ASUSBcsBatchTrace::TruncatedPrefix);
    assert(rBig.declaredWords == 128 && rBig.copiedBytes == 256 && rBig.payload[63] == 0xCAFE003Fu);

    ASUSBcsBatchTrace::RecentBuffer rb{};
    for (uint32_t s = 1; s <= 70; s++) {
        assert(rb.beginWrite());
        ASUSBcsBatchTrace::Record rec = (s % 10 == 0) ? rBig : rSmall;
        rec.stamp = s;
        rec.status = (s % 10 == 0) ? ASUSBcsBatchTrace::TruncatedPrefix : ASUSBcsBatchTrace::Complete;
        rb.append(rec);
        rb.endWrite();
    }
    assert(rb.next == 70 && rb.truncatedCount == 7 && rb.dropped == 0);
    rb.freeze(32, 70);
    assert(rb.frozen == 1 && rb.faultIndex == 32 && rb.faultStamp == 70 && !rb.beginWrite());
    printf("PASS #09 ASUSBcsBatchTrace Complete vs TruncatedPrefix & 64-entry wraparound (next=%u trunc=%u)\n",
           rb.next, rb.truncatedCount);

    // B. ASUSUiTimeoutDiag busy-owner-independent minimal BCS freeze
    static uint8_t fakeMachine[0x800];
    static uint64_t fakeReturnedArr[64];
    static uint32_t fakeRetVal = 19;
    std::memset(fakeMachine, 0, sizeof(fakeMachine));
    // Note: kernelRange requires high-half canonical address, so route read via our alias!
    // Map machine at gBaseAlias+0x000, returnedArr at +0x800, retVal at +0xa00 inside gRingBuf
    std::memset(gRingBuf, 0, sizeof(gRingBuf));
    *reinterpret_cast<uint64_t *>(gRingBuf + 0x10) = gBaseAlias + 0x2000; // accel
    *reinterpret_cast<uint32_t *>(gRingBuf + 0x30) = 64;                  // count
    *reinterpret_cast<uint64_t *>(gRingBuf + 0x28) = gBaseAlias + 0x800;  // array
    *reinterpret_cast<uint32_t *>(gRingBuf + 0x104 + 32 * 24) = 20;       // submitted=20
    *reinterpret_cast<uint32_t *>(gRingBuf + 0x100 + 32 * 24) = 19;       // cached=19
    *reinterpret_cast<uint64_t *>(gRingBuf + 0x800 + 32 * 8) = gBaseAlias + 0xa00;
    *reinterpret_cast<uint32_t *>(gRingBuf + 0xa00) = 19;                 // returned=19
    gAsusBcsNofaultCopy = reinterpret_cast<void *>(&mappedCopy);

    ASUSWakeSourceTrace::bcsRecentPublished = true;
    ASUSWakeSourceTrace::bcsRecent.frozen = 0;
    ASUSWakeSourceTrace::bcsRecentBatches.frozen = 0;
    ASUSUiTimeoutDiag::originalTimeout = reinterpret_cast<uint64_t>(&fakeNativeTimeout);
    ASUSUiTimeoutDiag::ready = true;
    // Simulate detailed owner ALREADY BUSY on another thread (e.g. concurrent RCS timeout)!
    ASUSUiTimeoutDiag::owner = 0x9999;
    gNativeTimeoutCalls = 0;
    void *res = ASUSUiTimeoutDiag::timeout(reinterpret_cast<void *>(gBaseAlias), 32);
    assert(res == reinterpret_cast<void *>(0xdeadbeef));
    assert(gNativeTimeoutCalls == 1);
    assert(ASUSUiTimeoutDiag::buffer.busy == 1);
    assert(ASUSWakeSourceTrace::bcsRecent.frozen == 1 && ASUSWakeSourceTrace::bcsRecent.faultIndex == 32);
    assert(ASUSWakeSourceTrace::bcsRecentBatches.frozen == 1 && ASUSWakeSourceTrace::bcsRecentBatches.faultStamp == 20);
    printf("PASS #09 busy-owner-independent minimal BCS freeze (nativeCalls=%u busy=%u bcsFrozen=%u faultStamp=%u)\n",
           gNativeTimeoutCalls, ASUSUiTimeoutDiag::buffer.busy,
           ASUSWakeSourceTrace::bcsRecent.frozen, ASUSWakeSourceTrace::bcsRecentBatches.faultStamp);
    return 0;
}
"""
run_cpp("v9at #09 rolling BCS ring + TruncatedPrefix + busy-owner-independent freeze", bcs_diag_code)
passed.append("bcs_rolling_ring_and_busy_freeze")

# 8. Offline binary audit
build_res = json.loads((ROOT / "candidate-build/result.json").read_text())
kext_path = Path(build_res["kext"])
bin_path = kext_path / "Contents/MacOS/NootedGreen"
actual_sha = hashlib.sha256(bin_path.read_bytes()).hexdigest()
assert actual_sha == build_res["sha256"]
subprocess.run(["/usr/bin/codesign", "--verify", "--strict", str(kext_path)], check=True)
strings_out = subprocess.check_output(["/usr/bin/strings", str(bin_path)], text=True)
nm_out = subprocess.check_output(["/usr/bin/nm", str(bin_path)], text=True)

required = [
    "v9at-v24-audit-full-fix",
    "xe-fwack-req-max-wait-us",
    "xe-fwack-req-timeouts",
    "xe-fwack-unconfirmed-targets",
    "xe-rec-pend-readfail-skips",
    "asus-bcs-recent-v1",
    "asus-bcs-recent-batch-v1",
    "asus-console-output-black",
    "armed-v2-csc-hold",
]
for s in required:
    assert s in strings_out, f"Missing string: {s}"
assert "asusWillShutdown" not in nm_out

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
(Path(__file__).resolve().parents[1]/"证据/binary.json").write_text(json.dumps(audit, indent=2) + "\n")
print("=== V9AT OFFLINE BINARY AUDIT PASS ===")
print(json.dumps(audit, indent=2))

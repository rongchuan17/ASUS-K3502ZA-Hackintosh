#!/usr/bin/env python3
"""Dual-mode (-O2 and ASan+UBSan) offline verification suite for 241 Perf1:
  1. ASUSHwpPolicy exhaustive bitfield & edge-case tests (autonomous vs legacy, P-core/E-core, EPP, pkg-ctrl, invalid caps)
  2. ASUSGtFreqPolicy extended tests (CCS0 computeActive instant 1500 MHz, 515ms/1500ms long batch zero-drop, accurate busyPct,
     and strict regression proof that light 120 Hz desktop UI remains at 450 MHz)
  3. Full v26 + CCS6 regression test suite against 241/source (all existing tests must stay 100% PASS)
"""
from pathlib import Path
import subprocess as sp
import tempfile
import sys

ROOT = Path(__file__).resolve().parents[1]
WS = ROOT.parent
SRC = ROOT / "source"
D237 = WS / "237-GPU复位后L3与MOCS缓存恢复修复-20261218"

MODES = [
    ("O2", ["-O2", "-Wall", "-Wextra", "-Werror"]),
    ("ASAN_UBSAN", ["-O1", "-Wall", "-Wextra", "-Werror", "-fsanitize=address,undefined", "-fno-sanitize-recover=all"]),
]

TEST_CPP = r"""
#include <cassert>
#include <cstdint>
#include <cstdio>
#include "ASUSHwpPolicy.hpp"
#include "ASUSGtFreqPolicy.hpp"

static uint32_t makeCap(uint8_t hi, uint8_t guar, uint8_t eff, uint8_t lo) {
    return static_cast<uint32_t>(hi)
         | (static_cast<uint32_t>(guar) << 8)
         | (static_cast<uint32_t>(eff) << 16)
         | (static_cast<uint32_t>(lo) << 24);
}

static uint64_t makeReq(uint8_t mn, uint8_t mx, uint8_t des, uint8_t epp, uint64_t hi32 = 0) {
    return (hi32 << 32)
         | static_cast<uint64_t>(mn)
         | (static_cast<uint64_t>(mx) << 8)
         | (static_cast<uint64_t>(des) << 16)
         | (static_cast<uint64_t>(epp) << 24);
}

static void testHwpPolicy() {
    using namespace ASUSHwpPolicy;

    // Real i5-12500H caps: P-core hi=57 (~4.5GHz), lo=4; E-core hi=33 (3.3GHz), lo=4
    const uint32_t capP = makeCap(57, 32, 10, 4);
    const uint32_t capE = makeCap(33, 25, 10, 4);

    // 1. P-core stuck at XCPM idle Desired=8 (0.69 GHz) -> Autonomous clears Desired=0, Max=57, Min=4, EPP=48
    {
        uint64_t cur = makeReq(8, 45, 8, 0x80);
        uint64_t nv = computeRequest(cur, capP, 48, true);
        assert((nv & 0xffu) == 4u);
        assert(((nv >> 8) & 0xffu) == 57u);
        assert(((nv >> 16) & 0xffu) == 0u);  // Desired=0!
        assert(((nv >> 24) & 0xffu) == 48u);
        assert((nv >> 32) == 0u);
    }

    // 2. E-core stuck at XCPM idle Desired=8 (0.80 GHz) -> Autonomous clears Desired=0, Max=33, Min=4, EPP=48
    {
        uint64_t cur = makeReq(8, 45, 8, 0x80);
        uint64_t nv = computeRequest(cur, capE, 48, true);
        assert((nv & 0xffu) == 4u);
        assert(((nv >> 8) & 0xffu) == 33u);
        assert(((nv >> 16) & 0xffu) == 0u);  // Desired=0!
        assert(((nv >> 24) & 0xffu) == 48u);
    }

    // 3. EPP override -1 preserves existing EPP while still enabling autonomous mode
    {
        uint64_t cur = makeReq(8, 45, 21, 0x80);
        uint64_t nv = computeRequest(cur, capE, -1, true);
        assert((nv & 0xffu) == 4u);
        assert(((nv >> 8) & 0xffu) == 33u);
        assert(((nv >> 16) & 0xffu) == 0u);
        assert(((nv >> 24) & 0xffu) == 0x80u);
    }

    // 4. Package control bit (bit 42) set -> untouched in both modes
    {
        uint64_t cur = makeReq(7, 0xff, 0xff, 0x00, 0x400ULL);
        assert(cur & kPackageControlBit);
        assert(computeRequest(cur, capP, 48, true) == cur);
        assert(computeRequest(cur, capP, 48, false) == cur);
    }

    // 5. Upper bits [63:32] (e.g. activity window) preserved when bit 42 is clear
    {
        uint64_t cur = makeReq(8, 45, 45, 0x80, 0x00000015ULL);
        uint64_t nv = computeRequest(cur, capP, 0, true);
        assert((nv >> 32) == 0x00000015ULL);
        assert(((nv >> 16) & 0xffu) == 0u);
        assert(((nv >> 24) & 0xffu) == 0u);
    }

    // 6. Malformed/zero/0xff cap -> safe fallback (does not corrupt min/max/des, still applies EPP)
    {
        uint64_t cur = makeReq(8, 45, 20, 0x80);
        assert(computeRequest(cur, 0u, 48, true) == makeReq(8, 45, 20, 48));
        assert(computeRequest(cur, 0xffffffffu, 48, true) == makeReq(8, 45, 20, 48));
    }

    // 7. Cap with lo=0 or lo > hi -> falls back safely to curMin (or 1), always min <= max
    {
        uint64_t cur = makeReq(6, 45, 10, 0x80);
        uint64_t nv1 = computeRequest(cur, makeCap(33, 25, 10, 0), 48, true);
        assert((nv1 & 0xffu) == 6u && ((nv1 >> 8) & 0xffu) == 33u && ((nv1 >> 16) & 0xffu) == 0u);
        uint64_t cur2 = makeReq(40, 45, 10, 0x80);
        uint64_t nv2 = computeRequest(cur2, makeCap(33, 25, 10, 50), 48, true);
        assert((nv2 & 0xffu) == 1u && ((nv2 >> 8) & 0xffu) == 33u && ((nv2 >> 16) & 0xffu) == 0u);
    }

    // 8. Legacy mode (autonomous=false) matches exact v27 rescale formula
    {
        // P-core: hi=57 > max=45 -> max=57, des=(45*57+22)/45 = 57
        uint64_t pCur = makeReq(4, 45, 45, 0x80);
        uint64_t pNv = computeRequest(pCur, capP, 48, false);
        assert(pNv == makeReq(4, 57, 57, 48));

        // E-core: hi=33 <= max=45 -> max/des unchanged, only EPP updated
        uint64_t eCur = makeReq(4, 45, 8, 0x80);
        uint64_t eNv = computeRequest(eCur, capE, 48, false);
        assert(eNv == makeReq(4, 45, 8, 48));
    }

    // 9. Idempotency: re-applying autonomous request produces identical value (zero spurious wrmsr!)
    {
        uint64_t nv = computeRequest(makeReq(8, 45, 8, 0x80), capP, 48, true);
        assert(computeRequest(nv, capP, 48, true) == nv);
    }
}

static void testGtFreqPolicyPerf1() {
    using namespace ASUSGtFreqPolicy;
    constexpr uint64_t MS = 1000000ULL;
    Config cfg{};
    cfg.minFloorMhz = 450u;
    cfg.midSubmitsPerSec = 240u;
    cfg.maxSubmitsPerSec = 600u;
    cfg.instantBurstSubmits = 120u;
    cfg.minBusyPctForRateMax = 8u;

    State st{};
    uint64_t t = 1000 * MS;
    uint32_t subs = 0;
    uint64_t act = 0;

    // 1. Settle to 450 MHz on light 120 Hz desktop UI (no CCS compute)
    assert(selectAdaptiveFloorMhz(st, cfg, t, subs, act, 0, false) == 1050u);
    t += 200 * MS; subs += 38; act += 8 * MS;
    assert(selectAdaptiveFloorMhz(st, cfg, t, subs, act, 0, false) == 1050u);
    t += 200 * MS; subs += 38; act += 8 * MS;
    assert(selectAdaptiveFloorMhz(st, cfg, t, subs, act, 0, false) == 450u);

    // 2. Sustained light 120 Hz UI (190 RCS/s, 4% busy, computeActive=false) MUST stay at 450 MHz!
    for (int i = 0; i < 10; ++i) {
        t += 200 * MS; subs += 38; act += 8 * MS;
        assert(selectAdaptiveFloorMhz(st, cfg, t, subs, act, 500000ULL, false) == 450u);
    }

    // 3. Cold CCS0 compute burst after >1s idle gap (even at 1 ms liveInFlightNs!) -> instant 1500 MHz!
    t += 1500 * MS;
    subs += 1;
    uint32_t f = selectAdaptiveFloorMhz(st, cfg, t, subs, act, 1 * MS, true);
    assert(f == 1500u);
    assert(st.lastBusyPct == 100u);

    // 4. Exact reproduction of mem_gpu_audit win 2..6 (520 ms continuous CCS0 batch across 3 windows):
    //    Previously wiped at 250 ms and dropped to 450 MHz! Now stays locked at 1500 MHz with 100% busy!
    t += 200 * MS; // batch at 201 ms in-flight
    f = selectAdaptiveFloorMhz(st, cfg, t, subs, act, 201 * MS, true);
    assert(f == 1500u);
    assert(st.lastBusyPct == 100u);

    t += 200 * MS; // batch at 401 ms in-flight
    f = selectAdaptiveFloorMhz(st, cfg, t, subs, act, 401 * MS, true);
    assert(f == 1500u);
    assert(st.lastBusyPct == 100u);

    t += 200 * MS; // batch finishes at 520 ms -> credits full 520 ms to act, next batch starts (2 ms old)
    act += 520 * MS;
    subs += 1;
    f = selectAdaptiveFloorMhz(st, cfg, t, subs, act, 2 * MS, true);
    assert(f == 1500u);
    assert(st.lastBusyPct == 100u);

    // 5. Long 1.5s compute kernel never drops out of 1500 MHz across 7 consecutive 200 ms windows
    for (int w = 1; w <= 7; ++w) {
        t += 200 * MS;
        uint64_t age = static_cast<uint64_t>(w) * 200 * MS;
        f = selectAdaptiveFloorMhz(st, cfg, t, subs, act, age, true);
        assert(f == 1500u);
        assert(st.lastBusyPct == 100u);
    }

    // 6. Compute finishes -> 2 calm windows cleanly step back down to 450 MHz (zero sticky lock!)
    t += 200 * MS; subs += 2; act += 2 * MS;
    assert(selectAdaptiveFloorMhz(st, cfg, t, subs, act, 0, false) == 1500u); // calmStreak=1
    t += 200 * MS; subs += 2; act += 2 * MS;
    assert(selectAdaptiveFloorMhz(st, cfg, t, subs, act, 0, false) == 450u);  // calmStreak=2 -> 450 MHz!
}

int main() {
    testHwpPolicy();
    testGtFreqPolicyPerf1();
    printf("PASS: ASUSHwpPolicy (9 cases) + ASUSGtFreqPolicy Perf1 (6 cases, 0 drops, 450MHz idle intact)\n");
    return 0;
}
"""


def run_cmd(argv, cwd=None):
    p = sp.run(argv, cwd=cwd, capture_output=True, text=True)
    if p.returncode != 0:
        print("FAIL:", " ".join(map(str, argv)), file=sys.stderr)
        print(p.stdout, file=sys.stderr)
        print(p.stderr, file=sys.stderr)
        sys.exit(1)
    if "warning:" in p.stderr:
        raise RuntimeError(p.stderr)
    return p.stdout.strip()


def main():
    logs = []
    with tempfile.TemporaryDirectory() as td_str:
        td = Path(td_str)
        cpp = td / "test_perf1.cpp"
        cpp.write_text(TEST_CPP)
        for label, flags in MODES:
            out = td / f"test_perf1_{label}"
            run_cmd(["clang++", "-std=c++17", *flags, "-I", str(SRC), str(cpp), "-o", str(out)])
            res = run_cmd([str(out)])
            line = f"[PASS] perf1_unit ({label}): {res}"
            print(line)
            logs.append(line)

        # Also run 237's test_kernel_v26.py logic directly against 241/source!
        v26_script = (D237 / "tests/test_kernel_v26.py").read_text()
        adapted = v26_script.replace(
            'V26 = Path(__file__).resolve().parents[1]',
            f'V26 = Path("{ROOT}")',
        ).replace(
            'WS = V26.parent',
            f'WS = Path("{WS}")',
        )
        v26_copy = td / "run_v26_against_241.py"
        v26_copy.write_text(adapted)
        res = run_cmd([sys.executable, str(v26_copy)])
        print(res)
        logs.append(res)

    (ROOT / "tests/perf1_tests.log").write_text("\n".join(logs) + "\n")
    print("ALL 241 PERF1 + V26 REGRESSION TESTS PASSED!")


if __name__ == "__main__":
    main()

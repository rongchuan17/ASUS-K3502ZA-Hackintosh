#!/usr/bin/env python3
"""
Full Staged Correctness Regression for libv9mtlinitfix v4.19.
Uses DYLD_INSERT_LIBRARIES=<v419> V9MTL_V419_FORCE=1 V9MTL_INITFIX_DISABLE=1
plus V9MTL_STATS_PATH=<v419> (zero mutation of /Library/GPUBundles).
"""
from __future__ import annotations

from fractions import Fraction
import json
import os
import re
import subprocess as sp
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
WORK = ROOT.parent.parent
REPO = WORK.parent
V419 = ROOT / "libv9mtlinitfix.dylib"
V9AX_TESTS = REPO / "07-增量诊断/20261214-v9ax-独立复验系统性修复/tests"
V9AV_TESTS = REPO / "07-增量诊断/20261213-v9av-独立验收续修候选/tests"
V9AU_TESTS = REPO / "07-增量诊断/20261213-v9au-四轮审计系统性修复候选/tests"
SAMPLES = REPO / "07-增量诊断/20261201-AV1硬解适配/05-AV1显示隔离/samples"
EV = WORK / "证据/v419-regression"
EV.mkdir(parents=True, exist_ok=True)


def resolve_bin(name: str) -> str:
    for base in (V9AX_TESTS, V9AV_TESTS, V9AU_TESTS):
        p = base / name
        if p.is_file():
            return str(p)
    raise FileNotFoundError(name)


def staged_env(extra: dict[str, str] | None = None) -> dict[str, str]:
    env = dict(os.environ)
    for k in list(env):
        if k.startswith(("V9", "DYLD_")):
            del env[k]
    env["DYLD_INSERT_LIBRARIES"] = str(V419)
    env["V9MTL_V419_FORCE"] = "1"
    env["V9MTL_INITFIX_DISABLE"] = "1"
    env["V9MTL_STATS_PATH"] = str(V419)
    if extra:
        env.update(extra)
    return env


def run_step(name: str, cmd: list[str], env: dict[str, str], timeout: int = 120) -> dict:
    t0 = time.monotonic()
    p = sp.run(cmd, env=env, text=True, stdout=sp.PIPE, stderr=sp.STDOUT, timeout=timeout)
    dt = round(time.monotonic() - t0, 2)
    print(f"[{name}] rc={p.returncode} ({dt:.2f}s)", flush=True)
    return {"name": name, "rc": p.returncode, "elapsed_s": dt, "output": p.stdout}


def main() -> None:
    assert V419.is_file(), f"Missing {V419}"
    env = staged_env()
    results = []
    fails = []
    logs = []

    def record(res: dict, extra_ok: bool = True, note: str = "") -> None:
        ok = (res["rc"] == 0 and extra_ok)
        results.append({"name": res["name"], "rc": res["rc"], "elapsed_s": res["elapsed_s"], "ok": ok, "note": note})
        logs.append(f"=== {res['name']} rc={res['rc']} ok={ok} {note} ===\n{res['output'].strip()}\n")
        if not ok:
            fails.append({"name": res["name"], "rc": res["rc"], "note": note})

    r5 = run_step("res_r15_5rounds_105w", [resolve_bin("res_r15_check")], staged_env({"REPEATS": "5"}), timeout=90)
    win_lines = [l for l in r5["output"].splitlines() if l.startswith("window ")]
    bad_win = [l for l in win_lines if int(l.split("drains=")[1].split()[0]) < 16]
    px_bad = [l for l in win_lines if "px=0" not in l or "failed=0" not in l]
    r5_ok = (len(win_lines) == 105 and len(bad_win) == 0 and len(px_bad) == 0 and "EXTENDED_RESOURCES_SUMMARY fails=0" in r5["output"])
    record(r5, extra_ok=r5_ok, note=f"windows={len(win_lines)} bad_lt16={len(bad_win)} px_bad={len(px_bad)}")

    for bname in (
        "test_p202_resource_sync", "test_v410_sync_edges",
        "test_v411_resources_extended", "test_v411_clear_extended",
        "test_v24_mipmap_full", "guard49", "edges", "managed",
        "test_hdr10_xq_syphon_v46",
    ):
        record(run_step(bname, [resolve_bin(bname)], env, timeout=90))

    for cname, flags in [
        ("depth:D32-65", ["--size", "65"]),
        ("depth:D32S8-65", ["--size", "65", "--d32s8"]),
        ("depth:D32-load", ["--size", "257", "--load-pass"]),
        ("depth:D32S8-split", ["--size", "65", "--d32s8", "--split-stencil-clear"]),
    ]:
        record(run_step(cname, [resolve_bin("depth")] + flags, env, timeout=45))

    for cname, flags in [
        ("stencil:d32s8", ["--size", "65", "--d32s8"]),
        ("stencil:split", ["--size", "65", "--d32s8", "--split-stencil-clear"]),
        ("stencil:post", ["--size", "65", "--d32s8", "--post-stencil-clear"]),
    ]:
        record(run_step(cname, [resolve_bin("stencil")] + flags, env, timeout=45))

    video_bin = resolve_bin("video")
    env_vid = staged_env({"METAL_FIRST": "1", "K3502ZA_VT_FRAME_SHA256": "1"})
    for sname in ("av1-1080p-8bit", "av1-4k-10bit"):
        spath = SAMPLES / f"{sname}.mp4"
        ref_p = SAMPLES / f"{sname}.software.framehash"
        expected_hashes = [l.split()[-1] for l in ref_p.read_text().splitlines() if l.startswith("0,")]
        r_vid = run_step(f"video:{sname}", [video_bin, str(spath), "hardware"], env_vid, timeout=90)
        res_h = re.findall(r"frame_sha256 pts=(-?\d+/\d+) ([a-f0-9]{64})", r_vid["output"])
        actual_hashes = [v[1] for v in sorted(res_h, key=lambda v: Fraction(v[0]))]
        hw_ok = ("using_hw=yes" in r_vid["output"])
        zero_err = all(k + "=0" in r_vid["output"] for k in ("callback_errors", "hash_errors", "submission_errors", "finish", "wait"))
        ref_ok = (len(expected_hashes) > 0 and actual_hashes == expected_hashes)
        record(r_vid, extra_ok=(hw_ok and zero_err and ref_ok),
               note=f"frames={len(actual_hashes)}/{len(expected_hashes)} hw={hw_ok} ref_match={ref_ok}")

    summary = {
        "schema": "v9bb-v419-regression-v1",
        "dylib": str(V419),
        "total": len(results),
        "passed": sum(1 for r in results if r["ok"]),
        "failures": fails,
        "results": results,
    }
    (EV / "v419_regression.log").write_text("\n".join(logs) + "\n")
    (EV / "v419_regression.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps({"total": summary["total"], "passed": summary["passed"], "failures": fails}, indent=2))
    assert not fails, f"v4.19 regression failures: {fails}"


if __name__ == "__main__":
    main()

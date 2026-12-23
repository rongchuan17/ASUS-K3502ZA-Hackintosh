#!/usr/bin/env python3
"""Verify SHA256SUMS.txt manifests across historical archives have zero drift."""
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT.parent
OUT = ROOT / "证据/historical.txt"

targets = []
for p in sorted(ARCHIVE.iterdir()):
    if p.name.startswith(("01-", "08-", "09-", "10-", "11-", "12-", "13-", "14-")):
        for manifest in sorted(p.rglob("SHA256SUMS.txt")):
            targets.append(manifest)

v9au = ARCHIVE / "07-增量诊断" / "20261213-v9au-四轮审计系统性修复候选" / "SHA256SUMS.txt"
if v9au.exists():
    targets.append(v9au)

lines = []
failures = []
for manifest in targets:
    p = subprocess.run(
        ["shasum", "-a", "256", "-c", manifest.name],
        cwd=str(manifest.parent),
        capture_output=True,
        text=True,
    )
    rel = manifest.relative_to(ARCHIVE)
    ok_cnt = sum(1 for l in p.stdout.splitlines() if l.endswith(": OK"))
    fail_lines = [l for l in (p.stdout + "\n" + p.stderr).splitlines() if "FAILED" in l or "No such file" in l]
    lines.append(f"=== {rel} (rc={p.returncode}, ok={ok_cnt}, fail={len(fail_lines)}) ===")
    if fail_lines:
        lines.extend(fail_lines[:20])
        failures.append((str(rel), p.returncode, len(fail_lines)))
    print(f"[{rel}] rc={p.returncode} ok={ok_cnt} fail={len(fail_lines)}", flush=True)

summary = f"HISTORICAL_MANIFESTS={len(targets)} FAILURES={len(failures)} details={failures}"
lines.append(summary)
OUT.write_text("\n".join(lines) + "\n")
print(summary, flush=True)
if failures:
    raise SystemExit(1)

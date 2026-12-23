#!/usr/bin/env python3
"""Self-restoring A/B benchmark for:
  1. GPU cold-burst & sustained Metal compute: gt_min_mhz = 450 vs 1500
  2. CPU idle watts + 1T/4T/12T burst scaling: epp = 48 vs 16 vs 0
ALWAYS restores original gt_min_mhz and epp in a finally block!
"""
import os, subprocess as sp, sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent


def rd_sysctl(k):
    return int(sp.check_output(["/usr/sbin/sysctl", "-n", k], text=True).strip())


def wr_sysctl(k, v):
    sp.run(["/usr/sbin/sysctl", "-w", f"{k}={v}"], check=True, stdout=sp.DEVNULL)


def main():
    if os.geteuid() != 0:
        print("Must run with sudo for temporary sysctl A/B", file=sys.stderr)
        sys.exit(1)
    orig_gt = rd_sysctl("debug.xepm.gt_min_mhz")
    orig_epp = rd_sysctl("debug.xepm.epp")
    print(f"Saved original sysctls: gt_min_mhz={orig_gt}, epp={orig_epp}", flush=True)
    try:
        print("\n================ PART A: GPU gt_min_mhz=450 vs 1500 ================", flush=True)
        for mhz in (450, 1500):
            wr_sysctl("debug.xepm.gt_min_mhz", mhz)
            sp.run([str(TOOLS / "gpu_shortburst_bench")], check=True)
        wr_sysctl("debug.xepm.gt_min_mhz", orig_gt)

        print("\n================ PART B: CPU EPP=48 vs 16 vs 0 ================", flush=True)
        for epp in (48, 16, 0):
            wr_sysctl("debug.xepm.epp", epp)
            syncs = rd_sysctl("debug.xepm.hwp_syncs")
            print(f"--- Set debug.xepm.epp={epp} (hwp_syncs={syncs}) ---", flush=True)
            sp.run([str(TOOLS / "epp_burst_bench")], check=True)
    finally:
        wr_sysctl("debug.xepm.gt_min_mhz", orig_gt)
        wr_sysctl("debug.xepm.epp", orig_epp)
        print(f"\nRESTORED: gt_min_mhz={rd_sysctl('debug.xepm.gt_min_mhz')}, epp={rd_sysctl('debug.xepm.epp')}", flush=True)


if __name__ == "__main__":
    main()

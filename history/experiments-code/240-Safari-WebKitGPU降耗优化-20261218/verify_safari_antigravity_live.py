#!/usr/bin/env python3
"""Live verification: open antigravity.google/auth-success in Safari and confirm 0% GPU / 0 ANGLE."""

import subprocess
import time


def sysctl_map():
    out = subprocess.check_output(
        [
            "sysctl",
            "debug.xepm.gt_busy_pct",
            "debug.xepm.gt_cur_floor_mhz",
            "debug.xepm.rcs_single_el_blocks",
            "debug.xepm.single_el_blocks",
        ],
        text=True,
    )
    d = {}
    for ln in out.splitlines():
        k, v = ln.split(":")
        d[k.strip().split(".")[-1]] = int(v.strip())
    return d


def main():
    url = "https://antigravity.google/auth-success?app=antigravity"
    subprocess.run(
        [
            "osascript",
            "-e",
            f'tell application "Safari" to make new document with properties {{URL:"{url}"}}',
        ],
        check=True,
    )
    time.sleep(5.0)

    s1 = sysctl_map()
    time.sleep(3.0)
    s2 = sysctl_map()

    print(f"LIVE CHECK ({url} open in Safari, 5s load + 3s window):")
    print(f"  gt_busy_pct      : {s1['gt_busy_pct']}% -> {s2['gt_busy_pct']}%")
    print(f"  gt_cur_floor_mhz : {s1['gt_cur_floor_mhz']} -> {s2['gt_cur_floor_mhz']} MHz")
    print(f"  rcs_single_el_blk: +{s2['rcs_single_el_blocks'] - s1['rcs_single_el_blocks']} in 3s")
    print(f"  single_el_blocks : +{s2['single_el_blocks'] - s1['single_el_blocks']} in 3s")

    ps = subprocess.check_output(["ps", "-eo", "pid,pcpu,rss,comm"], text=True)
    for ln in ps.splitlines():
        if any(k in ln for k in ("WebKit.GPU", "WebKit.WebContent", "Safari.app/Contents/MacOS/Safari")):
            print("  PS:", ln)

    logs = subprocess.check_output(
        [
            "/usr/bin/log",
            "show",
            "--last",
            "25s",
            "--style",
            "compact",
            "--predicate",
            'process == "com.apple.WebKit.GPU" OR eventMessage CONTAINS "safari-gpu-saver" OR eventMessage CONTAINS "libANGLE" OR eventMessage CONTAINS "baozipt"',
        ],
        text=True,
    )
    hits = [
        ln
        for ln in logs.splitlines()
        if any(tok in ln for tok in ("ANGLE", "signal_drain", "deny", "safari-gpu-saver"))
    ]
    print(f"  ANGLE/signal_drain/deny log matches: {len(hits)}")
    for ln in hits[:15]:
        print("   ", ln)

    subprocess.run(["osascript", "-e", 'tell application "Safari" to quit'], check=False)


if __name__ == "__main__":
    main()

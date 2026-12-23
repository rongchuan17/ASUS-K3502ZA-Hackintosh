#!/usr/bin/env python3
"""Read-only check for post-Geekbench window drag/resize stutter causes."""
import re, subprocess as sp, time

def run(cmd, timeout=25):
    r = sp.run(cmd, capture_output=True, text=True, timeout=timeout)
    return r.stdout + r.stderr

print("=== pmset -g therm ===")
print(run(["/usr/bin/pmset", "-g", "therm"]).strip())
print("\n=== pmset -g batt ===")
print(run(["/usr/bin/pmset", "-g", "batt"]).strip())

print("\n=== IntelAccelerator live 5-sample trace (1s interval) ===")
for i in range(5):
    raw = run(["/usr/sbin/ioreg", "-lw0", "-r", "-c", "IntelAccelerator"])
    xe = {k: int(v) for k, v in re.findall(r'"xe-([^"]+)" = (\d+)', raw)}
    c_init = xe.get("ctx1-init-calls", 0)
    c_slot = xe.get("ctx1-slot-calls", 0)
    init_us = xe.get("ctx1-init-elapsed-ns", 0) / c_init / 1000.0 if c_init else 0
    slot_us = xe.get("ctx1-slot-elapsed-ns", 0) / c_slot / 1000.0 if c_slot else 0
    print(
        f"  t={i}s floor={xe.get('gt-cur-floor-mhz')}MHz busy={xe.get('gt-busy-pct')}% "
        f"sub1s={xe.get('perf-submits-last-1s')} rcs={xe.get('perf-rb-submits-rcs')} "
        f"ccs={xe.get('perf-rb-submits-ccs')} bcs={xe.get('perf-rb-submits-bcs')} "
        f"fw_cnt={xe.get('fw-count')} fw_held={xe.get('fw-grace-held-dom')} "
        f"ctx1_init={c_init}({init_us:.0f}us) ctx1_slot={c_slot}({slot_us:.0f}us) "
        f"resets={xe.get('rec-resets')} to={xe.get('wake-timeout-count')}"
    )
    if i < 4:
        time.sleep(1.0)

print("\n=== Recent WindowServer/GPU errors (last 4m) ===")
pred = '(process == "WindowServer" AND messageType >= error) OR (senderImagePath CONTAINS "Intel" AND messageType >= error) OR (senderImagePath CONTAINS "IOAccelerator" AND messageType >= error)'
out = run(["/usr/bin/log", "show", "--style", "compact", "--last", "4m", "--predicate", pred], timeout=35)
lines = [l for l in out.splitlines() if l.strip() and not l.startswith("Filtering") and not l.startswith("Timestamp")]
print(f"total_lines={len(lines)}")
for l in lines[-40:]:
    print(" ", l)

print("\n=== Antigravity / Geekbench / GPU processes ===")
ps = run(["/bin/ps", "-Ao", "pid,ppid,pcpu,pmem,state,comm"])
for l in ps.splitlines():
    if any(k in l for k in ("WindowServer", "Antigravity", "Geekbench", "geekbench", "MTLCompiler", "mediaanalysis", "spotlight", "mds")):
        print(" ", l)

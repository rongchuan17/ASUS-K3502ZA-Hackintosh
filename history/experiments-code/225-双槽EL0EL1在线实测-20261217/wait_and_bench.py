#!/usr/bin/env python3
"""Wait for admin_window.sh to activate sysctl change, run bench_phase.py,
and unconditionally signal stop so admin_window.sh restores defaults immediately."""
from pathlib import Path
import subprocess as sp, sys, time

DIR = Path(__file__).resolve().parent
tag = sys.argv[1]
active = DIR / "state.active"
stop = DIR / "state.stop"
restored = DIR / "state.restored"

# Wait up to 90s for user admin prompt & sysctl flip
for _ in range(450):
    if active.is_file():
        break
    time.sleep(0.2)
else:
    print("TIMEOUT waiting for state.active", file=sys.stderr)
    sys.exit(2)

try:
    p = sp.run([sys.executable, str(DIR / "bench_phase.py"), tag], check=False)
    rc = p.returncode
finally:
    stop.write_text("stop\n")
    for _ in range(50):
        if restored.is_file():
            break
        time.sleep(0.2)

# Verify sysctl truly restored to 1
for k in ["debug.xepm.single_el", "debug.xepm.rcs_single_el", "debug.xepm.async_idle"]:
    v = sp.check_output(["/usr/sbin/sysctl", "-n", k], text=True).strip()
    print(f"POST-RESTORE {k} = {v}", flush=True)
    assert v == "1", f"FAILED TO RESTORE {k} (got {v})"

sys.exit(rc)

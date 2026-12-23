"""Read the S0ixStandby PMC power-button probe."""

import re
import subprocess
import time


def read_probe():
    output = subprocess.check_output(
        ["/usr/sbin/ioreg", "-l", "-w0", "-r", "-c", "S0ixStandby", "-d", "1"],
        text=True, timeout=5,
    )
    values = dict(re.findall(r'^\s+"(PMC power button [^"]+)" = ("[^"]*"|\d+)$',
                             output, flags=re.MULTILINE))
    probe = {key: value.strip('"') for key, value in values.items()}
    recent = re.search(r'^\s+"Recent log" = \((.*)\)$', output, flags=re.MULTILINE)
    probe["Recent log"] = re.findall(r'"([^"]+)"', recent[1]) if recent else []
    return probe


def main():
    probe = read_probe()
    status = probe.get("PMC power button probe", "未加载采样版")
    print(f"采样状态 {status}", flush=True)
    if status != "sampling for 10 minutes":
        return

    previous = set(probe.get("Recent log", []))
    for message, seconds in (
        ("先不按电源键，等待 3 秒。", 3),
        ("现在短按一次电源键，立刻松开。", 6),
        ("现在按住电源键约 1.5 秒，再松开。", 7),
        ("再按住电源键约 2 秒，然后松开。", 7),
    ):
        print(message, flush=True)
        time.sleep(seconds)
        probe = read_probe()
        raw = probe.get("PMC power button register")
        print(f"  电平 {probe.get('PMC power button level', '未知')}"
              f" | GEN_PMCON_B {hex(int(raw)) if raw is not None else '未知'}", flush=True)
        events = [
            line for line in probe.get("Recent log", [])
            if "PMC power button " in line and line not in previous
        ]
        for line in events:
            print(f"  {line}", flush=True)
        if not events:
            print("  此阶段未采到电平边沿。", flush=True)
        previous.update(events)
    print(f"采集结束 | {probe.get('PMC power button probe', '采样版已离线')}", flush=True)


if __name__ == "__main__":
    main()

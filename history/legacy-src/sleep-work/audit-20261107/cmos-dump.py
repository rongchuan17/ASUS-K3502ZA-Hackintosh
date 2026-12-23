#!/usr/bin/env python3
# cmos-dump.py — read-only CMOS/RTC 256-byte dump, for picking a spare byte.
# Run as root on Linux (needs /dev/port). Skips 0x0C because reading Status C
# clears the update/periodic/alarm flags.
#
# Usage:
#   sudo python3 cmos-dump.py
#   sudo python3 cmos-dump.py --hex
#
# Output:
#   - stable candidates (0x00/0xFF in both reads, < 0x80, excluding known-used)
#   - full 256-byte hex
#   - saves the same text to /tmp/cmos-dump-<timestamp>.txt

import os
import sys
import time
from datetime import datetime

CMOS_INDEX = 0x70
CMOS_DATA = 0x71
SKIP = {0x0C}
# time/alarm/status, century, AppleRTC trace record, macOS RTC checksum
KNOWN_USED = set(range(0x00, 0x10)) | {0x32, 0x58, 0x59} | set(range(0xB0, 0xB8))


def open_port():
    try:
        return os.open("/dev/port", os.O_RDWR)
    except PermissionError:
        sys.exit("需要 root：请用 sudo 运行")
    except FileNotFoundError:
        sys.exit("没有 /dev/port（内核可能未启用 CONFIG_DEVPORT）")


def read_byte(fd, index):
    os.lseek(fd, CMOS_INDEX, os.SEEK_SET)
    os.write(fd, bytes([index & 0xFF]))
    os.lseek(fd, CMOS_DATA, os.SEEK_SET)
    return os.read(fd, 1)[0]


def dump(fd):
    return [0 if i in SKIP else read_byte(fd, i) for i in range(256)]


def main():
    if os.geteuid() != 0:
        sys.exit("需要 root：请用 sudo 运行")
    fd = open_port()
    try:
        a = dump(fd)
        time.sleep(2)
        b = dump(fd)
    finally:
        os.close(fd)

    cand = [i for i in range(256)
            if i not in KNOWN_USED and i not in SKIP and i < 0x80
            and a[i] == b[i] and a[i] in (0x00, 0xFF)]

    lines = []
    lines.append(f"cmos-dump {datetime.now().isoformat(timespec='seconds')}")
    lines.append("stable candidates <0x80 (00/FF at both reads, excl known-used):")
    lines.append("  " + " ".join(f"{i:02x}" for i in cand))
    if not cand:
        lines.append("  (none — do not proceed)")
    lines.append("hex[00..FF]:")
    for base in range(0, 256, 16):
        lines.append(f"  {base:02x}: " + " ".join(f"{a[i]:02x}" for i in range(base, base + 16)))
    lines.append("diff 5s-vs-now bytes:")
    diff = [i for i in range(256) if i not in SKIP and a[i] != b[i]]
    lines.append("  " + (" ".join(f"{i:02x}" for i in diff) if diff else "(none)"))

    text = "\n".join(lines)
    print(text)
    path = f"/tmp/cmos-dump-{datetime.now().strftime('%Y%m%d-%H%M%S')}.txt"
    with open(path, "w") as f:
        f.write(text + "\n")
    print(f"\nsaved: {path}")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Summarize observed Linux ACPI sleep and mailbox events in an extracted run."""

import argparse
import re
from pathlib import Path


CMD1 = 0xFE0D0701
MAILBOX_WRITE = re.compile(
    r"\becw_write: .*?\bop=1 addr=(0x[0-9a-f]+) width=(\d+) val=(0x[0-9a-f]+|\(fault\))",
    re.IGNORECASE,
)
LOSS = re.compile(r"^\s*(?:overrun|commit overrun|dropped events):\s*(\d+)", re.MULTILINE)


def read(run, name):
    path = run / name
    return path.read_text(errors="replace").strip() if path.is_file() else ""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path, help="extracted trace directory")
    run = parser.parse_args().run
    if not run.is_dir():
        parser.error("expected an extracted trace directory")

    trace = read(run, "trace.txt")
    before_id = read(run, "boot-before.txt")
    after_id = read(run, "boot-after.txt")
    same_boot = bool(before_id and before_id == after_id)
    before_log = read(run, "dmesg-before.txt")
    after_log = read(run, "dmesg-after.txt")
    fresh_log = after_log[len(before_log):] if before_log and after_log.startswith(before_log) else ""
    after_entry = fresh_log.partition("PM: suspend entry (deep)")[2]
    after_resume = after_entry.partition("Low-level resume complete")[2]
    deep_resumed = same_boot and "PM: suspend exit" in after_resume

    losses = [int(count) for count in LOSS.findall(read(run, "trace-stats.txt"))]
    profile = read(run, "kprobe-profile.txt")
    ecw_profile = re.search(r"^\s*(?:\S+/)?ecw_write\s+\d+\s+(\d+)\s*$", profile, re.MULTILINE)
    misses = int(ecw_profile[1]) if ecw_profile else None
    cmd1_writes = 0
    invalid_values = 0
    candidates = []
    for line in trace.splitlines():
        if "ecw_write:" not in line:
            continue
        match = MAILBOX_WRITE.search(line)
        if match is None:
            invalid_values += 1
            continue
        address, width = int(match[1], 16), int(match[2])
        offset = CMD1 - address
        if width not in (8, 16, 32, 64):
            invalid_values += 1
            continue
        if not 0 <= offset < width // 8:
            continue
        if match[3] == "(fault)":
            invalid_values += 1
            continue
        cmd1_writes += 1
        if (int(match[3], 16) >> (offset * 8)) & 0xFF == 0x8B:
            candidates.append(line.strip())

    print(f"run={run.name}")
    print(f"same_boot={'yes' if same_boot else 'unverified'}")
    print(f"deep_resumed={'yes' if deep_resumed else 'unverified'}")
    print(f"trace_buffer_loss={'yes' if any(losses) else 'no' if losses else 'unknown'}")
    print(f"ecw_probe_misses={misses if misses is not None else 'unknown'}")
    print(f"decoded_cmd1_write_requests={cmd1_writes} invalid_ecw_events={invalid_values}")
    if candidates:
        print("cmd1_8b=observed_aml_write_request")
        print(*candidates, sep="\n")
    elif cmd1_writes and losses and not any(losses) and misses == 0 and not invalid_values:
        print("cmd1_8b=not_observed_in_captured_aml_write_requests")
    else:
        print("cmd1_8b=unverified")


if __name__ == "__main__":
    main()

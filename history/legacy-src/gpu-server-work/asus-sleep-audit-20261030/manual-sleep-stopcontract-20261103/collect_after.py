#!/usr/bin/env python3
"""Read-only evidence after the user's manual sleep attempt.

This script never requests a power action and never writes EFI or NVRAM.
Only local case evidence is written. Each OS read is independent and bounded.
"""
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import struct
import subprocess
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent
LOCAL_TZ = ZoneInfo("Asia/Shanghai")
REPORT_FILE_LIMIT = 8 * 1024 * 1024
REPORT_TOTAL_LIMIT = 32 * 1024 * 1024


def now():
    return datetime.now(LOCAL_TZ).isoformat()


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def command(out, name, argv, binary=False):
    """Save stdout, stderr, exit status, and errors without aborting siblings."""
    record = {"argv": argv, "started_local": now(), "timeout_seconds": 45}
    stdout = b""
    stderr = b""
    try:
        result = subprocess.run(argv, capture_output=True, timeout=45, check=False)
        stdout, stderr = result.stdout, result.stderr
        record["returncode"] = result.returncode
    except subprocess.TimeoutExpired as error:
        stdout, stderr = error.stdout or b"", error.stderr or b""
        record.update({"returncode": None, "error": "timeout"})
    except (OSError, ValueError) as error:
        record.update({"returncode": None, "error": str(error)})
    suffix = ".bin" if binary else ".txt"
    (out / (name + suffix)).write_bytes(stdout)
    (out / (name + ".stderr.txt")).write_bytes(stderr)
    record.update({"finished_local": now(), "stdout_file": name + suffix,
                   "stderr_file": name + ".stderr.txt", "stdout_bytes": len(stdout)})
    save(out / (name + ".command.json"), record)
    return record, stdout


def text_if_ok(pair):
    return pair[1].decode("utf-8", errors="replace").strip() if pair[0].get("returncode") == 0 else None


def read_before():
    provenance = {"pointer": str(ROOT / "latest-before.txt")}
    try:
        target = Path((ROOT / "latest-before.txt").read_text().strip())
        if not target.is_absolute():
            target = ROOT / target
        target = target.resolve()
        if target.is_dir():
            target = target / "snapshot.json"
        if ROOT not in target.parents:
            raise ValueError("before snapshot must be inside this case directory")
        raw = target.read_bytes()
        before = json.loads(raw)
        if not isinstance(before, dict):
            raise ValueError("before snapshot must be an object")
        provenance.update({"path": str(target), "sha256": hashlib.sha256(raw).hexdigest()})
        return before, provenance
    except (OSError, ValueError) as error:
        provenance["error"] = str(error)
        return {}, provenance


def report_name(name):
    name = name.lower()
    compact = name.replace(" ", "").replace("-", "").replace("_", "")
    return name.endswith(".panic") or "panic" in name or "sleepwakefailure" in compact


def normalize_inventory(value):
    if isinstance(value, dict):
        return value
    if isinstance(value, list):
        return {item["path"]: item for item in value if isinstance(item, dict) and isinstance(item.get("path"), str)}
    return None


def collect_reports(out, previous):
    """Inspect only fixed report roots; inventory paths never become read paths."""
    roots = [("system", Path("/Library/Logs/DiagnosticReports")),
             ("user", Path.home() / "Library/Logs/DiagnosticReports")]
    destination = out / "new-reports"
    result = {"roots": [str(root) for _, root in roots], "inventory": {},
              "copied": [], "skipped": [], "walk_errors": [], "copied_bytes": 0,
              "per_file_limit_bytes": REPORT_FILE_LIMIT, "total_limit_bytes": REPORT_TOTAL_LIMIT,
              "baseline_inventory_available": previous is not None}

    def walk_error(error):
        result["walk_errors"].append(str(error))

    for label, root in roots:
        if not root.exists():
            result["skipped"].append({"path": str(root), "reason": "report root absent"})
            continue
        for directory, dirs, names in os.walk(root, followlinks=False, onerror=walk_error):
            dirs[:] = sorted(d for d in dirs if not (Path(directory) / d).is_symlink())
            for name in sorted(names):
                if not report_name(name):
                    continue
                source = Path(directory) / name
                entry = {"path": str(source)}
                try:
                    info = source.lstat()
                    if not stat.S_ISREG(info.st_mode):
                        entry["reason"] = "not a regular file; symlinks are not followed"
                        result["skipped"].append(entry)
                        continue
                    current = {"size": info.st_size, "mtime_ns": info.st_mtime_ns}
                    result["inventory"][str(source)] = current
                    if previous is None:
                        entry["reason"] = "before report inventory unavailable; no new/changed assertion"
                        result["skipped"].append(entry)
                        continue
                    prior = previous.get(str(source))
                    if isinstance(prior, dict) and all(prior.get(key) == current[key] for key in ("size", "mtime_ns")):
                        continue
                    entry["change"] = "new" if prior is None else "size_or_mtime_changed"
                    if info.st_size > REPORT_FILE_LIMIT:
                        entry["reason"] = "over per-file size limit"
                        result["skipped"].append(entry)
                        continue
                    if result["copied_bytes"] + info.st_size > REPORT_TOTAL_LIMIT:
                        entry["reason"] = "over aggregate report size limit"
                        result["skipped"].append(entry)
                        continue
                    # Refuse a symlink swap and require the enumerated regular file.
                    descriptor = os.open(source, os.O_RDONLY | os.O_NOFOLLOW)
                    with os.fdopen(descriptor, "rb") as stream:
                        opened = os.fstat(stream.fileno())
                        identity = (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns)
                        if not stat.S_ISREG(opened.st_mode) or (opened.st_dev, opened.st_ino, opened.st_size, opened.st_mtime_ns) != identity:
                            raise ValueError("report changed before read")
                        data = stream.read(REPORT_FILE_LIMIT + 1)
                        final = os.fstat(stream.fileno())
                        if len(data) != info.st_size or (final.st_dev, final.st_ino, final.st_size, final.st_mtime_ns) != identity:
                            raise ValueError("report changed during read")
                    if len(data) > REPORT_FILE_LIMIT or result["copied_bytes"] + len(data) > REPORT_TOTAL_LIMIT:
                        raise ValueError("report exceeds size budget after read")
                    relative = Path(label) / source.relative_to(root)
                    target = destination / relative
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with target.open("xb") as stream:
                        stream.write(data)
                    entry.update({"destination": str(target.relative_to(out)), "bytes": len(data),
                                  "source_size": info.st_size, "source_mtime_ns": info.st_mtime_ns,
                                  "sha256": hashlib.sha256(data).hexdigest()})
                    result["copied"].append(entry)
                    result["copied_bytes"] += len(data)
                except (OSError, ValueError) as error:
                    entry["reason"] = str(error)
                    result["skipped"].append(entry)
    return result


def sleep_count(text):
    if not isinstance(text, str):
        return None
    matches = re.findall(r"^Sleep Count:\s*(\d+)\s*$", text, re.MULTILINE)
    return int(matches[0]) if len(matches) == 1 else None


def unpack_status(pair, fmt, names):
    if pair[0].get("returncode") != 0:
        return {"available": False, "reason": "sysctl read failed; see command record"}
    if len(pair[1]) != struct.calcsize(fmt):
        return {"available": False, "reason": "unexpected telemetry byte length", "bytes": len(pair[1])}
    return {"available": True, "value": dict(zip(names, struct.unpack(fmt, pair[1])))}


def main():
    started = now()
    out = ROOT / ("after-" + datetime.now(LOCAL_TZ).strftime("%Y%m%d-%H%M%S-%f"))
    out.mkdir(exist_ok=False)
    before, provenance = read_before()
    save(out / "before-reference.json", provenance)
    reads = {}
    commands = [
        ("boot_uuid_first", ["/usr/sbin/sysctl", "-n", "kern.bootsessionuuid"], False),
        ("boottime", ["/usr/sbin/sysctl", "-n", "kern.boottime"], False),
        ("kernel_uuid", ["/usr/sbin/sysctl", "-n", "kern.uuid"], False),
        ("kernel_version", ["/usr/sbin/sysctl", "kern.osrelease", "kern.osversion"], False),
        ("bootargs", ["/usr/sbin/sysctl", "-n", "kern.bootargs"], False),
        ("loaded_images", ["/usr/bin/kmutil", "showloaded", "--list-only"], False),
        ("pmset_stats", ["/usr/bin/pmset", "-g", "stats"], False),
        ("pmset_assertions", ["/usr/bin/pmset", "-g", "assertions"], False),
        ("pmset_log", ["/usr/bin/pmset", "-g", "log"], False),
        ("root_ioreg", ["/usr/sbin/ioreg", "-a", "-l", "-p", "IOService", "-d", "1"], False),
        ("fw_awake", ["/usr/sbin/sysctl", "-b", "debug.ngreen_asus_fw_awake"], True),
        ("direct_lrca", ["/usr/sbin/sysctl", "-b", "debug.ngreen_asus_direct_lrca"], True),
        ("stop_contract", ["/usr/sbin/sysctl", "-b", "debug.ngreen_asus_stop_contract"], True),
        ("timing_guard", ["/usr/sbin/sysctl", "-b", "debug.ngreen_asus_timing_guard"], True),
        ("dmesg", ["/sbin/dmesg"], False),
    ]
    for name, argv, binary in commands:
        reads[name] = command(out, name, argv, binary)
    reports = collect_reports(out, normalize_inventory(before.get("report_inventory")))
    save(out / "report-collection.json", reports)
    reads["boot_uuid_last"] = command(out, "boot_uuid_last", ["/usr/sbin/sysctl", "-n", "kern.bootsessionuuid"])
    boot_first = text_if_ok(reads["boot_uuid_first"])
    boot_last = text_if_ok(reads["boot_uuid_last"])
    stable_boot = bool(boot_first and boot_last and boot_first == boot_last)
    old_boot = before.get("boot_uuid")
    comparable = bool(stable_boot and isinstance(old_boot, str) and old_boot == boot_first)
    before_stats = before.get("pmset_stats")
    if not isinstance(before_stats, str) and isinstance(before.get("qualification"), dict):
        before_stats = before["qualification"].get("pmset_stats")
    count_before = sleep_count(before_stats)
    count_after = sleep_count(text_if_ok(reads["pmset_stats"]))
    delta = count_after - count_before if comparable and count_before is not None and count_after is not None else None
    if old_boot and boot_first and old_boot != boot_first:
        observation = "boot_changed_counts_not_comparable"
    elif not comparable or delta is None:
        observation = "insufficient_comparable_accounting"
    elif delta > 0:
        observation = "same_boot_OS_sleep_count_increased"
    elif delta == 0:
        observation = "same_boot_no_OS_sleep_count_increase"
    else:
        observation = "same_boot_counter_decreased_inconsistent"
    summary = {
        "schema_version": 1, "captured_local": started, "finished_local": now(),
        "before_captured_local": before.get("captured_local"), "before_reference": provenance,
        "before_boot_uuid": old_boot, "boot_uuid": boot_first, "boot_uuid_last": boot_last,
        "boot_stable_during_collection": stable_boot, "same_boot_as_before": comparable,
        "sleep_count_before": count_before, "sleep_count_after": count_after,
        "sleep_count_delta_same_boot_only": delta, "observation": observation,
        "new_or_changed_reports_copied": reports["copied"], "report_copied_bytes": reports["copied_bytes"],
        "report_inventory": reports["inventory"],
        "fw_awake_status": unpack_status(reads["fw_awake"], "<8I6Q", ["version", "bytes", "requested", "initialized", "phase", "errors", "timerPhase", "inBody", "startedNs", "closedNs", "dispatches", "completed", "rearms", "rejected"]),
        "direct_lrca_status": unpack_status(reads["direct_lrca"], "<16I", ["version", "bytes", "requested", "initialized", "profile", "activeLeases", "freeHook", "initCalls", "withCalls", "resetCalls", "published", "copies", "repairs", "errors", "retired", "freeCalls"]),
        "stop_contract_status": unpack_status(reads["stop_contract"], "<8I8Q", ["version", "bytes", "requested", "validated", "enabled", "error", "reserved0", "reserved1", "entries", "poweroff_entries", "service_stop_entries", "legacy_entries", "poweroff_exits", "service_stop_exits", "native_calls", "last_native_result_low8"]),
        "timing_guard_status": unpack_status(reads["timing_guard"], "<8I", ["word" + str(n) for n in range(8)]),
        "commands": {name: value[0] for name, value in reads.items()},
        "conclusion_limit": "OS accounting and saved reports only. No automatic hardware S3 success or root-cause conclusion. Sleep counts are never joined across a changed boot UUID.",
        "EFI_writes": [], "NVRAM_writes": [], "power_actions": [],
    }
    save(out / "snapshot.json", summary)
    (ROOT / "latest-after.txt").write_text(str(out / "snapshot.json") + "\n")
    print(json.dumps({"snapshot": str(out / "snapshot.json"), "observation": observation,
                      "same_boot_as_before": comparable, "sleep_count_delta_same_boot_only": delta,
                      "new_reports_copied": len(reports["copied"]), "power_actions": []}, ensure_ascii=False))


if __name__ == "__main__":
    main()

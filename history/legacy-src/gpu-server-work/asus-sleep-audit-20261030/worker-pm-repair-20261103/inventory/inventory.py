#!/usr/bin/env python3
"""Reproducible, source-pinned thread_call inventory. Never touches live devices.

This is a lexical inventory plus reviewed annotations, not a C++ whole-program
or native-driver reachability proof. Comments/strings are excluded, balanced
arguments/bodies are retained, and every source call site must be assigned.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
SOURCE = ROOT / "work/asus-sleep-audit-20261030/fb-timing-divguard-v1/project/src/NootedGreen/kern_gen11.cpp"
HEADER = SOURCE.with_suffix(".hpp")
SNAPSHOT = ROOT / "work/asus-sleep-handoff-20261103/snapshot-20261103-010852/snapshot.json"
SOURCE_SHA = "544f3c2229b8de74a92a956641252c9189f710076e08a0bb51bbaace63fbbce4"
SUPPORTING_PINNED = {
    "kern_gen11.hpp": "279c8b7cdd1ec98575b2faa398218971a30c599f126bf9446a82af4cd447578f",
    "kern_green.hpp": "e98dc547d69c382f6a498c28eadf83c3951a7b900efd13b981bda5813df96aed",
    "kern_xepm.cpp": "93159c3c52d165e31e2d41243bcf265dd35656130246dcbf9806dbdb6434fbfa",
}
SNAPSHOT_SHA = "e8cc7fc5a1fe8016a0e6b45ea70003e5124a14307cad68fb13c61f8aca38d167"
API_RE = re.compile(r"\bthread_call_(?:allocate\w*|enter\w*|cancel\w*|free)\s*\(")
CALL_RE = re.compile(r"\b([A-Za-z_]\w*(?:::[A-Za-z_]\w*)*)\s*\(")
SKIP_CALLS = {"if", "for", "while", "switch", "sizeof", "alignof", "decltype", "return", "catch", "static_cast", "reinterpret_cast", "const_cast", "dynamic_cast"}


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def mask_noncode(s: str) -> str:
    """Mask comments and literals without changing offsets or newlines."""
    out = list(s)
    i = 0
    while i < len(s):
        end = None
        if s.startswith("//", i):
            end = s.find("\n", i)
            if end < 0:
                end = len(s)
        elif s.startswith("/*", i):
            end = s.find("*/", i + 2)
            if end < 0:
                raise ValueError("unterminated block comment")
            end += 2
        elif s[i] in "\"'":
            quote = s[i]
            # Apostrophes in comments were consumed above; all remaining are
            # C++ character/string literals in this pinned source.
            j = i + 1
            while j < len(s):
                if s[j] == "\\":
                    j += 2
                    continue
                if s[j] == quote:
                    break
                j += 1
            if j >= len(s):
                raise ValueError(f"unterminated literal at offset {i}")
            end = j + 1
        if end is not None:
            for j in range(i, end):
                if out[j] != "\n":
                    out[j] = " "
            i = end
        else:
            i += 1
    return "".join(out)


def matching(code: str, start: int) -> int:
    pairs = {"(": ")", "{": "}", "[": "]"}
    opening, closing = code[start], pairs[code[start]]
    depth = 0
    for i in range(start, len(code)):
        if code[i] == opening:
            depth += 1
        elif code[i] == closing:
            depth -= 1
            if not depth:
                return i
    raise ValueError(f"unbalanced {opening} at {start}")


def lineno(s: str, offset: int) -> int:
    return s.count("\n", 0, offset) + 1


def split_arguments(code: str, start: int, end: int) -> list[tuple[int, int]]:
    stack: list[str] = []
    pairs = {"(": ")", "[": "]", "{": "}"}
    begin = start + 1
    result = []
    for i in range(begin, end):
        ch = code[i]
        if ch in pairs:
            stack.append(pairs[ch])
        elif stack and ch == stack[-1]:
            stack.pop()
        elif ch == "," and not stack:
            result.append((begin, i))
            begin = i + 1
    result.append((begin, end))
    return result


def function_spans(source: str, code: str) -> list[dict]:
    depths = [0] * (len(code) + 1)
    for i, ch in enumerate(code):
        depths[i + 1] = depths[i] + (ch == "{") - (ch == "}")
    if depths[-1] != 0:
        raise ValueError("unbalanced source braces")
    pattern = re.compile(r"(?m)^[ \t]*[^#\n;{}=]+?\b([A-Za-z_]\w*(?:::[A-Za-z_]\w*)*)\s*\(")
    result = []
    for m in pattern.finditer(code):
        if depths[m.start()] != 0 or m.group(1) in SKIP_CALLS:
            continue
        op = code.find("(", m.start(1))
        close = matching(code, op)
        j = close + 1
        while j < len(code) and code[j].isspace():
            j += 1
        if code[j:j + 5] == "const":
            j += 5
            while j < len(code) and code[j].isspace():
                j += 1
        if j >= len(code) or code[j] != "{":
            continue
        end = matching(code, j)
        result.append({"name": m.group(1), "start": m.start(), "body_start": j,
                       "end": end, "line_start": lineno(source, m.start()),
                       "line_end": lineno(source, end),
                       "sha256": digest(source[m.start():end + 1].encode())})
    return result


def calls_in(source: str, code: str, start: int, end: int) -> list[dict]:
    result = []
    for m in CALL_RE.finditer(code, start, end):
        name = m.group(1)
        if name in SKIP_CALLS:
            continue
        result.append({"name": name, "line": lineno(source, m.start())})
    return result


def build() -> dict:
    raw = SOURCE.read_bytes()
    if digest(raw) != SOURCE_SHA:
        raise ValueError("source hash changed: re-review annotations, do not silently reuse this inventory")
    source = raw.decode()
    code = mask_noncode(source)
    supporting_sources = []
    for name, expected in SUPPORTING_PINNED.items():
        path = SOURCE.parent / name
        actual = digest(path.read_bytes())
        if actual != expected:
            raise ValueError(f"supporting source hash changed: {name}; re-review boundary annotations")
        supporting_sources.append({"path": str(path), "sha256": actual})
    annotations_path = HERE / "worker_annotations.json"
    annotations = json.loads(annotations_path.read_text())
    snapshot_raw = SNAPSHOT.read_bytes()
    if digest(snapshot_raw) != SNAPSHOT_SHA:
        raise ValueError("archived snapshot changed; review current-configuration classifications")
    snapshot = json.loads(snapshot_raw)
    args = snapshot["args"].split()
    value_keys = {a.partition("=")[0] for a in args if "=" in a}
    if {"ngreenauxbl", "ngreenv60", "ngreenexp", "ngreenpm"} & value_keys:
        raise ValueError("numeric boot gates changed; review inactive branch classifications")
    spans = function_spans(source, code)
    by_name = {p["name"]: p for p in spans}
    short_names: dict[str, list[str]] = {}
    for p in spans:
        short_names.setdefault(p["name"].split("::")[-1], []).append(p["name"])
    assignments = annotations["allocation_sites"] | annotations["enter_sites"]
    sites = []
    workers = {w["id"]: dict(w) for w in annotations["workers"]}
    for worker in workers.values():
        worker["allocation_sites"] = []
        worker["enter_sites"] = []
    for m in API_RE.finditer(code):
        api = m.group().split("(")[0].strip()
        op = code.find("(", m.start())
        close = matching(code, op)
        line = lineno(source, m.start())
        parts = split_arguments(code, op, close)
        owner = next((p["name"] for p in spans if p["body_start"] <= m.start() <= p["end"]), None)
        if not owner:
            raise ValueError(f"unresolved enclosing function for {api}:{line}")
        key = str(line)
        if key not in assignments:
            raise ValueError(f"unassigned thread_call site {api}:{line}")
        wid = assignments[key]
        if wid not in workers:
            raise ValueError(f"unknown worker {wid}")
        site = {"api": api, "line": line, "line_end": lineno(source, close),
                "enclosing_function": owner, "worker_id": wid,
                "arguments": [source[a:b].strip() for a, b in parts],
                "expression": source[m.start():close + 1]}
        sites.append(site)
        if api.startswith("thread_call_allocate"):
            workers[wid]["allocation_sites"].append(line)
            if site["arguments"][0].startswith("["):
                start, end = parts[0]
                lam = code.find("{", start, end)
                lam_end = matching(code, lam)
                workers[wid]["callback_source"] = {
                    "name": f"lambda@{line}", "line_start": lineno(source, lam),
                    "line_end": lineno(source, lam_end),
                    "sha256": digest(source[lam:lam_end + 1].encode()),
                    "lexical_calls": calls_in(source, code, lam + 1, lam_end),
                }
        elif api.startswith("thread_call_enter"):
            workers[wid]["enter_sites"].append(line)
    found_lines = {str(x["line"]) for x in sites}
    if found_lines != set(assignments):
        raise ValueError(f"annotation/source call-site mismatch: {set(assignments) ^ found_lines}")

    graph = {}
    for p in spans:
        local = set()
        unresolved = set()
        for call in calls_in(source, code, p["body_start"] + 1, p["end"]):
            candidates = short_names.get(call["name"].split("::")[-1], [])
            if call["name"] in by_name:
                candidates = [call["name"]]
            if len(candidates) == 1:
                local.add(candidates[0])
            else:
                unresolved.add(call["name"])
        graph[p["name"]] = {"local_calls": sorted(local), "unresolved_or_external_calls": sorted(unresolved)}

    for worker in workers.values():
        cb = worker.get("callback")
        if cb:
            p = by_name.get(cb)
            if not p:
                raise ValueError(f"missing named callback {cb}")
            worker["callback_source"] = {k: p[k] for k in ("name", "line_start", "line_end", "sha256")}
            worker["callback_source"]["lexical_calls"] = calls_in(source, code, p["body_start"] + 1, p["end"])
            queue, seen = [cb], set()
        else:
            queue = []
            for call in worker["callback_source"]["lexical_calls"]:
                found = short_names.get(call["name"].split("::")[-1], [])
                if len(found) == 1:
                    queue.extend(found)
            seen = set()
        while queue:
            fn = queue.pop()
            if fn in seen:
                continue
            seen.add(fn)
            queue.extend(graph[fn]["local_calls"])
        worker["lexical_local_call_closure"] = [{"name": n, "line_start": by_name[n]["line_start"],
            "line_end": by_name[n]["line_end"], "sha256": by_name[n]["sha256"]} for n in sorted(seen)]
        worker["closure_is_path_sensitive"] = False
        worker["closure_is_complete_native_reachability_proof"] = False
        worker["unresolved_or_external_calls_in_closure"] = sorted({n for fn in seen for n in graph[fn]["unresolved_or_external_calls"]})
        for flag in worker["boot_gate"].get("required_flags", []):
            if flag not in args:
                raise ValueError(f"annotation flag missing from snapshot: {worker['id']} {flag}")
        for flag in worker["boot_gate"].get("absent_flags", []):
            if flag in args:
                raise ValueError(f"annotation flag unexpectedly in snapshot: {worker['id']} {flag}")

    outside_sites = []
    scanned = []
    for path in sorted(SOURCE.parent.iterdir()):
        if path == SOURCE or path.suffix not in (".cpp", ".hpp", ".h"):
            continue
        outside_raw = path.read_bytes()
        outside_source = outside_raw.decode()
        outside_code = mask_noncode(outside_source)
        scanned.append({"path": str(path), "sha256": digest(outside_raw)})
        for m in API_RE.finditer(outside_code):
            op = outside_code.find("(", m.start())
            close = matching(outside_code, op)
            outside_sites.append({"path": str(path), "line": lineno(outside_source, m.start()),
                                  "api": m.group().split("(")[0].strip(),
                                  "expression": outside_source[m.start():close + 1],
                                  "within_primary_count": False})
    if len(outside_sites) != 4 or any(Path(s["path"]).name != "kern_xepm.cpp" for s in outside_sites):
        raise ValueError("outside-primary-file async surface changed; extend review before claiming current coverage")

    return {
        "schema": "asus-B366-thread-call-inventory-v1",
        "scope": "Lexical thread_call sites in pinned kern_gen11.cpp, manually reviewed gates and indirect boundaries; no runtime power actions",
        "inputs": {"source": str(SOURCE), "source_sha256": SOURCE_SHA,
                   "header": str(HEADER), "header_sha256": digest(HEADER.read_bytes()),
                   "supporting_pinned_sources": supporting_sources,
                   "snapshot": str(SNAPSHOT), "snapshot_sha256": digest(snapshot_raw),
                   "snapshot_captured_local": snapshot["captured_local"], "snapshot_boot_uuid": snapshot["boot"],
                   "boot_args": snapshot["args"], "is_live_snapshot": False,
                   "annotations_sha256": digest(annotations_path.read_bytes())},
        "summary": {"allocation_site_count": sum(s["api"].startswith("thread_call_allocate") for s in sites),
                    "enter_site_count": sum(s["api"].startswith("thread_call_enter") for s in sites),
                    "cancel_or_free_site_count": sum(s["api"].startswith(("thread_call_cancel", "thread_call_free")) for s in sites),
                    "worker_count": len(workers), "named_callback_count": sum(bool(w.get("callback")) for w in workers.values()),
                    "lambda_callback_count": sum(not bool(w.get("callback")) for w in workers.values()),
                    "source_function_definitions_extracted": len(spans),
                    "all_thread_call_sites_assigned": True,
                    "runtime_active_workers_proven": False,
                    "whole_driver_lifecycle_coverage_proven": False},
        "method_limits": [
            "All thread_call API tokens outside comments and literals in this exact file are counted. C++ preprocessing and native function pointer targets are not solved.",
            "Local call closure is conservative lexical reachability: branch-inactive calls remain in the closure. Manual boot_gate is the reviewed path-sensitive layer.",
            "A call handle being allocated does not prove its callback was scheduled or running.",
            "No archived/live counter proves the exact in-flight set at the failed sleep. Snapshot arguments are an archived qualification input, not current runtime verification.",
            "External SDK methods, header inlines, assembly/callback pointers and native driver calls need separate audit; lexical closure is not a hardware safety proof.",
            "Inventory excludes asynchronous work allocated in other source files and native drivers. synchronous_boundaries records relevant non-thread_call entries explicitly.",
        ],
        "sites": sites,
        "workers": list(workers.values()),
        "synchronous_boundaries": annotations["synchronous_boundaries"],
        "outside_primary_file_scan": {"method": "same lexical API scan of immediate sibling .cpp/.hpp/.h files; not a preprocessor or native-driver proof",
            "scanned_files": scanned, "sites": outside_sites,
            "gate_review": "kern_xepm.cpp xePmInstall:216 returns before both xpApply allocations unless -ngreenpm or numeric ngreenpm is present; neither is in pinned archived args. Sensor sysctl remains registered, so module presence does not imply profile callbacks."},
        "remaining_unknowns": annotations["remaining_unknowns"],
        "function_graph": graph,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="verify committed output byte-for-byte; never write")
    options = parser.parse_args()
    data = build()
    output = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    destination = HERE / "worker-coverage-B366.json"
    if options.check:
        if not destination.exists() or destination.read_text() != output:
            raise ValueError("generated inventory differs; regenerate and review")
    else:
        destination.write_text(output)
    print(json.dumps({"ok": True, "mode": "check" if options.check else "generate", "output": str(destination), **data["summary"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, KeyError, OSError) as error:
        print(f"inventory rejected: {error}", file=sys.stderr)
        sys.exit(1)

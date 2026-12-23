#!/usr/bin/env python3
"""Collect source-pinned custom GGTT[0] owners. Read-only inputs; offline output."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import re
import runpy

HERE = Path(__file__).resolve().parent
LEXER = HERE.parent / "inventory/inventory.py"
lex = runpy.run_path(str(LEXER))
SOURCE = lex["SOURCE"]


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def generate() -> dict:
    raw = SOURCE.read_bytes()
    if sha(raw) != lex["SOURCE_SHA"]:
        raise ValueError("B366 source changed; re-review owners before regenerating")
    snapshot_raw = lex["SNAPSHOT"].read_bytes()
    if sha(snapshot_raw) != lex["SNAPSHOT_SHA"]:
        raise ValueError("archived argument snapshot changed")
    header = SOURCE.with_suffix(".hpp")
    green_header = SOURCE.parent / "kern_green.hpp"
    green_cpp = SOURCE.parent / "kern_green.cpp"
    for path, expected in ((header, lex["SUPPORTING_PINNED"]["kern_gen11.hpp"]),
                           (green_header, lex["SUPPORTING_PINNED"]["kern_green.hpp"]),
                           (green_cpp, "8a8860e6e46e888105db096cc0a561f633206a6241a3c0f85a277d5f57c067fd")):
        if sha(path.read_bytes()) != expected:
            raise ValueError(f"supporting source changed: {path.name}")
    source = raw.decode()
    code = lex["mask_noncode"](source)
    spans = lex["function_spans"](source, code)
    by_name = {p["name"]: p for p in spans}
    snapshot = json.loads(snapshot_raw)
    args = snapshot["args"].split()
    if "-ngreenxefix" not in args or "-ngreenv99g" in args or "-ngreenengineinert" in args:
        raise ValueError("reviewed branch assumptions no longer match archived args")

    owners = [
        {
            "id": "startup-safe-page", "function": "Gen11::start", "range": [7127, 7138],
            "purpose": "Install wired zero-page as persistent GGTT[0] safety mapping before original accelerator start",
            "callers": [{"kind": "native symbol route", "symbol": "IntelAccelerator::start(IOService*)", "source_lines": [3260, 3262]}, {"kind": "local continuation", "symbol": "original IntelAccelerator::start", "source_lines": [7142], "note": "safe-page write precedes original start in wrapper"}],
            "current_gate": {"classification": "permitted-conditional-on-spoof-start-and-buffer-allocation", "condition": "!isRealTGL && v116DummyPhys && mmioValid()", "evidence_lines": [7109, 7111, 7116, 7127], "runtime_executed_proven": False},
            "transaction": {"kind": "persistent-safe-map", "save": [7131, 7132], "temporary_maps": [], "restore": [], "install": [7133, 7134], "flush": [7135], "aperture_access": "dummy buffer is zeroed through its own temporary CPU mapping at 7118-7119", "normal_return_restores_previous_mapping": False},
            "ownership": "global v116DummyBuf/v116DummyPhys; old PTE is read only for logging; lifetime/termination synchronization is outside this block",
            "synchronization": {"explicit_GGTT_lock": None, "caller_lock_context": "not established by this source inventory", "commands_quiesced": "write is before original wrapper start; concurrent other callers/starts not excluded", "notes": ["mmioValid proves mapping pointers, not hardware power", "LO/HI are separate 32-bit writes"]}
        },
        {
            "id": "periodic-safe-page", "function": "Gen11::v71EmrEnforcer", "range": [11402, 11413],
            "purpose": "Re-enforce persistent safety mapping every 50 ms",
            "callers": [{"kind": "thread_call allocation", "source_lines": [7545, 7550, 11427, 11431]}],
            "current_gate": {"classification": "permitted-conditional-on-started-chain-and-dummy-page", "condition": "spoof start schedules chain; body if(v116DummyPhys)", "evidence_lines": [7527, 7545, 11402], "runtime_executed_proven": False},
            "transaction": {"kind": "persistent-safe-map-repair", "save": [], "temporary_maps": [], "restore": [], "install": [11407, 11408], "flush": [11409], "comparison_reads": [11404], "aperture_access": "none", "normal_return_restores_previous_mapping": False},
            "ownership": "global safe dummy page; does not distinguish a deliberate temporary borrower from an unexpected PTE change",
            "synchronization": {"explicit_GGTT_lock": None, "caller_lock_context": "thread_call context; arbitrary external lock dependencies not ruled out", "commands_quiesced": "not required or checked in this body; task is intended to run while GPU operates", "notes": ["Only LO is compared; HI is not independently validated before deciding no change", "Can overwrite another custom borrower's temporary mapping if its LO differs from wantLo", "Observed interleaving is not established; the source permits no shared exclusion"]}
        },
        {
            "id": "lrca-repair-copy", "function": "Gen11::xeLrcaRepair", "range": [7955, 7977],
            "purpose": "Borrow GGTT[0] to copy 96 dwords from RCS context page1 to submission slot 0x19 when headers require repair",
            "callers": [{"kind": "direct source call", "symbol": "Gen11::populateResetRegisterList", "source_lines": [8071]}, {"kind": "direct source call", "symbol": "Gen11::startGraphicsEngine", "source_lines": [8679], "note": "after original startGraphicsEngine returned"}],
            "current_gate": {"classification": "permitted-conditional-on-existing-RCS-context-and-valid-PTEs", "condition": "!isRealTGL && lastRCSCtx && lrcaGpuVa && aperture>=4K && slot/ctx PTE present", "evidence_lines": [7934, 7942, 7944, 7947, 7952], "runtime_executed_proven": False},
            "transaction": {"kind": "temporary-aperture-borrow", "save": [7955, 7956], "temporary_maps": [{"target": "context page1", "write": [7959, 7960], "flush": 7961, "CPU_action": "read ap[0..95] into stack buffer"}, {"target": "submission slot page 0x19", "write": [7964, 7965], "flush": 7966, "CPU_action": "check ap[1], conditionally overwrite ap[0..95]"}], "restore": [7975, 7976], "flush": [7977], "aperture_access": "CPU read and conditional write", "normal_return_restores_previous_mapping": True},
            "ownership": "uses raw lastRCSCtx set by withOptions; saves whatever PTE happens to be visible; restoring saved value is not proof that value was the safe mapping",
            "synchronization": {"explicit_GGTT_lock": None, "caller_lock_context": "native reset/start lock context requires precise audit; no common lock in helper", "commands_quiesced": "not tested in helper; call after native start return is not proof that GPU has not submitted commands", "notes": ["wbinvd before borrow and sfence after copy are cache/order operations, not mutual exclusion", "No early source return occurs between first temporary write and restoration; panic or concurrent remap remains unhandled"]}
        },
        {
            "id": "context-init-page1", "function": "Gen11::IGHardwareContextinitWithOptions", "range": [8968, 9019],
            "purpose": "Borrow GGTT[0] to inspect and conditionally repair newly initialized RCS LRCA page1",
            "callers": [{"kind": "native symbol route", "symbol": "IGHardwareContext::initWithOptions", "source_lines": [3125, 3179]}, {"kind": "original-call-first wrapper", "source_lines": [8940, 8941]}],
            "current_gate": {"classification": "permitted-on-successful-RCS-context-init", "condition": "!isRealTGL && original_ret && engType==0 && nonzero LRCA && valid page1 PTE && aperture>=4K", "evidence_lines": [8944, 8946, 8951, 8962], "runtime_executed_proven": False},
            "transaction": {"kind": "temporary-aperture-borrow", "save": [8968, 8969], "temporary_maps": [{"target": "context page1", "write": [8970, 8971], "flush": 8972, "CPU_action": "read ap[]; if DW1==0x00ffffff, zero/write Gen12 ring-LRI and marker dwords"}], "restore": [9017, 9018], "flush": [9019], "aperture_access": "CPU read and conditional write", "normal_return_restores_previous_mapping": True},
            "ownership": "native context pointer passed to wrapper; page PTE copied from context GGTT page; previous GGTT[0] PTE is stored in unprotected local pair",
            "synchronization": {"explicit_GGTT_lock": None, "caller_lock_context": "native context initialization locks and concurrency not established", "commands_quiesced": "RCS context construction is not whole-GPU idle proof", "notes": ["No current boot flag disables this repair independently", "LRI repair is conditional, but mapping borrow happens even when header already valid", "IOLog/SYSLOG execute while temporary mapping is installed; avoid proposing a spinlock around entire current body"]}
        },
        {
            "id": "context-withOptions-copy", "function": "Gen11::IGHardwareContextwithOptions", "range": [9087, 9130],
            "purpose": "Borrow GGTT[0] first for actual RCS context page1 then slot 0x19, copying valid LRI image if slot is invalid",
            "callers": [{"kind": "native symbol route", "symbol": "IGHardwareContext::withOptions", "source_lines": [3121, 3179]}, {"kind": "original-call-first wrapper", "source_lines": [9031, 9032]}],
            "current_gate": {"classification": "permitted-on-successful-RCS-withOptions", "condition": "!isRealTGL && ctx && engType==0 && nonzero LRCA && aperture>=4K && slot/ctx PTE present", "evidence_lines": [9034, 9069, 9070, 9077, 9082], "runtime_executed_proven": False},
            "transaction": {"kind": "temporary-aperture-borrow", "save": [9087, 9088], "temporary_maps": [{"target": "context page1", "write": [9092, 9093], "flush": 9094, "CPU_action": "read ap[0..95] into stack buffer"}, {"target": "submission slot page 0x19", "write": [9103, 9104], "flush": 9105, "CPU_action": "check ap[1], conditionally copy stack image into ap[]"}], "restore": [9128, 9129], "flush": [9130], "aperture_access": "CPU read and conditional write", "normal_return_restores_previous_mapping": True},
            "ownership": "sets raw lastRCSCtx for later helper; retained ownership of that pointer is not established; v508Count only limits diagnostics, not repair/borrowing",
            "synchronization": {"explicit_GGTT_lock": None, "caller_lock_context": "native context allocation locks/concurrency unknown", "commands_quiesced": "not tested; no verified submission fence", "notes": ["May nest with initWithOptions native construction path; exact call nesting and native locking must be verified", "Logging and aperture copy occur inside unprotected borrow window", "Normal-path restore does not prevent saving another borrower's temporary mapping"]}
        },
        {
            "id": "forcewake-ring-diagnostic", "function": "Gen11::forceWake", "range": [11958, 11974],
            "purpose": "Temporarily map preamble RING_START page to inspect already executed commands",
            "callers": [{"kind": "native ForceWake route", "source_lines": [3298, 3300]}, {"kind": "local/header bridge", "source_lines": [661, 675, 1208, 1265, 11749, 11796, 11836], "header_lines": [2042], "note": "callers can enter forceWake, but current hcQuiet prevents diagnostic block"}],
            "current_gate": {"classification": "disabled-under-current-archived-args", "condition": "!hcQuiet && !hangcheckDumped && fwCallCount==15, but -ngreenxefix sets hcQuiet=1", "evidence_lines": [11851, 11852, 11853], "runtime_executed_proven": False},
            "transaction": {"kind": "temporary-aperture-borrow", "save": [11958, 11959], "temporary_maps": [{"target": "RING_START page", "write": [11960, 11961], "flush": 11962, "CPU_action": "read ap[] for diagnostics"}], "restore": [11972, 11973], "flush": [11974], "aperture_access": "CPU read only", "normal_return_restores_previous_mapping": True},
            "ownership": "diagnostic uses global aperture and temporary local PTE pair",
            "synchronization": {"explicit_GGTT_lock": None, "caller_lock_context": "forceWake may be called from IRQ/native locks; later gFwLock acquisition at 12225 does not protect this earlier block", "commands_quiesced": "not proved; call-count==15 does not prove hang or idle", "notes": ["Inactive now; do not attribute current failure to this block"]}
        },
        {
            "id": "forcewake-LRCA-diagnostic", "function": "Gen11::forceWake", "range": [11995, 12016],
            "purpose": "Temporarily map LRCA page0 then page1 for diagnostic dump",
            "callers": [{"kind": "same forceWake native/header callers as ring diagnostic"}],
            "current_gate": {"classification": "disabled-under-current-archived-args", "condition": "same outer !hcQuiet diagnostic guard, additionally LRCA address and both PTEs present", "evidence_lines": [11852, 11853, 11981, 11991], "runtime_executed_proven": False},
            "transaction": {"kind": "temporary-aperture-borrow", "save": [11995, 11996], "temporary_maps": [{"target": "LRCA page0", "write": [11998, 11999], "flush": 12000, "CPU_action": "read ap[]"}, {"target": "LRCA page1", "write": [12006, 12007], "flush": 12008, "CPU_action": "read ap[]"}], "restore": [12014, 12015], "flush": [12016], "aperture_access": "CPU read only", "normal_return_restores_previous_mapping": True},
            "ownership": "global aperture, local save pair",
            "synchronization": {"explicit_GGTT_lock": None, "caller_lock_context": "same as forcewake-ring-diagnostic", "commands_quiesced": "source comment 'GPU is hung' is not supported by an actual hung/idle gate here", "notes": ["Inactive under current xefix; comment is not proof of safe mapping replacement"]}
        },
        {
            "id": "forcewake-stamp-diagnostic", "function": "Gen11::forceWake", "range": [12035, 12069],
            "purpose": "Temporarily map PIPE_CONTROL stamp target pages 0x40000 and 0x40001 for diagnostic read",
            "callers": [{"kind": "same forceWake native/header callers as ring diagnostic"}],
            "current_gate": {"classification": "disabled-under-current-archived-args", "condition": "same !hcQuiet diagnostic guard; each target map additionally requires target PTE present", "evidence_lines": [11852, 11853, 12043, 12057], "runtime_executed_proven": False},
            "transaction": {"kind": "temporary-aperture-borrow", "save": [12035, 12036], "temporary_maps": [{"target": "stamp PC1 page 0x40000", "write": [12045, 12046], "flush": 12047, "CPU_action": "read ap[]"}, {"target": "stamp PC2 page 0x40001", "write": [12059, 12060], "flush": 12061, "CPU_action": "read ap[0x7e..0x81]"}], "restore": [12067, 12068], "flush": [12069], "aperture_access": "CPU read only", "normal_return_restores_previous_mapping": True},
            "ownership": "global aperture, local save pair; restore executes even if no target PTE qualified",
            "synchronization": {"explicit_GGTT_lock": None, "caller_lock_context": "same as forcewake-ring-diagnostic", "commands_quiesced": "not proved", "notes": ["Inactive now; if ever enabled must join same transaction owner, not merely rely on gFwLock"]}
        },
        {
            "id": "forcewake-zero-read-diagnostic", "function": "Gen11::forceWake", "range": [12124, 12125],
            "purpose": "Read GGTT[0] PTE for diagnostics; no local PTE writes",
            "callers": [{"kind": "same forceWake native/header callers as ring diagnostic"}],
            "current_gate": {"classification": "disabled-under-current-archived-args", "condition": "same !hcQuiet outer diagnostic guard", "evidence_lines": [11852, 11853], "runtime_executed_proven": False},
            "transaction": {"kind": "read-only", "save": [], "temporary_maps": [], "restore": [], "flush": [], "aperture_access": "none", "normal_return_restores_previous_mapping": False},
            "ownership": "read only; no custom writer ownership",
            "synchronization": {"explicit_GGTT_lock": None, "caller_lock_context": "not reviewed beyond disabled outer gate", "commands_quiesced": "not applicable to local writer", "notes": []}
        },
        {
            "id": "v99-variable-range-remap", "function": "Gen11::raWriteRegister32", "range": [5815, 5822],
            "purpose": "Copy 4000 source PTEs into display buffer slot; slot0/base+i includes page0 at i=0",
            "callers": [{"kind": "native register write route", "symbol": "AppleIntelRegisterAccessManager::WriteRegister32", "source_lines": [2241, 2242]}, {"kind": "direct source wrapper", "symbol": "Gen11::raWriteRegister32b", "source_lines": [5478], "note": "precise installed route/caller locks require separate native audit"}],
            "current_gate": {"classification": "disabled-under-current-archived-args", "condition": "v99Arg = (-ngreenv99g || !-ngreenxefix); current xefix present and v99g absent", "evidence_lines": [5758, 5759, 5765], "runtime_executed_proven": False},
            "transaction": {"kind": "persistent-range-remap-including-zero", "save": [], "temporary_maps": [], "restore": [], "install": [5818, 5819], "flush": [5822], "aperture_access": "mapping update for display scanout, no local aperture CPU copy in range", "normal_return_restores_previous_mapping": False},
            "ownership": "static slotPages/slotCount state; updates up to 4000 entries, no previous-PTE restore",
            "synchronization": {"explicit_GGTT_lock": None, "caller_lock_context": "native register writer context not established", "commands_quiesced": "not proved; per-flip path when enabled", "notes": ["Do not miss potential page0 writer because macro argument is base+i rather than literal0", "Inactive currently; enabling v99g invalidates narrow ownership analysis"]}
        }
    ]
    macro_re = re.compile(r"\b(readReg32|writeReg32)\s*\(\s*(GGTT_PTE_(?:LO|HI))\s*\(")
    accesses = []
    for m in macro_re.finditer(code):
        outer = code.find("(", m.start())
        outer_end = lex["matching"](code, outer)
        macro_start = code.find("(", m.start(2))
        macro_end = lex["matching"](code, macro_start)
        page = source[macro_start + 1:macro_end].strip()
        line = lex["lineno"](source, m.start())
        fn = next((p for p in spans if p["body_start"] <= m.start() <= p["end"]), None)
        if not fn:
            raise ValueError(f"unresolved function at {line}")
        literal_zero = page == "0"
        matching_owners = [g for g in owners if g["range"][0] <= line <= g["range"][1]]
        if literal_zero or m.group(1) == "writeReg32":
            if len(matching_owners) != 1:
                raise ValueError(f"unassigned zero access or writer at {line}")
            group = matching_owners[0]
            if group["function"] != fn["name"]:
                raise ValueError(f"enclosing function annotation mismatch at {line}: {fn['name']}")
        else:
            group = None
        accesses.append({"line": line, "operation": "write" if m.group(1).startswith("write") else "read",
                         "half": m.group(2).rsplit("_", 1)[1], "page_expression": page,
                         "literal_page_zero": literal_zero, "function": fn["name"],
                         "owner_id": group["id"] if group else None,
                         "expression": source[m.start():outer_end + 1]})
    for g in owners:
        p = by_name[g["function"]]
        g["function_source"] = {k: p[k] for k in ("name", "line_start", "line_end", "sha256")}
        g["sites"] = [a for a in accesses if a["owner_id"] == g["id"]]
        g["actual_sleep_execution_proven"] = False
    explicit = [a for a in accesses if a["literal_page_zero"]]
    writes = [a for a in explicit if a["operation"] == "write"]
    if len(accesses) != 105 or len(explicit) != 53 or len(writes) != 36:
        raise ValueError("GGTT access surface differs from reviewed B366")
    return {
        "schema": "B366-custom-GGTT-zero-owners-v1", "scope": "Source-level custom GGTT macro accesses and reviewed ownership windows; not native GTT writer or runtime concurrency coverage",
        "inputs": {"source": str(SOURCE), "source_sha256": sha(raw), "snapshot": str(lex["SNAPSHOT"]),
                   "snapshot_sha256": sha(snapshot_raw), "snapshot_boot_uuid": snapshot["boot"], "boot_args": snapshot["args"],
                   "supporting_sources": [{"path": str(p), "sha256": sha(p.read_bytes())} for p in (header, green_header, green_cpp)],
                   "is_live_snapshot": False},
        "summary": {"all_GGTT_macro_accesses": len(accesses), "explicit_zero_accesses": len(explicit),
                    "explicit_zero_reads": len(explicit) - len(writes), "explicit_zero_writes": len(writes),
                    "explicit_zero_functions": len({a["function"] for a in explicit}),
                    "variable_page_write_sites": len([a for a in accesses if a["operation"] == "write" and not a["literal_page_zero"]]),
                    "reviewed_groups": len(owners), "common_custom_GGTT_transaction_lock_present": False,
                    "runtime_race_or_sleep_cause_proven": False, "native_writer_coverage_complete": False},
        "owners": owners, "all_macro_accesses": accesses,
        "facts": [
            "Six source functions contain literal GGTT_PTE_LO/HI(0) accesses. All 53 accesses and both variable-range writer sites are assigned to reviewed owners.",
            "Current xefix suppresses all forceWake GGTT-zero diagnostic mappings via hcQuiet. Function entry activity does not imply diagnostic mapping activity.",
            "Current xefix with no v99g suppresses variable-range V99 remap, including possible page0 writes.",
            "Source-permitted current temporary borrowers are xeLrcaRepair, initWithOptions and withOptions. They restore saved LO/HI on normal source paths, without a common GGTT transaction owner.",
            "No explicit shared lock spans save -> temporary LO/HI writes -> flush -> aperture operations -> restore -> flush across these custom callers and the v71 enforcer.",
            "wbinvd, sfence and TLB flush establish neither mutual exclusion nor whole-GPU command quiescence. No source comment is accepted as proof that GPU commands are stopped.",
            "setApertureIfNecessary maps BAR2 and caches shared aperturePtr/apertureLen; it does not allocate a private scratch aperture or serialize GGTT0 borrowing.",
        ],
        "integration_consequences": [
            "Any future common owner must cover complete high-level borrow transactions, plus persistent safe-map install/enforcement, rather than lock each writeReg32 independently.",
            "A low-level writeReg32 hook would not by itself protect save/read/restore semantics, CPU aperture access or native GTT writers; generic register hooks cannot be claimed complete.",
            "Adding one sleepable lock or spinlock around current bodies is not yet qualified: native caller lock order/IRQ context, logging/allocation while borrowed, and GPU submission concurrency remain to be established.",
            "Moving temporary CPU copies to a separately qualified mapping could remove GGTT0 borrowing, but physical-page ownership/cache/power prerequisites are not established here and no such change is implemented.",
            "The PM coordinator must close/drain all applicable custom ownership transactions while preserving GGTT safety before native GPU commands. Pausing v71 alone does not meet this condition.",
        ],
        "unknowns": [
            "Actual route hits and temporary transactions at the failed sleep are not recorded; enabled-source classification is not runtime proof.",
            "Native driver writes to GGTT0 and native GTT lock protocol are outside this source-level macro inventory.",
            "Native locks held by init/withOptions, reset-register-list and startGraphicsEngine callers; complete +0x88/IRQ/workloop ordering.",
            "Whether command submission is quiesced throughout each borrowing window, and the exact boundary before first submission during restoration.",
            "lastRCSCtx retain/clear lifetime and aperture/dummy-buffer teardown ownership.",
            "Read-only symbolic page expressions can evaluate to0; all are listed, but only literal0 and variable writer semantics are manually path-reviewed.",
            "No power action, EFI change, source repair, live GPU access or installation was performed by this collection.",
        ]
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    data = generate()
    text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    path = HERE / "custom-writers.json"
    if args.check:
        if path.read_text() != text:
            raise ValueError("saved custom-writers.json differs from reproducible collection")
    else:
        path.write_text(text)
    print(json.dumps({"passed": True, "mode": "check" if args.check else "generate", **data["summary"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()

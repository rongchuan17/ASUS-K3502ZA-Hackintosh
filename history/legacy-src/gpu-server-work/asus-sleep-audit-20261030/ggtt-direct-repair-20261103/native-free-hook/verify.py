#!/usr/bin/env python3
"""Exact-image free-entry relocation and lifecycle audit. Analysis only."""
from pathlib import Path
import hashlib
import json
import re
import runpy
import subprocess

OUT = Path(__file__).resolve().parent
AUDIT = OUT.parents[1]
WORK = AUDIT.parent
Image = runpy.run_path(str(AUDIT / "aux-vdd-contract-audit-20261102/macho_read.py"))["Image"]
image = Image(WORK / "asus-upgrade-20261029/backup/Library/Extensions/AppleIntelTGLGraphics.kext/Contents/MacOS/AppleIntelTGLGraphics",
              "BA3AA1C0-FE6B-33B3-9D85-73F848394E3D")
assert hashlib.sha256(image.data).hexdigest() == "1b2f5aa3131f9b909fe984877e41d5ebcdb2837572b45e1e901a72a6271515a2"
ENTRY = 0x7c5d8
END = ENTRY + 16
SYMBOL = "__ZN17IGHardwareContext4freeEv"
PREFIX = "554889e553504889fb488b47404885c0"
assert image.read(ENTRY, 16).hex() == PREFIX

asm = subprocess.check_output(["xcrun", "otool", "-tvV", str(image.path)], text=True)
nm = subprocess.check_output(["xcrun", "nm", "-nm", str(image.path)], text=True)
symbols = {}
for line in nm.splitlines():
    m = re.match(r"^([0-9a-fA-F]{16})\s+.*?\s(\S+)$", line)
    if m:
        symbols[m.group(2)] = int(m.group(1), 16)
assert symbols[SYMBOL] == ENTRY

instructions = []
label = None
for line in asm.splitlines():
    if line.endswith(":") and not line[:1].isdigit():
        label = line[:-1]
    m = re.match(r"^([0-9a-fA-F]{16})\s+([A-Za-z_.][\w.]*)\s*(.*?)\s*$", line)
    if m:
        instructions.append({"address": int(m.group(1), 16), "mnemonic": m.group(2),
                             "operands": m.group(3), "function": label})

prefix_instructions = [x for x in instructions if ENTRY <= x["address"] < END]
expected = [(0, "55"), (1, "4889e5"), (4, "53"), (5, "50"),
            (6, "4889fb"), (9, "488b4740"), (13, "4885c0")]
assert [x["address"] - ENTRY for x in prefix_instructions] == [x[0] for x in expected]
for instruction, (offset, expected_bytes) in zip(prefix_instructions, expected):
    assert image.read(ENTRY + offset, len(bytes.fromhex(expected_bytes))).hex() == expected_bytes
    assert "%rip" not in instruction["operands"]
    assert not re.match(r"^(j|call|loop|ret)", instruction["mnemonic"])
    instruction["bytes"] = expected_bytes
    instruction["length"] = len(bytes.fromhex(expected_bytes))
assert sum(x["length"] for x in prefix_instructions) == 16
assert next(x for x in instructions if x["address"] == END)["mnemonic"] == "je"

direct_edges = []
unresolved_direct_edges = []
indirect_transfers = 0
for insn in instructions:
    if not re.match(r"^(j\w*|call\w*|loop\w*)$", insn["mnemonic"]):
        continue
    operand = insn["operands"].split("##", 1)[0].strip()
    if operand.startswith("*"):
        indirect_transfers += 1
        continue
    token = operand.split()[0] if operand else ""
    if token.startswith("0x"):
        target = int(token, 16)
    elif token in symbols:
        target = symbols[token]
    else:
        unresolved_direct_edges.append({"address": hex(insn["address"]), "operand": operand})
        continue
    if ENTRY <= target < END:
        direct_edges.append({"site": hex(insn["address"]), "target": hex(target),
                             "mnemonic": insn["mnemonic"], "function": insn["function"]})
interior_edges = [e for e in direct_edges if ENTRY < int(e["target"], 16) < END]
assert not interior_edges
interior_symbols = [{"name": name, "address": hex(address)} for name, address in symbols.items()
                    if ENTRY < address < END]
assert not interior_symbols

checks = []
def exact(address, expected, meaning):
    assert image.read(address, len(bytes.fromhex(expected))).hex() == expected
    checks.append({"address": hex(address), "bytes": expected, "meaning": meaning, "passed": True})

exact(0x7bb71, "49898598000000", "Native init stores the newly owned IGSharedMappedBuffer in context+0x98")
exact(0x7c690, "488bb398000000", "Original free first loads context+0x98 only after earlier list/ring/channel cleanup")
exact(0x7c6bf, "488b064889f7ff5028", "Original free invokes buffer release via vslot0x28 at 0x7c6c5")
exact(0x7c6c8, "48c7839800000000000000", "Original free then clears context+0x98")
exact(0x10ae9, "48837f3800", "Shared-buffer free checks CPU mapping existence")
exact(0x10b07, "48c7433800000000", "Shared-buffer free clears CPU VA after native unlock path")

start = asm.index(SYMBOL + ":")
end = asm.index("\n__ZNK17IGHardwareContext5checkEv:", start)
(OUT / "native-free.asm").write_text(asm[start:end] + "\n")

result = {
    "passed": True,
    "image": {"path": str(image.path), "uuid": image.uuid, "sha256": hashlib.sha256(image.data).hexdigest()},
    "symbol": SYMBOL, "entry": hex(ENTRY), "relocated_window": [hex(ENTRY), hex(END)],
    "window_is_half_open": True, "prefix": PREFIX,
    "whole_instruction_count": 7, "whole_instruction_bytes": 16,
    "instructions": prefix_instructions, "contains_RIP_relative_operand": False,
    "contains_relative_control_transfer": False,
    "first_unrelocated_instruction": {"address": hex(END), "mnemonic": "je", "target": "0x7c5f8"},
    "direct_edges_into_window": direct_edges, "direct_edges_into_interior": interior_edges,
    "symbol_definitions_inside_window": interior_symbols,
    "decoded_instructions_scanned": len(instructions), "indirect_control_transfers_not_solved": indirect_transfers,
    "unresolved_direct_operands": unresolved_direct_edges,
    "scan_limits": ["Scan covers the exact native image's otool-decoded __text and its symbol table, not every possible dynamically computed target or other loaded images.",
                    "No known direct edge enters the interior. This is not a universal proof against computed jumps, malicious rewriting, or future image changes.",
                    "Seven decoded instructions span the maximum 16-byte prefix. For that relocation the final test flags must survive the return jump to native je at 0x7c5e8.",
                    "Auto routing in the actual baseline Lilu may relocate 5, 6, or 16 whole bytes for 5-, 6-, or 14-byte jump forms; see router-verification.json. Return must preserve registers/flags; this script does not execute a kernel hook."],
    "lifecycle_checks": checks,
    "lifecycle_conclusions": [
        "At wrapper entry original free has not run. The native context still holds the buffer reference stored at +0x98, if non-null under native invariants.",
        "Clearing the matching cached (buffer, context-key) reference before original free releases that extra reference while native owner reference still exists; it should not be the last reference under those invariants.",
        "The wrapper must never retain the context being freed, wait for itself, or hold the cache spinlock across object release or original free.",
        "The wrapper should load buffer before clearIf, avoid later context field access, and call the original free exactly once regardless of opt-in/profile status once the hook is installed.",
        "Existing buffer leases keep CPU mapping storage alive after native context free, but clearIf does not drain those leases. Old in-flight repair can still complete using old image unless separate native/copy synchronization prevents it.",
        "SMB retain protects its CPU object/map lifetime; it does not authorize BAR2 hardware access, prove PM readiness, or establish logical context freshness.",
        "Original free can perform transferOwnership(buffer,2) before releasing it. Candidate must keep its explicit native ownership-transfer exclusion or separately prove this path's interaction with existing leases.",
    ],
    "installed_hook_qualified": False, "power_actions": [], "EFI_writes": [], "main_source_changes": []
}
(OUT / "verification.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
print(json.dumps({"passed": True, "prefix_instructions": 7, "prefix_bytes": 16,
                  "direct_interior_edges": len(interior_edges), "interior_symbols": len(interior_symbols),
                  "native_lifecycle_checks": len(checks), "decoded_instructions_scanned": len(instructions)}, ensure_ascii=False))

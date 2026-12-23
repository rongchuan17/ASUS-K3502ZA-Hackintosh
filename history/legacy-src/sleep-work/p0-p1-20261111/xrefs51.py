#!/usr/bin/env python3
"""xrefs51.py — byte-pattern xref scanner for the IT5571 128 KiB firmware image.

Scans for MCS-51 absolute transfer / DPTR-load patterns targeting the
addresses under investigation, and for MOV DPTR,#addr accesses to key XRAM
registers.  Pure byte search; every hit must be disassembled in context
(disasm51_ite.py) before being accepted as a real reference.

Usage: python3 -B xrefs51.py ec-fw-ite.bin [targets...]
Default targets are the P1 0x8B callchain set.
"""
import sys
from collections import defaultdict

BANKS = [
    (0x00000, 0x07FFF, "common"),
    (0x08000, 0x0FFFF, "bank0"),
    (0x10000, 0x17FFF, "bank1"),
    (0x18000, 0x1FFFF, "bank2"),
]

def bank_of(off):
    for lo, hi, name in BANKS:
        if lo <= off <= hi:
            return name
    return "?"

def find_all(data, pat):
    hits = []
    start = 0
    while True:
        i = data.find(pat, start)
        if i < 0:
            return hits
        hits.append(i)
        start = i + 1

def main():
    path = sys.argv[1]
    data = open(path, "rb").read()
    assert len(data) == 0x20000, f"unexpected size {len(data)}"

    # targets of interest (CPU PC, low byte first in opcode operand)
    targets = {
        # P1 core chain
        0xD6CE: "0xD6CE cmd-param store + dispatch",
        0x6306: "0x6306 trampoline to 0xD6CE",
        0x626B: "0x626B sibling trampoline",
        0x6301: "0x6301 sibling trampoline",
        0x5C26: "0x5C26 1510/1514 producer",
        0x5C9B: "0x5C9B call site",
        0x6CFA: "0x6CFA inline-table dispatcher",
        0xD8E2: "0xD8E2 selector-0x8B handler",
        0xD906: "0xD906 selector-0x8C handler",
        0xD6FD: "0xD6FD dispatch call",
        0x6200: "0x6200 bank trampoline group",
        # lock-down helpers
        0xD26F: "0xD26F 0946==6C anchor",
        0xFD38: "0xFD38 0946==6C anchor",
    }

    print("# LCALL 12 hi lo / LJMP 02 hi lo / MOV DPTR,#addr 90 hi lo")
    for tgt, label in sorted(targets.items()):
        hi, lo = (tgt >> 8) & 0xFF, tgt & 0xFF
        for op in (b"\x12", b"\x02", b"\x90"):
            for off in find_all(data, op + bytes([hi, lo])):
                print(f"  {op.hex()} {tgt:04X} @file {off:05X} ({bank_of(off)})  {label}")

    print()
    print("# XRAM scratch / mailbox register accesses (MOV DPTR,#addr)")
    regs = {
        0x0E64: "0x0E64 mailbox byte0",
        0x0E65: "0x0E65 mailbox byte1",
        0x0E66: "0x0E66 mailbox byte2",
        0x0E68: "0x0E68 table-lookup result",
        0x0E69: "0x0E69",
        0x1510: "0x1510 host-channel status",
        0x1514: "0x1514 host-channel data",
        0x0132: "0x0132",
        0x0134: "0x0134 selector table base",
        0x0136: "0x0136",
        0x013C: "0x013C",
        0x013D: "0x013D",
        0x04F1: "0x04F1 power state",
        0x04F2: "0x04F2 pending request",
        0x04F6: "0x04F6 last reason",
        0x0946: "0x0946 channel-select anchor",
        0x1120: "0x1120 status/control",
        0x3202: "0x3202 eSPI VW Index2",
    }
    for reg, label in sorted(regs.items()):
        hi, lo = (reg >> 8) & 0xFF, reg & 0xFF
        pat = b"\x90" + bytes([hi, lo])
        offs = find_all(data, pat)
        for off in offs:
            print(f"  90 {reg:04X} @file {off:05X} ({bank_of(off)})  {label}")
        if not offs:
            print(f"  90 {reg:04X}  (no hits)  {label}")

    print()
    print("# inline table after 0xD6FD (hex)")
    table = data[0xD700:0xD740]
    for i in range(0, len(table), 8):
        chunk = table[i:i+8]
        print(f"  0x{0xD700+i:05X}: " + " ".join(f"{b:02x}" for b in chunk))

if __name__ == "__main__":
    main()

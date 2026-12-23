#!/usr/bin/env python3
"""disasm_pe32.py — 反汇编 PE32 指定 RVA 范围，用 RVA 作 base（call/jmp 目标为真实 RVA）。"""
import struct, sys
from capstone import Cs, CS_ARCH_X86, CS_MODE_64

def load_sections(data):
    e_lfanew = struct.unpack_from('<I', data, 0x3C)[0]
    coff = e_lfanew + 4
    num = struct.unpack_from('<H', data, coff + 2)[0]
    opt_size = struct.unpack_from('<H', data, coff + 16)[0]
    sect = coff + 20 + opt_size
    out = []
    for i in range(num):
        s = sect + i * 40
        name = data[s:s+8].rstrip(b'\x00').decode('ascii', 'ignore')
        vsize = struct.unpack_from('<I', data, s + 8)[0]
        vaddr = struct.unpack_from('<I', data, s + 12)[0]
        rawsize = struct.unpack_from('<I', data, s + 16)[0]
        rawptr = struct.unpack_from('<I', data, s + 20)[0]
        out.append((name, vaddr, vsize, rawptr, rawsize))
    return out

def disasm(data, rva, count, label):
    sections = load_sections(data)
    off, name = None, None
    for n, vaddr, vsize, rawptr, rawsize in sections:
        if vaddr <= rva < vaddr + max(vsize, rawsize):
            off = rawptr + (rva - vaddr); name = n
    if off is None:
        print(f"{label}: RVA 0x{rva:X} 不在任何 section"); return
    print(f"=== {label} (RVA 0x{rva:X}, {name}) ===")
    md = Cs(CS_ARCH_X86, CS_MODE_64)
    code = data[off:off+count]
    for ins in md.disasm(code, rva):   # base = rva
        print(f"  {ins.address:05X}: {ins.mnemonic:8} {ins.op_str}")

def main():
    path, rva, count = sys.argv[1], int(sys.argv[2], 16), int(sys.argv[3], 16)
    data = open(path, 'rb').read()
    disasm(data, rva, count, path)

if __name__ == '__main__':
    main()

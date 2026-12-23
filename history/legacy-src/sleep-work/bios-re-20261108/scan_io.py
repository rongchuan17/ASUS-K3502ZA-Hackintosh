#!/usr/bin/env python3
"""scan_io.py — 反汇编整个 PE32，列出所有 in/out 指令 + 引用的 GUID。"""
import struct, sys
from capstone import Cs, CS_ARCH_X86, CS_MODE_64
from capstone.x86 import X86_OP_IMM, X86_OP_MEM

def load_sections(data):
    e_lfanew = struct.unpack_from('<I', data, 0x3C)[0]
    coff = e_lfanew + 4
    num = struct.unpack_from('<H', data, coff + 2)[0]
    opt_size = struct.unpack_from('<H', data, coff + 16)[0]
    sect = coff + 20 + opt_size
    sections = []
    for i in range(num):
        s = sect + i * 40
        name = data[s:s+8].rstrip(b'\x00').decode('ascii','ignore')
        vsize = struct.unpack_from('<I', data, s+8)[0]
        vaddr = struct.unpack_from('<I', data, s+12)[0]
        rawsize = struct.unpack_from('<I', data, s+16)[0]
        rawptr = struct.unpack_from('<I', data, s+20)[0]
        sections.append((name, vaddr, vsize, rawptr, rawsize))
    return sections

def rva_to_off(sections, rva):
    for name, vaddr, vsize, rawptr, rawsize in sections:
        if vaddr <= rva < vaddr + max(vsize, rawsize):
            return rawptr + (rva - vaddr), name
    return None, None

def scan(data):
    sections = load_sections(data)
    md = Cs(CS_ARCH_X86, CS_MODE_64)
    # 反汇编所有 executable section (.text)
    for name, vaddr, vsize, rawptr, rawsize in sections:
        if name != '.text':
            continue
        code = data[rawptr:rawptr+rawsize]
        for ins in md.disasm(code, 0):
            rva = vaddr + ins.address
            if ins.mnemonic in ('out', 'in'):
                print(f"  {rva:05X}: {ins.mnemonic} {ins.op_str}")
            # LocateProtocol 的 GUID 通过 lea rcx, [rip+...] 传入
            # 这里只列 out/in，GUID 单独处理

def main():
    for fn in sys.argv[1:]:
        data = open(fn, 'rb').read()
        print(f"=== {fn} 的 in/out 指令 ===")
        scan(data)
        print()

if __name__ == '__main__':
    main()

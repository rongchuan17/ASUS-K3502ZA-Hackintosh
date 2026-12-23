#!/usr/bin/env python3
"""fulldisasm.py — 反汇编 .text 段全文，用正确的 RVA 作为 base，使 call/jmp 目标显示为 RVA。"""
import struct, sys
from capstone import Cs, CS_ARCH_X86, CS_MODE_64

def load_text(data):
    e_lfanew = struct.unpack_from('<I', data, 0x3C)[0]
    coff = e_lfanew + 4
    num = struct.unpack_from('<H', data, coff + 2)[0]
    opt_size = struct.unpack_from('<H', data, coff + 16)[0]
    sect = coff + 20 + opt_size
    for i in range(num):
        s = sect + i * 40
        name = data[s:s+8].rstrip(b'\x00').decode('ascii','ignore')
        if name == '.text':
            vaddr = struct.unpack_from('<I', data, s+12)[0]
            rawsize = struct.unpack_from('<I', data, s+16)[0]
            rawptr = struct.unpack_from('<I', data, s+20)[0]
            return vaddr, data[rawptr:rawptr+rawsize]
    return 0, b''

def main():
    fn = sys.argv[1]
    data = open(fn, 'rb').read()
    vaddr, code = load_text(data)
    md = Cs(CS_ARCH_X86, CS_MODE_64)
    for ins in md.disasm(code, vaddr):  # base = vaddr，使目标为 RVA
        print(f"{ins.address:05X}: {ins.mnemonic:8} {ins.op_str}")

if __name__ == '__main__':
    main()

#!/usr/bin/env python3
"""find_producer.py — 在所有含 6AFD2B77 的模块里，找 .text 引用该 GUID 的模块，判断 Install vs Locate。"""
import struct, glob
from capstone import Cs, CS_ARCH_X86, CS_MODE_64
from capstone.x86 import X86_OP_MEM, X86_REG_RIP

TARGET = bytes.fromhex('772bfd6ac198cd4aa6f98a9439de0fb1')

def load_sections(data):
    e = struct.unpack_from('<I', data, 0x3C)[0]; coff = e + 4
    num = struct.unpack_from('<H', data, coff+2)[0]; osz = struct.unpack_from('<H', data, coff+16)[0]
    sect = coff + 20 + osz; out = []
    for i in range(num):
        s = sect + i*40
        name = data[s:s+8].rstrip(b'\x00').decode('ascii','ignore')
        vs = struct.unpack_from('<I', data, s+8)[0]; va = struct.unpack_from('<I', data, s+12)[0]
        rs = struct.unpack_from('<I', data, s+16)[0]; rp = struct.unpack_from('<I', data, s+20)[0]
        out.append((name, va, vs, rp, rs))
    return out

def find_text_refs(data):
    """返回 .text 里所有 rip 相对引用目标 RVA 的集合。"""
    secs = load_sections(data)
    md = Cs(CS_ARCH_X86, CS_MODE_64); md.detail = True
    refs = {}
    for name, va, vs, rp, rs in secs:
        if name != '.text':
            continue
        code = data[rp:rp+rs]
        for ins in md.disasm(code, va):
            for op in ins.operands:
                if op.type == X86_OP_MEM and op.mem.base == X86_REG_RIP:
                    tgt = ins.address + ins.size + op.mem.disp
                    refs.setdefault(tgt, []).append((ins.address, ins.mnemonic, ins.op_str))
    return refs

import os
files = sorted(glob.glob('pe-*.bin'))
print(f"共 {len(files)} 个含目标 GUID 的模块 PE32\n")
for fn in files:
    data = open(fn, 'rb').read()
    guid_off = data.find(TARGET)
    if guid_off < 0:
        continue
    # 找 GUID 在哪个 section（映射到 RVA）
    secs = load_sections(data)
    guid_rva = None
    for name, va, vs, rp, rs in secs:
        if rp <= guid_off < rp + rs:
            guid_rva = va + (guid_off - rp)
    if guid_rva is None:
        continue
    refs = find_text_refs(data)
    # 是否有 .text 引用该 GUID RVA（或 ±16 以内，考虑 GUID 数组）
    hits = []
    for tgt in sorted(refs):
        if guid_rva - 32 <= tgt <= guid_rva + 32:
            hits.extend((t, m, o) for t, m, o in refs[tgt])
    if hits:
        print(f"{fn} (GUID@RVA 0x{guid_rva:X}): .text 引用 {len(hits)} 处")
        for t, m, o in hits[:6]:
            print(f"    0x{t:X}: {m} {o}")

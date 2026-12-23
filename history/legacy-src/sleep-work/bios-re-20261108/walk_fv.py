#!/usr/bin/env python3
"""walk_fv.py — 手写 FFS 走查器，把 FV 内偏移映射到 FirmwareFile。"""
import struct, sys

def guid_str(b):
    a = struct.unpack_from('<I', b, 0)[0]
    c = struct.unpack_from('<H', b, 4)[0]
    d = struct.unpack_from('<H', b, 6)[0]
    e = b[8:16].hex().upper()
    return f"{a:08X}-{c:04X}-{d:04X}-{e[:4]}-{e[4:]}"

def parse_fv(data, base, label, target_off, depth=0):
    # 读 FV header
    hdrlen = struct.unpack_from('<H', data, base + 0x30)[0]
    extoff = struct.unpack_from('<H', data, base + 0x34)[0]
    fvlen = struct.unpack_from('<Q', data, base + 0x20)[0]
    sig = data[base+0x28:base+0x2C]
    if sig != b'_FVH':
        return
    first = base + hdrlen
    if extoff:
        first = base + extoff
    print(f"{'  '*depth}[FV @0x{base:X} len=0x{fvlen:X} hdr=0x{hdrlen:X} ext=0x{extoff:X} firstfile=0x{first:X}]")
    off = first
    guard = 0
    while off < base + fvlen and guard < 2000:
        guard += 1
        # 8 字节对齐
        if off & 7:
            off = (off + 7) & ~7
        if off + 0x18 > base + fvlen:
            break
        # FFS header
        fname = guid_str(data[off:off+16])
        ftype = data[off+0x12]
        fsize = data[off+0x14] | (data[off+0x15] << 8) | (data[off+0x16] << 16)
        fstate = data[off+0x17]
        if fsize == 0 or fsize == 0xFFFFFF or fsize < 0x18:
            # 可能是 padding/垃圾
            off += 8
            continue
        hit = ' <<< 命中' if (off <= target_off < off + fsize) else ''
        print(f"{'  '*depth}  0x{off:X} type=0x{ftype:02X} size=0x{fsize:X} state=0x{fstate:02X} GUID={fname}{hit}")
        # 若命中且是嵌套 FV / 压缩，递归
        if hit and depth < 3:
            body = data[off+0x18 : off+fsize]
            # 找内嵌 _FVH
            for j in range(len(body)-4):
                if body[j:j+4] == b'_FVH' and j >= 0x28:
                    parse_fv(data, off+0x18 + (j-0x28), label, target_off, depth+1)
                    break
        off += fsize

def main():
    fn = sys.argv[1]
    target = int(sys.argv[2], 16) if len(sys.argv) > 2 else -1
    data = open(fn, 'rb').read()
    # 找所有顶层 _FVH
    off = 0
    while True:
        i = data.find(b'_FVH', off)
        if i < 0:
            break
        if i >= 0x28 and data[i-0x28:i-0x28+16] == b'\x00'*16:
            fvlen = struct.unpack_from('<Q', data, i-0x28+0x20)[0]
            if 0 < fvlen < 0x10000000:
                parse_fv(data, i-0x28, fn, target)
        off = i + 1

if __name__ == '__main__':
    main()

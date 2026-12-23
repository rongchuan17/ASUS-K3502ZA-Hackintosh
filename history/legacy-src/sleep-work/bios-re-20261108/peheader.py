#!/usr/bin/env python3
"""dump a PE32's header + section table from a raw offset in a file."""
import struct, sys

def parse(fn, mz_off):
    data = open(fn, 'rb').read()
    if data[mz_off:mz_off+2] != b'MZ':
        print(f"0x{mz_off:X} 不是 MZ")
        return
    e_lfanew = struct.unpack_from('<I', data, mz_off+0x3C)[0]
    pe = mz_off + e_lfanew
    if data[pe:pe+4] != b'PE\0\0':
        print(f"PE 头不在 0x{pe:X}")
        return
    coff = pe + 4
    machine = struct.unpack_from('<H', data, coff)[0]
    num = struct.unpack_from('<H', data, coff+2)[0]
    opt_size = struct.unpack_from('<H', data, coff+16)[0]
    opt = coff + 20
    magic = struct.unpack_from('<H', data, opt)[0]
    print(f"MZ@0x{mz_off:X}  machine=0x{machine:04X}  sections={num}  opt_size=0x{opt_size:X}  magic=0x{magic:04X}")
    # SizeOfImage / SizeOfHeaders
    if magic == 0x20b:  # PE32+
        size_of_image = struct.unpack_from('<I', data, opt+0x38)[0]
        size_of_headers = struct.unpack_from('<I', data, opt+0x3C)[0]
        image_base = struct.unpack_from('<Q', data, opt+0x18)[0]
        entry = struct.unpack_from('<I', data, opt+0x10)[0]
    else:  # PE32
        size_of_image = struct.unpack_from('<I', data, opt+0x38)[0]
        size_of_headers = struct.unpack_from('<I', data, opt+0x3C)[0]
        image_base = struct.unpack_from('<I', data, opt+0x1C)[0]
        entry = struct.unpack_from('<I', data, opt+0x10)[0]
    print(f"  image_base=0x{image_base:X}  entry=0x{entry:X}  SizeOfImage=0x{size_of_image:X}  SizeOfHeaders=0x{size_of_headers:X}")
    sect = opt + opt_size
    print(f"  段表 (file 相对 mz):")
    for i in range(num):
        s = sect + i*40
        name = data[s:s+8].rstrip(b'\x00').decode('ascii', 'ignore')
        vsize = struct.unpack_from('<I', data, s+8)[0]
        vaddr = struct.unpack_from('<I', data, s+12)[0]
        rawsize = struct.unpack_from('<I', data, s+16)[0]
        rawptr = struct.unpack_from('<I', data, s+20)[0]
        print(f"    {name:8} RVA=0x{vaddr:05X} vsize=0x{vsize:05X} rawptr=0x{rawptr:05X} rawsize=0x{rawsize:05X}  (file 0x{mz_off+rawptr:X}-0x{mz_off+rawptr+rawsize:X})")
    return data[mz_off:]

if __name__ == '__main__':
    fn = sys.argv[1]
    mz = int(sys.argv[2], 16)
    parse(fn, mz)

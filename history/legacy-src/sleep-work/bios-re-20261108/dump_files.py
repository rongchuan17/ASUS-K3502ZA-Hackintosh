#!/usr/bin/env python3
"""dump_files.py — 提取所有固件文件，输出 name + GUID + 类型，供定位 SMM/睡眠/EC 模块。"""
import sys, struct
import uefi_firmware.uefi as U

def u64(d, o): return struct.unpack_from('<Q', d, o)[0]

def guid_str(b):
    if not b or len(b) != 16:
        return str(b)
    # bytes 是 little-endian 的 4-2-2 + 8 字节
    a = struct.unpack_from('<I', b, 0)[0]
    c = struct.unpack_from('<H', b, 4)[0]
    d = struct.unpack_from('<H', b, 6)[0]
    e = b[8:16].hex()
    return f"{a:08X}-{c:04X}-{d:04X}-{e[:4]}-{e[4:]}"

def find_fvs(data):
    fvs = {}
    off = 0
    while True:
        i = data.find(b'_FVH', off)
        if i < 0: break
        hdr = i - 0x28
        if hdr >= 0 and data[hdr:hdr+16] == b'\x00'*16:
            length = u64(data, hdr + 0x20)
            if 0 < length < 0x10000000:
                if hdr not in fvs or length > fvs[hdr]:
                    fvs[hdr] = length
        off = i + 1
    return sorted(fvs.items())

def collect(obj, files):
    t = type(obj).__name__
    name = getattr(obj, 'name', None)
    guid = getattr(obj, 'guid', None)
    if t in ('FirmwareFile', 'FirmwareFileSystemSection', 'GuidDefinedSection'):
        if name or (guid and guid != b'\xff'*16):
            files.append((t, name, guid))
    for c in getattr(obj, 'objects', []) or []:
        collect(c, files)

def main():
    path = sys.argv[1] if len(sys.argv) > 1 else 'K3502ZAAS.312'
    data = open(path, 'rb').read()
    fvs = find_fvs(data)
    all_files = []
    for idx, (hdr, length) in enumerate(fvs):
        vol = data[hdr:hdr+length]
        try:
            fv = U.FirmwareVolume(vol, name=f"FV{idx}")
            fv.process()
        except Exception:
            continue
        files = []
        collect(fv, files)
        for t, name, guid in files:
            g = guid_str(guid) if guid else ''
            all_files.append((idx, hdr, t, name, g))

    print(f"共 {len(all_files)} 个文件条目\n")
    # 全部输出（name 优先，无 name 用 GUID）
    for idx, hdr, t, name, g in all_files:
        nm = name if name else f"(no-name {g})"
        print(f"FV{idx:2d} @0x{hdr:07x} {nm}")

if __name__ == '__main__':
    main()

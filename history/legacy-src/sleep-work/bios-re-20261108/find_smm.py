#!/usr/bin/env python3
"""find_smm.py — 从正确提取的 FV_MAIN 里定位并提取 SleepSmi / PchSmiDispatcher 的 PE32。"""
import struct, sys
import uefi_firmware.uefi as U

TARGETS = {
    'SleepSmi':        '6298FE18-D5EF-42B7-BB0C-2953283F5704',
    'PchSmiDispatcher':'B0D6ED53-B844-43F5-BD2F-61095264E77E',
}

def guid_str(b):
    if not b or len(b) != 16: return ''
    a = struct.unpack_from('<I', b, 0)[0]
    c = struct.unpack_from('<H', b, 4)[0]
    d = struct.unpack_from('<H', b, 6)[0]
    e = b[8:16].hex()
    return f"{a:08X}-{c:04X}-{d:04X}-{e[:4]}-{e[4:]}"

def find_pe32_with_guid(obj, guid, out):
    """递归找指定 GUID 的 FirmwareFile 里的 PE32。"""
    t = type(obj).__name__
    g = guid_str(getattr(obj, 'guid', None))
    for attr in ('subsections', 'parsed_objects', 'objects'):
        kids = getattr(obj, attr, None)
        if isinstance(kids, (list, tuple)):
            for k in kids:
                find_pe32_with_guid(k, guid, out)
    # 自身是 FirmwareFile 且 GUID 匹配
    if t == 'FirmwareFile' and g == guid:
        pes = []
        def grab(o):
            for a in ('subsections', 'parsed_objects', 'objects'):
                for k in (getattr(o, a, None) or []):
                    grab(k)
            d = getattr(o, 'data', None)
            if isinstance(d, (bytes, bytearray)) and len(d) > 0x40 and d[:2] == b'MZ':
                pes.append(d)
        grab(obj)
        out.extend(pes)

def find_fvs(data):
    fvs = []
    # 直接扫描 _FVH
    off = 0
    while True:
        i = data.find(b'_FVH', off)
        if i < 0: break
        hdr = i - 0x28
        if hdr >= 0 and data[hdr:hdr+16] == b'\x00'*16:
            l = struct.unpack_from('<Q', data, hdr+0x20)[0]
            if 0 < l < 0x10000000:
                fvs.append((hdr, l))
        off = i + 1
    return fvs

def main():
    data = open('pfat-FV_MAIN_WRAPPER.bin','rb').read()
    print(f"FV_MAIN 大小 0x{len(data):X}")
    fvs = find_fvs(data)
    print(f"顶层 FV: {len(fvs)} 个 -> {[(hex(h), hex(l)) for h,l in fvs[:8]]}")

    # 递归收集所有 PE32（带 GUID）
    found = {}
    def walk_fv(fvdata, depth):
        try:
            fv = U.FirmwareVolume(fvdata)
            fv.process()
        except Exception:
            return
        def walk_obj(obj):
            t = type(obj).__name__
            g = guid_str(getattr(obj, 'guid', None))
            if t == 'FirmwareFile' and g in TARGETS.values():
                pes = []
                find_pe32_with_guid(obj, g, pes)
                name = [k for k,v in TARGETS.items() if v==g][0]
                found[name] = pes
                print(f"  [{depth}] 找到 {name} (GUID {g}) PE32 {len(pes)} 个")
            for a in ('subsections','parsed_objects','objects'):
                for k in (getattr(obj, a, None) or []):
                    walk_obj(k)
        walk_obj(fv)

    for hdr, l in fvs:
        walk_fv(data[hdr:hdr+l], 0)

    for name, pes in found.items():
        for i, pe in enumerate(pes):
            fn = f'{name}.bin'
            open(fn,'wb').write(pe)
            print(f"保存 {fn}: {len(pe)} 字节")

if __name__ == '__main__':
    main()

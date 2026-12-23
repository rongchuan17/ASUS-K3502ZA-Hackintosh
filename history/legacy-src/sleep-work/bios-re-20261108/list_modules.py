#!/usr/bin/env python3
"""list_modules.py — 列出 FV_MAIN 每个 FirmwareFile 的 GUID + UI 名 + PE32 大小。"""
import struct
import uefi_firmware.uefi as U

TARGET = bytes.fromhex('772bfd6ac198cd4aa6f98a9439de0fb1')

def guid_str(b):
    if not b or len(b) != 16: return ''
    a = struct.unpack_from('<I', b, 0)[0]
    c = struct.unpack_from('<H', b, 4)[0]
    d = struct.unpack_from('<H', b, 6)[0]
    e = b[8:16].hex().upper()
    return f"{a:08X}-{c:04X}-{d:04X}-{e[:4]}-{e[4:]}"

ALL = ('objects', 'sections', 'subsections', 'parsed_objects', 'raw_blobs')

def is_pe32(d):
    return isinstance(d, (bytes, bytearray)) and len(d) > 0x40 and d[:2] == b'MZ' and b'PE\0\0' in d[:0x200]

def collect_file(obj, out):
    """收集某个 FirmwareFile 直属的 UI 名和 PE32，不进嵌套 FirmwareFile。"""
    name = None
    pe = None
    def scan(o):
        nonlocal name, pe
        t = type(o).__name__
        # UI 名：section type 0x15
        n = getattr(o, 'name', None)
        if n and isinstance(n, str) and n.strip():
            name = n
        d = getattr(o, 'data', None)
        if pe is None and is_pe32(d):
            pe = d
        for a in ALL:
            for k in (getattr(o, a, None) or []):
                if type(k).__name__ != 'FirmwareFile':
                    scan(k)
    scan(obj)
    return name, pe

def walk(obj, out):
    t = type(obj).__name__
    if t == 'FirmwareFile':
        fg = guid_str(getattr(obj, 'guid', None))
        name, pe = collect_file(obj, None)
        out.append((fg, name, pe))
    for a in ALL:
        for k in (getattr(obj, a, None) or []):
            walk(k, out)

data = open('pfat-FV_MAIN_WRAPPER.bin', 'rb').read()
fv = U.FirmwareVolume(data, name="FVMAIN")
fv.process()

mods = []
walk(fv, mods)
# 去重（按 guid+name+pe 大小）
seen = {}
for fg, name, pe in mods:
    key = (fg, name, len(pe) if pe else 0)
    if key not in seen:
        seen[key] = True
        mark = '  <== 含目标GUID' if (pe and TARGET in pe) else ''
        nm = name or '(无UI名)'
        print(f"  {fg}  {nm:32s}  PE32={len(pe) if pe else 0}B{mark}")

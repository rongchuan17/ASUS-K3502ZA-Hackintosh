#!/usr/bin/env python3
"""extract_all_pe.py — 递归提取 FV_MAIN 里所有 PE32（含解压），带 FirmwareFile GUID，搜目标 GUID。"""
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

def find_pe_in_file(obj, out, file_guid):
    """在某个 FirmwareFile 里递归找 PE32，记录其文件 GUID。"""
    d = getattr(obj, 'data', None)
    if isinstance(d, (bytes, bytearray)) and len(d) > 0x40 and d[:2] == b'MZ' and b'PE\0\0' in d[:0x200]:
        out.append((file_guid, d))
    for a in ALL:
        for k in (getattr(obj, a, None) or []):
            find_pe_in_file(k, out, file_guid)

def walk(obj, results):
    t = type(obj).__name__
    if t == 'FirmwareFile':
        fg = guid_str(getattr(obj, 'guid', None))
        find_pe_in_file(obj, results, fg)
    for a in ALL:
        for k in (getattr(obj, a, None) or []):
            walk(k, results)

data = open('pfat-FV_MAIN_WRAPPER.bin', 'rb').read()
fv = U.FirmwareVolume(data, name="FVMAIN")
fv.process()

results = []
walk(fv, results)
print(f"提取到 {len(results)} 个 PE32")

seen = set()
for file_guid, pe in results:
    if pe in seen:
        continue
    seen.add(pe)
    if TARGET in pe:
        # 找 GUID 在 PE32 里的位置
        off = pe.find(TARGET)
        print(f"  ★ 命中: FileGUID={file_guid} PE32={len(pe)}B GUID@file_off=0x{off:X}")
        # 保存
        import re
        fn = f"pe-{file_guid[:8]}.bin"
        open(fn, 'wb').write(pe)
        print(f"      保存 {fn}")

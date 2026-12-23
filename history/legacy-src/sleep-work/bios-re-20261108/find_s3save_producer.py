#!/usr/bin/env python3
"""find_s3save_producer.py — 正确提取每个 FirmwareFile 的 PE32，找引用 6AFD2B77 的模块。"""
import struct
import uefi_firmware.uefi as U

TARGET = bytes.fromhex('772bfd6ac198cd4aa6f98a9439de0fb1')
GUID_S3SAVE = '6AFD2B77-98C1-4ACD-A6F9-8A9439DE0FB1'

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

def direct_pe32(obj):
    """返回该对象（section）直属 data 里的 PE32，不递归进嵌套 FV。"""
    d = getattr(obj, 'data', None)
    if is_pe32(d):
        return d
    return None

def collect_modules(obj, out):
    t = type(obj).__name__
    if t == 'FirmwareFile':
        fg = guid_str(getattr(obj, 'guid', None))
        # 在该文件的直属 sections 里找 PE32
        def find_direct(o):
            for a in ALL:
                for k in (getattr(o, a, None) or []):
                    pe = direct_pe32(k)
                    if pe:
                        out.append((fg, pe))
                    # 继续在 section 内部（但不再进嵌套 FirmwareFile）
                    kt = type(k).__name__
                    if kt != 'FirmwareFile':
                        find_direct(k)
        find_direct(obj)
    for a in ALL:
        for k in (getattr(obj, a, None) or []):
            collect_modules(k, out)

data = open('pfat-FV_MAIN_WRAPPER.bin', 'rb').read()
fv = U.FirmwareVolume(data, name="FVMAIN")
fv.process()

mods = []
collect_modules(fv, mods)
print(f"提取到 {len(mods)} 个 (文件GUID, PE32) 对")

# 去重（按 PE32 内容）
seen = {}
for fg, pe in mods:
    if pe not in seen:
        seen[pe] = fg

print(f"去重后 {len(seen)} 个 PE32")
print(f"\n包含目标 GUID (6AFD2B77) 的模块：")
for pe, fg in seen.items():
    if TARGET in pe:
        off = pe.find(TARGET)
        print(f"  FileGUID={fg}  PE32={len(pe)}B  GUID@0x{off:X}")
        open(f'pe-{fg[:8]}-{off:X}.bin', 'wb').write(pe)

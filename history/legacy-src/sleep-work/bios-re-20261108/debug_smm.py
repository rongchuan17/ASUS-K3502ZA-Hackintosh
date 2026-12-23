#!/usr/bin/env python3
"""调试：dump SleepSmi FirmwareFile 的完整结构。"""
import struct
import uefi_firmware.uefi as U

def guid_str(b):
    if not b or len(b) != 16: return ''
    a = struct.unpack_from('<I', b, 0)[0]
    c = struct.unpack_from('<H', b, 4)[0]
    d = struct.unpack_from('<H', b, 6)[0]
    e = b[8:16].hex()
    return f"{a:08X}-{c:04X}-{d:04X}-{e[:4]}-{e[4:]}"

ALL = ('objects', 'sections', 'subsections', 'parsed_objects', 'raw_blobs')
data = open('pfat-FV_MAIN_WRAPPER.bin','rb').read()
fv = U.FirmwareVolume(data, name="FVMAIN")
fv.process()

def dump(obj, depth=0):
    t = type(obj).__name__
    d = getattr(obj, 'data', None)
    dlen = len(d) if isinstance(d, (bytes, bytearray)) else 0
    dhead = d[:16].hex() if dlen else ''
    extra = ''
    if t == 'FirmwareFile':
        extra = f" guid={guid_str(getattr(obj,'guid',None))} type=0x{getattr(obj,'type',0):02x}"
    if hasattr(obj, 'size'):
        extra += f" size=0x{getattr(obj,'size',0):X}"
    print(f"{'  '*depth}{t}{extra} data={dlen}B head={dhead}")
    for a in ALL:
        for k in (getattr(obj, a, None) or []):
            dump(k, depth+1)

# 找到 SleepSmi FirmwareFile 并 dump
def find_and_dump(obj):
    t = type(obj).__name__
    if t == 'FirmwareFile' and guid_str(getattr(obj, 'guid', None)) == '6298FE18-D5EF-42B7-BB0C-2953283F5704':
        print("=== SleepSmi FirmwareFile ===")
        dump(obj)
        return True
    for a in ALL:
        for k in (getattr(obj, a, None) or []):
            if find_and_dump(k):
                return True
    return False

find_and_dump(fv)

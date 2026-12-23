#!/usr/bin/env python3
"""列出 FV_MAIN 里所有 FirmwareFile 的 GUID 和大小。"""
import struct
import uefi_firmware.uefi as U

def guid_str(b):
    if not b or len(b) != 16: return ''
    a = struct.unpack_from('<I', b, 0)[0]
    c = struct.unpack_from('<H', b, 4)[0]
    d = struct.unpack_from('<H', b, 6)[0]
    return f"{a:08X}-{c:04X}-{d:04X}-{b[8:12].hex().upper()}-{b[12:16].hex().upper()}"

data = open('pfat-FV_MAIN_WRAPPER.bin','rb').read()
fv = U.FirmwareVolume(data, name="FVMAIN")
fv.process()

def walk(obj, depth=0):
    t = type(obj).__name__
    if t == 'FirmwareFile':
        g = guid_str(getattr(obj, 'guid', None))
        sz = getattr(obj, 'size', 0)
        print(f"{'  '*depth}{t} GUID={g} size=0x{sz:X}")
    for a in ('subsections', 'parsed_objects', 'objects'):
        for k in (getattr(obj, a, None) or []):
            walk(k, depth+1)

walk(fv)

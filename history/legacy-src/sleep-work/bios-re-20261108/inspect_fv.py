#!/usr/bin/env python3
"""检查 uefi_firmware 库的 FirmwareFile 对象结构，找到 PE32 数据在哪。"""
import struct
import uefi_firmware.uefi as U

def u64(d, o): return struct.unpack_from('<Q', d, o)[0]

data = open('K3502ZAAS.312','rb').read()
hdr = 0x19c2fb  # FV3 (大 DXE 卷)
vol = data[hdr:hdr+0x4c6000]
fv = U.FirmwareVolume(vol, name="FV3")
fv.process()

def describe(obj):
    out = []
    t = type(obj).__name__
    for a in ('name','ui_string','guid','size','header_size'):
        if hasattr(obj, a):
            v = getattr(obj, a)
            if isinstance(v, (bytes, bytearray)):
                v = v.hex()[:20]
            out.append(f"{a}={v}")
    # 有没有 data/body 属性
    for a in ('data','body','payload','image'):
        if hasattr(obj, a):
            v = getattr(obj, a)
            if isinstance(v, (bytes, bytearray)):
                out.append(f"{a}=<{len(v)} bytes, head={v[:8].hex()}>")
    return t + '(' + ', '.join(out) + ')'

seen = set()
def walk(obj, depth=0):
    t = type(obj).__name__
    # 只打印含 PE32 数据或压缩段的对象
    has_pe = False
    for a in ('data','body','payload','image'):
        v = getattr(obj, a, None)
        if isinstance(v, (bytes, bytearray)) and (v[:2] == b'MZ' or b'PE\0\0' in v[:0x200]):
            has_pe = True
    if t in ('FirmwareFile', 'FirmwareFileSystemSection', 'GuidDefinedSection',
             'CompressedSection', 'FreeformGuidSection') or has_pe:
        d = describe(obj)
        if d not in seen and depth < 5:
            seen.add(d)
            print('  '*depth + d)
    for c in getattr(obj, 'objects', []) or []:
        walk(c, depth+1)

walk(fv)
print("\n--- 统计：所有对象的类型和 data 长度 ---")
from collections import Counter
cnt = Counter()
def count(obj):
    t = type(obj).__name__
    for a in ('data','body','payload','image'):
        v = getattr(obj, a, None)
        if isinstance(v, (bytes, bytearray)):
            cnt[f"{t}.{a}({len(v)})"] += 1
    for c in getattr(obj, 'objects', []) or []:
        count(c)
count(fv)
for k, v in cnt.most_common(30):
    print(f"  {k}: {v}")

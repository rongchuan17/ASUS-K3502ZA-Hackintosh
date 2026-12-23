#!/usr/bin/env python3
"""extract_fv.py — 从 AMI BIOS Guard 胶囊里定位所有固件卷(FV)，列出每个文件(FFS)的 GUID/类型/名称。

用法: python3 extract_fv.py <bios_image>
"""
import sys, struct
import uefi_firmware.uefi as U

def u16(d, o): return struct.unpack_from('<H', d, o)[0]
def u32(d, o): return struct.unpack_from('<I', d, o)[0]
def u64(d, o): return struct.unpack_from('<Q', d, o)[0]

def find_fvs(data):
    """扫描 _FVH 签名，回退 0x28 得到 FV 头起始，读 FvLength。"""
    fvs = []
    off = 0
    while True:
        i = data.find(b'_FVH', off)
        if i < 0:
            break
        hdr = i - 0x28
        if hdr >= 0:
            # 校验 ZeroVector (0..0x0F 应为 0)
            zv = data[hdr:hdr+16]
            if zv == b'\x00'*16:
                length = u64(data, hdr + 0x20)
                if 0 < length < 0x10000000:
                    fvs.append((hdr, length))
        off = i + 1
    # 去重（同一 hdr）
    seen = {}
    for h, l in fvs:
        if h not in seen or l > seen[h]:
            seen[h] = l
    return sorted(seen.items())

def walk(obj, depth=0, out=None):
    if out is None:
        out = []
    ind = "  " * depth
    t = type(obj).__name__
    name = getattr(obj, 'name', None)
    guid = getattr(obj, 'guid', None)
    ui = getattr(obj, 'ui_string', None)
    out.append(f"{ind}{t} guid={guid} name={name!r} ui={ui!r}")
    for c in getattr(obj, 'objects', []) or []:
        walk(c, depth+1, out)
    return out

def main():
    path = sys.argv[1] if len(sys.argv) > 1 else 'K3502ZAAS.312'
    data = open(path, 'rb').read()
    fvs = find_fvs(data)
    print(f"找到 {len(fvs)} 个固件卷:")
    for hdr, length in fvs:
        print(f"  FV @ 0x{hdr:08x}  length=0x{length:08x} ({length//1024} KiB)")

    # 对每个 FV 解析并列出文件
    for idx, (hdr, length) in enumerate(fvs):
        vol = data[hdr:hdr+length]
        try:
            fv = U.FirmwareVolume(vol, name=f"FV{idx}")
            fv.process()
        except Exception as e:
            print(f"\n=== FV{idx} @0x{hdr:08x} 解析失败: {e}")
            continue
        print(f"\n=== FV{idx} @0x{hdr:08x} (length 0x{length:x}) ===")
        for line in walk(fv, 1):
            print("  " + line)

if __name__ == '__main__':
    main()

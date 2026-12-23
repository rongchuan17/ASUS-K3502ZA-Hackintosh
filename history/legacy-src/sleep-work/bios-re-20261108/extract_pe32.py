#!/usr/bin/env python3
"""extract_pe32.py — 提取 UEFI 固件里所有 PE32 可执行模块，搜睡眠/SLP/SMI 相关字符串。"""
import sys, struct, re
import uefi_firmware.uefi as U

def u64(d, o): return struct.unpack_from('<Q', d, o)[0]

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

def guid_str(b):
    if not b or len(b) != 16: return ''
    a = struct.unpack_from('<I', b, 0)[0]
    c = struct.unpack_from('<H', b, 4)[0]
    d = struct.unpack_from('<H', b, 6)[0]
    e = b[8:16].hex()
    return f"{a:08X}-{c:04X}-{d:04X}-{e[:4]}-{e[4:]}"

# 睡眠/SLP/SMI 相关关键字
KEYWORDS = [b'SLP_S3', b'SLP_S4', b'SLP_EN', b'SleepType', b'SleepState',
            b'AcpiEnterSleep', b'SmmSleep', b'SleepSmi', b'S3Resume',
            b'Pm1Cnt', b'PM1_CNT', b'SLP_TYP', b'SetSleep', b'Suspend',
            b'SleepNotify', b'SxHandler', b'RegisterSx', b'SleepTrap',
            b'LegacySleep', b'ExtendedSleep']

def extract_pe32(obj, out):
    """递归找 PE32 section 的原始字节。"""
    t = type(obj).__name__
    data = getattr(obj, 'data', None)
    if data:
        # PE32 有 'MZ' 头或 'PE\0\0'
        if data[:2] == b'MZ' or b'PE\0\0' in data[:0x200]:
            out.append(data)
    for c in getattr(obj, 'objects', []) or []:
        extract_pe32(c, out)

def main():
    path = sys.argv[1] if len(sys.argv) > 1 else 'K3502ZAAS.312'
    data = open(path, 'rb').read()
    fvs = find_fvs(data)
    hits = []
    for idx, (hdr, length) in enumerate(fvs):
        vol = data[hdr:hdr+length]
        try:
            fv = U.FirmwareVolume(vol, name=f"FV{idx}")
            fv.process()
        except Exception:
            continue
        pes = []
        extract_pe32(fv, pes)
        for pe in pes:
            for kw in KEYWORDS:
                if kw in pe:
                    hits.append((idx, hdr, kw, len(pe)))
                    break
    print(f"扫描 {len(fvs)} 个 FV，命中睡眠/SLP/SMI 关键字的 PE32 模块 {len(hits)} 个：")
    for idx, hdr, kw, sz in hits:
        print(f"  FV{idx} @0x{hdr:07x}  命中 {kw!r}  (PE32 {sz} 字节)")

if __name__ == '__main__':
    main()

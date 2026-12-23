#!/usr/bin/env python3
"""extract_smm.py — 递归提取 UEFI 固件里所有 PE32 模块（含解压），搜睡眠/SLP/SMI 字符串。"""
import sys, struct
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
            if 0 < length < 0x10000000 and hdr not in fvs:
                fvs[hdr] = length
        off = i + 1
    return sorted(fvs.items())

KEYWORDS = [b'SLP_S3', b'SLP_S4', b'SLP_EN', b'SLP_TYP', b'SleepType',
            b'AcpiEnterSleep', b'SmmSleep', b'SleepSmi', b'S3Resume',
            b'Pm1Cnt', b'PM1_CNT', b'RegisterSx', b'SxHandler',
            b'LegacySleep', b'ExtendedSleep', b'SleepTrap', b'Suspend',
            b'SleepNotify', b'SetSleep']

def collect_pe32(obj, out):
    """递归收集所有对象的 data 里含 PE32 (MZ/PE) 的字节。"""
    t = type(obj).__name__
    # 尝试 process 解压（sections）
    for attr in ('subsections', 'parsed_objects', 'objects'):
        kids = getattr(obj, attr, None)
        if isinstance(kids, (list, tuple)):
            for k in kids:
                collect_pe32(k, out)
    # 检查自身 data
    data = getattr(obj, 'data', None)
    if isinstance(data, (bytes, bytearray)) and len(data) > 0x40:
        if data[:2] == b'MZ' and b'PE\0\0' in data[:0x200]:
            out.append(data)

def main():
    path = sys.argv[1] if len(sys.argv) > 1 else 'K3502ZAAS.312'
    data = open(path, 'rb').read()
    fvs = find_fvs(data)
    print(f"共 {len(fvs)} 个 FV")
    all_pe = []
    for idx, (hdr, length) in enumerate(fvs):
        vol = data[hdr:hdr+length]
        try:
            fv = U.FirmwareVolume(vol, name=f"FV{idx}")
            fv.process()
        except Exception:
            continue
        pes = []
        collect_pe32(fv, pes)
        for pe in pes:
            all_pe.append((idx, hdr, pe))

    print(f"提取到 {len(all_pe)} 个 PE32 模块")
    hits = []
    for idx, hdr, pe in all_pe:
        for kw in KEYWORDS:
            if kw in pe:
                hits.append((idx, hdr, kw, len(pe)))
                break
    print(f"\n命中睡眠/SLP/SMI 关键字的模块 {len(hits)} 个：")
    for idx, hdr, kw, sz in hits:
        print(f"  FV{idx} @0x{hdr:07x}  命中 {kw!r}  (PE32 {sz} 字节)")

if __name__ == '__main__':
    main()

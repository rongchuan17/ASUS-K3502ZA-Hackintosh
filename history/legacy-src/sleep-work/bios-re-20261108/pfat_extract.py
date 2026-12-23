#!/usr/bin/env python3
"""pfat_extract.py — 按 AMI PFAT（BIOS Guard）格式正确提取 FV_MAIN，去掉块间元数据。"""
import struct, re

def main():
    data = open('K3502ZAAS.312','rb').read()
    # 找 "_AMIPFAT"
    i = data.find(b'_AMIPFAT')
    if i < 0:
        print("找不到 _AMIPFAT"); return
    pfat = data[i-8:]  # 从 Size 字段开始

    # AmiBiosGuardHeader: Size(0) Checksum(4) Tag(8) Flags(0x10)
    size = struct.unpack_from('<I', pfat, 0)[0]
    tag = pfat[8:16]
    print(f"PFAT Size=0x{size:X} Tag={tag!r}")

    # 条目文本: 0x11 .. size
    txt = pfat[0x11:size].decode('utf-8', 'ignore')
    lines = [l for l in txt.splitlines() if l.strip()]
    print(f"标题: {lines[0]}")
    entries = []
    for l in lines[1:]:
        # 格式 "flags param count ;name"
        m = re.match(r'(\S+)\s+(\S+)\s+(\d+)\s*;\s*(.*)', l)
        if m:
            entries.append((int(m.group(1)), m.group(2), int(m.group(3)), m.group(4)))
    for e in entries:
        print(f"  文件: flags={e[0]} param={e[1]} count={e[2]} name={e[3]}")

    # 遍历块: 从 size 开始
    block_off = size
    out_files = {}  # name -> data
    for (flags, param, count, name) in entries:
        for bi in range(count):
            # IntelBiosGuardHeader: Attributes(0x14) ScriptSize(0x1C) DataSize(0x20)
            attrs = struct.unpack_from('<I', pfat, block_off + 0x14)[0]
            sfam = attrs & 1  # Signed Flash Address Map
            script_size = struct.unpack_from('<I', pfat, block_off + 0x1C)[0]
            data_size = struct.unpack_from('<I', pfat, block_off + 0x20)[0]
            script_bgn = block_off + 0x30
            data_bgn = script_bgn + script_size
            data_end = data_bgn + data_size
            blk = pfat[data_bgn:data_end]
            print(f"  {name}[{bi}] off=0x{block_off:X} script=0x{script_size:X} data=0x{data_size:X} SFAM={sfam}")
            out_files.setdefault(name, b''); out_files[name] += blk
            block_off = data_end
            # 若 SFAM 置位，数据后跟签名（header 0x8 + RSA 2K/3K）
            if sfam:
                sig_unknown0 = struct.unpack_from('<I', pfat, data_end)[0]
                rsa = 0x204 if sig_unknown0 == 1 else 0x304  # 2K / 3K
                block_off += 0x8 + rsa
                print(f"      签名: Unknown0={sig_unknown0} RSA={'2K' if rsa==0x204 else '3K'} 跳过 0x{0x8+rsa:X}")

    print(f"\n块结束 offset=0x{block_off:X}，pfat 总长=0x{len(pfat):X}")

    # 保存每个文件 + ALL
    for name, d in out_files.items():
        fn = f'pfat-{name}.bin'
        open(fn, 'wb').write(d)
        print(f"  保存 {fn}: 0x{len(d):X} 字节")
    all_data = b''.join(out_files.values())
    open('fv-main.bin', 'wb').write(all_data)
    print(f"\nFV_MAIN (ALL 拼接) = 0x{len(all_data):X} 字节 -> fv-main.bin")

if __name__ == '__main__':
    main()

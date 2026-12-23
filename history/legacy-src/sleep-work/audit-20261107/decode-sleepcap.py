#!/usr/bin/env python3
"""decode-sleepcap.py — 复位后解码 SLP_EN 时刻 PMIO 捕获（用于 fECSupportsDeepSleep 验证）。

用法（复位/唤醒后，在睡眠问题工作目录下）：
    python3 work/audit-20261107/decode-sleepcap.py
"""
import subprocess, re, sys

out = subprocess.run(['ioreg', '-l', '-p', 'IOService'], capture_output=True, text=True).stdout
m = re.search(r'"asus-wake-arm-cmos-5s-all-hex" = "([0-9a-fA-F]+)"', out)
if not m:
    print("MISSING: 找不到 asus-wake-arm-cmos-5s-all-hex")
    sys.exit(1)
b = bytes.fromhex(m.group(1))

u16 = lambda o: int.from_bytes(b[o:o+2], 'little')
u32 = lambda o: int.from_bytes(b[o:o+4], 'little')

print("=== ACPI 标记 0x60 ===")
marker = b[0x60]
print(f"0x60 = 0x{marker:02x}  ", {
    0x00: '无标记（未写 SLP_EN）',
    0x05: 'SLP_EN 已写 -> 从未恢复（入口/平台侧）',
    0x06: 'LegacyWake -> 已恢复',
    0x07: 'ExtendedWake -> 已恢复',
}.get(marker, '?'))

print()
print("=== SLP_EN 时刻 PMIO 捕获（CMOS 0x63..0x78）===")
pm1_sts = u16(0x63)
pm1_en  = u16(0x65)
pm1_cnt = u16(0x67)
smi_en  = u32(0x69)
smi_sts = u32(0x6D)
gpe0_en = u32(0x71)
pm1_wr  = u32(0x75)

print(f"  PM1_STS     = 0x{pm1_sts:04x}   (bit15 WAK_STS={ (pm1_sts>>15)&1 })")
print(f"  PM1_EN      = 0x{pm1_en:04x}   (bit10 RTC_EN={(pm1_en>>10)&1}, bit8 PWRBTN_EN={(pm1_en>>8)&1})")
print(f"  PM1_CNT     = 0x{pm1_cnt:04x}")
print(f"  SMI_EN      = 0x{smi_en:08x}")
print(f"  SMI_STS     = 0x{smi_sts:08x}")
print(f"  GPE0_EN     = 0x{gpe0_en:08x}")
print(f"  PM1_CNT写   = 0x{pm1_wr:08x}")

print()
print("=== 判定（fECSupportsDeepSleep 验证）===")
print("  基线（shallow, 已知）：PM1_EN=0x0420  GPE0_EN=0x00A200")
print("  补丁后（deep，期望变化）：PM1_EN / GPE0_EN 应改变")
if pm1_en == 0x0420 and gpe0_en == 0x00A200:
    print("  -> 结果：与 shallow 基线一致 => 补丁未生效（唤醒使能配置没变）")
elif marker == 0x05:
    print(f"  -> 结果：PM1_EN/GPE0_EN 变了 => 补丁已生效（deep 路径配置）")
    print("     睡眠是否修复：看这次是否还 ~20s 复位")
else:
    print("  -> 结果：无法判定（0x60 不是 0x05，可能本轮没写 SLP_EN）")

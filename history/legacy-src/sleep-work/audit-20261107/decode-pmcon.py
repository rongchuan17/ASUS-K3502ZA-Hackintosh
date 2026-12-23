#!/usr/bin/env python3
"""decode-pmcon.py — 解码 SLP_EN 时刻的 GEN_PMCON_A/B（粘滞电源/复位原因位）。

用法（复位/唤醒后）：
    python3 work/audit-20261107/decode-pmcon.py
"""
import subprocess, re, sys

out = subprocess.run(['ioreg', '-l', '-p', 'IOService'], capture_output=True, text=True).stdout
m = re.search(r'"asus-wake-arm-cmos-5s-all-hex" = "([0-9a-fA-F]+)"', out)
if not m:
    print("MISSING: 找不到 asus-wake-arm-cmos-5s-all-hex")
    sys.exit(1)
b = bytes.fromhex(m.group(1))

u32 = lambda o: int.from_bytes(b[o:o+4], 'little')

# Alder Lake PMC GEN_PMCON_A 位（coreboot soc/pmc.h）
GEN_PMCON_A_BITS = {
    9:  "HOST_RST_STS (主机复位)",
    14: "PWR_FLR (电源失败)",
    16: "SUS_PWR_FLR (挂起电源失败)",
    21: "MEM_SR (内存自刷新/S3)",
    24: "GBL_RST_STS (全局复位)",
}

POST_RESET_A = 0xD8DA3879  # 复位后（本机探针读到的稳定值）
POST_RESET_B = 0x00062610

print("=== ACPI 标记 0x60 ===")
print(f"0x60 = 0x{b[0x60]:02x}  ", {
    0x00: '无标记（可能被 POST 清除）', 0x05: 'SLP_EN 已写（从未恢复）',
    0x06: 'LegacyWake', 0x07: 'ExtendedWake',
}.get(b[0x60], '?'))

print()
print("=== 捕获 magic 0x7F ===")
print(f"0x7F = 0x{b[0x7f]:02x}  ", {
    0x4E: 'GEN_PMCON 捕获已执行（有效）', 0x4A: '唤醒向量', 0x49: 'PCI', 0x00: '无',
}.get(b[0x7f], '?'))

print()
print("=== GEN_PMCON（SLP_EN 时刻，复位前）===")
a = u32(0x63)
bb = u32(0x67)
pwrm = u32(0x6B)
print(f"  PWRM(原始)      = 0x{pwrm:08x}  (页对齐 PMC 基址应为 0xFE000000)")
print(f"  GEN_PMCON_A     = 0x{a:08x}  (复位后基准 0x{POST_RESET_A:08x})")
print(f"  GEN_PMCON_B     = 0x{bb:08x}  (复位后基准 0x{POST_RESET_B:08x})")

print()
print("  GEN_PMCON_A 位解码：")
for bit, name in sorted(GEN_PMCON_A_BITS.items()):
    v = bool(a & (1 << bit))
    post = bool(POST_RESET_A & (1 << bit))
    mark = "●" if v else "○"
    print(f"    {mark} bit{bit:2d} {name}: SLP_EN={'1' if v else '0'}  复位后={'1' if post else '0'}")

print()
print("=== 判定 ===")
if b[0x7f] != 0x4E:
    print(f"✗ magic = 0x{b[0x7f]:02x}，GEN_PMCON 捕获没跑，本次数据无效")
elif a == POST_RESET_A and bb == POST_RESET_B:
    print("✓ SLP_EN 时刻的 GEN_PMCON_A/B 与复位后完全一致（0xD8DA3879/0x00062610）")
    print("  -> 固件在 SLP_EN 那一刻没留下任何错误/挂起位；关机决策是在 S3 驻留期间才发生的")
    print("     （且复位后错误位仍全 0 = 干净软件关机，不是电源失败/复位）")
else:
    diff_bits = [(bit, name) for bit, name in GEN_PMCON_A_BITS.items()
                 if (a & (1 << bit)) != (POST_RESET_A & (1 << bit))]
    if diff_bits:
        print("⚠️ SLP_EN 时刻与复位后的 GEN_PMCON_A 有差异位：")
        for bit, name in diff_bits:
            print(f"    bit{bit} {name}: SLP_EN={bool(a&(1<<bit))} 复位后={bool(POST_RESET_A&(1<<bit))}")
    else:
        print(f"? GEN_PMCON_A/B 值不同（A: 0x{a:08x} vs 0x{POST_RESET_A:08x}, B: 0x{bb:08x} vs 0x{POST_RESET_B:08x}）")
        print("   但错误位无差异，差异在其它状态位，需对照 coreboot 语义解读")

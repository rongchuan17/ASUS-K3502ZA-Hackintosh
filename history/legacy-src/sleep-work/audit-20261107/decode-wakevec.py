#!/usr/bin/env python3
"""decode-wakevec.py — 解码 SLP_EN 时刻的 FACS 唤醒向量（32+64位）+ found 标志 + FACS 地址 + bootstrap。

用法（复位/唤醒后）：
    python3 work/audit-20261107/decode-wakevec.py
"""
import subprocess, re, sys

out = subprocess.run(['ioreg', '-l', '-p', 'IOService'], capture_output=True, text=True).stdout
m = re.search(r'"asus-wake-arm-cmos-5s-all-hex" = "([0-9a-fA-F]+)"', out)
if not m:
    print("MISSING: 找不到 asus-wake-arm-cmos-5s-all-hex")
    sys.exit(1)
b = bytes.fromhex(m.group(1))

u32 = lambda o: int.from_bytes(b[o:o+4], 'little')
u64 = lambda o: int.from_bytes(b[o:o+8], 'little')

print("=== ACPI 标记 0x60 ===")
print(f"0x60 = 0x{b[0x60]:02x}  ", {
    0x00: '无标记（可能被 POST/复位清除）', 0x05: 'SLP_EN 已写（从未恢复）',
    0x06: 'LegacyWake', 0x07: 'ExtendedWake',
}.get(b[0x60], '?'))

print()
print("=== 捕获 magic 0x7F ===")
print(f"0x7F = 0x{b[0x7f]:02x}  ", {
    0x4A: '唤醒向量捕获已执行（有效）', 0x4B: 'NVS', 0x49: 'PCI', 0x4C: 'NVS boot', 0x00: '无',
}.get(b[0x7f], '?'))

print()
print("=== FACS 捕获 ===")
found = b[0x6F]
facs = u32(0x70)
wv32 = u32(0x63)
wv64 = u64(0x67)
boot = b[0x74:0x78]
print(f"  found 标志              = {found}  ({'FACS 找到+签名校验通过' if found else 'FACS 没找到/走表失败'})")
print(f"  FACS 物理地址           = 0x{facs:08x}")
print(f"  FirmwareWakingVector (32) = 0x{wv32:08x}")
print(f"  XFirmwareWakingVector (64) = 0x{wv64:016x}   <-- UEFI 真正生效")
print(f"  bootstrap @0x2000 前4字节 = {' '.join(f'{x:02x}' for x in boot)}  (fa 开头=恢复stub)")

print()
print("=== 判定 ===")
if b[0x7f] != 0x4A:
    print(f"✗ magic = 0x{b[0x7f]:02x}，唤醒向量捕获没跑，本次数据无效")
elif found == 0:
    print("✗ found=0：FACS 走表没找到 FACS（RSDP/XSDT/FADT/FACS 某一步失败），向量=0 是默认值，不是真数据")
    print("   下一步：查走表（RSDP 扫描范围 / X_FIRMWARE_CTRL 偏移 / FACS 签名）")
elif wv64 != 0 or wv32 != 0:
    wv = wv64 if wv64 else wv32
    print(f"✓ FACS 找到，唤醒向量已设置 = 0x{wv:x} -> macOS 正确设置了唤醒向量（这条排除）")
    if boot[0] == 0xfa:
        print("   （bootstrap @0x2000 以 fa/CLI 开头，恢复 stub 在位，一致）")
else:
    print("✗ FACS 找到，但 32位+64位 唤醒向量都为 0 -> macOS 没设置 FACS 唤醒向量（强根因候选）")
    print("   FACS 地址见上，可用于 Linux 对照：Linux 在 S3 前会把这里写成非 0")
    if boot[0] == 0xfa:
        print("   （bootstrap @0x2000 有恢复 stub，但向量=0 没指向它，方向一致）")

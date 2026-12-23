#!/usr/bin/env python3
"""decode-nvs.py — 解码 ACPI NVS 覆盖检测（启动时 vs SLP_EN 时刻）。

用法（复位/唤醒后）：
    python3 work/audit-20261107/decode-nvs.py
"""
import subprocess, re, sys

out = subprocess.run(['ioreg', '-l', '-p', 'IOService'], capture_output=True, text=True).stdout
m = re.search(r'"asus-wake-arm-cmos-5s-all-hex" = "([0-9a-fA-F]+)"', out)
if not m:
    print("MISSING: 找不到 asus-wake-arm-cmos-5s-all-hex")
    sys.exit(1)
b = bytes.fromhex(m.group(1))

print("=== ACPI 标记 0x60 ===")
print(f"0x60 = 0x{b[0x60]:02x}  ", {
    0x00: '无标记', 0x05: 'SLP_EN 已写（从未恢复）', 0x06: 'LegacyWake', 0x07: 'ExtendedWake',
}.get(b[0x60], '?'))

print()
print("=== 捕获 magic 0x7F ===")
print(f"0x7F = 0x{b[0x7f]:02x}  ", {
    0x4B: 'NVS SLP_EN 捕获已执行（有效）',
    0x4C: 'NVS 启动参考已捕获，但 SLP_EN 捕获没跑（hook 未触发）',
    0x4A: '唤醒向量', 0x49: 'PCI', 0x48: 'display wells', 0x00: '无',
}.get(b[0x7f], '?'))

print()
print("=== ACPI NVS 首 8 字节（区域 0x42BC1000）===")
nvs_boot = b[0x63:0x6B]
nvs_slp  = b[0x6B:0x73]
print(f"  启动时(kext load): {' '.join(f'{x:02x}' for x in nvs_boot)}")
print(f"  SLP_EN 时刻      : {' '.join(f'{x:02x}' for x in nvs_slp)}")

print()
print("=== 判定 ===")
if b[0x7f] != 0x4B:
    print(f"✗ magic = 0x{b[0x7f]:02x}，SLP_EN 时刻的 NVS 捕获没跑，本次数据无效")
    print("   （0x4C = hook 还没装好/没触发；0x49/0x48/0x00 = 旧捕获的残留）")
elif nvs_boot == nvs_slp:
    print("✓ 启动时与 SLP_EN 时刻的 NVS 完全一致 -> macOS 睡眠代码没改这块 NVS（这条排除）")
else:
    diff = sum(1 for a, c in zip(nvs_boot, nvs_slp) if a != c)
    print(f"⚠️ NVS 有 {diff} 个字节在启动后到 SLP_EN 之间被改了 -> 可能被 macOS 睡眠代码覆盖（可疑）")
    print("   （注意：也可能是 ACPI 方法正常写入，需对照 Linux 判断）")

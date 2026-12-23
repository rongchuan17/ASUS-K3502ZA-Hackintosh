#!/usr/bin/env python3
"""decode-pcidstate.py — 解码 SLP_EN 时刻 PCI D-state 捕获（bus 0, device 0..31, function 0）。

用法（复位/唤醒后）：
    python3 work/audit-20261107/decode-pcidstate.py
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
print("=== PCI 捕获 magic 0x7F ===")
magic = b[0x7f]
print(f"0x7F = 0x{magic:02x}  ", {0x49: 'PCI D-state 捕获已执行', 0x48: 'PMIO 捕获', 0x00: '无'}.get(magic, '?'))

print()
print("=== bus 0, device 0..31, function 0 的 D-state（复位前最后一刻）===")
names = {
    0x00: 'Host bridge', 0x01: 'PCIe root port (PEG)', 0x02: 'VGA (iGPU)',
    0x04: 'Signal proc', 0x06: 'PCIe root port (PEG)', 0x07: 'PCIe root port (PEG)',
    0x0d: 'USB/XHCI', 0x0e: 'RAID/NVMe', 0x14: 'USB (XHCI)', 0x15: 'I2C',
    0x16: 'MEI', 0x1c: 'PCIe root port', 0x1e: 'Comm', 0x1f: 'LPC/audio/SATA',
}
dname = {0: 'D0(醒)', 1: 'D1', 2: 'D2', 3: 'D3(关)', 0xE: 'no-PM', 0xF: 'absent'}

suspects = []
for dev in range(32):
    nib = (b[0x63 + dev//2] >> (4 * (dev % 2))) & 0x0F
    name = names.get(dev, '?')
    print(f"  0x{dev:02x}.0 [{name:24s}] = {dname.get(nib, hex(nib))}")
    if nib == 0:  # D0 = still awake = suspect
        suspects.append((dev, name))

print()
print("=== 判定 ===")
print("D0 = 设备仍在 D0（醒着），进 S3 前应全部 D3。")
if suspects:
    print("⚠️ 以下设备仍在 D0（可疑，可能导致芯片组进不了 S3）：")
    for dev, name in suspects:
        print(f"  0x{dev:02x}.0 {name}")
else:
    print("✓ 所有 bus 0 设备都已进 D3（device D-state 这条在 bus 0 上排除）")

print()
print("对照 Linux：在 Linux 里跑  lspci -vv  看每个设备的 'Status: ... PME' 和电源状态，")
print("或  cat /sys/bus/pci/devices/*/power/control 看 runtime PM。")

#!/usr/bin/env python3
"""decode-pwelltrace.py — 复位后解码：显示 PM 事件环 + wakemark + SLP_EN 时刻显示电源域捕获。

用法（复位/唤醒后，在睡眠问题工作目录下）：
    python3 work/audit-20261107/decode-pwelltrace.py
"""
import subprocess, re, sys

out = subprocess.run(['ioreg', '-l', '-p', 'IOService'], capture_output=True, text=True).stdout

m = re.search(r'"asus-wake-arm-cmos-5s-all-hex" = "([0-9a-fA-F]+)"', out)
if not m:
    print("MISSING: 找不到 asus-wake-arm-cmos-5s-all-hex（probe 未加载？）")
    sys.exit(1)
b = bytes.fromhex(m.group(1))

u16 = lambda o: int.from_bytes(b[o:o+2], 'little')
u32 = lambda o: int.from_bytes(b[o:o+4], 'little')

# ── 1. 调用顺序环 ──────────────────────────────────────────────
names = {
    0x10: 'FBPS0', 0x11: 'FBPS1', 0x12: 'FBPS2',
    0x20: 'ExitWake>', 0x21: 'ExitWake<',
    0x30: 'EnterSleep>', 0x31: 'EnterSleep<',
    0x40: 'ExitSleep>', 0x41: 'ExitSleep<',
    0x52: 'disEng>', 0x53: 'disEng<',
    0x70: 'PGE en>', 0x71: 'PGE dis>', 0x72: 'PGE en<', 0x73: 'PGE dis<',
}
n = b[0x50]
print("=== 显示 PM 事件环 ===")
print("last event index =", n, "(即本次 boot 共", n + 1, "个事件)")
print("last 8 events (oldest -> newest):")
for i in range(8):
    idx = n - 7 + i
    pos = 0x51 + (idx & 7)
    ev = b[pos]
    mark = "  <-- LAST" if i == 7 else ""
    print(f"  ev{idx:3d} @0x{pos:02x}: 0x{ev:02x}  {names.get(ev, '?')}{mark}")

# ── 2. ACPI 标记 ──────────────────────────────────────────────
print()
print("=== ACPI 标记 0x60 ===")
print(f"0x60 = 0x{b[0x60]:02x}  ", {
    0x00: '无标记（未写 SLP_EN，也未唤醒）',
    0x05: 'SLP_EN 已写 -> 从未恢复（入口/平台侧失败）',
    0x06: 'LegacyWake -> macOS 已恢复（GPU resume 侧）',
    0x07: 'ExtendedWake -> macOS 已恢复（GPU resume 侧）',
}.get(b[0x60], '?'))

# ── 3. SLP_EN 时刻显示电源域捕获 ────────────────────────────────
print()
print("=== SLP_EN 时刻显示电源域捕获 ===")
magic = b[0x7f]
print(f"0x7F magic = 0x{magic:02x}  ", {0x48: 'sleepcap 捕获已执行', 0x47: 'gpupm 捕获', 0x00: '无捕获'}.get(magic, '?'))
if magic in (0x47, 0x48):
    rows = [
        ("0x45400 BIOS  requester", u32(0x63)),
        ("0x45404 DRIVER requester", u32(0x67)),
        ("0x45408 KVMR  requester", u32(0x6B)),
        ("0x4540C DEBUG requester", u32(0x6F)),
        ("0x45410 CTL5  (misc)", u32(0x73)),
        ("0x45504 DC_STATE_EN", u32(0x77)),
        ("0x46430 CHICKEN_DCPR_1", u32(0x7B)),
    ]
    print("寄存器值（复位前最后一刻，写 SLP_EN 时）：")
    for name, v in rows:
        print(f"  {name:28s} = 0x{v:08x}")
    drv = u32(0x67)
    pg1_req = (drv >> 1) & 1
    pg1_state = drv & 1
    pg2_req = (drv >> 3) & 1
    pg2_state = (drv >> 2) & 1
    print(f"  -> DRIVER: PG1 REQ={pg1_req} STATE={pg1_state}  PG2 REQ={pg2_req} STATE={pg2_state}")
    print("  -> 判定：DRIVER REQ=1 => 显示电源域还开着；REQ=0/STATE=0 => 已关（或 MMIO 门控读回 0）")

# ── 4. 0x5E/0x5F（sleepoff 释放前后 0x45404 低字节）────────────
if b[0x5e] != 0 or b[0x5f] != 0:
    print()
    print(f"driver 0x45404 low: before=0x{b[0x5e]:02x} after=0x{b[0x5f]:02x}")

print()
print("判读：")
print("  Q2(入口vs唤醒): 0x60=05 => 入口失败；06/07 => 唤醒失败。")
print("  Q1(谁再请求PG1): 看环 0x31 之后；0x70=PGE 驱动路径，无事件=直接MMIO/DMC。")
print("  关键新数据: SLP_EN 时刻 DRIVER requester 的 PG1 REQ/STATE 是否仍为 1。")

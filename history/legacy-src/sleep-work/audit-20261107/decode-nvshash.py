#!/usr/bin/env python3
"""decode-nvshash.py — 解码 ACPI NVS 全区域哈希对比（-ngreennvshash 实验）。

CMOS 布局：
  0x60         = ACPI 标记（上下文信息，可能被探针清）
  0x63..0x66   = H0 启动参考哈希（kext 加载 +15s，每次启动重写）
  0x67..0x6A   = H_SLP 哈希（写 SLP_EN 前一刻；主份）
  0x6B..0x6E   = H1 空闲参考哈希（kext 加载 +60s）
  0x6F..0x72   = H_SLP 哈希（副份；boot 捕获不碰，跨启动留存）
  0x73         = ★ 判定字节（仅 SLP 捕获写，跨启动留存）：
                   0x01 = H_SLP == 本 boot H0 → NVS 未变
                   0x00 = H_SLP != 本 boot H0 → NVS 被睡眠路径改写
                   0xFF = 无效（哈希失败或 +15s 捕获前就睡了）
  0x7F         = 阶段 magic（0x4D / 0x4F，上下文信息）

★ 核心判据是 0x73 判定字节：它由 kext 在写 SLP_EN 那一刻用「本次启动的 H0」
  与「刚算出的 H_SLP」在内存中直接对比得出——**同一次启动内对比**，对
  「新鲜启动 NVS 逐次变化」（已实测证实）免疫。

哈希算法：FNV-1a 32 位，区域 0x42BC1000..0x42CD6FFF（1,138,688 字节），
排除 FACS（0x42CD5000..0x42CD503F）。

用法（任意一次启动后进 macOS）：
    python3 work/audit-20261107/decode-nvshash.py
"""
import subprocess, re, sys

out = subprocess.run(['ioreg', '-l', '-p', 'IOService'], capture_output=True, text=True).stdout
m = re.search(r'"asus-wake-arm-cmos-5s-all-hex" = "([0-9a-fA-F]+)"', out)
if not m:
    print("MISSING: 找不到 asus-wake-arm-cmos-5s-all-hex（探针未加载？）")
    sys.exit(1)
b = bytes.fromhex(m.group(1))

h0   = int.from_bytes(b[0x63:0x67], 'little')
h1   = int.from_bytes(b[0x6B:0x6F], 'little')
hslp = int.from_bytes(b[0x67:0x6B], 'little')
hdup = int.from_bytes(b[0x6F:0x73], 'little')
verdict = b[0x73]

print("=== 上下文信息 ===")
print(f"0x60 = 0x{b[0x60]:02x}  ", {
    0x00: '无标记（可能被探针清，不代表没睡过）', 0x05: 'SLP_EN 已写',
    0x06: 'LegacyWake', 0x07: 'ExtendedWake'}.get(b[0x60], '?'))
print(f"0x7F = 0x{b[0x7f]:02x}  ", {
    0x4F: 'SLP 捕获已写（本轮干净）', 0x4D: 'boot 参考（SLP magic 可能已被新启动覆盖）',
    0x00: '无'}.get(b[0x7f], '?'))

print()
print("=== NVS 全区域哈希（FNV-1a，排除 FACS；跨启动值逐次变化属正常）===")
print(f"  H0    本启动参考 (+15s): 0x{h0:08x}")
print(f"  H1    本启动参考 (+60s): 0x{h1:08x}")
print(f"  H_SLP 主份 (SLP_EN前)  : 0x{hslp:08x}")
print(f"  H_SLP 副份 (0x6F..72)  : 0x{hdup:08x}")

print()
print("=== 判定（以 0x73 判定字节为准：同一次启动内对比）===")
if verdict == 0x01:
    print("✓ 判定字节 0x01：H_SLP == 本次启动的 H0")
    print("  → macOS 睡眠路径（_PTS 之后到 SLP_EN 之间）没有改写 NVS 任何字节（FACS 除外）。")
    print("  → 「macOS 写脏固件 NVS」假设排除。")
elif verdict == 0x00:
    print("⚠️ 判定字节 0x00：H_SLP != 本次启动的 H0")
    print("  → 睡眠路径改写了 NVS（同 boot 对比，不受跨启动方差影响）——重大嫌疑！")
    print("  下一步：分块哈希定位改的是哪一段，再用 GNVS 布局图给字节命名；")
    print("  并对照 Linux（run-nvs.sh 在 deep S3 前后各一次）判断是否固件公共行为。")
elif verdict == 0xFF:
    print("✗ 判定字节 0xFF：哈希失败（映射异常），或睡眠发生在 +15s 捕获之前。")
    print("  请重跑一轮，睡眠前确保等满 60 秒。")
else:
    print("✗ 判定字节 0x%02x：还没有一次 SLP 捕获（还没睡过，或旧 kext 版本无此字节）。" % verdict)
    print("  装新版 kext（UUID C22C4B6D 之后的版本）并睡一轮后再解码。")

if hslp != 0 and hslp != hdup:
    print()
    print("附注：H_SLP 主副份不一致（旧 kext 没写副份的过渡现象；睡过一轮后自然一致）。")
elif hslp == 0 and verdict not in (0x00, 0x01):
    print()
    print("附注：H_SLP 为 0（尚未有 SLP 捕获）。")
if h0 != 0 and h1 != 0 and h0 != h1:
    print()
    print("附注：H0 != H1（+15s 到 +60s 之间 NVS 有变化；不影响判定字节结论，仅供了解）。")

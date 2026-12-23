#!/bin/bash
# asus-ec-dump.sh — ASUS K3502ZA Linux 侧 EC RAM 只读 dump（对照 macOS 探针窗口）
# 用法：sudo bash asus-ec-dump.sh [输出目录]
# 默认输出：./ec-dump-<时间戳>/
#
# 只读操作，不写任何 EC 寄存器、不改睡眠行为。
# 对应 macOS 探针的窗口：物理 0xFE0D0000，192KiB（ECW1=+0x380, ECW2=+0x700, ECW3=+0xCF0）
set -u

OUT="${1:-./ec-dump-$(date -u +%Y%m%d-%H%M%SZ)}"
mkdir -p "$OUT"

echo "=== 1. 身份信息 ==="
uname -a | tee "$OUT/identity.txt"
cat /etc/os-release 2>/dev/null | head -3 | tee -a "$OUT/identity.txt"
uptime | tee -a "$OUT/identity.txt"

echo
echo "=== 2. 尝试 A：/sys/kernel/debug/pmc_core 或 ec 内存映射 ==="
# 方法 A1：通过 /dev/mem 直接读 0xFE0D0000 起 192KiB（最直接，与 macOS 探针完全对齐）
if [ -c /dev/mem ]; then
    echo "方法 A1: dd 从 /dev/mem 读 0xFE0D0000 (192KiB)"
    dd if=/dev/mem of="$OUT/ec-ram-0xFE0D0000.bin" \
       bs=4096 skip=$((0xFE0D0000/4096)) count=48 2>"$OUT/dd-stderr.txt" \
       && echo "  OK: $OUT/ec-ram-0xFE0D0000.bin" \
       || echo "  失败（可能 CONFIG_STRICT_DEVMEM 限制），见 $OUT/dd-stderr.txt"
else
    echo "  /dev/mem 不存在，跳过 A1"
fi

echo
echo "=== 3. 尝试 B：acpi_ec / sysfs 只读接口 ==="
for f in /sys/kernel/debug/ec/ec0/io /sys/bus/acpi/devices/PNP0C09:00/physical_node; do
    if [ -e "$f" ]; then
        echo "发现: $f"
        ls -la "$f" 2>/dev/null | tee -a "$OUT/ec-sysfs.txt"
    fi
done

echo
echo "=== 4. 尝试 C：ectool（如果安装了） ==="
if command -v ectool >/dev/null 2>&1; then
    ectool version 2>&1 | tee "$OUT/ectool-version.txt"
    ectool ecinfo 2>&1 | tee "$OUT/ectool-ecinfo.txt" || true
else
    echo "ectool 未安装（不影响 A1 路径）"
fi

echo
echo "=== 5. EC 相关内核日志 ==="
dmesg 2>/dev/null | grep -iE '\bec\b|EC0|embedded' | tail -30 | tee "$OUT/dmesg-ec.txt" || \
    sudo dmesg | grep -iE '\bec\b|EC0|embedded' | tail -30 | tee "$OUT/dmesg-ec.txt"

echo
echo "=== 6. 汇总 ==="
if [ -s "$OUT/ec-ram-0xFE0D0000.bin" ]; then
    SIZE=$(stat -c%s "$OUT/ec-ram-0xFE0D0000.bin" 2>/dev/null || stat -f%z "$OUT/ec-ram-0xFE0D0000.bin")
    SHA=$(sha256sum "$OUT/ec-ram-0xFE0D0000.bin" | cut -d' ' -f1)
    echo "dump: $SIZE bytes, sha256=$SHA"
    echo
    echo "非 0x00/0xFF 字节分布（与 macOS 探针同格式）："
    python3 - "$OUT/ec-ram-0xFE0D0000.bin" <<'PYEOF'
import sys
data = open(sys.argv[1], 'rb').read()
nz = [(i, b) for i, b in enumerate(data) if b not in (0x00, 0xFF)]
print(f"  非 0/FF 字节数: {len(nz)}")
for i, b in nz[:50]:
    zone = "ECW1" if 0x380 <= i < 0x400 else "ECW2" if 0x700 <= i < 0x780 else "ECW3" if i >= 0xCF0 else "其他"
    rel = i - (0x380 if zone == "ECW1" else 0x700 if zone == "ECW2" else 0xCF0 if zone == "ECW3" else 0)
    print(f"  +0x{i:05x} [{zone}{f'+0x{rel:02x}' if zone != '其他' else ''}] = 0x{b:02x}")
if len(nz) > 50:
    print(f"  ... 共 {len(nz)} 处")
PYEOF
else
    echo "⚠️  A1 dump 失败。把 $OUT/dd-stderr.txt 的内容发回去。"
fi

echo
echo "完成。把整个 $OUT 目录发回给 Claude。"

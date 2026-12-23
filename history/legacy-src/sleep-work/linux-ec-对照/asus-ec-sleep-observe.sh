#!/bin/bash
# asus-ec-sleep-observe.sh — ASUS K3502ZA Linux 侧睡眠前后 EC 只读观测
# 用法：sudo bash asus-ec-sleep-observe.sh [输出目录]
# 默认输出：./ec-sleep-observe-<UTC时间戳>/
#
# 只读原则：不写任何 EC 寄存器/端口；ec_sys 以 write_support=0 加载（纯只读）。
# 睡眠动作（echo mem）是唯一写操作，且只写内核电源接口，不碰 EC。
# 若脚本中断，所有已采集文件保留在输出目录。
set -u

OUT="${1:-./ec-sleep-observe-$(date -u +%Y%m%d-%H%M%SZ)}"
mkdir -p "$OUT"
LOG="$OUT/summary.txt"
echo "=== ASUS EC 睡眠观测 $(date -u +%FT%TZ) ===" | tee "$LOG"

# ---------- 0. 身份 ----------
{
  echo "--- identity ---"
  uname -a
  grep -E 'PRETTY_NAME' /etc/os-release 2>/dev/null
  uptime
} | tee -a "$LOG"

# ---------- 1. 加载 ec_sys 只读 ----------
echo
echo "[1/6] 加载 ec_sys（write_support=0，只读）" | tee -a "$LOG"
if ! modprobe ec_sys write_support=0 2>>"$LOG"; then
    echo "  modprobe ec_sys 失败，尝试不带参数" | tee -a "$LOG"
    modprobe ec_sys 2>>"$LOG" || {
        echo "  ✗ ec_sys 不可用（内核未编译 CONFIG_ACPI_EC_SYS 或模块缺失）" | tee -a "$LOG"
        echo "  兜底：仍会采集 dmesg 与 /dev/mem ECW 窗口" | tee -a "$LOG"
    }
fi

IO=/sys/kernel/debug/ec/ec0/io
HAVE_IO=0
if [ -r "$IO" ]; then
    HAVE_IO=1
    echo "  ec0/io 可读: $IO" | tee -a "$LOG"
else
    echo "  ✗ $IO 不可读" | tee -a "$LOG"
fi

snapshot_io() {
    local tag="$1"
    if [ "$HAVE_IO" = 1 ]; then
        od -A x -t x1 "$IO" > "$OUT/io-$tag.txt" 2>/dev/null \
            && echo "  io-$tag.txt 已保存 ($(wc -l < "$OUT/io-$tag.txt") 行)" | tee -a "$LOG"
    fi
}

# ---------- 2. 睡前基线 ----------
echo
echo "[2/6] 睡前 EC 快照" | tee -a "$LOG"
snapshot_io "before"
dmesg 2>/dev/null | grep -iE 'acpi.*ec|embedded|_Q[0-9A-F]' | tail -40 > "$OUT/dmesg-before.txt"
echo "  dmesg-before.txt 已保存" | tee -a "$LOG"

# mem_sleep 当前模式
if [ -f /sys/power/mem_sleep ]; then
    grep -o '\[[a-z]*\]' /sys/power/mem_sleep | tee -a "$LOG"
    cat /sys/power/mem_sleep > "$OUT/mem_sleep-before.txt"
fi

# ---------- 3. 记录墙钟 ----------
date -u +%s > "$OUT/t-before"

# ---------- 4. 执行 deep S3 ----------
echo
echo "[3/6] 5 秒后进入 deep S3（若当前模式非 deep 会先切换）" | tee -a "$LOG"
if [ -f /sys/power/mem_sleep ]; then
    if ! grep -q '\[deep\]' /sys/power/mem_sleep; then
        echo deep > /sys/power/mem_sleep 2>>"$LOG" \
            && echo "  mem_sleep -> deep" | tee -a "$LOG" \
            || echo "  ✗ 无法切换 deep（BIOS 可能只支持 s2idle）" | tee -a "$LOG"
    else
        echo "  已是 deep" | tee -a "$LOG"
    fi
fi
sleep 5
echo mem > /sys/power/state
RC=$?
date -u +%s > "$OUT/t-after"
echo "  echo mem 返回 rc=$RC；醒来时刻 $(date -u +%FT%TZ)" | tee -a "$LOG"

# ---------- 5. 醒后快照 ----------
echo
echo "[4/6] 醒后 EC 快照" | tee -a "$LOG"
snapshot_io "after"
dmesg 2>/dev/null | grep -iE 'acpi.*ec|embedded|_Q[0-9A-F]|suspend|resume|PM:' | tail -80 > "$OUT/dmesg-after.txt"
echo "  dmesg-after.txt 已保存" | tee -a "$LOG"
if [ -f /sys/power/mem_sleep ]; then cat /sys/power/mem_sleep > "$OUT/mem_sleep-after.txt"; fi

# ---------- 6. 补充 ECW 共享内存窗口（0xFE0D0000 192KiB，与 macOS 探针对齐） ----------
echo
echo "[5/6] ECW 共享内存窗口 dump（/dev/mem，与 macOS 探针同地址）" | tee -a "$LOG"
if [ -c /dev/mem ]; then
    dd if=/dev/mem of="$OUT/ecw-0xFE0D0000-after.bin" \
       bs=4096 skip=$((0xFE0D0000/4096)) count=48 2>>"$LOG" \
       && echo "  ecw-0xFE0D0000-after.bin 已保存 (192KiB)" | tee -a "$LOG" \
       || echo "  ✗ /dev/mem 读取失败（STRICT_DEVMEM）" | tee -a "$LOG"
fi

# ---------- 7. 自动 diff ----------
echo
echo "[6/6] io-before vs io-after 自动 diff" | tee -a "$LOG"
if [ -s "$OUT/io-before.txt" ] && [ -s "$OUT/io-after.txt" ]; then
    diff "$OUT/io-before.txt" "$OUT/io-after.txt" > "$OUT/io-diff.txt" 2>&1
    if [ -s "$OUT/io-diff.txt" ]; then
        echo "  --- 差异行（前 40 行）---" | tee -a "$LOG"
        head -40 "$OUT/io-diff.txt" | tee -a "$LOG"
    else
        echo "  io 镜像无差异" | tee -a "$LOG"
    fi
fi

# 汇总墙钟差
if [ -s "$OUT/t-before" ] && [ -s "$OUT/t-after" ]; then
    DT=$(( $(cat "$OUT/t-after") - $(cat "$OUT/t-before") ))
    echo "  睡眠墙钟时长约 ${DT}s" | tee -a "$LOG"
fi

echo
echo "=== 完成。打包发回：$OUT ==="
tar czf "$OUT.tar.gz" "$OUT" 2>/dev/null && echo "已打包: $OUT.tar.gz" | tee -a "$LOG"

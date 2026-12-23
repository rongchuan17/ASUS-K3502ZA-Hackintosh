#!/bin/bash
# run.sh — 在 Linux 里构建并加载 genpmcon_probe，进 deep S3，抓写 SLP_EN 时刻的 GEN_PMCON_A/B。
#
# 用法（在 Ubuntu 里，以 root 运行）：
#   sudo bash /media/$USER/OC/linux-genpmcon/run.sh
#
# 流程：
#   1) 检查/安装 build 工具 + 内核头
#   2) make 编译 genpmcon_probe.ko
#   3) 清 dmesg -> insmod -> 确认加载
#   4) 确认并切到 deep -> echo mem > /sys/power/state（睡眠）
#   5) 约 30 秒后按电源键唤醒
#   6) 读 dmesg 里的 "GENPMCON" 行 + /dev/mem 前后快照
#   7) rmmod 清理
#
# 关键判读：看 dmesg 里 "GENPMCON PM1_CNT=0x1401"（SLP_TYP 写，无 SLP_EN）和
#   "GENPMCON PM1_CNT=0x3401"（SLP_EN 写）两行的 A 值 bit21(MEM_SR)：
#   - SLP_EN 写那一刻 MEM_SR=0 -> Linux 正常，macOS 的 MEM_SR=1 是 macOS 特有（异常）
#   - SLP_EN 写那一刻 MEM_SR=1 -> 正常，macOS 的发现不是根因
set -u

BASE=$(cd -- "$(dirname -- "$0")" && pwd -P)
OUT="$BASE/genpmcon-result-$(date -u +%Y%m%d-%H%M%SZ)"
mkdir -p "$OUT"
cd "$BASE"

echo "=== genpmcon_probe 运行脚本 ==="
echo "输出目录：$OUT"

# ---- 1. 检查/装依赖 ----
if ! command -v make >/dev/null 2>&1 || ! command -v gcc >/dev/null 2>&1; then
    echo "缺少 make/gcc，尝试安装 build-essential ..."
    apt-get update -y >"$OUT/apt.log" 2>&1 || true
    apt-get install -y build-essential >>"$OUT/apt.log" 2>&1 || {
        echo "安装 build-essential 失败，请看 $OUT/apt.log"; exit 1; }
fi
KHEADERS="/lib/modules/$(uname -r)/build"
if [ ! -d "$KHEADERS" ]; then
    echo "缺少内核头 $KHEADERS，尝试安装 linux-headers-$(uname -r) ..."
    apt-get install -y "linux-headers-$(uname -r)" >>"$OUT/apt.log" 2>&1 || {
        echo "安装内核头失败。此脚本需要内核头才能编译模块。"; exit 1; }
fi

# ---- 2. 编译 ----
echo "编译模块 ..."
make >"$OUT/make.log" 2>&1 || { echo "编译失败，请看 $OUT/make.log"; exit 1; }
[ -f genpmcon_probe.ko ] || { echo "找不到 genpmcon_probe.ko"; exit 1; }
echo "编译 OK：genpmcon_probe.ko"

# ---- 3. 加载 + 前后快照 ----
snapshot_pmcon() {
    local phase=$1
    if [ -c /dev/mem ]; then
        # GEN_PMCON_A=0xFE001020, B=0xFE001024（读 4 字节）
        dd if=/dev/mem of="$OUT/genpmcon-$phase.bin" bs=1 skip=$((0xFE001020)) count=8 \
           2>>"$OUT/devmem.log" || true
        if [ -s "$OUT/genpmcon-$phase.bin" ]; then
            od -A x -t x4 -v "$OUT/genpmcon-$phase.bin" > "$OUT/genpmcon-$phase.txt" 2>/dev/null || \
            od -A x -t x1 -v "$OUT/genpmcon-$phase.bin" > "$OUT/genpmcon-$phase.txt"
        fi
    else
        echo "/dev/mem 不存在（可能需要内核参数 iomem=relaxed）" > "$OUT/genpmcon-$phase.txt"
    fi
}

snapshot_pmcon before
cat /proc/cmdline > "$OUT/cmdline.txt"
cat /sys/power/mem_sleep > "$OUT/mem_sleep-before.txt"
cat /proc/sys/kernel/random/boot_id > "$OUT/boot-before.txt"

dmesg -C 2>/dev/null || true
insmod genpmcon_probe.ko || { echo "insmod 失败"; dmesg | tail -20; exit 1; }
lsmod | grep genpmcon > "$OUT/lsmod.txt" || { echo "模块未加载"; exit 1; }
echo "模块已加载。dmesg 里应能看到 'genpmcon: loaded'。"

# ---- 4. 切 deep + 睡眠 ----
if grep -qw deep /sys/power/mem_sleep; then
    echo deep > /sys/power/mem_sleep
fi
cat /sys/power/mem_sleep > "$OUT/mem_sleep-set.txt"
echo
echo "即将进入 deep S3。约 30 秒后，用你之前在 Linux 成功唤醒的方式（电源键）唤醒。"
echo
sync -f "$OUT" 2>/dev/null || sync
echo mem > /sys/power/state || echo "suspend 返回非零 rc=$?" > "$OUT/suspend-rc.txt"
echo "已唤醒。"

# ---- 5. 读结果 ----
dmesg > "$OUT/dmesg-after.txt"
grep -i 'GENPMCON\|genpmcon' "$OUT/dmesg-after.txt" > "$OUT/genpmcon-lines.txt" || true
snapshot_pmcon after
cat /proc/sys/kernel/random/boot_id > "$OUT/boot-after.txt"
cat /sys/power/mem_sleep > "$OUT/mem_sleep-after.txt"

# ---- 6. 清理 ----
rmmod genpmcon_probe.ko 2>/dev/null || true
make clean >/dev/null 2>&1 || true

echo
echo "=== 结果 ==="
echo "GENPMCON 捕获行（dmesg）："
if [ -s "$OUT/genpmcon-lines.txt" ]; then
    cat "$OUT/genpmcon-lines.txt"
else
    echo "  （没有 GENPMCON 行 —— 可能睡眠没真正触发 PM1_CNT 写，或模块没钩到）"
fi
echo
echo "GEN_PMCON_A/B 前后快照："
for p in before after; do
    if [ -s "$OUT/genpmcon-$p.txt" ]; then
        echo "  [$p]"; sed -n '1,4p' "$OUT/genpmcon-$p.txt"
    fi
done
echo
echo "boot_id 前后："
echo "  before: $(cat "$OUT/boot-before.txt" 2>/dev/null)"
echo "  after : $(cat "$OUT/boot-after.txt" 2>/dev/null)"
if cmp -s "$OUT/boot-before.txt" "$OUT/boot-after.txt"; then
    echo "  -> boot_id 不变（成功 S3 并恢复，不是复位）"
else
    echo "  -> boot_id 变了（说明这轮是复位/重启，数据仍有效但注意解读）"
fi
echo
echo "完整输出目录：$OUT"
echo "把 genpmcon-lines.txt 和 genpmcon-{before,after}.txt 的内容发回分析。"

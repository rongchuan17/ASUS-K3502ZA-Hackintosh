#!/bin/bash
# run-hibcal.sh — Linux S4 休眠阳性校准：验证 EC 的 0x04F6=0xB1 是否对应
# 「PCH 同时断言 SLP_S3# + SLP_S4#」（即真 S4 信号）。
#
# 原理：Linux 休眠(S4, SLP_TYP=6)时 PCH 同时拉低 SLP_S3# 和 SLP_S4#。
# EC 入口轮询会看到 bit0 低 + bit1 低 → 写 0x04F6=0xB1 → 走关机序列。
# 若休眠后读回 0x04F6=0xB1，就独立校准了 0xB1 的语义：
#   「EC 看到的就是 S4/S5 双线低信号」——与 macOS 故障轮完全一致。
#
# 前提：有可用的 swap（休眠需要 swap >= 内存）。
# 用法（root）:  sudo bash run-hibcal.sh
set -u
cd "$(dirname "$0")"

echo "=== 检查 swap ==="
SWAP_KB=$(awk '/SwapTotal/{print $2}' /proc/meminfo)
if [ "${SWAP_KB:-0}" -lt 2000000 ]; then
    echo "swap 只有 ${SWAP_KB} KB，休眠需要 swap >= 内存（本机内存远大于此），无法测试"
    echo "若想测试：先建一个 >= 16GB 的 swap 文件，再重跑本脚本"
    exit 1
fi
echo "swap = $((SWAP_KB/1024)) MB，足够"

echo
echo "=== 编译 rr_read（清 0x04F6 用）==="
gcc -O2 -o rr_read rr_read.c || exit 1

echo
echo "=== 1. 清 0x04F6 并读回确认 ==="
./rr_read -w 04F6=00
./rr_read 04F6

echo
echo "=== 2. 休眠（echo disk > /sys/power/state）==="
echo "BOOT_ID_BEFORE=$(cat /proc/sys/kernel/random/boot_id)" > /tmp/hibcal.env
cat /proc/sys/kernel/random/boot_id
echo "3 秒后进入休眠；唤醒时按电源键。"
sleep 3
echo disk > /sys/power/state || { echo "休眠触发失败"; exit 1; }

echo
echo "=== 3. 已恢复，对比 boot_id（不变 = 真休眠恢复）==="
. /tmp/hibcal.env
NOW=$(cat /proc/sys/kernel/random/boot_id)
echo "before: $BOOT_ID_BEFORE"
echo "after : $NOW"
[ "$BOOT_ID_BEFORE" = "$NOW" ] && echo "✓ boot_id 不变：真休眠恢复" || echo "✗ boot_id 变了：这不是休眠恢复"

echo
echo "=== 4. 读 0x04F6（关键判读）==="
./rr_read 04F6
echo
echo "判读："
echo "  0xB1 → EC 在 S4 入口读到 SLP_S3#低 + SLP_S4#低 → 0xB1 语义校准成功"
echo "         （证明 macOS 故障轮的 0xB1 = EC 看到了与真 S4 相同的双线低信号）"
echo "  0xB4 → EC 先进了 S3 再看到 S4# 低（与预期不符，需检查休眠路径）"
echo "  0x00 → 本轮没走 EC 关机分支（休眠可能没真触发）"

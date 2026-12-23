#!/bin/bash
# run-s3req-test.sh — 验证 EC「主机请求 S3」路径（0x04F2=3 → 0xB47A）是否可用。
#
# 背景：macOS 睡眠失败的直接机制是 EC 常规入口轮询读到 0x3202 bit1(SLP_S4#) 低，
# 走 S4/S5 关机（0x04F6=0xB1）。EC 固件另有一条「主机请求」路径（0x04F2=3），
# 只等 SLP_S3# 断言就进 S3，不检查 bit1——是潜在绕过点。
# 疑点：请求路径入口 ae10 会把 0x1120.bit2 置位，而等待循环把 bit2 置位当作
# 「中止」条件——静态分析无法确定循环会不会立即中止。
#
# 本脚本在 Linux S0 下做【安全静态测试】（不睡眠、不触发电源序列）：
#   写 0x04F2=3 → 观察 0x04F2 / 0x04F1 / 0x1120 / 0x3202 的变化。
# 判读：
#   - 0x04F2 保持 3      → 等待循环真的在等 SLP_S3#（后门可行）
#   - 0x04F2 变回 0      → 请求被立即中止（需要先清 0x1120.bit2 再试，见测试 2）
#
# 用法（Ubuntu 里，root）:  sudo bash run-s3req-test.sh
set -u
cd "$(dirname "$0")"

echo "=== 编译 rr_read ==="
gcc -O2 -o rr_read rr_read.c || exit 1

echo
echo "=== 当前状态（基线）==="
./rr_read 04F2 04F1 1120 3202

echo
echo "=== 测试 1：写 0x04F2=3，观察 2 秒 ==="
./rr_read -w 04F2=03
sleep 2
./rr_read 04F2 04F1 1120 3202

echo
echo "=== 测试 2（若 0x04F2 变回 0 才需要）：清 0x1120.bit2 后再写 ==="
echo "先看当前 0x1120 值，把它 & ~0x04 后写回，再写 0x04F2=3"
echo "（0x1120 当前值以上面输出为准；默认按 0x00 处理）"
./rr_read -w 1120=00
./rr_read -w 04F2=03
sleep 2
./rr_read 04F2 04F1 1120 3202

echo
echo "--- 判读 ---"
echo "0x04F2 = 3 且保持 3   → 请求在等待 SLP_S3#（后门可行，可做 macOS kext 方案）"
echo "0x04F2 = 0            → 请求被中止（见上方两种测试各自的差异）"
echo "0x04F1 = 3            → 请求被提交（在 S0 下不应发生；若发生说明 bit0 被误读，需注意）"
echo "0x1120 bit2 = 1       → 中止标志已置位（测试 2 会先清它）"
echo ""
echo "测试后建议把 0x04F2 清回 0：sudo ./rr_read -w 04F2=00"

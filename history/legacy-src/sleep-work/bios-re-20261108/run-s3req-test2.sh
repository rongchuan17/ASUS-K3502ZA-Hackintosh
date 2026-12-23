#!/bin/bash
# run-s3req-test2.sh — 验证 EC「主机睡眠请求」锁存机制（0x0E65=类型 + 0x0E68=有效）。
#
# 背景：直接写 0x04F2=3 已被实证证伪（S0 下请求立即中止，见 run-s3req-test.sh）。
# 固件的真实设计流：主机先把「睡眠类型」锁存进 0x0E65（3=S3），置 0x0E68（有效标志），
# EC 在合适的时机（推测：SLP_S3# 断言后）由 0xD8E2 把锁存搬到 0x04F2，再经请求路径
# 提交（此时 bit0 已低，直接提交、跳过中止检查）。
#
# 本脚本在 Linux S0 下做【安全静态测试】：
#   1) 写锁存（0x0E65=3, 0x0E68=1）→ 2 秒后读回：
#       锁存仍在 → EC 没有在 S0 消费它（等到睡眠信号才处理）→ 锁存路线可行
#       锁存被清/被改 → EC 在 S0 就消费了 → 锁存路线也可能失效，需进一步分析
#   2) 高频采样 0x04F2（0.5 秒 × 10 次），看有没有「锁存→请求→提交/中止」的瞬时活动
#
# 用法（Ubuntu 里，root）:  sudo bash run-s3req-test2.sh
set -u
cd "$(dirname "$0")"

echo "=== 编译 rr_read ==="
gcc -O2 -o rr_read rr_read.c || exit 1

echo
echo "=== 基线（写锁存前）==="
./rr_read 0E65 0E68 04F2 04F1

echo
echo "=== 写锁存：0x0E65=3（S3），0x0E68=1（有效）——单 -w 后跟两个 addr=value ==="
./rr_read -w 0E65=03 0E68=01

echo
echo "=== 高频采样 0x04F2 / 0x04F1（0.3 秒 × 10 次，捕捉瞬时活动）==="
for i in 1 2 3 4 5 6 7 8 9 10; do
    ./rr_read 0E65 0E68 04F2 04F1 1120 | tr '\n' ' '
    echo ""
    sleep 0.3
done

echo
echo "=== 2 秒后终态 ==="
./rr_read 0E65 0E68 04F2 04F1 1120

echo
echo "--- 判读 ---"
echo "0x0E65=03 / 0x0E68=01 保持不动 → EC 没有在 S0 消费锁存 → 锁存路线可行"
echo "   （macOS 侧可在 SLP_EN 前写锁存，EC 在 S3# 断言后自己提交进 S3）"
echo "0x0E68 变 0 / 0x0E65 被改 → EC 在 S0 就消费了锁存 → 路线存疑"
echo "0x04F2 采样中出现 03 → 锁存被搬运到请求寄存器（观察它之后是否被提交或中止）"
echo "0x04F1=03 → 提交发生（S0 下不应出现；出现则说明机制时序与我们预期不同）"
echo ""
echo "测试后清理锁存：sudo ./rr_read -w 0E65=00 -w 0E68=00"

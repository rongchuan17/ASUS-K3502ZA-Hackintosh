#!/bin/bash
# run-rr.sh — 编译并运行 RR_M 读 / WR_M 写（EC XRAM 关键寄存器）。
# 用法（Ubuntu 里，root）:
#   sudo bash run-rr.sh                  # 读默认关键寄存器
#   sudo bash run-rr.sh 04F6             # 只读 0x04F6
#   sudo bash run-rr.sh -w 04F6=00       # 写 0x04F6 = 0x00（清零对照用）
set -u
cd "$(dirname "$0")"

echo "=== 编译 rr_read ==="
if ! command -v gcc >/dev/null 2>&1; then
    echo "缺 gcc，尝试安装 build-essential ..."
    apt-get update -y >/dev/null 2>&1 || true
    apt-get install -y build-essential >/dev/null 2>&1 || { echo "安装失败"; exit 1; }
fi
gcc -O2 -o rr_read rr_read.c || { echo "编译失败"; exit 1; }
echo "编译 OK"

echo
echo "=== 读 EC XRAM（当前时刻）==="
./rr_read "$@"

echo
echo "--- 说明 ---"
echo "0x04F1 = EC 电源状态 (0=S0, 3=S3 入口, 5=S5/关机)"
echo "0x04F6 = 关机原因码："
echo "         0xB1 = 入口轮询就读到 SLP_S3#低 + SLP_S4#也低 → 直接走 S4/S5（实测确认）"
echo "         0xB4 = 已进 S3(状态3)后 SLP_S4# 才拉低 → S3→S5"
echo "         0xA1 = GPIO 0x1605.bit4 关机分支"
echo "0x04FE = 事件记录 (0x31/0x35=S3 退出, 0x55=深状态经 SLP_S4#高返回 S0)"
echo "0x3202 = eSPI VW Index 2 (bit0=SLP_S3# 低有效, bit1=SLP_S4# 低有效)"
echo "0xFF 表示读超时（协议没握手成功）"

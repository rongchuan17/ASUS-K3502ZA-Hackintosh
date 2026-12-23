#!/bin/bash
# asus-pci-dstate.sh — Linux 侧 PCI 设备列表 + D-state 读取（对照 macOS 捕获）。
# 用途：拿到这台机器每个 PCI 设备的名称/ID，用来把 macOS 捕获里的设备号(0x00..0x1f)映射成名字。
# 用法（root）：sudo bash asus-pci-dstate.sh [输出目录]
set -u

OUT="${1:-/tmp/asus-pci-dstate}"
mkdir -p "$OUT"

echo "=== 1. PCI 设备列表（lspci -nn）==="
if command -v lspci >/dev/null 2>&1; then
    lspci -nn 2>/dev/null | tee "$OUT/lspci.txt"
else
    echo "!! lspci 不可用。请先安装：sudo apt install pciutils"
    exit 1
fi

echo
echo "=== 2. bus 0 各设备的 PMCSR D-state（setpci 读，验证格式）==="
echo "（注意：清醒状态下几乎全是 D0；要抓『睡前 D3』需挂到 suspend hook）"
for dev in $(seq 0 31); do
    d=$(printf "%02x" $dev)
    val=$(setpci -s 00:$d.0 CAP_PM+4.w 2>/dev/null || echo "")
    if [ -n "$val" ]; then
        v=$((16#$val)) 2>/dev/null
        ds=$(( v & 0x3 ))
        echo "00:$d.0  PMCSR=0x$val  D-state=D$ds" | tee -a "$OUT/dstate.txt"
    else
        echo "00:$d.0  无 PM capability 或不存在" | tee -a "$OUT/dstate.txt"
    fi
done

echo
echo "=== 3. runtime 电源控制（可选参考）==="
cat /sys/bus/pci/devices/*/power/control 2>/dev/null | sort | uniq -c

echo
echo "输出文件：$OUT/lspci.txt、$OUT/dstate.txt"
echo "把这两个文件发回。"

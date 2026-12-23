#!/bin/bash
# 自动抓取 PM timeout —— 睡眠早退后立刻运行，循环监视 dmesg
# 用法：sudo bash 自动抓取PM超时.sh
# 先睡眠，10 秒后按键回桌面，然后立刻运行本脚本。
# 它每 2 秒读一次 dmesg，发现 PM notification timeout 就保存并退出；
# 也保存每次快照到 /tmp/pm-timeout-watch/ 供事后分析。
set -u
OUT=/tmp/pm-timeout-watch
mkdir -p "$OUT"
echo "开始监视 $(date '+%H:%M:%S')——现在重新去睡眠一次也行，脚本会持续看。"
echo "按 Ctrl-C 停止。"
i=0
while true; do
    i=$((i+1))
    dmesg | grep -iE 'notification timeout|PM .*timeout' > "$OUT/hit-$i.txt" 2>/dev/null
    if [ -s "$OUT/hit-$i.txt" ]; then
        echo "★★★ 抓到了！（$OUT/hit-$i.txt）"
        cat "$OUT/hit-$i.txt"
        cp "$OUT/hit-$i.txt" "$OUT/FINAL-HIT.txt"
        break
    fi
    sleep 2
done

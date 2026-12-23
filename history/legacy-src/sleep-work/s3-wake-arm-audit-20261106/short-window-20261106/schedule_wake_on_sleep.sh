#!/bin/bash
# 在检测到 darkwakelinger（睡眠请求）后，安排 T+23 秒的 RTC 唤醒。
# 只读 pmset 状态 + 登记一次 wake；不执行睡眠/重启/关机。
# 用法：sudo -v; sudo bash schedule_wake_on_sleep.sh &
#       然后在几秒内从苹果菜单点“睡眠”。
set -u
out="/Users/a123456/Documents/ASUS-K3502ZA-睡眠问题/work/s3-wake-arm-audit-20261106/short-window-20261106/schedule.log"
mkdir -p "$(dirname "$out")"
echo "=== script start $(date '+%Y-%m-%d %H:%M:%S.%N') ===" >>"$out"

# 等待 powerd 的 darkwakelinger 断言（睡眠请求已发出，dark wake 开始）。
# 15 秒 dark wake 内用户态仍在运行，因此有时间登记闹钟。
for _ in $(seq 1 300); do
    if pmset -g assertions 2>/dev/null | grep -q 'darkwakelinger'; then
        break
    fi
    sleep 0.1
done

detected=$(date '+%Y-%m-%d %H:%M:%S.%N')
if ! pmset -g assertions 2>/dev/null | grep -q 'darkwakelinger'; then
    echo "detected=NO darkwakelinger; no wake scheduled" >>"$out"
    exit 1
fi

target=$(date -v+23S '+%m/%d/%y %H:%M:%S')
echo "detected=$detected target=$target" >>"$out"
pmset schedule wake "$target" >>"$out" 2>&1
rc=$?
echo "pmset_rc=$rc" >>"$out"
pmset -g sched >>"$out" 2>&1
exit "$rc"

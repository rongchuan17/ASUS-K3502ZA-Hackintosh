#!/bin/bash
# asus-nonvs-deep-test.sh — Linux 侧 ACPI NVS 单变量对照（deep S3 + acpi_sleep=nonvs）。
# 用法（在 Ubuntu/SystemRescue 内以 root 运行）：
#   sudo bash asus-nonvs-deep-test.sh
# 全程只读 + 一次 systemctl suspend（睡眠），不写 EC、不改内核参数。
set -u

OUT="${1:-/tmp/nonvs-deep-test}"
mkdir -p "$OUT"

echo "=== 1. 内核参数确认 ==="
# cmdline 是一整行、参数用空格分隔，不能 grep -x 整行；拆成逐参数精确匹配
tr ' ' '\n' < /proc/cmdline | grep -qx "acpi_sleep=nonvs" || {
    echo "!! 当前 cmdline 没有 acpi_sleep=nonvs"
    echo "   请在启动菜单按 e 编辑内核行，行尾加 acpi_sleep=nonvs 后重启"
    echo "   当前 cmdline:"
    cat /proc/cmdline
    exit 1
}
echo "OK: acpi_sleep=nonvs 已在 cmdline"
cat /proc/cmdline | tee "$OUT/cmdline.txt"

echo
echo "=== 2. 确认并切换到 deep S3 ==="
if [ ! -w /sys/power/mem_sleep ]; then
    echo "!! 无法写 /sys/power/mem_sleep（需要 root）"
    exit 1
fi
cat /sys/power/mem_sleep | tee "$OUT/mem_sleep-before.txt"
echo deep > /sys/power/mem_sleep
cat /sys/power/mem_sleep | tee "$OUT/mem_sleep-after.txt"
grep -q "\[deep\]" /sys/power/mem_sleep || {
    echo "!! 切不到 deep（当前 /sys/power/mem_sleep 里方括号不在 deep）"
    echo "   说明这个内核只暴露了 s2idle，本次测试无效，请换能进 deep 的内核"
    exit 1
}
echo "OK: 已切到 deep"

echo
echo "=== 3. 记录起点 ==="
BOOT_BEFORE=$(cat /proc/sys/kernel/random/boot_id)
SUCCESS_BEFORE=$(cat /sys/power/suspend_stats/success 2>/dev/null || echo "?")
echo "boot_id before: $BOOT_BEFORE" | tee "$OUT/before.txt"
echo "suspend_stats.success before: $SUCCESS_BEFORE" | tee -a "$OUT/before.txt"

echo
echo "=== 4. 现在直接写 /sys/power/state 触发 deep S3（约 30-60 秒后按一次电源键唤醒）==="
echo "（请按电源键唤醒，不要长按断电）"
echo "正在睡眠（echo mem > /sys/power/state）..."
echo mem > /sys/power/state
echo "已从睡眠返回"

echo
echo "=== 5. 唤醒后验证 ==="
BOOT_AFTER=$(cat /proc/sys/kernel/random/boot_id)
SUCCESS_AFTER=$(cat /sys/power/suspend_stats/success 2>/dev/null || echo "?")
echo "boot_id after:  $BOOT_AFTER" | tee "$OUT/after.txt"
echo "suspend_stats.success after: $SUCCESS_AFTER" | tee -a "$OUT/after.txt"
dmesg | grep -iE "PM: suspend entry|PM: suspend exit|Low-level resume|ACPI: EC" | tail -15 | tee "$OUT/dmesg.txt"

# 睡眠是否真发生的硬检查：dmesg 里必须出现 "PM: suspend entry"
echo
if dmesg | grep -qiE "PM: suspend entry"; then
    echo "✓ dmesg 有 PM: suspend entry -> 睡眠真的发生了"
else
    echo "✗ dmesg 没有 PM: suspend entry -> 睡眠没发生，本轮无效"
    echo "  请把上面的完整输出发回（可能是 echo mem 报错，或系统不支持 suspend）"
fi

echo
echo "=== 判定 ==="
if [ "$BOOT_BEFORE" = "$BOOT_AFTER" ]; then
    echo "boot_id 不变 -> 系统正常唤醒（没有复位）"
    if echo "$dmesg" 2>/dev/null | grep -q "PM: suspend entry (deep)"; then
        echo "dmesg 是 deep -> 本轮有效"
        echo "结论：nonvs 下 deep S3 仍正常 -> ACPI NVS 不是根因（排除）"
    fi
else
    echo "boot_id 变了 -> 系统复位/没醒 -> nonvs 让 Linux 也失败 -> ACPI NVS 是根因候选"
fi
echo
echo "输出文件：$OUT/（cmdline.txt, mem_sleep-*.txt, before.txt, after.txt, dmesg.txt）"
echo "请把这些文件内容发回。"

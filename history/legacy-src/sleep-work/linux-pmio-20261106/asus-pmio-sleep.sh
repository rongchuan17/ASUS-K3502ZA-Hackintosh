#!/bin/bash
# Record native EC port traffic and ACPI shared-memory write requests.
set -euo pipefail
mode=--deep-sleep
pmio=--pmio
post80=0
case ${1-} in
    --post80) post80=1; shift ;;
    -h|--help)
        echo '用法：sudo bash asus-pmio-sleep.sh [--post80]'
        echo '--post80 额外记录 Linux deep S3 前后 I/O 端口 0x80 的字节读数。'
        exit 0
        ;;
esac
if (( $# )); then
    echo '用法：sudo bash asus-pmio-sleep.sh [--post80]' >&2
    exit 2
fi

# 单文件版本：固定 deep-sleep + --pmio；输出写在脚本同级目录。
echo "即将启用跟踪并进入 deep S3；约 30 秒后按一次电源键唤醒。"
echo "输出目录：$(cd -- "$(dirname -- "$0")" && pwd -P)/asus-ec-trace-<UTC>-deep-sleep"
read -r -p "输入 YES 继续（其他取消）： " ans
[[ "$ans" == YES ]] || { echo '已取消，未做任何动作。'; exit 0; }

trace=/sys/kernel/tracing
debug=/proc/dynamic_debug/control
[[ -w $debug ]] || debug=/sys/kernel/debug/dynamic_debug/control
[[ -w $trace/kprobe_events && -w $debug ]] || {
    echo '需要已挂载的 tracefs 和可写的 dynamic_debug 控制接口。' >&2
    exit 1
}
base=$(cd -- "$(dirname -- "$0")" && pwd -P)
tag=asus_ec_$$
out="$base/asus-ec-trace-$(date -u +%Y%m%d-%H%M%SZ)-$mode"
mkdir -- "$out"
instance="$trace/instances/$tag"
probe_added=0
pmio_probe_added=0
pmio_read_added=0
pmio_stack_added=0
acpi_eval_added=0
acpi_sleep_added=0
instance_added=0
previous_mode=
ec_module_added=0
ec_io=/sys/kernel/debug/ec/ec0/io
sleep_rc=0
enabled_lines=()
cleanup() {
    local rc=$? failed=0 line
    trap - EXIT
    if (( instance_added )); then
        echo 0 > "$instance/tracing_on" || failed=1
        rmdir "$instance" || failed=1
    fi
    if (( probe_added )); then
        printf '%s\n' "-:$tag/ecw_write" >> "$trace/kprobe_events" || failed=1
    fi
    if (( pmio_probe_added )); then
        printf '%s\n' "-:$tag/pmio_write" >> "$trace/kprobe_events" || failed=1
    fi
    if (( pmio_read_added )); then
        printf '%s\n' "-:$tag/pmio_read" >> "$trace/kprobe_events" || failed=1
    fi
    if (( pmio_stack_added )); then
        printf '%s\n' "-:$tag/pmio_stack" >> "$trace/kprobe_events" || failed=1
    fi
    if (( acpi_eval_added )); then
        printf '%s\n' "-:$tag/acpi_eval" >> "$trace/kprobe_events" || failed=1
    fi
    if (( acpi_sleep_added )); then
        printf '%s\n' "-:$tag/acpi_sleep" >> "$trace/kprobe_events" || failed=1
    fi
    for line in "${enabled_lines[@]}"; do
        printf 'file drivers/acpi/ec.c line %s -p\n' "$line" > "$debug" || failed=1
    done
    if [[ -n $previous_mode ]]; then
        printf '%s\n' "$previous_mode" > /sys/power/mem_sleep || failed=1
    fi
    if (( ec_module_added )); then
        modprobe -r ec_sys || failed=1
    fi
    printf 'capture_exit=%s cleanup_failed=%s\n' "$rc" "$failed" > "$out/status.txt"
    if tar -czf "$out.tar.gz" -C "$base" "${out##*/}"; then
        printf '结果压缩包：%s.tar.gz\n' "$out"
    else
        echo "打包失败，原始结果在 $out" >&2
        (( rc != 0 )) || rc=1
    fi
    if (( failed )); then
        echo "清理不完整，详见 $out/status.txt" >&2
        exit 1
    fi
    if (( rc == 0 )); then
        printf '采集完成：%s\n' "$out"
    fi
    exit "$rc"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM HUP

snapshot_ec() {
    local phase=$1
    if [[ -r $ec_io ]] &&
        dd if="$ec_io" of="$out/ec-$phase.bin" bs=256 count=1 iflag=fullblock \
            2>> "$out/ec-snapshot.log" &&
        [[ $(wc -c < "$out/ec-$phase.bin") -eq 256 ]]; then
        od -A x -t x1 -v "$out/ec-$phase.bin" > "$out/ec-$phase.txt"
    else
        printf '%s: EC 快照不可用或不完整\n' "$phase" >> "$out/ec-snapshot.log"
    fi
}
snapshot_suspend_stats() {
    local phase=$1
    if [[ -r /sys/kernel/debug/suspend_stats ]]; then
        cat /sys/kernel/debug/suspend_stats > "$out/suspend-stats-$phase.txt"
    fi
}

snapshot_pmio() {
    local phase=$1
    if [[ -c /dev/port ]]; then
        dd if=/dev/port of="$out/pmio-$phase.bin" bs=1 skip=$((0x1800)) count=$((0x80)) \
            2>> "$out/pmio-snapshot.log" || true
        if [[ -s "$out/pmio-$phase.bin" ]]; then
            od -A x -t x1 -v "$out/pmio-$phase.bin" > "$out/pmio-$phase.txt"
        fi
    else
        printf '%s: /dev/port 不存在
' "$phase" >> "$out/pmio-snapshot.log"
    fi
}

snapshot_post80() {
    local phase=$1 value
    if (( ! post80 )); then
        return 0
    fi
    if [[ -c /dev/port ]] &&
        value=$(dd if=/dev/port bs=1 skip=$((0x80)) count=1 \
            2>> "$out/post80-read.log" | od -An -tx1); then
        value=${value//[[:space:]]/}
        if [[ $value =~ ^[[:xdigit:]]{2}$ ]]; then
            printf '%s port=0x80 width=8 value=0x%s\n' "$phase" "$value" |
                tee -a "$out/post80.txt"
            return $?
        fi
    fi
    printf '%s port=0x80 width=8 status=unavailable\n' "$phase" |
        tee -a "$out/post80.txt"
    return 1
}

snapshot_ec_ram() {
    local phase=$1
    if [[ -c /dev/mem ]]; then
        dd if=/dev/mem of="$out/ec-ram-$phase.bin" bs=4096 \
            skip=$((0xFE0D0000/4096)) count=48 2>> "$out/ec-ram-snapshot.log" || true
    else
        printf '%s: /dev/mem 不存在
' "$phase" >> "$out/ec-ram-snapshot.log"
    fi
}

snapshot_platform() {
    local phase=$1
    cat /proc/acpi/wakeup > "$out/acpi-wakeup-$phase.txt" 2>/dev/null || true
    cat /sys/kernel/debug/wakeup_sources > "$out/wakeup-sources-$phase.txt" 2>/dev/null || true
    cat /proc/interrupts > "$out/interrupts-$phase.txt" 2>/dev/null || true
    if command -v lspci >/dev/null 2>&1; then
        lspci -vv > "$out/lspci-$phase.txt" 2>/dev/null || true
    fi
    for f in /sys/bus/pci/devices/*/power_state; do
        [[ -r $f ]] || continue
        printf '%s: %s\n' "$f" "$(cat "$f")"
    done > "$out/pci-power-$phase.txt" 2>/dev/null || true
}

if ! snapshot_post80 baseline; then
    echo '无法读取 /dev/port 的 0x80，本轮取消睡眠。' >&2
    exit 1
fi
uname -a > "$out/kernel.txt"
cat /proc/cmdline > "$out/cmdline.txt" 2>/dev/null || true
cat /proc/sys/kernel/random/boot_id > "$out/boot-before.txt"
cat /sys/power/mem_sleep > "$out/mem_sleep-before.txt"
if [[ -r "$trace/available_events" ]]; then
    grep -Ei 'acpi|suspend|resume|power' "$trace/available_events" > "$out/available-events.txt" 2>/dev/null || true
fi
if [[ -r "$trace/available_filter_functions" ]]; then
    grep -E '^(acpi_|intel_oc_wdt|iTCO)' "$trace/available_filter_functions" > "$out/available-functions.txt" 2>/dev/null || true
fi
awk '$1 ~ /^drivers\/acpi\/ec\.c:/ && $2 ~ /\](acpi_ec_write_cmd|acpi_ec_write_data|acpi_ec_read_data|acpi_ec_event_processor|acpi_ec_query|acpi_ec_transaction|acpi_ec_suspend|acpi_ec_resume)$/' "$debug" > "$out/debug-before.txt"
for func in acpi_ec_write_cmd acpi_ec_write_data acpi_ec_read_data; do
    grep -q "\]${func} " "$out/debug-before.txt" || {
        echo "缺少调试点 $func" >&2
        exit 1
    }
done
if [[ ! -r $ec_io && ! -d /sys/module/ec_sys ]]; then
    if modprobe ec_sys write_support=0 >> "$out/ec-snapshot.log" 2>&1; then
        ec_module_added=1
    fi
fi
snapshot_ec before
snapshot_suspend_stats before
snapshot_pmio before
snapshot_ec_ram before
snapshot_platform before

mkdir "$instance"
instance_added=1
echo 0 > "$instance/tracing_on"
echo mono > "$instance/trace_clock"
printf 'p:%s/ecw_write acpi_ex_system_memory_space_handler %s\n' "$tag" \
    'op=$arg1:u32 addr=$arg2:x64 width=$arg3:u32 val=+0($arg4):x64' >> "$trace/kprobe_events"
probe_added=1
event="$instance/events/$tag/ecw_write"
echo 'op == 1 && addr >= 0xfe0d0000 && addr < 0xfe100000' > "$event/filter"
cat "$event/format" > "$out/ecw-event-format.txt"
echo 1 > "$event/enable"
if [[ $pmio == --pmio ]]; then
    printf 'p:%s/pmio_write acpi_os_write_port %s\n' "$tag" \
        'port=$arg1:x64 value=$arg2:x32 width=$arg3:u32' >> "$trace/kprobe_events"
    pmio_probe_added=1
    event="$instance/events/$tag/pmio_write"
    # K3502ZA FADT: PM1, SMI_EN/STS, GPE0 and the Intel OC WDT (0x1854).
    echo '(port >= 0x1800 && port < 0x1880)' > "$event/filter"
    cat "$event/format" > "$out/pmio-event-format.txt"
    echo 1 > "$event/enable"

    # 只读 PMIO 读请求（记录内核在睡前读了哪些寄存器）
    if printf 'p:%s/pmio_read acpi_os_read_port %s\n' "$tag" \
        'port=$arg1:x64 width=$arg3:u32 value=+0($arg2):u32' \
        >> "$trace/kprobe_events" 2>/dev/null; then
        pmio_read_added=1
        event="$instance/events/$tag/pmio_read"
        echo '(port >= 0x1800 && port < 0x1880)' > "$event/filter" \
            2>/dev/null || echo 'pmio_read filter skipped' >> "$out/probe.log"
        echo 1 > "$event/enable" \
            2>/dev/null || echo 'pmio_read enable failed' >> "$out/probe.log"
    else
        echo 'pmio_read probe unavailable' >> "$out/probe.log"
    fi

    # 只对 SMI_EN/SMI_STS/WDT 写请求抓内核栈，定位调用者
    if printf 'p:%s/pmio_stack acpi_os_write_port %s\n' "$tag" \
        'port=$arg1:x64 value=$arg2:x32 width=$arg3:u32 $stack' \
        >> "$trace/kprobe_events" 2>/dev/null; then
        pmio_stack_added=1
        event="$instance/events/$tag/pmio_stack"
        echo '(port == 0x1830 || port == 0x1834 || port == 0x1854)' > "$event/filter" \
            2>/dev/null || echo 'pmio_stack filter skipped' >> "$out/probe.log"
        echo 1 > "$event/enable" \
            2>/dev/null || echo 'pmio_stack enable failed' >> "$out/probe.log"
    else
        echo 'pmio_stack probe unavailable' >> "$out/probe.log"
    fi
fi

# ACPI 方法名与 S3 入口（best-effort；符号不存在则跳过）
if printf 'p:%s/acpi_eval acpi_evaluate_object path=+0($arg2):string\n' "$tag" \
    >> "$trace/kprobe_events" 2>/dev/null; then
    acpi_eval_added=1
    event="$instance/events/$tag/acpi_eval"
    # 不写 $arg2 过滤器：kprobe 过滤器只接受事件格式里的字段，
    # 写 $arg2 会返回 EPERM 并让 set -e 退出。
    echo 1 > "$event/enable" \
        2>/dev/null || echo 'acpi_eval enable failed' >> "$out/probe.log"
else
    echo 'acpi_eval probe unavailable' >> "$out/probe.log"
fi
if printf 'p:%s/acpi_sleep acpi_enter_sleep_state state=$arg1:u8\n' "$tag" \
    >> "$trace/kprobe_events" 2>/dev/null; then
    acpi_sleep_added=1
    event="$instance/events/$tag/acpi_sleep"
    echo 1 > "$event/enable" \
        2>/dev/null || echo 'acpi_sleep enable failed' >> "$out/probe.log"
else
    echo 'acpi_sleep probe unavailable' >> "$out/probe.log"
fi
echo 1 > "$instance/events/power/suspend_resume/enable"
dmesg --time-format raw > "$out/dmesg-before.txt"
while read -r location _ flags _; do
    if [[ $flags != *p* ]]; then
        line=${location##*:}
        enabled_lines+=("$line")
        printf 'file drivers/acpi/ec.c line %s +p\n' "$line" > "$debug"
    fi
done < "$out/debug-before.txt"
echo 1 > "$instance/tracing_on"
printf 'capture_begin %s %s\n' "$mode" "$(date -u +%FT%TZ)" > "$instance/trace_marker"
if [[ -r $ec_io ]]; then
    echo ec_read_control_begin > "$instance/trace_marker"
    dd if="$ec_io" of="$out/ec-control-e9.bin" bs=1 skip=233 count=1 \
        2>> "$out/ec-snapshot.log" || true
    echo ec_read_control_end > "$instance/trace_marker"
fi
sleep 5
if [[ $mode == --deep-sleep ]]; then
    grep -qw deep /sys/power/mem_sleep
    previous_mode=$(sed -n 's/.*\[\([^]]*\)\].*/\1/p' /sys/power/mem_sleep)
    [[ -n $previous_mode ]]
    echo deep > /sys/power/mem_sleep
    echo sleep_request > "$instance/trace_marker"
    sync -f "$out"
    echo '即将进入 deep S3。约 30 秒后，用此前在 Linux 成功唤醒的方式唤醒。'
    snapshot_post80 pre_suspend
    echo mem > /sys/power/state || sleep_rc=$?
    printf 'sleep_returned rc=%s\n' "$sleep_rc" > "$instance/trace_marker"
    snapshot_post80 first_userspace_after_resume || true
fi
sleep 3
snapshot_post80 after_3s || true
echo capture_end > "$instance/trace_marker"
echo 0 > "$instance/tracing_on"
cat "$instance/trace" > "$out/trace.txt"
if [[ -r $trace/kprobe_profile ]]; then
    awk '$1 == "ecw_write" || $1 == "pmio_write" || $1 == "pmio_read" || $1 == "pmio_stack" || $1 == "acpi_eval" || $1 == "acpi_sleep"' "$trace/kprobe_profile" > "$out/kprobe-profile.txt"
fi
for stats in "$instance"/per_cpu/cpu*/stats; do
    printf '\n%s\n' "$stats"
    cat "$stats"
done > "$out/trace-stats.txt"
dmesg --time-format raw > "$out/dmesg-after.txt"
snapshot_ec after
snapshot_suspend_stats after
snapshot_pmio after
snapshot_ec_ram after
snapshot_platform after
cat /sys/power/mem_sleep > "$out/mem_sleep-after.txt"
cat /proc/sys/kernel/random/boot_id > "$out/boot-after.txt"
cmp "$out/boot-before.txt" "$out/boot-after.txt"
# EXIT restores state and packages the result, including failed sleep attempts.
exit "$sleep_rc"

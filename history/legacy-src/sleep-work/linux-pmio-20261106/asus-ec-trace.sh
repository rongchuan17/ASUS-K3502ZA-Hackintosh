#!/bin/bash
# Record native EC port traffic and ACPI shared-memory write requests.
set -euo pipefail
mode=${1:-}
pmio=${2:-}
if [[ $# -lt 1 || $# -gt 2 || ( $mode != --awake && $mode != --deep-sleep ) ||
    ( $# -eq 2 && $pmio != --pmio ) ]]; then
    echo "用法：sudo bash $0 {--awake|--deep-sleep} [--pmio]" >&2
    exit 2
fi
[[ $(uname -sm) == 'Linux x86_64' && $EUID == 0 ]] || {
    echo '请在华硕 x86_64 Linux 上以 root 运行。' >&2
    exit 1
}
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

uname -a > "$out/kernel.txt"
cat /proc/sys/kernel/random/boot_id > "$out/boot-before.txt"
cat /sys/power/mem_sleep > "$out/mem_sleep-before.txt"
awk '$1 ~ /^drivers\/acpi\/ec\.c:/ && $2 ~ /\](acpi_ec_write_cmd|acpi_ec_write_data|acpi_ec_read_data|acpi_ec_event_processor)$/' "$debug" > "$out/debug-before.txt"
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
    echo mem > /sys/power/state || sleep_rc=$?
    printf 'sleep_returned rc=%s\n' "$sleep_rc" > "$instance/trace_marker"
fi
sleep 3
echo capture_end > "$instance/trace_marker"
echo 0 > "$instance/tracing_on"
cat "$instance/trace" > "$out/trace.txt"
if [[ -r $trace/kprobe_profile ]]; then
    awk '$1 == "ecw_write" || $1 == "pmio_write"' "$trace/kprobe_profile" > "$out/kprobe-profile.txt"
fi
for stats in "$instance"/per_cpu/cpu*/stats; do
    printf '\n%s\n' "$stats"
    cat "$stats"
done > "$out/trace-stats.txt"
dmesg --time-format raw > "$out/dmesg-after.txt"
snapshot_ec after
snapshot_suspend_stats after
cat /sys/power/mem_sleep > "$out/mem_sleep-after.txt"
cat /proc/sys/kernel/random/boot_id > "$out/boot-after.txt"
cmp "$out/boot-before.txt" "$out/boot-after.txt"
# EXIT restores state and packages the result, including failed sleep attempts.
exit "$sleep_rc"

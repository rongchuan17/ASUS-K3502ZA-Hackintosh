#!/bin/bash
# Collect Linux tracing capabilities beside this script. No sleep or EC access.
set -eu
if [ "$(uname -s)" != Linux ]; then
    echo '请在这台华硕的 Linux / SystemRescue 中运行。' >&2
    exit 1
fi
if [ "$(id -u)" -ne 0 ]; then
    echo "请使用 sudo bash \"$0\" 运行。" >&2
    exit 1
fi
BASE="$(cd -- "$(dirname -- "$0")" && pwd -P)"
OUT="$BASE/asus-ec-qualify-$(date -u +%Y%m%d-%H%M%SZ)"
if [ -e "$OUT" ] || [ -e "$OUT.tar.gz" ]; then
    echo '输出名称已存在，请稍后重试。不会覆盖已有数据。' >&2
    exit 1
fi
mkdir "$OUT"
{
    date -u +%FT%TZ
    uname -a
    cat /proc/sys/kernel/random/boot_id
    cat /proc/uptime
    cat /sys/power/mem_sleep 2>/dev/null || true
    cat /sys/kernel/security/lockdown 2>/dev/null || true
    for p in /sys/class/dmi/id/sys_vendor /sys/class/dmi/id/product_name /sys/class/dmi/id/bios_version; do
        if [ -r "$p" ]; then printf '%s: ' "$p"; cat "$p"; fi
    done
} > "$OUT/identity.txt"
{
    for name in bash python3 bpftrace bpftool trace-cmd perf acpidump iasl tar gzip; do
        command -v "$name" || true
    done
    for p in /sys/kernel/tracing /sys/kernel/debug/tracing /sys/kernel/debug/dynamic_debug/control /sys/kernel/btf/vmlinux; do
        ls -ld "$p" 2>/dev/null || true
    done
    grep -E ' (tracefs|debugfs) ' /proc/mounts || true
    printf 'kptr_restrict='; cat /proc/sys/kernel/kptr_restrict 2>/dev/null || true
    printf 'dmesg_restrict='; cat /proc/sys/kernel/dmesg_restrict 2>/dev/null || true
} > "$OUT/capabilities.txt"
PATTERN='CONFIG_(KPROBES|KPROBE_EVENTS|FPROBE|FPROBE_EVENTS|FTRACE|FUNCTION_TRACER|DYNAMIC_DEBUG|ACPI_DEBUG|ACPI_EC_DEBUGFS|DEBUG_INFO_BTF|BPF_SYSCALL|TRACING)='
if [ -r /proc/config.gz ]; then
    zcat /proc/config.gz | grep -E "$PATTERN" > "$OUT/kernel-config.txt" || true
elif [ -r "/boot/config-$(uname -r)" ]; then
    grep -E "$PATTERN" "/boot/config-$(uname -r)" > "$OUT/kernel-config.txt" || true
fi
if [ -r /proc/kallsyms ]; then
    grep -E ' (acpi_ec_(transaction|write|read|query|suspend|resume)|acpi_ex_system_(memory|io)_space_handler|acpi_os_write_(memory|port)|acpi_evaluate_object|acpi_enter_sleep_state)([ .]|$)' /proc/kallsyms > "$OUT/relevant-symbols.txt" || true
fi
for TRACE in /sys/kernel/tracing /sys/kernel/debug/tracing; do
    if [ -r "$TRACE/available_events" ]; then
        printf '%s\n' "$TRACE" > "$OUT/tracefs-path.txt"
        grep -Ei 'acpi|suspend|resume|power:.*(machine|suspend)' "$TRACE/available_events" > "$OUT/available-events.txt" || true
        if [ -r "$TRACE/available_filter_functions" ]; then
            grep -E '^(acpi_ec_|acpi_ex_system_(memory|io)_space_handler|acpi_os_write_(memory|port)|acpi_evaluate_object|acpi_enter_sleep_state)' "$TRACE/available_filter_functions" > "$OUT/available-functions.txt" || true
        fi
        find "$TRACE/events" -type f -name format -path '*/acpi/*' -print 2>/dev/null > "$OUT/acpi-format-paths.txt" || true
        while IFS= read -r p; do printf '\nFILE %s\n' "$p"; cat "$p"; done < "$OUT/acpi-format-paths.txt" > "$OUT/acpi-event-formats.txt"
        break
    fi
done
if [ -r /sys/kernel/debug/dynamic_debug/control ]; then
    grep -E 'drivers/acpi/(ec\.c|acpica/(exregion|evregion|hwregs|hwsleep)\.c)' /sys/kernel/debug/dynamic_debug/control > "$OUT/dynamic-debug-callsites.txt" || true
fi
printf '%s\n' '只读资格采集完成。未睡眠、重启、写 EC、加载模块、挂载文件系统或启用跟踪。' > "$OUT/README.txt"
tar -czf "$OUT.tar.gz" -C "$BASE" "$(basename -- "$OUT")"
printf '\n采集目录：%s\n压缩包：%s.tar.gz\n均与此 Bash 脚本位于同级目录。\n' "$OUT" "$OUT"
if [ ! -s "$OUT/tracefs-path.txt" ]; then
    echo '未找到可读取的 tracefs；已记录现状，没有自行挂载。'
fi

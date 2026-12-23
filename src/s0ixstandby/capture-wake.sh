#!/bin/bash
set -euo pipefail

sample_compositor=false
probe_refresh=false
video_sync=false
lid_test=false
for option in "$@"; do
    case "$option" in
        --sample-compositor) sample_compositor=true ;;
        --probe-refresh) probe_refresh=true ;;
        --video-sync) video_sync=true ;;
        --lid-test) lid_test=true ;;
        *) printf '用法：%s [--sample-compositor] [--probe-refresh] [--video-sync] [--lid-test]\n' "$0" >&2; exit 2 ;;
    esac
done
if [[ "$probe_refresh" == true ]]; then
    probe_script="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/probe-refresh.py"
fi
if [[ "$video_sync" == true && ( ! -t 0 || ! -t 1 ) ]]; then
    printf '录像同步需要在终端前台运行。\n' >&2
    exit 2
fi

record_video_markers() {
    /usr/bin/python3 - "$output" <<'PY'
import ctypes
import sys
import time


class MachTimebase(ctypes.Structure):
    _fields_ = [("numer", ctypes.c_uint32), ("denom", ctypes.c_uint32)]


lib = ctypes.CDLL(None)
lib.mach_absolute_time.argtypes = []
lib.mach_absolute_time.restype = ctypes.c_uint64
lib.mach_timebase_info.argtypes = [ctypes.POINTER(MachTimebase)]
lib.mach_timebase_info.restype = ctypes.c_int
timebase = MachTimebase()
if lib.mach_timebase_info(ctypes.byref(timebase)) or not timebase.denom:
    raise RuntimeError("无法读取 Mach 时钟")

with open(sys.argv[1], "a", encoding="utf-8") as log:
    print("\n[Video markers: Mach absolute nanoseconds]", file=log)
    for marker in range(1, 7):
        ticks = lib.mach_absolute_time()
        print(f"录像标记 {marker}", flush=True)
        after_print = lib.mach_absolute_time()
        start_ns = ticks * timebase.numer // timebase.denom
        end_ns = after_print * timebase.numer // timebase.denom
        print(f"marker {marker}: print_start_ns={start_ns} print_end_ns={end_ns}", file=log, flush=True)
        if marker != 6:
            time.sleep(0.5)
PY
}

capture_display_state() {
    printf '\n[Display state: %s]\n' "$1"
    /usr/sbin/ioreg -r -c AppleBacklightDisplay -d 1 -w0 |
        /usr/bin/grep -oE '"(brightness|linear-brightness|bklt)"=\{[^}]+\}' || true
    if [[ "$sample_compositor" == true ]]; then
        # Report pixel statistics only. Temporary images stay in a private directory.
        /usr/bin/python3 - <<'PY'
import struct
import subprocess
import tempfile
from pathlib import Path

try:
    with tempfile.TemporaryDirectory(prefix="s0ix-compositor-") as temp:
        image = Path(temp) / "capture.png"
        thumbnail = Path(temp) / "sample.bmp"
        subprocess.run(
            ["/usr/sbin/screencapture", "-x", "-m", str(image)],
            check=True, timeout=4, capture_output=True,
        )
        subprocess.run(
            ["/usr/bin/sips", "-Z", "64", "-s", "format", "bmp",
             str(image), "--out", str(thumbnail)],
            check=True, timeout=4, capture_output=True,
        )
        data = thumbnail.read_bytes()
        offset = struct.unpack_from("<I", data, 10)[0]
        header_size = struct.unpack_from("<I", data, 14)[0]
        width, height, planes, bpp, compression = struct.unpack_from("<iiHHI", data, 18)
        # A real macOS screenshot can produce a 32-bit BMP V5 with BGRA bitfields.
        rgb_bitfields = (
            bpp == 32 and compression == 3 and header_size >= 52
            and struct.unpack_from("<III", data, 54) == (0x00FF0000, 0x0000FF00, 0x000000FF)
        )
        if (data[:2] != b"BM" or not 1 <= width <= 64 or not 1 <= abs(height) <= 64
                or planes != 1 or not ((bpp in (24, 32) and compression == 0) or rgb_bitfields)):
            raise ValueError("unexpected BMP layout")
        pixel_bytes = bpp // 8
        stride = (width * pixel_bytes + 3) & ~3
        if header_size < 40 or offset < 14 + header_size or offset + stride * abs(height) > len(data):
            raise ValueError("incomplete BMP")
        peaks = [
            max(data[pos:pos + 3])
            for row in range(abs(height))
            for pos in range(offset + row * stride, offset + row * stride + width * pixel_bytes, pixel_bytes)
        ]
        bright = sum(peak >= 16 for peak in peaks)
        print(f"compositor sample: pixels={len(peaks)} above_black={bright} peak_rgb={max(peaks)}")
except ValueError as error:
    print(f"compositor sample unavailable: {error}")
except (OSError, struct.error, subprocess.SubprocessError) as error:
    print(f"compositor sample unavailable: {type(error).__name__}")
PY
    fi
    return 0
}

read_registry() {
    /usr/sbin/ioreg -rd1 -c S0ixStandby -w0
}

read_lid_state() {
    /usr/sbin/ioreg -rd1 -c IOPMrootDomain -w0 |
        /usr/bin/grep -E '"(AppleClamshellState|AppleClamshellCausesSleep|SleepDisabled|IOPMSystemSleepType)" = ' ||
        printf 'IOPMrootDomain lid state unavailable\n'
}

sleep_count() {
    /usr/bin/awk -F ' = ' '/"Sleep count" = [0-9]+/ && !found { print $2; found = 1 }'
}

snapshot() {
    printf '\n[%s]\n' "$(date '+%F %T %z')"
    printf '%s\n' "$1" | grep -E '"(Sleep count|Last [^"]+|Fixed power button wake|EC wake|EC wakes|EC GPE[^"]*|AC RTC wake block|GPU[^"]*|Display [^"]+|Battery full state|D3[^"]*|SLP_S0[^"]*|LPIT[^"]*|Recent log)" = ' || true
}

capture_framebuffer_trace() {
    local registry
    if ! registry=$(/usr/sbin/ioreg -d 1 -l -w0); then
        printf 'IORegistry root read failed.\n'
        return
    fi
    /usr/bin/awk '
        /"asus-edp-[^"]+" = / { print }
        /"asus-sleepdiag-(build|nvramfix-state)" = / { print }
        /"asus-sleepdiag-trace-s2" = <[0-9a-fA-F]+>/ { print; found = 1 }
        END { if (!found) print "NootedGreen framebuffer trace unavailable" }
    ' <<< "$registry"
}

capture_edp_aux() {
    printf '\n[Kernel eDP AUX]\n'
    if messages=$(/usr/bin/sudo -n /sbin/dmesg 2>/dev/null); then
        if ! printf '%s\n' "$messages" | grep -F 'ASUS eDP AUX'; then
            printf 'No eDP AUX lines in kernel buffer.\n'
        fi
    else
        printf 'Kernel buffer unavailable.\n'
    fi
}

latest_doze_return() {
    # Trace ABI v2: 32-byte header, 40-byte records. Accept committed FB0
    # records only. Event 225 marks the end of a native Doze -> Wake.
    /usr/bin/awk '
        function u32(s,    i, n, h) {
            for (i = 7; i >= 1; i -= 2) {
                h = tolower(substr(s, i, 2))
                n = n * 256 + (index("0123456789abcdef", substr(h, 1, 1)) - 1) * 16 + index("0123456789abcdef", substr(h, 2, 1)) - 1
            }
            return n
        }
        /"asus-sleepdiag-trace-s2" = </ {
            sub(/^.*</, "")
            sub(/>.*/, "")
            if (length($0) != 41024 || substr($0, 1, 24) != "415350320200000000020000") next
            nextSeq = u32(substr($0, 25, 8))
            for (i = 65; i + 79 <= length($0); i += 80) {
                if (substr($0, i + 8, 8) != "e1000000" || substr($0, i + 32, 8) != "00000000") continue
                seq = u32(substr($0, i, 8))
                if (seq > latest && seq <= nextSeq && nextSeq - seq < 512 && substr($0, i, 8) == substr($0, i + 64, 8))
                    latest = seq
            }
        }
        END { printf "%.0f\n", latest }
    ' <<< "$1"
}

capture_power_events() {
    printf '\n[Recent power events]\n'
    /usr/bin/pmset -g log | /usr/bin/awk -v day="$started_day" -v time="$started_time" '
        ($1 > day || ($1 == day && $2 >= time)) &&
        /Entering Sleep state|DarkWake from|Wake from|Wake reason|Wake Requests|DarkWake to FullWake|Sleep prevented/ { print }
    ' || true
    printf '\n[Current power assertions]\n'
    /usr/bin/pmset -g assertions || true
    printf '\n[Kernel sleep and framebuffer transitions]\n'
    /usr/bin/log show --start "$started_day $started_time$started_zone" --style compact \
        --predicate '(process == "kernel" AND (eventMessage CONTAINS "kPMCPUAssertion" OR eventMessage CONTAINS "power state transition" OR eventMessage CONTAINS "modeset" OR eventMessage CONTAINS "link training failed" OR eventMessage CONTAINS "Insufficient link bandwidth" OR eventMessage CONTAINS "without enabling VBL")) OR (process == "WindowServer" AND subsystem == "com.apple.CoreDisplay" AND (eventMessage CONTAINS "displayDidWake" OR eventMessage CONTAINS "Driver mode changed"))' || true
}

initial=$(read_registry)
baseline=$(printf '%s\n' "$initial" | sleep_count)
if [[ -z "$baseline" ]]; then
    echo 'S0ixStandby 服务或 Sleep count 不可读。' >&2
    exit 1
fi

umask 077
output=$(mktemp "$HOME/Desktop/s0ix-wake.XXXXXXXX")
read -r started_day started_time started_zone <<< "$(date '+%F %T %z')"
printf '[Scheduled power events before sleep]\n' >> "$output"
/usr/bin/pmset -g sched >> "$output" 2>&1 || true
snapshot "$initial" >> "$output"
if [[ "$lid_test" == true ]]; then
    last_lid_state=$(read_lid_state)
    printf '\n[Lid state before test]\n%s\n' "$last_lid_state" >> "$output"
fi
last_trace=$(capture_framebuffer_trace)
initial_doze=$(latest_doze_return "$last_trace")
printf '%s\n' "$last_trace" >> "$output"
printf '\n[Power assertions before sleep]\n' >> "$output"
/usr/bin/pmset -g assertions >> "$output" 2>&1 || true
capture_edp_aux >> "$output"
display_before=$(capture_display_state "awake, before selecting Sleep" 2>&1)
printf '%s\n' "$display_before" >> "$output"
if [[ "$sample_compositor" == true ]]; then
    printf '%s\n' "$display_before" | /usr/bin/grep '^compositor sample' || true
    if ! /usr/bin/grep -qE '^compositor sample: .* above_black=[1-9][0-9]* ' <<< "$display_before"; then
        printf '清醒桌面采样未通过，已结束采集。\n' >&2
        exit 1
    fi
fi
if [[ "$probe_refresh" == true ]]; then
    if ! /usr/bin/python3 "$probe_script" check 2>&1 | tee -a "$output"; then
        printf '刷新率检查未通过，已结束采集。\n' >&2
        exit 1
    fi
fi
if [[ "$video_sync" == true ]]; then
    printf '请连续录到唤醒后返回这个终端，并拍下随后显示的录像标记。\n'
fi
printf '采集文件 %s\n等待下一次显示恢复或整机唤醒，最多 4 分钟。\n' "$output"
if [[ "$lid_test" == true ]]; then
    printf '现在合盖。约 30 秒后开盖，屏幕未亮时短按一次电源键。\n'
fi

deadline=$((SECONDS + 240))
while (( SECONDS < deadline )); do
    sleep 3
    if ! state=$(read_registry); then
        continue
    fi
    count=$(printf '%s\n' "$state" | sleep_count)
    if [[ "$lid_test" == true ]]; then
        lid_state=$(read_lid_state)
        if [[ "$lid_state" != "$last_lid_state" ]]; then
            printf '\n[Lid state at %s]\n%s\n' "$(date '+%F %T %z')" "$lid_state" >> "$output"
            last_lid_state=$lid_state
            sync
        fi
    fi
    trace=$(capture_framebuffer_trace)
    recovery=''
    result=''
    if [[ -n "$count" ]] && (( count > baseline )); then
        recovery='system-wake'
        result='Sleep count 已增加，已记录整机唤醒。'
    elif (( $(latest_doze_return "$trace") > initial_doze )); then
        recovery='fb0-doze-return'
        result='已记录 FB0 的 Doze 返回。整机睡眠及唤醒来源以电源日志为准。'
    fi
    if [[ "$trace" != "$last_trace" || -n "$result" ]]; then
        snapshot "$state" >> "$output"
        printf '%s\n' "$trace" >> "$output"
        last_trace=$trace
    fi
    if [[ -n "$result" ]]; then
        printf '\n%s\n' "$result" | tee -a "$output"
        sync
        capture_edp_aux >> "$output"
        sleep 16
        if state=$(read_registry); then
            snapshot "$state" >> "$output"
            count=$(printf '%s\n' "$state" | sleep_count)
            if [[ -n "$count" ]] && (( count > baseline )); then
                recovery='system-wake'
            fi
        fi
        capture_framebuffer_trace >> "$output"
        if [[ "$lid_test" == true ]]; then
            printf '\n[Lid state after recovery]\n' >> "$output"
            read_lid_state >> "$output"
        fi
        capture_edp_aux >> "$output"
        sync
        capture_display_state "after display recovery" >> "$output" 2>&1
        sync
        if [[ "$probe_refresh" == true ]]; then
            printf '\n[Temporary refresh-rate probe]\ntrigger: %s\nstarted: %s\n' \
                "$recovery" "$(date '+%F %T %z')" >> "$output"
            sync
            if /usr/bin/python3 "$probe_script" cycle >> "$output" 2>&1; then
                printf 'probe exit status: 0\n' >> "$output"
            else
                printf 'probe exit status: %s\n' "$?" >> "$output"
            fi
            sync
            capture_framebuffer_trace >> "$output"
            capture_display_state "after refresh-rate probe" >> "$output" 2>&1
            sync
        fi
        capture_power_events >> "$output" 2>&1
        sync
        echo '已保存最后一份 S0ix、显示和 framebuffer 快照。'
        if [[ "$video_sync" == true ]]; then
            printf '保持录像，回到这个终端按回车生成录像标记。\n'
            if ! IFS= read -r -t 90; then
                printf '未收到回车，已跳过录像标记。\n' | tee -a "$output"
            elif ! record_video_markers; then
                printf '录像标记生成失败。\n' | tee -a "$output" >&2
            fi
            sync
        fi
        exit 0
    fi
done

printf '\n采集结束，未读到新的 Sleep count 或 FB0 Doze 返回标记。\n' | tee -a "$output"
capture_power_events >> "$output" 2>&1

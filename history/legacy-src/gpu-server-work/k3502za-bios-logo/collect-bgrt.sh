#!/bin/sh
# Run on the K3502ZA under Linux, with the output directory on writable storage.
set -eu

out=${1:?Usage: sh collect-bgrt.sh /path/to/output}
mkdir -p "$out"
bgrt=/sys/firmware/acpi/bgrt

{
    for field in product_name board_name board_version bios_version; do
        path="/sys/class/dmi/id/$field"
        if [ -r "$path" ]; then
            printf '%s=' "$field"
            cat "$path"
        fi
    done

    for field in version status type xoffset yoffset; do
        path="$bgrt/$field"
        if [ -r "$path" ]; then
            printf 'bgrt_%s=' "$field"
            cat "$path"
        fi
    done

    printf '\nMTD inventory\n'
    if [ -r /proc/mtd ]; then
        cat /proc/mtd
    fi
    for name in /sys/class/mtd/mtd*/name; do
        [ -r "$name" ] || continue
        mtd=${name%/name}
        printf '%s %s size=%s\n' "${mtd##*/}" "$(cat "$name")" "$(cat "$mtd/size")"
    done

    printf '\nRelevant kernel messages\n'
    dmesg 2>/dev/null | grep -Ei 'BGRT|intel[-_]spi|spi-nor|mtd|Boot Guard' || true
} > "$out/platform.txt"

if [ -r "$bgrt/image" ]; then
    cat "$bgrt/image" > "$out/bgrt.bmp"
    (cd "$out" && sha256sum bgrt.bmp > bgrt.sha256)
else
    printf 'BGRT image is unavailable or unreadable.\n' >> "$out/platform.txt"
fi
printf 'Saved results in %s\n' "$out"

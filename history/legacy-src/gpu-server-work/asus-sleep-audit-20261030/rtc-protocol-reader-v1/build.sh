#!/bin/sh
set -eu
cd "$(dirname "$0")"
: "${ASUS_ZIG:=./toolchain/zig-x86_64-macos-0.15.2/zig}"
export ZIG_GLOBAL_CACHE_DIR="${TMPDIR:-/private/tmp}/asus-zig-cache"
"$ASUS_ZIG" cc -target x86_64-uefi-msvc -std=c11 -O2 -Wall -Wextra -Werror -ffreestanding -fno-stack-protector -mno-red-zone -nostdlib -s reader.c -o AsusRtcRead.efi

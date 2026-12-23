#!/bin/sh
set -eu
cd "$(dirname "$0")"
ASUS_QUAL_DIR="$PWD"
: "${ASUS_ZIG:=$ASUS_QUAL_DIR/../rtc-protocol-reader-v1/toolchain/zig-x86_64-macos-0.15.2/zig}"
export ZIG_GLOBAL_CACHE_DIR="$ASUS_QUAL_DIR/build/zig-global"
export ZIG_LOCAL_CACHE_DIR="$ASUS_QUAL_DIR/build/zig-local"
mkdir -p build
python3 prepare_case.py
"$ASUS_ZIG" cc -c -target x86_64-uefi-msvc -std=c11 -O2 -Wall -Wextra -Werror -ffreestanding -fno-builtin -fno-stack-protector -mno-red-zone -DQ_SEED qual_app.c -o build/seed.obj
"$ASUS_ZIG" build-exe build/seed.obj -target x86_64-uefi-msvc --subsystem efi_boot_service_driver -fentry=EfiMain -O ReleaseSmall -fstrip -femit-bin=build/AsusJournalSeed.efi
"$ASUS_ZIG" cc -target x86_64-uefi-msvc -std=c11 -O2 -Wall -Wextra -Werror -ffreestanding -fno-builtin -fno-stack-protector -mno-red-zone -nostdlib -s qual_app.c -o build/AsusJournalRead.efi

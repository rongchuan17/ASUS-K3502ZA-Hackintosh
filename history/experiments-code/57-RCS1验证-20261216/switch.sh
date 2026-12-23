#!/bin/bash
set -euo pipefail
export PATH=/usr/bin:/bin:/usr/sbin:/sbin
cd "$(dirname "$0")"
tool="$PWD/../56-v9bg-20261216/工具/rcs_efi.py"
disk=disk0s10
id=9C84351A-3C37-40DE-897C-8AA97861A58B
info(){ diskutil info -plist "$disk" | plutil -extract "$1" raw -o - -; }
[[ "$(info DiskUUID)" = "$id" ]]
[[ -z "$(info MountPoint 2>/dev/null || true)" ]] || { diskutil info "$disk" |grep 'Mounted: *No'; }
tmp=$(mktemp -d /private/tmp/rcs1.XXXXXXXX)
mounted=0
cleanup(){ if [[ $mounted == 1 ]]; then diskutil unmount "$disk"; fi; rmdir "$tmp" || true; }
trap cleanup EXIT
diskutil mount -mountPoint "$tmp" "$disk"
mounted=1
[[ "$(info MountPoint)" = "$tmp" ]]
df -h "$tmp"
shasum -a 256 "$tmp/EFI/OC/config.plist"
python3 -I "$tool" deploy
sync
diskutil unmount "$disk"
mounted=0
[[ -d "$tmp" ]] || mkdir "$tmp"
diskutil mount readOnly -mountPoint "$tmp" "$disk"
mounted=1
[[ "$(info MountPoint)" = "$tmp" ]]
python3 -I "$tool" verify
dwarfdump -u "$tmp/EFI/OC/Kexts/NootedGreenK3502ZAV9bf2Rcs1.kext/Contents/MacOS/NootedGreen"
diskutil unmount "$disk"
mounted=0

#!/bin/bash
# 安装只读 CMOS 探针（cmos-candidate）到 OpenCore EFI。
# 只替换 ASUSResetProbe.kext 并在 boot-args 追加两个门控参数；
# 不改其他 kext、ACPI、驱动或 pmset。安装后由用户手动普通重启。
set -euo pipefail

WS="/Users/a123456/Documents/ASUS-K3502ZA-睡眠问题"
SRC="$WS/work/s3-wake-arm-audit-20261106/cmos-candidate/ASUSResetProbe.kext"
EXPECTED_CFG="33a06894d13a9b2d3db2788bc21d00dbdf9163393a65cd5bec26e610a16b1adc"
EXPECTED_OLD_UUID="E26935E1-23B3-312D-A856-350AD4B9DEA7"
EXPECTED_NEW_UUID="44A781DD-BC2F-3A98-B79E-035FFEE60648"
OC="/Volumes/OC"
CFG="$OC/EFI/OC/config.plist"
KEXT="$OC/EFI/OC/Kexts/ASUSResetProbe.kext"

if [[ $(id -u) -ne 0 ]]; then
    echo "请用 sudo 运行：sudo bash $0" >&2
    exit 1
fi
[[ -d "$SRC" ]] || { echo "找不到候选 kext: $SRC" >&2; exit 1; }

# 1. 挂载 OpenCore EFI（优先 disk0s6，其次 disk0s1）。
if [[ ! -f "$CFG" ]]; then
    mkdir -p "$OC"
    mounted=0
    for d in disk0s6 disk0s1; do
        if diskutil mount -mountPoint "$OC" "$d" >/dev/null 2>&1; then
            if [[ -f "$CFG" ]]; then mounted=1; break; fi
            diskutil unmount "$OC" >/dev/null 2>&1 || true
        fi
    done
    [[ $mounted -eq 1 ]] || { echo "找不到含 EFI/OC/config.plist 的 EFI 分区" >&2; exit 1; }
fi

# 2. 身份核验。
sha=$(shasum -a 256 "$CFG" | awk '{print $1}')
[[ "$sha" == "$EXPECTED_CFG" ]] || {
    echo "config SHA 不匹配：$sha" >&2
    echo "期望：$EXPECTED_CFG" >&2
    exit 1
}
old_uuid=$(dwarfdump --uuid "$KEXT/Contents/MacOS/ASUSResetProbe" | awk '{print $2}')
[[ "$old_uuid" == "$EXPECTED_OLD_UUID" ]] || {
    echo "现有探针 UUID 不匹配：$old_uuid" >&2
    exit 1
}
new_uuid_src=$(dwarfdump --uuid "$SRC/Contents/MacOS/ASUSResetProbe" | awk '{print $2}')
[[ "$new_uuid_src" == "$EXPECTED_NEW_UUID" ]] || {
    echo "候选探针 UUID 不匹配：$new_uuid_src" >&2
    exit 1
}

# 3. 备份（OC 盘 + 工作区）。
ts=$(date +%Y%m%d-%H%M%S)
bak="$WS/work/s3-wake-arm-audit-20261106/cmos-install-$ts"
mkdir -p "$bak"
cp -p "$CFG" "$bak/config.plist.before"
cp -R "$KEXT" "$bak/ASUSResetProbe.kext.before"
cp -p "$CFG" "$OC/EFI/OC/config.plist.bak-cmos-$ts"
cp -R "$KEXT" "$OC/EFI/OC/Kexts/ASUSResetProbe.kext.bak-cmos-$ts"

# 4. 替换 kext。
rm -rf "$KEXT"
cp -R "$SRC" "$KEXT"

# 5. 追加 boot-args（保留原有全部参数）。
python3 - "$CFG" <<'PY'
import plistlib, sys
p = sys.argv[1]
with open(p, 'rb') as f:
    d = plistlib.load(f)
key = '7C436110-AB2A-4BBB-A880-FE41995C9F82'
ba = d['NVRAM']['Add'][key]['boot-args']
for a in ('-asuswakearmcmos', '-asuswakearmawake'):
    if a not in ba.split():
        ba = ba.rstrip() + ' ' + a
d['NVRAM']['Add'][key]['boot-args'] = ba
with open(p, 'wb') as f:
    plistlib.dump(d, f)
print('boot-args:', ba)
PY

plutil -lint "$CFG"
new_uuid=$(dwarfdump --uuid "$KEXT/Contents/MacOS/ASUSResetProbe" | awk '{print $2}')
[[ "$new_uuid" == "$EXPECTED_NEW_UUID" ]] || {
    echo "安装后探针 UUID 不匹配：$new_uuid" >&2
    exit 1
}
new_sha=$(shasum -a 256 "$CFG" | awk '{print $1}')

cat >"$bak/receipt.txt" <<EOF
installed: $(date -Iseconds)
config_before_sha256: $EXPECTED_CFG
config_after_sha256: $new_sha
probe_before_uuid: $EXPECTED_OLD_UUID
probe_after_uuid: $EXPECTED_NEW_UUID
source_kext: $SRC
oc_backup_config: $OC/EFI/OC/config.plist.bak-cmos-$ts
oc_backup_kext: $OC/EFI/OC/Kexts/ASUSResetProbe.kext.bak-cmos-$ts
workspace_backup: $bak
note: 未重启、未睡眠；由用户手动普通重启后生效。
EOF
cat "$bak/receipt.txt"
echo
echo "安装完成。请手动普通重启一次（不要睡眠），然后按 README 做 5s/180s CMOS 观测。"

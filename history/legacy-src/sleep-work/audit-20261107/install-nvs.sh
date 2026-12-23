#!/bin/bash
# install-nvs.sh — 安装 NVS 覆盖检测版（NootedGreen E61D8EA3）+ 清理实验 boot-args。
# 改动：
#   - 换 kext（启动时 + SLP_EN 时刻各抓一次 ACPI NVS 首 8 字节）
#   - boot-args：删掉已排除的实验参数，加 -ngreennvs；保留 -ngreenwakemark。
# 备份，不重启不睡眠。
set -u

SRC_DIR="/Users/a123456/Documents/ASUS-K3502ZA-睡眠问题"
KEXT_SRC="$SRC_DIR/work/audit-20261107/ng-build-20261108-151000/build/NootedGreen.kext"
EXPECT_NG_UUID="E61D8EA3-52A4-379A-B826-4CE12F5EF360"
EXPECT_NG_SHA="04cb85952d8f6c0b7ac7ffdaffa79cc2b911657a33c56a7093bfd0d658838e2b"
BOOT_GUID="7C436110-AB2A-4BBB-A880-FE41995C9F82"
ADD_ARGS="-ngreennvs"
REMOVE_ARGS="-ngreenfbdpms -ngreengpusleepoff -ngreenpwelltrace -ngreensleepcap -ngreenigpud3 -ngreenwakevec"
PART="disk2s4"

if [ "$(id -u)" -ne 0 ]; then
    echo "请用 sudo 运行：sudo bash \"$0\""
    exit 1
fi
[ -f "$KEXT_SRC/Contents/MacOS/NootedGreen" ] || { echo "找不到候选 kext：$KEXT_SRC"; exit 1; }

TS=$(date +%Y%m%d-%H%M%S)
RECEIPT_DIR="$SRC_DIR/work/audit-20261107/nvs-install-$TS"
mkdir -p "$RECEIPT_DIR"

diskutil mount "$PART" || { echo "挂载失败"; exit 1; }
MP=$(diskutil info "$PART" | awk -F': *' '/Mount Point/{print $2}')
EFI="$MP/EFI/OC"
KEXT="$EFI/Kexts/NootedGreen.kext/Contents/MacOS/NootedGreen"
[ -f "$EFI/config.plist" ] || { echo "找不到 config.plist"; exit 1; }
[ -f "$KEXT" ] || { echo "找不到 $KEXT"; exit 1; }

cp -p "$EFI/config.plist" "$RECEIPT_DIR/config.plist.before"
cp -p "$KEXT" "$RECEIPT_DIR/NootedGreen.before"
cp -p "$EFI/config.plist" "$EFI/config.plist.bak-nvs-$TS"
cp -p "$KEXT" "$EFI/Kexts/NootedGreen.kext.bak-nvs-$TS"

OLD_NG_UUID=$(dwarfdump --uuid "$KEXT" 2>/dev/null | awk -F'UUID: ' '{print $2}' | awk '{print $1}' | head -1)
echo "当前 NootedGreen UUID：${OLD_NG_UUID:-未知}"

cp "$KEXT_SRC/Contents/MacOS/NootedGreen" "$KEXT"
sync
NEW_SHA=$(shasum -a 256 "$KEXT" | awk '{print $1}')
NEW_UUID=$(dwarfdump --uuid "$KEXT" 2>/dev/null | awk -F'UUID: ' '{print $2}' | awk '{print $1}' | head -1)
echo "新 SHA256：$NEW_SHA"
echo "新 UUID：$NEW_UUID"
[ "$NEW_SHA" = "$EXPECT_NG_SHA" ] || { echo "!! SHA 不匹配"; exit 1; }
[ "$NEW_UUID" = "$EXPECT_NG_UUID" ] || { echo "!! UUID 不匹配"; exit 1; }
codesign --verify --strict "$KEXT_SRC" 2>/dev/null && echo "签名校验 OK"

echo "=== 修改 boot-args ==="
python3 - "$EFI/config.plist" "$BOOT_GUID" "$RECEIPT_DIR/config.plist.after" "$ADD_ARGS" "$REMOVE_ARGS" <<'PY'
import sys, plistlib
cfg_path, guid, after_path, add, remove = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5]
p = plistlib.loads(open(cfg_path, 'rb').read())
args = p['NVRAM']['Add'][guid]['boot-args'].split()
before = args[:]
remove_tokens = set(remove.split())
add_tokens = add.split()
args = [a for a in args if a not in remove_tokens]
for t in add_tokens:
    if t not in args:
        args.append(t)
p['NVRAM']['Add'][guid]['boot-args'] = ' '.join(args)
plistlib.dump(p, open(after_path, 'wb'))
print("  removed:", [t for t in before if t in remove_tokens])
print("  added  :", [t for t in add_tokens if t not in before])
print("  tail   :", ' '.join(args[-4:]))
PY

plutil -lint "$RECEIPT_DIR/config.plist.after" || { echo "plutil 校验失败"; exit 1; }
NEW_CFG_SHA=$(shasum -a 256 "$RECEIPT_DIR/config.plist.after" | awk '{print $1}')
cp "$RECEIPT_DIR/config.plist.after" "$EFI/config.plist"
sync
echo "config.plist 已写入，SHA256：$NEW_CFG_SHA"

cat > "$RECEIPT_DIR/receipt.txt" <<EOF
nvs install: $TS
ng_before_uuid: ${OLD_NG_UUID:-未知}
ng_after_uuid: $NEW_UUID
ng_after_sha256: $NEW_SHA
config_before_sha256: $(shasum -a 256 "$RECEIPT_DIR/config.plist.before" | awk '{print $1}')
config_after_sha256: $NEW_CFG_SHA
bootargs_added: $ADD_ARGS
bootargs_removed: $REMOVE_ARGS
oc_backup_config: $EFI/config.plist.bak-nvs-$TS
oc_backup_kext: $EFI/Kexts/NootedGreen.kext.bak-nvs-$TS
workspace_backup: $RECEIPT_DIR
note: 未重启、未睡眠。
EOF
echo
echo "=== 完成 ==="
echo "回执：$RECEIPT_DIR/receipt.txt"
echo "下一步：普通重启 -> 确认 UUID E61D8EA3 -> 点睡眠 -> python3 work/audit-20261107/decode-nvs.py"

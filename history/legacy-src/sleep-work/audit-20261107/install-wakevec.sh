#!/bin/bash
# install-wakevec.sh — 安装唤醒向量捕获版（NootedGreen 6097FA3D）+ 清理实验 boot-args。
# 改动：
#   - 换 kext（唤醒向量捕获版）
#   - boot-args：删掉已排除的实验参数（fbdpms/sleepoff/pwelltrace/sleepcap/igpud3），
#     加 -ngreenwakevec；保留 -ngreenwakemark（唤醒标记）。
# 备份，不重启不睡眠。
set -u

SRC_DIR="/Users/a123456/Documents/ASUS-K3502ZA-睡眠问题"
KEXT_SRC="$SRC_DIR/work/audit-20261107/ng-build-20261108-145831/build/NootedGreen.kext"
EXPECT_NG_UUID="6097FA3D-343B-37C1-9974-4D1B974C43B4"
EXPECT_NG_SHA="0e0e8b6b82e6f3f236002a787be5b161e73290c3878ab513be1fefd93c850c8f"
BOOT_GUID="7C436110-AB2A-4BBB-A880-FE41995C9F82"
ADD_ARGS="-ngreenwakevec"
REMOVE_ARGS="-ngreenfbdpms -ngreengpusleepoff -ngreenpwelltrace -ngreensleepcap -ngreenigpud3"
PART="disk2s4"

if [ "$(id -u)" -ne 0 ]; then
    echo "请用 sudo 运行：sudo bash \"$0\""
    exit 1
fi
[ -f "$KEXT_SRC/Contents/MacOS/NootedGreen" ] || { echo "找不到候选 kext：$KEXT_SRC"; exit 1; }

TS=$(date +%Y%m%d-%H%M%S)
RECEIPT_DIR="$SRC_DIR/work/audit-20261107/wakevec-install-$TS"
mkdir -p "$RECEIPT_DIR"

diskutil mount "$PART" || { echo "挂载失败"; exit 1; }
MP=$(diskutil info "$PART" | awk -F': *' '/Mount Point/{print $2}')
EFI="$MP/EFI/OC"
KEXT="$EFI/Kexts/NootedGreen.kext/Contents/MacOS/NootedGreen"
[ -f "$EFI/config.plist" ] || { echo "找不到 config.plist"; exit 1; }
[ -f "$KEXT" ] || { echo "找不到 $KEXT"; exit 1; }

cp -p "$EFI/config.plist" "$RECEIPT_DIR/config.plist.before"
cp -p "$KEXT" "$RECEIPT_DIR/NootedGreen.before"
cp -p "$EFI/config.plist" "$EFI/config.plist.bak-wakevec-$TS"
cp -p "$KEXT" "$EFI/Kexts/NootedGreen.kext.bak-wakevec-$TS"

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
print("  tail   :", ' '.join(args[-5:]))
PY

plutil -lint "$RECEIPT_DIR/config.plist.after" || { echo "plutil 校验失败"; exit 1; }
NEW_CFG_SHA=$(shasum -a 256 "$RECEIPT_DIR/config.plist.after" | awk '{print $1}')
cp "$RECEIPT_DIR/config.plist.after" "$EFI/config.plist"
sync
echo "config.plist 已写入，SHA256：$NEW_CFG_SHA"

cat > "$RECEIPT_DIR/receipt.txt" <<EOF
wakevec install: $TS
ng_before_uuid: ${OLD_NG_UUID:-未知}
ng_after_uuid: $NEW_UUID
ng_after_sha256: $NEW_SHA
config_before_sha256: $(shasum -a 256 "$RECEIPT_DIR/config.plist.before" | awk '{print $1}')
config_after_sha256: $NEW_CFG_SHA
bootargs_added: $ADD_ARGS
bootargs_removed: $REMOVE_ARGS
oc_backup_config: $EFI/config.plist.bak-wakevec-$TS
oc_backup_kext: $EFI/Kexts/NootedGreen.kext.bak-wakevec-$TS
workspace_backup: $RECEIPT_DIR
note: 未重启、未睡眠。
EOF
echo
echo "=== 完成 ==="
echo "回执：$RECEIPT_DIR/receipt.txt"
echo "下一步：普通重启 -> 确认 UUID 6097FA3D -> 点睡眠 -> python3 work/audit-20261107/decode-wakevec.py"

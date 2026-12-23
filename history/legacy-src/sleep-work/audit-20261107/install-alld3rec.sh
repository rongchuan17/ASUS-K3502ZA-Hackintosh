#!/bin/bash
# install-alld3rec.sh — 安装「递归全设备降 D3」实验版（NootedGreen 2977CB4D）。
# 改动：-ngreenigpud3 门控下，递归枚举所有 PCI 设备（含多函数+二级总线 NVMe）全降 D3。
# boot-args 不变。只换 kext + 备份，不重启不睡眠。
set -u

SRC_DIR="/Users/a123456/Documents/ASUS-K3502ZA-睡眠问题"
KEXT_SRC="$SRC_DIR/work/audit-20261107/ng-build-20261108-144306/build/NootedGreen.kext"
EXPECT_NG_UUID="2977CB4D-2102-37DB-8AA2-926E589416C7"
EXPECT_NG_SHA="21df871d898d223d3e031cef7667bc2f15ed2d1c3ee19e4e8ab847a559dc6e4e"
PART="disk2s4"

if [ "$(id -u)" -ne 0 ]; then
    echo "请用 sudo 运行：sudo bash \"$0\""
    exit 1
fi
[ -f "$KEXT_SRC/Contents/MacOS/NootedGreen" ] || { echo "找不到候选 kext：$KEXT_SRC"; exit 1; }

TS=$(date +%Y%m%d-%H%M%S)
RECEIPT_DIR="$SRC_DIR/work/audit-20261107/alld3rec-install-$TS"
mkdir -p "$RECEIPT_DIR"

diskutil mount "$PART" || { echo "挂载失败"; exit 1; }
MP=$(diskutil info "$PART" | awk -F': *' '/Mount Point/{print $2}')
EFI="$MP/EFI/OC"
KEXT="$EFI/Kexts/NootedGreen.kext/Contents/MacOS/NootedGreen"
[ -f "$EFI/config.plist" ] || { echo "找不到 config.plist"; exit 1; }
[ -f "$KEXT" ] || { echo "找不到 $KEXT"; exit 1; }

cp -p "$EFI/config.plist" "$RECEIPT_DIR/config.plist.before"
cp -p "$KEXT" "$RECEIPT_DIR/NootedGreen.before"
cp -p "$KEXT" "$EFI/Kexts/NootedGreen.kext.bak-alld3rec-$TS"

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

cat > "$RECEIPT_DIR/receipt.txt" <<EOF
alld3rec install: $TS
ng_before_uuid: ${OLD_NG_UUID:-未知}
ng_after_uuid: $NEW_UUID
ng_after_sha256: $NEW_SHA
bootargs: unchanged (-ngreenigpud3 already present)
oc_backup_kext: $EFI/Kexts/NootedGreen.kext.bak-alld3rec-$TS
workspace_backup: $RECEIPT_DIR
note: 未重启、未睡眠。-ngreenigpud3 现在递归全设备降 D3（含多函数+二级总线）。
EOF
echo
echo "=== 完成 ==="
echo "回执：$RECEIPT_DIR/receipt.txt"
echo "下一步：普通重启 -> 确认 UUID 2977CB4D -> 点睡眠 -> python3 work/audit-20261107/decode-pcidstate.py"

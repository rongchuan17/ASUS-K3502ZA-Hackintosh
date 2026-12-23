#!/bin/bash
# install-nvs2.sh — 安装修正版 NVS 捕获（NootedGreen BDDCB486，修复 kext init 期 panic）。
# boot-args 不变（-ngreennvs 已在）。只换 kext + 备份，不重启不睡眠。
set -u
SRC_DIR="/Users/a123456/Documents/ASUS-K3502ZA-睡眠问题"
KEXT_SRC="$SRC_DIR/work/audit-20261107/ng-build-20261108-171036/build/NootedGreen.kext"
EXPECT_NG_UUID="BDDCB486-0263-36E2-8F27-957738915D37"
EXPECT_NG_SHA="9ec93ac5ed8f7775255ceb689f782fd427f0ba7ff113911319a7419b9e21b6cf"
PART="disk2s4"
if [ "$(id -u)" -ne 0 ]; then echo "请用 sudo 运行：sudo bash \"$0\""; exit 1; fi
[ -f "$KEXT_SRC/Contents/MacOS/NootedGreen" ] || { echo "找不到候选 kext"; exit 1; }
TS=$(date +%Y%m%d-%H%M%S)
RECEIPT_DIR="$SRC_DIR/work/audit-20261107/nvs2-install-$TS"; mkdir -p "$RECEIPT_DIR"
diskutil mount "$PART" || { echo "挂载失败"; exit 1; }
MP=$(diskutil info "$PART" | awk -F': *' '/Mount Point/{print $2}')
EFI="$MP/EFI/OC"
KEXT="$EFI/Kexts/NootedGreen.kext/Contents/MacOS/NootedGreen"
[ -f "$EFI/config.plist" ] || { echo "找不到 config.plist"; exit 1; }
[ -f "$KEXT" ] || { echo "找不到 $KEXT"; exit 1; }
cp -p "$EFI/config.plist" "$RECEIPT_DIR/config.plist.before"
cp -p "$KEXT" "$RECEIPT_DIR/NootedGreen.before"
cp -p "$KEXT" "$EFI/Kexts/NootedGreen.kext.bak-nvs2-$TS"
OLD_NG_UUID=$(dwarfdump --uuid "$KEXT" 2>/dev/null | awk -F'UUID: ' '{print $2}' | awk '{print $1}' | head -1)
echo "当前 UUID：${OLD_NG_UUID:-未知}"
cp "$KEXT_SRC/Contents/MacOS/NootedGreen" "$KEXT"; sync
NEW_SHA=$(shasum -a 256 "$KEXT" | awk '{print $1}')
NEW_UUID=$(dwarfdump --uuid "$KEXT" 2>/dev/null | awk -F'UUID: ' '{print $2}' | awk '{print $1}' | head -1)
echo "新 SHA256：$NEW_SHA"; echo "新 UUID：$NEW_UUID"
[ "$NEW_SHA" = "$EXPECT_NG_SHA" ] || { echo "!! SHA 不匹配"; exit 1; }
[ "$NEW_UUID" = "$EXPECT_NG_UUID" ] || { echo "!! UUID 不匹配"; exit 1; }
codesign --verify --strict "$KEXT_SRC" 2>/dev/null && echo "签名校验 OK"
cat > "$RECEIPT_DIR/receipt.txt" <<EOF2
nvs2 install: $TS
ng_before_uuid: ${OLD_NG_UUID:-未知}
ng_after_uuid: $NEW_UUID
ng_after_sha256: $NEW_SHA
bootargs: unchanged (-ngreennvs already present)
oc_backup_kext: $EFI/Kexts/NootedGreen.kext.bak-nvs2-$TS
workspace_backup: $RECEIPT_DIR
note: 未重启、未睡眠。修复 kext init 期 panic（NVS 捕获改为延迟 5s thread_call）。
EOF2
echo; echo "=== 完成 ==="; echo "回执：$RECEIPT_DIR/receipt.txt"
echo "下一步：普通重启 -> 确认 UUID BDDCB486 -> 点睡眠 -> python3 work/audit-20261107/decode-nvs.py"

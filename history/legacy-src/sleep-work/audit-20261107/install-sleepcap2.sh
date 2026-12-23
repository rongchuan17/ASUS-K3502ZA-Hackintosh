#!/bin/bash
# install-sleepcap2.sh — 替换为修正版 sleepcap 构建（NootedGreen C7FC05B5）。
# 修复了 processKext 调度 bug（wakemark 命中后 early-return 导致 sleepcap 未安装）。
# boot-args 不变（-ngreensleepcap 已在）。只换 kext 二进制 + 备份，不重启不睡眠。
set -u

SRC_DIR="/Users/a123456/Documents/ASUS-K3502ZA-睡眠问题"
KEXT_SRC="$SRC_DIR/work/audit-20261107/ng-build-20261107-235139/build/NootedGreen.kext"
EXPECT_NG_UUID="C7FC05B5-9129-3313-AE10-C29D84A08B8B"
EXPECT_NG_SHA="8709a6c3890ca475bc0c49a82ba474448a9cef45d7274bfb60742962c75d0cf3"
PART="disk2s4"

if [ "$(id -u)" -ne 0 ]; then
    echo "请用 sudo 运行：sudo bash \"$0\""
    exit 1
fi
[ -f "$KEXT_SRC/Contents/MacOS/NootedGreen" ] || { echo "找不到候选 kext：$KEXT_SRC"; exit 1; }

TS=$(date +%Y%m%d-%H%M%S)
RECEIPT_DIR="$SRC_DIR/work/audit-20261107/sleepcap2-install-$TS"
mkdir -p "$RECEIPT_DIR"

echo "=== 挂载 $PART ==="
diskutil mount "$PART" || { echo "挂载失败"; exit 1; }
MP=$(diskutil info "$PART" | awk -F': *' '/Mount Point/{print $2}')
EFI="$MP/EFI/OC"
KEXT="$EFI/Kexts/NootedGreen.kext/Contents/MacOS/NootedGreen"
[ -f "$EFI/config.plist" ] || { echo "找不到 config.plist"; exit 1; }
[ -f "$KEXT" ] || { echo "找不到 $KEXT"; exit 1; }

echo "=== 备份 ==="
cp -p "$EFI/config.plist" "$RECEIPT_DIR/config.plist.before"
cp -p "$KEXT" "$RECEIPT_DIR/NootedGreen.before"
cp -p "$KEXT" "$EFI/Kexts/NootedGreen.kext.bak-sleepcap2-$TS"
echo "已备份到 $RECEIPT_DIR 和 OC 分区"

OLD_NG_UUID=$(dwarfdump --uuid "$KEXT" 2>/dev/null | awk -F'UUID: ' '{print $2}' | awk '{print $1}' | head -1)
echo "当前磁盘 NootedGreen UUID：${OLD_NG_UUID:-未知}"

echo "=== 替换 kext ==="
cp "$KEXT_SRC/Contents/MacOS/NootedGreen" "$KEXT"
sync
NEW_SHA=$(shasum -a 256 "$KEXT" | awk '{print $1}')
NEW_UUID=$(dwarfdump --uuid "$KEXT" 2>/dev/null | awk -F'UUID: ' '{print $2}' | awk '{print $1}' | head -1)
echo "新 SHA256：$NEW_SHA"
echo "新 UUID：$NEW_UUID"
[ "$NEW_SHA" = "$EXPECT_NG_SHA" ] || { echo "!! SHA 不匹配，中止"; exit 1; }
[ "$NEW_UUID" = "$EXPECT_NG_UUID" ] || { echo "!! UUID 不匹配，中止"; exit 1; }
codesign --verify --strict "$KEXT_SRC" 2>/dev/null && echo "签名校验 OK"

# 确认 boot-args 里已有 -ngreensleepcap
python3 - "$EFI/config.plist" <<'PY'
import sys, plistlib
p = plistlib.loads(open(sys.argv[1], 'rb').read())
guid = '7C436110-AB2A-4BBB-A880-FE41995C9F82'
args = p['NVRAM']['Add'][guid]['boot-args'].split()
for t in ['-ngreensleepcap','-ngreenwakemark','-ngreenpwelltrace']:
    print(f"  {'OK ' if t in args else 'MISS'} {t}")
PY

cat > "$RECEIPT_DIR/receipt.txt" <<EOF
sleepcap2 install: $TS
ng_before_uuid: ${OLD_NG_UUID:-未知}
ng_after_uuid: $NEW_UUID
ng_after_sha256: $NEW_SHA
bootargs: unchanged (-ngreensleepcap already present)
oc_backup_kext: $EFI/Kexts/NootedGreen.kext.bak-sleepcap2-$TS
workspace_backup: $RECEIPT_DIR
note: 未重启、未睡眠；普通重启后生效。修复 processKext 调度 bug。
EOF
echo
echo "=== 完成 ==="
echo "回执：$RECEIPT_DIR/receipt.txt"
echo
echo "下一步（手动）："
echo "  1. 普通重启，进 macOS"
echo "  2. 确认 kext：kmutil showloaded | grep NootedGreen  → $EXPECT_NG_UUID"
echo "  3. 确认 sleepcap 钩子：ioreg -l -p IOService | grep -a sleepcap-state  → applied"
echo "  4. 点睡眠 3 分钟不碰，复位/唤醒后：python3 work/audit-20261107/decode-pwelltrace.py"

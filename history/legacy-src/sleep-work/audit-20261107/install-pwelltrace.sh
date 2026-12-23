#!/bin/bash
# install-pwelltrace.sh — 安装 P0 调用顺序环构建（NootedGreen F1D38342）。
# 以 sudo 运行。只改三样：换 NootedGreen kext 二进制、改 boot-args、备份。
# 不重启、不睡眠。
set -u

SRC_DIR="/Users/a123456/Documents/ASUS-K3502ZA-睡眠问题"
KEXT_SRC="$SRC_DIR/work/audit-20261107/pwelltrace-build-20261107-225534/build/NootedGreen.kext"
EXPECT_NG_UUID="F1D38342-D5C4-379F-861D-6AF9C8C95152"
EXPECT_NG_SHA="d5620c54084db0150f6d8784a96e5587fcb35c77ba3584c293347b475cbd60cd"
BOOT_GUID="7C436110-AB2A-4BBB-A880-FE41995C9F82"
ADD_ARGS="-ngreenpwelltrace"
REMOVE_ARGS="-ngreengputrace -ngreengpupm"
PART="disk2s4"

if [ "$(id -u)" -ne 0 ]; then
    echo "请用 sudo 运行：sudo bash \"$0\""
    exit 1
fi

[ -f "$KEXT_SRC/Contents/MacOS/NootedGreen" ] || { echo "找不到候选 kext：$KEXT_SRC"; exit 1; }

TS=$(date +%Y%m%d-%H%M%S)
RECEIPT_DIR="$SRC_DIR/work/audit-20261107/pwelltrace-install-$TS"
mkdir -p "$RECEIPT_DIR"

echo "=== 挂载 $PART ==="
diskutil mount "$PART" || { echo "挂载失败，请检查 U 盘是否插好"; exit 1; }
MP=$(diskutil info "$PART" | awk -F': *' '/Mount Point/{print $2}')
echo "挂载点：$MP"

EFI="$MP/EFI/OC"
[ -f "$EFI/config.plist" ] || { echo "找不到 $EFI/config.plist，分区不对？"; exit 1; }
KEXT="$EFI/Kexts/NootedGreen.kext/Contents/MacOS/NootedGreen"
[ -f "$KEXT" ] || { echo "找不到 $KEXT"; exit 1; }

echo "=== 备份 ==="
cp -p "$EFI/config.plist" "$RECEIPT_DIR/config.plist.before"
cp -p "$KEXT" "$RECEIPT_DIR/NootedGreen.before"
cp -p "$EFI/config.plist" "$EFI/config.plist.bak-pwelltrace-$TS"
cp -p "$KEXT" "$EFI/Kexts/NootedGreen.kext.bak-pwelltrace-$TS"
echo "已备份到 $RECEIPT_DIR 和 OC 分区"

OLD_NG_UUID=$(dwarfdump --uuid "$KEXT" 2>/dev/null | awk -F'UUID: ' '{print $2}' | awk '{print $1}' | head -1)
echo "当前磁盘 NootedGreen UUID：${OLD_NG_UUID:-未知}"

echo "=== 替换 kext 二进制 ==="
cp "$KEXT_SRC/Contents/MacOS/NootedGreen" "$KEXT"
sync
NEW_SHA=$(shasum -a 256 "$KEXT" | awk '{print $1}')
NEW_UUID=$(dwarfdump --uuid "$KEXT" 2>/dev/null | awk -F'UUID: ' '{print $2}' | awk '{print $1}' | head -1)
echo "新 kext SHA256：$NEW_SHA"
echo "新 kext UUID：$NEW_UUID"
[ "$NEW_SHA" = "$EXPECT_NG_SHA" ] || { echo "!! kext SHA 不匹配，中止"; exit 1; }
[ "$NEW_UUID" = "$EXPECT_NG_UUID" ] || { echo "!! kext UUID 不匹配，中止"; exit 1; }
codesign --verify --strict "$KEXT_SRC" 2>/dev/null && echo "签名校验 OK"

echo "=== 修改 boot-args ==="
python3 - "$EFI/config.plist" "$BOOT_GUID" "$RECEIPT_DIR/config.plist.after" "$ADD_ARGS" "$REMOVE_ARGS" <<'PY'
import sys, plistlib
cfg_path, guid, after_path, add, remove = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5]
p = plistlib.loads(open(cfg_path, 'rb').read())
args = p['NVRAM']['Add'][guid]['boot-args'].split()
add_tokens = add.split()
remove_tokens = set(remove.split())
before = args[:]
# remove
args = [a for a in args if a not in remove_tokens]
# dedupe-append add
for t in add_tokens:
    if t not in args:
        args.append(t)
p['NVRAM']['Add'][guid]['boot-args'] = ' '.join(args)
plistlib.dump(p, open(after_path, 'wb'))
print("boot-args 变化：")
print("  removed:", [t for t in before if t in remove_tokens])
print("  added  :", [t for t in add_tokens if t not in before])
print("  before:", ' '.join(before))
print("  after :", p['NVRAM']['Add'][guid]['boot-args'])
PY

echo "=== 校验并写入 config.plist ==="
plutil -lint "$RECEIPT_DIR/config.plist.after" || { echo "plutil 校验失败，中止"; exit 1; }
NEW_CFG_SHA=$(shasum -a 256 "$RECEIPT_DIR/config.plist.after" | awk '{print $1}')
cp "$RECEIPT_DIR/config.plist.after" "$EFI/config.plist"
sync
echo "config.plist 已写入，SHA256：$NEW_CFG_SHA"

# 回执
cat > "$RECEIPT_DIR/receipt.txt" <<EOF
pwelltrace install: $TS
ng_before_uuid: ${OLD_NG_UUID:-未知}
ng_after_uuid: $NEW_UUID
ng_after_sha256: $NEW_SHA
config_before_sha256: $(shasum -a 256 "$RECEIPT_DIR/config.plist.before" | awk '{print $1}')
config_after_sha256: $NEW_CFG_SHA
bootargs_added: $ADD_ARGS
bootargs_removed: $REMOVE_ARGS
oc_backup_config: $EFI/config.plist.bak-pwelltrace-$TS
oc_backup_kext: $EFI/Kexts/NootedGreen.kext.bak-pwelltrace-$TS
workspace_backup: $RECEIPT_DIR
note: 未重启、未睡眠；普通重启后生效。
EOF
echo
echo "=== 完成 ==="
echo "回执：$RECEIPT_DIR/receipt.txt"
echo
echo "下一步（手动）："
echo "  1. 普通重启（不要睡眠），进 OpenCore 选 macOS"
echo "  2. 确认：kmutil showloaded | grep NootedGreen  → 应为 $EXPECT_NG_UUID"
echo "  3. 点睡眠，3 分钟完全不碰（观察电源灯是否呼吸/风扇是否停）"
echo "  4. 若自发复位或按键盘后起来，运行解码脚本（见 receipt.md）读 0x50 环 + 0x60 wakemark"

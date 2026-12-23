#!/bin/bash
# install-wakevec2.sh — 只改 boot-args：-ngreennvs -> -ngreenwakevec（唤醒向量/FACS 捕获）。
# kext 不变（2B22AAE4 已含 asusCaptureWakeVec，gate 在 -ngreenwakevec 上）。
# 以 sudo 运行。备份 config，不重启不睡眠。
set -u

SRC_DIR="/Users/a123456/Documents/ASUS-K3502ZA-睡眠问题"
BOOT_GUID="7C436110-AB2A-4BBB-A880-FE41995C9F82"
ADD_ARGS="-ngreenwakevec"
REMOVE_ARGS="-ngreennvs"
PART="disk2s4"
EXPECT_NG_UUID="2B22AAE4-EFC3-3576-9635-496C36D027A7"

if [ "$(id -u)" -ne 0 ]; then
    echo "请用 sudo 运行：sudo bash \"$0\""
    exit 1
fi

TS=$(date +%Y%m%d-%H%M%S)
RECEIPT_DIR="$SRC_DIR/work/audit-20261107/wakevec2-install-$TS"
mkdir -p "$RECEIPT_DIR"

diskutil mount "$PART" || { echo "挂载失败"; exit 1; }
MP=$(diskutil info "$PART" | awk -F': *' '/Mount Point/{print $2}')
CFG="$MP/EFI/OC/config.plist"
KEXT="$MP/EFI/OC/Kexts/NootedGreen.kext/Contents/MacOS/NootedGreen"
[ -f "$CFG" ] || { echo "找不到 config.plist"; exit 1; }

cp -p "$CFG" "$RECEIPT_DIR/config.plist.before"
cp -p "$CFG" "$MP/EFI/OC/config.plist.bak-wakevec2-$TS"

python3 - "$CFG" "$BOOT_GUID" "$RECEIPT_DIR/config.plist.after" "$ADD_ARGS" "$REMOVE_ARGS" <<'PY'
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
# 关键参数终态核对
for t in ['-ngreenwakevec','-ngreenwakemark']:
    print(f"  {'OK ' if t in args else 'MISS'} {t}")
for t in ['-ngreennvs','-ngreensleepcap','-ngreenigpud3']:
    print(f"  {'残留! ' if t in args else '已清'} {t}")
PY

plutil -lint "$RECEIPT_DIR/config.plist.after" || { echo "plutil 校验失败"; exit 1; }
NEW_SHA=$(shasum -a 256 "$RECEIPT_DIR/config.plist.after" | awk '{print $1}')
cp "$RECEIPT_DIR/config.plist.after" "$CFG"
sync
echo "config.plist 已写入，SHA256：$NEW_SHA"

# 确认 kext 没被误换
NG_UUID=$(dwarfdump --uuid "$KEXT" 2>/dev/null | awk -F'UUID: ' '{print $2}' | awk '{print $1}' | head -1)
echo "磁盘 NootedGreen UUID：${NG_UUID:-未知}（应为 $EXPECT_NG_UUID）"
[ "$NG_UUID" = "$EXPECT_NG_UUID" ] || { echo "!! kext UUID 不对，请检查"; exit 1; }

cat > "$RECEIPT_DIR/receipt.txt" <<EOF
wakevec2 install: $TS
config_before_sha256: $(shasum -a 256 "$RECEIPT_DIR/config.plist.before" | awk '{print $1}')
config_after_sha256: $NEW_SHA
bootargs_added: $ADD_ARGS
bootargs_removed: $REMOVE_ARGS
kext_uuid: $NG_UUID (unchanged)
oc_backup_config: $MP/EFI/OC/config.plist.bak-wakevec2-$TS
workspace_backup: $RECEIPT_DIR
note: 未重启、未睡眠。只改 boot-args。
EOF
echo
echo "=== 完成 ==="
echo "回执：$RECEIPT_DIR/receipt.txt"
echo "下一步：普通重启 -> 点睡眠 3 分钟 -> python3 work/audit-20261107/decode-wakevec.py（magic 应为 0x4A）"

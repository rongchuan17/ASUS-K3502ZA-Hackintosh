#!/bin/bash
# fix-nvs-bootargs.sh — 只改 boot-args：去掉实验参数、加上 -ngreennvs（kext 已是 BDDCB486，不动）。
# 以 sudo 运行。备份 config，不重启不睡眠。
set -u

SRC_DIR="/Users/a123456/Documents/ASUS-K3502ZA-睡眠问题"
BOOT_GUID="7C436110-AB2A-4BBB-A880-FE41995C9F82"
ADD_ARGS="-ngreennvs"
REMOVE_ARGS="-ngreensleepcap -ngreenigpud3 -ngreenfbdpms -ngreengpusleepoff -ngreenpwelltrace -ngreenwakevec"
PART="disk2s4"

if [ "$(id -u)" -ne 0 ]; then
    echo "请用 sudo 运行：sudo bash \"$0\""
    exit 1
fi

TS=$(date +%Y%m%d-%H%M%S)
RECEIPT_DIR="$SRC_DIR/work/audit-20261107/nvs-fixboot-$TS"
mkdir -p "$RECEIPT_DIR"

diskutil mount "$PART" || { echo "挂载失败"; exit 1; }
MP=$(diskutil info "$PART" | awk -F': *' '/Mount Point/{print $2}')
CFG="$MP/EFI/OC/config.plist"
[ -f "$CFG" ] || { echo "找不到 config.plist"; exit 1; }

cp -p "$CFG" "$RECEIPT_DIR/config.plist.before"
cp -p "$CFG" "$MP/EFI/OC/config.plist.bak-nvsfix-$TS"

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
PY

plutil -lint "$RECEIPT_DIR/config.plist.after" || { echo "plutil 校验失败"; exit 1; }
NEW_SHA=$(shasum -a 256 "$RECEIPT_DIR/config.plist.after" | awk '{print $1}')
cp "$RECEIPT_DIR/config.plist.after" "$CFG"
sync
echo "config.plist 已写入，SHA256：$NEW_SHA"

# 确认当前 kext 是不是修正版
NG_UUID=$(dwarfdump --uuid "$MP/EFI/OC/Kexts/NootedGreen.kext/Contents/MacOS/NootedGreen" 2>/dev/null | awk -F'UUID: ' '{print $2}' | awk '{print $1}' | head -1)
echo "磁盘 NootedGreen UUID：$NG_UUID（应为 BDDCB486-0263-36E2-8F27-957738915D37）"

cat > "$RECEIPT_DIR/receipt.txt" <<EOF
nvs-fixboot: $TS
config_before_sha256: $(shasum -a 256 "$RECEIPT_DIR/config.plist.before" | awk '{print $1}')
config_after_sha256: $NEW_SHA
bootargs_added: $ADD_ARGS
bootargs_removed: $REMOVE_ARGS
oc_backup_config: $MP/EFI/OC/config.plist.bak-nvsfix-$TS
workspace_backup: $RECEIPT_DIR
note: 未重启、未睡眠。只改 boot-args。
EOF
echo
echo "=== 完成 ==="
echo "回执：$RECEIPT_DIR/receipt.txt"
echo "下一步：普通重启 -> 点睡眠 -> python3 work/audit-20261107/decode-nvs.py（这次 magic 应为 0x4B）"

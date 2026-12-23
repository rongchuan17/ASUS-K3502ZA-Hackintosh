#!/bin/bash
# install-pmcon.sh — 换 kext（2B57E953，GEN_PMCON 捕获）+ 改 boot-args：-ngreenwakevec -> -ngreenpmcon。
# 备份，不重启不睡眠。
set -u
SRC_DIR="/Users/a123456/Documents/ASUS-K3502ZA-睡眠问题"
KEXT_SRC="$SRC_DIR/work/audit-20261107/ng-build-20261108-200742/build/NootedGreen.kext"
EXPECT_NG_UUID="2B57E953-2F53-36BF-8091-666FFC9D2E0C"
EXPECT_NG_SHA="d1e024131511c8da3a0bd9f29f580a1a0710687315f3b109f62a789a0d000779"
BOOT_GUID="7C436110-AB2A-4BBB-A880-FE41995C9F82"
ADD_ARGS="-ngreenpmcon"
REMOVE_ARGS="-ngreenwakevec -ngreennvs -ngreensleepcap -ngreenigpud3"
PART="disk2s4"
if [ "$(id -u)" -ne 0 ]; then echo "请用 sudo 运行：sudo bash \"$0\""; exit 1; fi
[ -f "$KEXT_SRC/Contents/MacOS/NootedGreen" ] || { echo "找不到候选 kext"; exit 1; }
TS=$(date +%Y%m%d-%H%M%S)
RECEIPT_DIR="$SRC_DIR/work/audit-20261107/pmcon-install-$TS"; mkdir -p "$RECEIPT_DIR"
diskutil mount "$PART" || { echo "挂载失败"; exit 1; }
MP=$(diskutil info "$PART" | awk -F': *' '/Mount Point/{print $2}')
EFI="$MP/EFI/OC"
CFG="$EFI/config.plist"
KEXT="$EFI/Kexts/NootedGreen.kext/Contents/MacOS/NootedGreen"
[ -f "$CFG" ] || { echo "找不到 config.plist"; exit 1; }
[ -f "$KEXT" ] || { echo "找不到 $KEXT"; exit 1; }
cp -p "$CFG" "$RECEIPT_DIR/config.plist.before"
cp -p "$KEXT" "$RECEIPT_DIR/NootedGreen.before"
cp -p "$CFG" "$EFI/config.plist.bak-pmcon-$TS"
cp -p "$KEXT" "$EFI/Kexts/NootedGreen.kext.bak-pmcon-$TS"
OLD_NG_UUID=$(dwarfdump --uuid "$KEXT" 2>/dev/null | awk -F'UUID: ' '{print $2}' | awk '{print $1}' | head -1)
echo "当前 kext UUID：${OLD_NG_UUID:-未知}"
cp "$KEXT_SRC/Contents/MacOS/NootedGreen" "$KEXT"; sync
NEW_SHA=$(shasum -a 256 "$KEXT" | awk '{print $1}')
NEW_UUID=$(dwarfdump --uuid "$KEXT" 2>/dev/null | awk -F'UUID: ' '{print $2}' | awk '{print $1}' | head -1)
echo "新 SHA256：$NEW_SHA"; echo "新 UUID：$NEW_UUID"
[ "$NEW_SHA" = "$EXPECT_NG_SHA" ] || { echo "!! SHA 不匹配"; exit 1; }
[ "$NEW_UUID" = "$EXPECT_NG_UUID" ] || { echo "!! UUID 不匹配"; exit 1; }
codesign --verify --strict "$KEXT_SRC" 2>/dev/null && echo "签名校验 OK"
echo "=== 修改 boot-args ==="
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
cp "$RECEIPT_DIR/config.plist.after" "$CFG"
sync
echo "config.plist 已写入"
cat > "$RECEIPT_DIR/receipt.txt" <<EOF2
pmcon install: $TS
ng_before_uuid: ${OLD_NG_UUID:-未知}
ng_after_uuid: $NEW_UUID
ng_after_sha256: $NEW_SHA
bootargs_added: $ADD_ARGS
bootargs_removed: $REMOVE_ARGS
oc_backup_config: $EFI/config.plist.bak-pmcon-$TS
oc_backup_kext: $EFI/Kexts/NootedGreen.kext.bak-pmcon-$TS
workspace_backup: $RECEIPT_DIR
note: 未重启、未睡眠。GEN_PMCON_A/B 捕获（PMC+0x1020/0x1024，PWRM 从 GNVS 0x42CD4B18+0x291 读）。
EOF2
echo; echo "=== 完成 ==="; echo "回执：$RECEIPT_DIR/receipt.txt"
echo "下一步：普通重启 -> 点睡眠 3 分钟 -> python3 work/audit-20261107/decode-pmcon.py"

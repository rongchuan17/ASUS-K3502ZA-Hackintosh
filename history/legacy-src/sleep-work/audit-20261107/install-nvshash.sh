#!/bin/bash
# install-nvshash.sh — 换 kext（350C0886，NVS 全区域哈希捕获）+ boot-args 换成 -ngreennvshash。
# 备份，不重启不睡眠。
set -u
SRC_DIR="/Users/a123456/Documents/ASUS-K3502ZA-睡眠问题"
KEXT_SRC="$SRC_DIR/work/audit-20261107/ng-build-20261110-020003/build/NootedGreen.kext"
EXPECT_NG_UUID="BB5A8434-7090-3749-BFD0-B7C3E6FFDC81"
EXPECT_NG_SHA="02ce2f3d5abbf215a659baaf0c1a81bb2e25fe5ca1ae3fa0fca859c6f1d933c9"
BOOT_GUID="7C436110-AB2A-4BBB-A880-FE41995C9F82"
ADD_ARGS="-ngreennvshash"
REMOVE_ARGS="-ngreenpmiosnap -ngreenpmcon -ngreennvs -ngreensleepcap -ngreenigpud3 -ngreenwakevec -ngreenpwelltrace -ngreenfbdpms -ngreengpusleepoff -ngreengputrace -ngreengpupm"
PART="disk2s4"
if [ "$(id -u)" -ne 0 ]; then echo "请用 sudo 运行：sudo bash \"$0\""; exit 1; fi
[ -f "$KEXT_SRC/Contents/MacOS/NootedGreen" ] || { echo "找不到候选 kext"; exit 1; }
TS=$(date +%Y%m%d-%H%M%S)
RECEIPT_DIR="$SRC_DIR/work/audit-20261107/nvshash-install-$TS"; mkdir -p "$RECEIPT_DIR"
diskutil mount "$PART" || { echo "挂载失败"; exit 1; }
MP=$(diskutil info "$PART" | awk -F': *' '/Mount Point/{print $2}')
EFI="$MP/EFI/OC"
CFG="$EFI/config.plist"
KEXT="$EFI/Kexts/NootedGreen.kext/Contents/MacOS/NootedGreen"
[ -f "$CFG" ] || { echo "找不到 config.plist"; exit 1; }
[ -f "$KEXT" ] || { echo "找不到 $KEXT"; exit 1; }
cp -p "$CFG" "$RECEIPT_DIR/config.plist.before"
cp -p "$KEXT" "$RECEIPT_DIR/NootedGreen.before"
cp -p "$CFG" "$EFI/config.plist.bak-nvshash-$TS"
cp -p "$KEXT" "$EFI/Kexts/NootedGreen.kext.bak-nvshash-$TS"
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
removed = [a for a in args if a in remove_tokens]
args = [a for a in args if a not in remove_tokens]
added = [t for t in add_tokens if t not in args]
args.extend(added)
p['NVRAM']['Add'][guid]['boot-args'] = ' '.join(args)
plistlib.dump(p, open(after_path, 'wb'))
print("  removed:", ' '.join(removed) if removed else '(无)')
print("  added  :", ' '.join(added) if added else '(无)')
print("  tail   :", ' '.join(args[-8:]))
PY
cp -p "$RECEIPT_DIR/config.plist.after" "$CFG"; sync
plutil -lint "$CFG" >/dev/null && echo "config.plist 有效"
echo "config.plist 已写入，SHA256：$(shasum -a 256 "$CFG" | awk '{print $1}')"
echo
echo "=== 完成 ==="
echo "回执：$RECEIPT_DIR/receipt.txt"
{
  echo "install-nvshash $TS"
  echo "new kext UUID: $NEW_UUID"
  echo "new kext SHA:  $NEW_SHA"
  echo "old kext UUID: ${OLD_NG_UUID:-未知}"
  echo "boot-args: 移除各诊断捕获参数，新增 -ngreennvshash（保留 -ngreenwakemark / -asuswakearmcmos / -asuswakearmawake 及基础参数）"
  echo "backup: $EFI/config.plist.bak-nvshash-$TS / Kexts/NootedGreen.kext.bak-nvshash-$TS"
} > "$RECEIPT_DIR/receipt.txt"
echo "下一步：普通重启 -> 确认 UUID BB5A8434 -> 点睡眠 -> 复位后 python3 work/audit-20261107/decode-nvshash.py"

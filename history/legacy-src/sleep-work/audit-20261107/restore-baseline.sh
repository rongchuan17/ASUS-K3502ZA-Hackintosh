#!/bin/bash
# restore-baseline.sh — P0 恢复干净基线（2026-11-10 收口）。
#
# 基线定义（已与 install-20261106-211438/config.plist.before 逐 token 核对）：
#   kext      : 2CF51524-B4B7-36F2-87D3-7B5E99C7AD75（已验签的日常基线）
#   boot-args : 当前值精确移除 -ngreennvshash -ngreenwakemark（与基线 diff 仅此两项）
#   patch     : 移除 2 条 com.apple.driver.AppleACPIEC（EC probe 实验补丁），保留 3 条 kernel force-HT
#   pmset     : hibernatemode 3 / standby 1 / powernap 1 / proximitywake 1 / womp 1 / tcpkeepalive 1
#
# 全部先备份、写回执；不重启、不睡眠。
set -u
SRC_DIR="/Users/a123456/Documents/ASUS-K3502ZA-睡眠问题"
BASE_KEXT="$SRC_DIR/work/ec-sleep-skip-20261106/install-20261106-211438/NootedGreen.kext.before"
EXPECT_BASE_UUID="2CF51524-B4B7-36F2-87D3-7B5E99C7AD75"
BOOT_GUID="7C436110-AB2A-4BBB-A880-FE41995C9F82"
REMOVE_ARGS="-ngreennvshash -ngreenwakemark"
EC_PROBE_ID="com.apple.driver.AppleACPIEC"
PART="disk2s4"
if [ "$(id -u)" -ne 0 ]; then echo "请用 sudo 运行：sudo bash \"$0\""; exit 1; fi
[ -f "$BASE_KEXT/Contents/MacOS/NootedGreen" ] || { echo "找不到基线 kext 备份：$BASE_KEXT"; exit 1; }

# 核对基线 kext UUID
BASE_UUID=$(dwarfdump --uuid "$BASE_KEXT/Contents/MacOS/NootedGreen" 2>/dev/null | awk -F'UUID: ' '{print $2}' | awk '{print $1}' | head -1)
[ "$BASE_UUID" = "$EXPECT_BASE_UUID" ] || { echo "!! 基线 kext UUID 不匹配：$BASE_UUID != $EXPECT_BASE_UUID"; exit 1; }
echo "基线 kext UUID 核对 OK：$BASE_UUID"

TS=$(date +%Y%m%d-%H%M%S)
RECEIPT_DIR="$SRC_DIR/work/audit-20261107/baseline-restore-$TS"; mkdir -p "$RECEIPT_DIR"

diskutil mount "$PART" || { echo "挂载失败"; exit 1; }
MP=$(diskutil info "$PART" | awk -F': *' '/Mount Point/{print $2}')
EFI="$MP/EFI/OC"
CFG="$EFI/config.plist"
KEXT="$EFI/Kexts/NootedGreen.kext/Contents/MacOS/NootedGreen"
[ -f "$CFG" ] || { echo "找不到 config.plist"; exit 1; }
[ -f "$KEXT" ] || { echo "找不到 $KEXT"; exit 1; }

echo "=== 1. 备份当前状态 ==="
cp -p "$CFG" "$RECEIPT_DIR/config.plist.before"
cp -p "$KEXT" "$RECEIPT_DIR/NootedGreen.before"
pmset -g custom > "$RECEIPT_DIR/pmset.before.txt" 2>&1
OLD_UUID=$(dwarfdump --uuid "$KEXT" 2>/dev/null | awk -F'UUID: ' '{print $2}' | awk '{print $1}' | head -1)
echo "  当前 kext UUID：${OLD_UUID:-未知}"
echo "  备份 -> $RECEIPT_DIR/"

echo
echo "=== 2. 换回基线 kext ==="
cp "$BASE_KEXT/Contents/MacOS/NootedGreen" "$KEXT"; sync
NEW_UUID=$(dwarfdump --uuid "$KEXT" 2>/dev/null | awk -F'UUID: ' '{print $2}' | awk '{print $1}' | head -1)
NEW_SHA=$(shasum -a 256 "$KEXT" | awk '{print $1}')
echo "  新 kext UUID：$NEW_UUID（期望 $EXPECT_BASE_UUID）"
echo "  新 SHA256：$NEW_SHA"
[ "$NEW_UUID" = "$EXPECT_BASE_UUID" ] || { echo "!! UUID 不匹配，中止"; exit 1; }

echo
echo "=== 3. 修改 config.plist（精确移除实验参数 + 2 条 EC probe 补丁）==="
python3 - "$CFG" "$BOOT_GUID" "$RECEIPT_DIR/config.plist.after" "$REMOVE_ARGS" "$EC_PROBE_ID" <<'PY'
import sys, plistlib
cfg_path, guid, after_path, remove_args, ec_id = sys.argv[1:6]
p = plistlib.loads(open(cfg_path, 'rb').read())
# boot-args 精确移除
args = p['NVRAM']['Add'][guid]['boot-args'].split()
before = args[:]
removed = [a for a in args if a in set(remove_args.split())]
args = [a for a in args if a not in set(remove_args.split())]
p['NVRAM']['Add'][guid]['boot-args'] = ' '.join(args)
print("  removed boot-args:", ' '.join(removed) if removed else '(无)')
# Kernel/Patch 移除 EC probe
patches = p['Kernel']['Patch']
kept, dropped = [], []
for patch in patches:
    if patch.get('Identifier') == ec_id:
        dropped.append(patch)
    else:
        kept.append(patch)
p['Kernel']['Patch'] = kept
print(f"  Kernel/Patch: 移除 {len(dropped)} 条 {ec_id}，保留 {len(kept)} 条")
plistlib.dump(p, open(after_path, 'wb'))
PY
cp -p "$RECEIPT_DIR/config.plist.after" "$CFG"; sync
plutil -lint "$CFG" >/dev/null && echo "  config.plist 校验 OK"
echo "  config.plist SHA256：$(shasum -a 256 "$CFG" | awk '{print $1}')"

echo
echo "=== 4. 恢复 pmset ==="
pmset -a hibernatemode 3 standby 1 powernap 1 proximitywake 1 womp 1 tcpkeepalive 1
pmset -g custom | grep -E "hibernatemode|standby|powernap|proximitywake|womp|tcpkeepalive"

echo
echo "=== 完成 ==="
{
  echo "baseline-restore $TS"
  echo "old kext UUID: ${OLD_UUID:-未知}"
  echo "new kext UUID: $NEW_UUID"
  echo "new kext SHA:  $NEW_SHA"
  echo "boot-args: 移除 $REMOVE_ARGS"
  echo "Kernel/Patch: 移除 2 条 $EC_PROBE_ID"
  echo "pmset: hibernatemode 3 / standby 1 / powernap 1 / proximitywake 1 / womp 1 / tcpkeepalive 1"
  echo "backup: $RECEIPT_DIR"
} > "$RECEIPT_DIR/receipt.txt"
echo "回执：$RECEIPT_DIR/receipt.txt"
echo "下一步：普通重启 -> kmutil showloaded | grep -i NootedGreen 确认 UUID = $EXPECT_BASE_UUID"
echo "        -> 核对六项修复标记（BCS/UI/D13/光标/AUX 亮度/NVRAM 绕过/GGTT/除零）与 GPU 加速、亮度、声音、触摸、视频、风扇。"

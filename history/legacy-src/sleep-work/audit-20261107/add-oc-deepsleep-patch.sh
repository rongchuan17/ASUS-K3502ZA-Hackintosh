#!/bin/bash
# add-oc-deepsleep-patch.sh — 给 OpenCore config.plist 追加 fECSupportsDeepSleep 补丁条目。
# 以 sudo 运行。只追加 Kernel > Patch 一个条目 + 备份，不重启不睡眠。
# 幂等：若已存在同 Identifier+Comment 的条目则跳过。
set -u

SRC_DIR="/Users/a123456/Documents/ASUS-K3502ZA-睡眠问题"
PART="disk2s4"
IDENTIFIER="com.apple.driver.AppleACPIPlatform"
COMMENT="fECSupportsDeepSleep: Generation>=3 -> >=1"

if [ "$(id -u)" -ne 0 ]; then
    echo "请用 sudo 运行：sudo bash \"$0\""
    exit 1
fi

TS=$(date +%Y%m%d-%H%M%S)
RECEIPT_DIR="$SRC_DIR/work/audit-20261107/oc-deepsleep-patch-$TS"
mkdir -p "$RECEIPT_DIR"

echo "=== 挂载 $PART ==="
diskutil mount "$PART" || { echo "挂载失败"; exit 1; }
MP=$(diskutil info "$PART" | awk -F': *' '/Mount Point/{print $2}')
CFG="$MP/EFI/OC/config.plist"
[ -f "$CFG" ] || { echo "找不到 $CFG"; exit 1; }

cp -p "$CFG" "$RECEIPT_DIR/config.plist.before"
cp -p "$CFG" "$MP/EFI/OC/config.plist.bak-deepsleep-$TS"

python3 - "$CFG" "$RECEIPT_DIR/config.plist.after" "$IDENTIFIER" "$COMMENT" <<'PY'
import sys, plistlib, base64
cfg_path, after_path, identifier, comment = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]

find_bytes = base64.b64decode('g/gDclRBxobcAQAAAQ==')
repl_bytes = base64.b64decode('g/gBclRBxobcAQAAAQ==')

patch = {
    'Base': '',
    'Comment': comment,
    'Count': 1,
    'Enabled': True,
    'Find': find_bytes,
    'Identifier': identifier,
    'Limit': 0,
    'Mask': b'',
    'MaxKernel': '',
    'MinKernel': '',
    'Replace': repl_bytes,
    'ReplaceMask': b'',
    'Skip': 0,
}

p = plistlib.loads(open(cfg_path, 'rb').read())
kernel = p.setdefault('Kernel', {})
patches = kernel.setdefault('Patch', [])

# 幂等：检查是否已存在
already = any(
    isinstance(x, dict)
    and x.get('Identifier') == identifier
    and x.get('Comment') == comment
    for x in patches
)
if already:
    print("ALREADY-PRESENT: 该补丁条目已存在，跳过")
else:
    patches.append(patch)
    print("APPENDED: 已追加 fECSupportsDeepSleep 补丁条目")

plistlib.dump(p, open(after_path, 'wb'))
print("Patch 条目总数:", len(patches))
PY

echo "=== 校验 ==="
plutil -lint "$RECEIPT_DIR/config.plist.after" || { echo "plutil 校验失败，中止"; exit 1; }
# 回显补丁条目确认 Find/Replace 正确
python3 - "$RECEIPT_DIR/config.plist.after" "$IDENTIFIER" "$COMMENT" <<'PY'
import sys, plistlib, base64
p = plistlib.loads(open(sys.argv[1], 'rb').read())
identifier, comment = sys.argv[2], sys.argv[3]
for x in p['Kernel']['Patch']:
    if x.get('Identifier') == identifier and x.get('Comment') == comment:
        print("Find    hex:", x['Find'].hex())
        print("Replace hex:", x['Replace'].hex())
        assert x['Find'].hex() == '83f803725441c686dc01000001', "Find 不匹配"
        assert x['Replace'].hex() == '83f801725441c686dc01000001', "Replace 不匹配"
        print("Find/Replace 校验 OK")
PY

NEW_SHA=$(shasum -a 256 "$RECEIPT_DIR/config.plist.after" | awk '{print $1}')
cp "$RECEIPT_DIR/config.plist.after" "$CFG"
sync
echo "config.plist 已写入，SHA256：$NEW_SHA"

cat > "$RECEIPT_DIR/receipt.txt" <<EOF
oc-deepsleep-patch: $TS
config_before_sha256: $(shasum -a 256 "$RECEIPT_DIR/config.plist.before" | awk '{print $1}')
config_after_sha256: $NEW_SHA
identifier: $IDENTIFIER
oc_backup_config: $MP/EFI/OC/config.plist.bak-deepsleep-$TS
workspace_backup: $RECEIPT_DIR
note: 未重启、未睡眠。重启后 OpenCore 在 kext 加载前应用此补丁。
EOF
echo
echo "=== 完成 ==="
echo "回执：$RECEIPT_DIR/receipt.txt"
echo "下一步：普通重启 -> 点睡眠 -> python3 work/audit-20261107/decode-sleepcap.py（对比 PM1_EN/GPE0_EN 是否变化）"

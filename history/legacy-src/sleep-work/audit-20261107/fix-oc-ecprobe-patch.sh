#!/bin/bash
# fix-oc-ecprobe-patch.sh — 修正 bit1 门的字节模式（je rel8 误写成 rel32 的坑）。
# 把「EC probe: skip 0x04 bit1 gate」这条的 Find/Replace 从 6 字节改成正确的 10 字节。
# 以 sudo 运行。只改 config.plist 的一条 Patch + 备份，不重启不睡眠。
set -u

SRC_DIR="/Users/a123456/Documents/ASUS-K3502ZA-睡眠问题"
PART="disk2s4"
COMMENT="EC probe: skip 0x04 bit1 gate"

if [ "$(id -u)" -ne 0 ]; then
    echo "请用 sudo 运行：sudo bash \"$0\""
    exit 1
fi

TS=$(date +%Y%m%d-%H%M%S)
RECEIPT_DIR="$SRC_DIR/work/audit-20261107/oc-ecprobe-fix-$TS"
mkdir -p "$RECEIPT_DIR"

diskutil mount "$PART" || { echo "挂载失败"; exit 1; }
MP=$(diskutil info "$PART" | awk -F': *' '/Mount Point/{print $2}')
CFG="$MP/EFI/OC/config.plist"
[ -f "$CFG" ] || { echo "找不到 $CFG"; exit 1; }

cp -p "$CFG" "$RECEIPT_DIR/config.plist.before"
cp -p "$CFG" "$MP/EFI/OC/config.plist.bak-ecprobe-fix-$TS"

python3 - "$CFG" "$RECEIPT_DIR/config.plist.after" "$COMMENT" <<'PY'
import sys, plistlib, base64
cfg_path, after_path, comment = sys.argv[1], sys.argv[2], sys.argv[3]

p = plistlib.loads(open(cfg_path, 'rb').read())
patches = p['Kernel']['Patch']

correct_find = base64.b64decode('QfbGAg+EswAAAA==')      # 41 f6 c6 02 0f 84 b3 00 00 00
correct_repl = base64.b64decode('QfbGApCQkJCQkA==')      # 41 f6 c6 02 90 90 90 90 90 90

fixed = 0
for x in patches:
    if isinstance(x, dict) and x.get('Comment') == comment:
        old_find = x['Find'].hex()
        old_repl = x['Replace'].hex()
        x['Find'] = correct_find
        x['Replace'] = correct_repl
        fixed += 1
        print(f"修正 bit1 门: Find {old_find} -> {x['Find'].hex()}")
        print(f"              Replace {old_repl} -> {x['Replace'].hex()}")

if fixed == 0:
    print("!! 没找到 Comment 为", comment, "的条目，中止")
    sys.exit(1)

plistlib.dump(p, open(after_path, 'wb'))
print(f"修正 {fixed} 条")
PY

[ -f "$RECEIPT_DIR/config.plist.after" ] || { echo "Python 未产出 after 文件，中止"; exit 1; }

plutil -lint "$RECEIPT_DIR/config.plist.after" || { echo "plutil 校验失败"; exit 1; }
python3 - "$RECEIPT_DIR/config.plist.after" "$COMMENT" <<'PY'
import sys, plistlib
p = plistlib.loads(open(sys.argv[1], 'rb').read())
comment = sys.argv[2]
for x in p['Kernel']['Patch']:
    if x.get('Comment') == comment:
        assert x['Find'].hex() == '41f6c6020f84b3000000', x['Find'].hex()
        assert x['Replace'].hex() == '41f6c602909090909090', x['Replace'].hex()
        print(f"  OK {comment}: {x['Find'].hex()} -> {x['Replace'].hex()}")
PY

NEW_SHA=$(shasum -a 256 "$RECEIPT_DIR/config.plist.after" | awk '{print $1}')
cp "$RECEIPT_DIR/config.plist.after" "$CFG"
sync
echo "config.plist 已写入，SHA256：$NEW_SHA"

cat > "$RECEIPT_DIR/receipt.txt" <<EOF
oc-ecprobe-fix: $TS
config_before_sha256: $(shasum -a 256 "$RECEIPT_DIR/config.plist.before" | awk '{print $1}')
config_after_sha256: $NEW_SHA
fix: bit1 gate Find 6->10 bytes (je rel8 -> rel32)
oc_backup_config: $MP/EFI/OC/config.plist.bak-ecprobe-fix-$TS
workspace_backup: $RECEIPT_DIR
note: 未重启、未睡眠。
EOF
echo
echo "=== 完成 ==="
echo "回执：$RECEIPT_DIR/receipt.txt"
echo "下一步：普通重启 -> 查 CommandCount（应 >=5）-> 点睡眠 -> 观察是否还复位"

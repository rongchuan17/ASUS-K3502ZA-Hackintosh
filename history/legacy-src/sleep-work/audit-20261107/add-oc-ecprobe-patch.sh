#!/bin/bash
# add-oc-ecprobe-patch.sh — 回退 fECSupportsDeepSleep 补丁 + 追加 2 条 EC probe 置位补丁。
# 以 sudo 运行。只改 config.plist 的 Kernel > Patch + 备份，不重启不睡眠。
set -u

SRC_DIR="/Users/a123456/Documents/ASUS-K3502ZA-睡眠问题"
PART="disk2s4"
# 要移除的旧补丁（fECSupportsDeepSleep，已验证无效且引起卡 -v）
RM_ID="com.apple.driver.AppleACPIPlatform"
RM_COMMENT="fECSupportsDeepSleep: Generation>=3 -> >=1"

if [ "$(id -u)" -ne 0 ]; then
    echo "请用 sudo 运行：sudo bash \"$0\""
    exit 1
fi

TS=$(date +%Y%m%d-%H%M%S)
RECEIPT_DIR="$SRC_DIR/work/audit-20261107/oc-ecprobe-patch-$TS"
mkdir -p "$RECEIPT_DIR"

echo "=== 挂载 $PART ==="
diskutil mount "$PART" || { echo "挂载失败"; exit 1; }
MP=$(diskutil info "$PART" | awk -F': *' '/Mount Point/{print $2}')
CFG="$MP/EFI/OC/config.plist"
[ -f "$CFG" ] || { echo "找不到 $CFG"; exit 1; }

cp -p "$CFG" "$RECEIPT_DIR/config.plist.before"
cp -p "$CFG" "$MP/EFI/OC/config.plist.bak-ecprobe-$TS"

python3 - "$CFG" "$RECEIPT_DIR/config.plist.after" "$RM_ID" "$RM_COMMENT" <<'PY'
import sys, plistlib, base64
cfg_path, after_path, rm_id, rm_comment = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]

p = plistlib.loads(open(cfg_path, 'rb').read())
kernel = p.setdefault('Kernel', {})
patches = kernel.setdefault('Patch', [])

# 1. 移除旧的 fECSupportsDeepSleep 补丁（切片赋值，原地修改，保持引用）
before_n = len(patches)
patches[:] = [x for x in patches
              if not (isinstance(x, dict) and x.get('Identifier') == rm_id and x.get('Comment') == rm_comment)]
removed = before_n - len(patches)
print(f"移除 fECSupportsDeepSleep: {removed} 条")

# 2. 追加 2 条 EC probe 置位补丁
ec_id = 'com.apple.driver.AppleACPIEC'
new_patches = [
    {'Base': '', 'Comment': 'EC probe: skip 0x04 bit1 gate',
     'Count': 1, 'Enabled': True,
     'Find': base64.b64decode('QfbGAnS3'),
     'Identifier': ec_id, 'Limit': 0, 'Mask': b'',
     'MaxKernel': '', 'MinKernel': '',
     'Replace': base64.b64decode('QfbGApCQ'),
     'ReplaceMask': b'', 'Skip': 0},
    {'Base': '', 'Comment': 'EC probe: skip wake-events gate',
     'Count': 1, 'Enabled': True,
     'Find': base64.b64decode('RYX/dE0='),
     'Identifier': ec_id, 'Limit': 0, 'Mask': b'',
     'MaxKernel': '', 'MinKernel': '',
     'Replace': base64.b64decode('RYX/kJA='),
     'ReplaceMask': b'', 'Skip': 0},
]
added = 0
for np in new_patches:
    already = any(isinstance(x, dict) and x.get('Identifier') == np['Identifier']
                  and x.get('Comment') == np['Comment'] for x in patches)
    if not already:
        patches.append(np)
        added += 1
print(f"追加 EC probe 补丁: {added} 条")

plistlib.dump(p, open(after_path, 'wb'))
print(f"Patch 条目总数: {len(patches)}")
PY

echo "=== 校验 ==="
plutil -lint "$RECEIPT_DIR/config.plist.after" || { echo "plutil 校验失败"; exit 1; }
python3 - "$RECEIPT_DIR/config.plist.after" <<'PY'
import sys, plistlib
p = plistlib.loads(open(sys.argv[1], 'rb').read())
for x in p['Kernel']['Patch']:
    if x.get('Identifier') == 'com.apple.driver.AppleACPIEC':
        assert x['Find'].hex() in ('41f6c60274b7', '4585ff744d'), x['Find'].hex()
        assert x['Replace'].hex() in ('41f6c6029090', '4585ff9090'), x['Replace'].hex()
        print(f"  OK {x['Comment']}: {x['Find'].hex()} -> {x['Replace'].hex()}")
print("  fECSupportsDeepSleep 仍在?" , any(x.get('Comment','').startswith('fECSupportsDeepSleep') for x in p['Kernel']['Patch']))
PY

NEW_SHA=$(shasum -a 256 "$RECEIPT_DIR/config.plist.after" | awk '{print $1}')
cp "$RECEIPT_DIR/config.plist.after" "$CFG"
sync
echo "config.plist 已写入，SHA256：$NEW_SHA"

cat > "$RECEIPT_DIR/receipt.txt" <<EOF
oc-ecprobe-patch: $TS
config_before_sha256: $(shasum -a 256 "$RECEIPT_DIR/config.plist.before" | awk '{print $1}')
config_after_sha256: $NEW_SHA
removed: $RM_ID (fECSupportsDeepSleep)
added: 2 x com.apple.driver.AppleACPIEC (EC probe gates)
oc_backup_config: $MP/EFI/OC/config.plist.bak-ecprobe-$TS
workspace_backup: $RECEIPT_DIR
note: 未重启、未睡眠。重启后生效。
EOF
echo
echo "=== 完成 ==="
echo "回执：$RECEIPT_DIR/receipt.txt"
echo "下一步：普通重启 -> 确认 kext C561A994 -> 点睡眠 3 分钟 -> python3 work/audit-20261107/decode-sleepcap.py"

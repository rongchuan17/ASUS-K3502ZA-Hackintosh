#!/bin/bash
# 安装 SSDT-EC-PRW.aml：给 EC0 补 _PRW (GPE 0x6E, S3)。
# 只新增一个 ACPI 表和 config 的 ACPI/Add 条目；不改其他内容。
set -euo pipefail

WS="/Users/a123456/Documents/ASUS-K3502ZA-睡眠问题"
SRC="$WS/work/s3-wake-arm-audit-20261106/ec-prw-ssdt/SSDT-EC-PRW.aml"
EXPECTED_CFG="58d7e747650a1176e523bc91faa047f95f24d935f79d509eb883014041a05424"
OC="/Volumes/OC"
CFG="$OC/EFI/OC/config.plist"
ACPI_DIR="$OC/EFI/OC/ACPI"

if [[ $(id -u) -ne 0 ]]; then
    echo "请用 sudo 运行：sudo bash $0" >&2
    exit 1
fi
[[ -f "$SRC" ]] || { echo "找不到 $SRC" >&2; exit 1; }
[[ -f "$CFG" ]] || { echo "找不到 $CFG；请先挂载 OC 分区" >&2; exit 1; }

sha=$(shasum -a 256 "$CFG" | awk '{print $1}')
[[ "$sha" == "$EXPECTED_CFG" ]] || {
    echo "config SHA 不匹配：$sha" >&2
    echo "期望：$EXPECTED_CFG" >&2
    exit 1
}
if [[ -e "$ACPI_DIR/SSDT-EC-PRW.aml" ]]; then
    echo "SSDT-EC-PRW.aml 已存在；停止，不覆盖" >&2
    exit 1
fi

ts=$(date +%Y%m%d-%H%M%S)
bak="$WS/work/s3-wake-arm-audit-20261106/ec-prw-install-$ts"
mkdir -p "$bak"
cp -p "$CFG" "$bak/config.plist.before"
cp -R "$ACPI_DIR" "$bak/ACPI.before"
cp -p "$CFG" "$OC/EFI/OC/config.plist.bak-ecprw-$ts"

cp "$SRC" "$ACPI_DIR/SSDT-EC-PRW.aml"
python3 - "$CFG" <<'PY'
import plistlib, sys
p = sys.argv[1]
with open(p, 'rb') as f:
    d = plistlib.load(f)
add = d['ACPI']['Add']
if any(x.get('Path') == 'SSDT-EC-PRW.aml' for x in add):
    raise SystemExit('entry already exists')
add.append({
    'Comment': 'EC0 _PRW GPE 0x6E wake from S3',
    'Enabled': True,
    'Path': 'SSDT-EC-PRW.aml',
})
with open(p, 'wb') as f:
    plistlib.dump(d, f)
print('ACPI/Add count:', len(add))
PY

plutil -lint "$CFG"
new_sha=$(shasum -a 256 "$CFG" | awk '{print $1}')
python3 - "$bak/config.plist.before" "$CFG" <<'PY'
import plistlib, sys
a = plistlib.load(open(sys.argv[1], 'rb'))
b = plistlib.load(open(sys.argv[2], 'rb'))
# normalize the one expected difference
if len(b['ACPI']['Add']) != len(a['ACPI']['Add']) + 1:
    raise SystemExit('unexpected ACPI/Add count')
b['ACPI']['Add'] = a['ACPI']['Add']
if a != b:
    raise SystemExit('semantic diff beyond ACPI/Add')
print('semantic diff: only ACPI/Add entry (verified)')
PY

cat > "$bak/receipt.txt" <<EOF
installed: $(date -Iseconds)
purpose: EC0 _PRW (GPE 0x6E, wake from S3)
config_before_sha256: $EXPECTED_CFG
config_after_sha256: $new_sha
ssdt: $ACPI_DIR/SSDT-EC-PRW.aml
oc_backup_config: $OC/EFI/OC/config.plist.bak-ecprw-$ts
workspace_backup: $bak
note: 未重启、未睡眠；普通重启后生效。
EOF
cat "$bak/receipt.txt"
echo
echo "安装完成。请手动普通重启一次，先核对 EC0 的 acpi-wake-gpe=110，再决定睡眠测试。"

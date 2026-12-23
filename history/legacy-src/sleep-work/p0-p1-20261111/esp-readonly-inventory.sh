#!/bin/bash
# esp-readonly-inventory.sh — P0.1 只读盘点三个 ESP 候选与已挂载卷（2026-11-11）。
#
# 用途：定位本次实际引导 EFI。全程只读：mount_msdos -o ro 挂到 /tmp/esp*，
# 只做 ls / shasum / dwarfdump / plistlib 读取，不写任何 EFI 内容。
# 回执写入 work/p0-p1-20261111/esp-inventory-<ts>.txt，并把每个找到的
# config.plist 与 NootedGreen bundle 复制到同一目录供离线比对。
#
# 用法：cd '/Users/a123456/Documents/ASUS-K3502ZA-睡眠问题'
#       sudo bash work/p0-p1-20261111/esp-readonly-inventory.sh
set -u
SRC_DIR="/Users/a123456/Documents/ASUS-K3502ZA-睡眠问题"
RECEIPT_DIR="$SRC_DIR/work/p0-p1-20261111"
TS=$(date +%Y%m%d-%H%M%S)
RECEIPT="$RECEIPT_DIR/esp-inventory-$TS.txt"
mkdir -p "$RECEIPT_DIR"
[ "$(id -u)" -ne 0 ] && { echo "请用 sudo 运行：sudo bash \"$0\""; exit 1; }

MOUNTS="/tmp/esp1 /tmp/esp6 /tmp/esp9"
cleanup() {
  for m in $MOUNTS; do umount "$m" 2>/dev/null; done
  rmdir /tmp/esp1 /tmp/esp6 /tmp/esp9 2>/dev/null
}
trap cleanup EXIT

log() { tee -a "$RECEIPT"; }
{
  echo "# ESP 只读盘点回执 $TS"
  echo "# 机器：ASUS K3502ZA，macOS 26.7.1（25G241）"
  echo
} > "$RECEIPT"

echo "== 1. 候选盘身份（GPT 分区 UUID）==" | log
for p in disk0s1 disk0s6 disk0s9; do
  diskutil info "$p" | grep -E 'Device Identifier|Volume Name|File System|Disk / Partition UUID|Partition Type' | tee -a "$RECEIPT"
done

echo "== 2. 只读挂载 ==" | log
mkdir -p /tmp/esp1 /tmp/esp6 /tmp/esp9
mount_msdos -o ro /dev/disk0s1 /tmp/esp1 2>&1 | tee -a "$RECEIPT"
mount_msdos -o ro /dev/disk0s6 /tmp/esp6 2>&1 | tee -a "$RECEIPT"
mount_msdos -o ro /dev/disk0s9 /tmp/esp9 2>&1 | tee -a "$RECEIPT"
# 若上面报错，可手动退回：sudo diskutil mount readOnly disk0sX
mount | grep '/tmp/esp' | tee -a "$RECEIPT"

for m in /tmp/esp1 /tmp/esp6 /tmp/esp9; do
  echo "===================== $m =====================" | log
  if ! mount | grep -qE "on /private/tmp/${m##*/} "; then echo "!! 未挂载（mount_msdos 失败）" | log; continue; fi
  echo "-- 根目录：" | log
  ls -la "$m" | tee -a "$RECEIPT"
  CFG="$m/EFI/OC/config.plist"
  if [ -f "$CFG" ]; then
    cp -p "$CFG" "$RECEIPT_DIR/${m##*/}-config.plist"
    echo "-- config.plist SHA256:" | log
    shasum -a 256 "$CFG" | tee -a "$RECEIPT"
    echo "-- boot-args（NVRAM/Add）:" | log
    python3 - "$CFG" <<'PY' | tee -a "$RECEIPT"
import sys, plistlib
p = plistlib.loads(open(sys.argv[1],'rb').read())
for g,d in p.get('NVRAM',{}).get('Add',{}).items():
    if isinstance(d,dict) and d.get('boot-args'):
        print(g, '=>', d['boot-args'])
PY
    echo "-- AppleACPIEC 补丁:" | log
    python3 - "$CFG" <<'PY' | tee -a "$RECEIPT"
import sys, plistlib
p = plistlib.loads(open(sys.argv[1],'rb').read())
ps=[x for x in p.get('Kernel',{}).get('Patch',[]) if x.get('Identifier')=='com.apple.driver.AppleACPIEC']
print('count:', len(ps))
for x in ps:
    print(x.get('Comment'), '| Enabled=', x.get('Enabled'), '| Count=', x.get('Count'),
          '| Find=', (x.get('Find') or b'').hex(), '-> Replace=', (x.get('Replace') or b'').hex(),
          '| Mask=', (x.get('Mask') or b'').hex(), '| ReplaceMask=', (x.get('ReplaceMask') or b'').hex())
PY
    echo "-- ACPI/Add・Delete・BlessOverride:" | log
    python3 - "$CFG" <<'PY' | tee -a "$RECEIPT"
import sys, plistlib
p = plistlib.loads(open(sys.argv[1],'rb').read())
for e in p.get('ACPI',{}).get('Add',[]): print('Add:', e.get('Path'), 'Enabled=', e.get('Enabled'))
print('Delete:', p.get('ACPI',{}).get('Delete'))
print('BlessOverride:', p.get('Misc',{}).get('BlessOverride'))
PY
  else
    echo "!! 无 $CFG" | log
  fi
  KEXT="$m/EFI/OC/Kexts/NootedGreen.kext"
  if [ -d "$KEXT" ]; then
    cp -Rp "$KEXT" "$RECEIPT_DIR/${m##*/}-NootedGreen.kext"
    echo "-- NootedGreen 二进制 SHA256/UUID:" | log
    shasum -a 256 "$KEXT/Contents/MacOS/NootedGreen" | tee -a "$RECEIPT"
    dwarfdump --uuid "$KEXT/Contents/MacOS/NootedGreen" 2>/dev/null | head -1 | tee -a "$RECEIPT"
    echo "-- Kexts 目录:" | log
    ls -la "$m/EFI/OC/Kexts/" | tee -a "$RECEIPT"
  else
    echo "!! 无 $KEXT" | log
  fi
  if [ -f "$m/EFI/OC/OpenCore.efi" ]; then
    echo "-- OpenCore 版本串:" | log
    strings "$m/EFI/OC/OpenCore.efi" | grep -m3 -iE 'REL-[0-9]|RELEASE|DEBUG' | tee -a "$RECEIPT"
  fi
  echo "-- OC 日志（ESP 根目录 *.txt）:" | log
  ls -la "$m"/*.txt 2>/dev/null | tee -a "$RECEIPT"
  ls -la "$m/EFI"/*.txt 2>/dev/null | tee -a "$RECEIPT"
done

echo "===================== 已挂载的其他候选 =====================" | log
echo "-- /Volumes/Untitled（NTFS 旧配置候选）:" | log
ls -la '/Volumes/Untitled/EFI/OC/' 2>&1 | tee -a "$RECEIPT"
shasum -a 256 '/Volumes/Untitled/EFI/OC/config.plist' 2>&1 | tee -a "$RECEIPT"
echo "-- /Volumes/NO NAME（诊断 FAT）根目录:" | log
ls -la '/Volumes/NO NAME/' 2>&1 | head -30 | tee -a "$RECEIPT"

echo | log
echo "== 回执：$RECEIPT ==" | log

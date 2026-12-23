#!/bin/bash
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
OC=/Volumes/OC/EFI/OC
OUT="$HERE/results/ASUS-Cursor-v10-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$OUT"
sudo -v
{ date; sw_vers; sysctl kern.bootargs kern.boottime; } > "$OUT/system.txt" 2>&1 || true
sudo /usr/bin/kmutil showloaded > "$OUT/loaded-kexts.txt" 2>&1 || true
sudo /sbin/dmesg > "$OUT/dmesg.txt" 2>&1 || true
/usr/sbin/ioreg -a -r -c AppleIntelFramebuffer > "$OUT/framebuffer.plist" 2> "$OUT/ioreg-errors.txt"
/usr/sbin/system_profiler SPDisplaysDataType > "$OUT/displays.txt" 2>&1 || true
{ shasum -a 256 "$OC/Kexts/NootedGreen.kext/Contents/MacOS/NootedGreen"; dwarfdump --uuid "$OC/Kexts/NootedGreen.kext/Contents/MacOS/NootedGreen"; } > "$OUT/identity.txt" 2>&1 || true
python3 "$HERE/decode-snapshots.py" "$OUT/framebuffer.plist" "$OUT/v8-images" > "$OUT/v8-decode.txt" 2>&1 || true
python3 "$HERE/decode-memory.py" "$OUT/framebuffer.plist" "$OUT/v9-memory" > "$OUT/v9-decode.txt" 2>&1 || true
python3 "$HERE/decode-v10.py" "$OUT/framebuffer.plist" "$OUT/v10-status.json" > "$OUT/v10-decode.txt" 2>&1 || true
/usr/bin/ditto -c -k --keepParent "$OUT" "$OUT.zip"
echo "Report: $OUT.zip"
if ! grep -q '3784A38D-4E76-360E-AC99-5FDD9D8CA040' "$OUT/loaded-kexts.txt"; then
 echo 'Expected v10 UUID was not confirmed. Keep this report for inspection.'
fi

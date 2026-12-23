#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$(pwd)"
WS="$(cd "$ROOT/.." && pwd)"

# 1. Build Metal v4.42-v25
M_SRC="$ROOT/候选/metal-v442/source/queue-candidate.m"
M_OUT="$ROOT/候选/metal-v442/libv9mtlinitfix.dylib"
M_REF="$WS/67-跨引擎定向唤醒-20261216/候选/libv9mtlinitfix.dylib"

/usr/bin/clang -O2 -Werror -dynamiclib -fblocks -fno-objc-arc -fobjc-weak \
  -framework Foundation -framework Metal -framework IOSurface -framework CoreFoundation \
  -install_name /Library/GPUBundles/V9AV1/libv9mtlinitfix.dylib \
  "$M_SRC" -o "$M_OUT"
/usr/bin/codesign -f -s - "$M_OUT"
/usr/bin/codesign --verify --strict "$M_OUT"
diff -u <(nm -gUj "$M_REF" | sort) <(nm -gUj "$M_OUT" | sort)
diff -u <(otool -L "$M_REF" | tail -n +2) <(otool -L "$M_OUT" | tail -n +2)
echo "Metal v4.42 exports: $(nm -gUj "$M_OUT" | wc -l | tr -d ' ')"
shasum -a 256 "$M_OUT"
dwarfdump -u "$M_OUT"

# 2. Build Xe v27m-v25
X_SRC="$ROOT/候选/xe-v27m/source/libxedrv_v24.m"
X_OUT="$ROOT/候选/xe-v27m/libxedrv.dylib"
X_REF="$WS/68-Xe纹理队列离线修复-20261216/候选/libxedrv.dylib"
X_ID="$(otool -D "$X_REF" | tail -1)"

/usr/bin/clang -O2 -Wall -Wextra -Wno-unused-parameter -Wno-unused-function -Wno-deprecated-declarations \
  -fblocks -fno-objc-arc -dynamiclib \
  -framework Foundation -framework Metal -framework IOSurface -framework CoreFoundation -lobjc \
  -install_name "$X_ID" \
  "$X_SRC" -o "$X_OUT"
/usr/bin/codesign -f -s - "$X_OUT"
/usr/bin/codesign --verify --strict "$X_OUT"
diff -u <(nm -gUj "$X_REF" | sort) <(nm -gUj "$X_OUT" | sort)
diff -u <(otool -L "$X_REF" | tail -n +2) <(otool -L "$X_OUT" | tail -n +2)
echo "Xe v27m exports: $(nm -gUj "$X_OUT" | wc -l | tr -d ' ')"
shasum -a 256 "$X_OUT"
dwarfdump -u "$X_OUT"

# 3. Generate audit diffs
diff -ruN "$WS/67-跨引擎定向唤醒-20261216/候选/source" "$ROOT/候选/metal-v442/source" > "$ROOT/证据/metal-v434-to-v442.diff" || true
diff -ruN "$WS/215-Metal队列唤醒-20261216/候选/source" "$ROOT/候选/metal-v442/source" > "$ROOT/证据/metal-v441-to-v442.diff" || true
diff -ruN "$WS/68-Xe纹理队列离线修复-20261216/候选/source" "$ROOT/候选/xe-v27m/source" > "$ROOT/证据/xe-v25-to-v27m.diff" || true
wc -l "$ROOT/证据/metal-v434-to-v442.diff" "$ROOT/证据/metal-v441-to-v442.diff" "$ROOT/证据/xe-v25-to-v27m.diff"

#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
python3 工具/edit.py
out=候选/libxedrv.dylib
old=$(echo ../07*/20261213-v9av*/userland-libxedrv-v24/libxedrv.dylib)
clang -O2 -fblocks -fno-objc-arc -dynamiclib -framework Foundation -framework Metal -framework IOSurface -framework CoreFoundation -lobjc -install_name "$(otool -D "$old"|tail -1)" 候选/source/libxedrv_v24.m -o "$out"
codesign -f -s - "$out"
codesign --verify --strict "$out"
diff <(nm -gUj "$old"|sort) <(nm -gUj "$out"|sort)
diff <(otool -L "$old"|tail -n+2) <(otool -L "$out"|tail -n+2)
shasum -a 256 "$old" "$out"
dwarfdump -u "$out"

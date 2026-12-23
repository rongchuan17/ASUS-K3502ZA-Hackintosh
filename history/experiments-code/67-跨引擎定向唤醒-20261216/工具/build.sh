set -eu
cd "$(dirname "$0")/.."
d=候选
out="$d/libv9mtlinitfix.dylib"
sys=$(echo ../44*/候选/metal-v430/libv9mtlinitfix.dylib)
/usr/bin/clang -O2 -Werror -dynamiclib -fblocks -fno-objc-arc -fobjc-weak -framework Foundation -framework Metal -framework IOSurface -framework CoreFoundation -install_name /Library/GPUBundles/V9AV1/libv9mtlinitfix.dylib "$d/source/queue-candidate.m" -o "$out"
/usr/bin/codesign -f -s - "$out"
/usr/bin/codesign --verify --strict "$out"
diff <(nm -gUj "$sys" | sort) <(nm -gUj "$out" | sort)
diff <(otool -L "$sys" | tail -n +2) <(otool -L "$out" | tail -n +2)
nm -gUj "$out" | wc -l
shasum -a 256 "$out"
dwarfdump -u "$out"

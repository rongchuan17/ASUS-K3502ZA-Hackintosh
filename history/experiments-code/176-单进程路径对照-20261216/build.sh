set -eu
python3 -B generate.py
out=lab/libxedrv.dylib
old=$(echo ../68-*/候选/libxedrv.dylib)
clang -O2 -fblocks -fno-objc-arc -dynamiclib -framework Foundation -framework Metal -framework IOSurface -framework CoreFoundation -lobjc -install_name "$(otool -D "$old"|tail -1)" lab/experiment.m -o "$out"
codesign -f -s - "$out"
codesign --verify --strict "$out"
clang++ -O2 -std=c++17 -fobjc-arc front.mm -framework Cocoa -framework Metal -framework CoreVideo -framework QuartzCore -o front
shasum -a 256 "$out" > lab.sha

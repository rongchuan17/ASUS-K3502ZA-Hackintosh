#!/bin/zsh
set -e
root=${0:A:h}
deps=${1:?Pass the directory containing MacKernelSDK and the Lilu debug release}
sdk="$deps/MacKernelSDK"
lilu="$deps/Lilu.kext/Contents/Resources"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
out="$root/PanelWatermarkFix-1.7.kext"
mkdir -p "$out/Contents/MacOS"
cat > "$tmp/info.c" <<'C'
#include <mach/mach_types.h>
extern kern_return_t PanelWatermarkFix_kern_start(kmod_info_t *, void *);
extern kern_return_t PanelWatermarkFix_kern_stop(kmod_info_t *, void *);
__attribute__((visibility("default"))) KMOD_EXPLICIT_DECL(org.asus.k3502za.PanelWatermarkFix, "1.7.0", PanelWatermarkFix_kern_start, PanelWatermarkFix_kern_stop)
__private_extern__ kmod_start_func_t *_realmain = 0;
__private_extern__ kmod_stop_func_t *_antimain = 0;
__private_extern__ int _kext_apple_cc = __APPLE_CC__;
C
flags=(-arch x86_64 -mkernel -nostdinc -fno-builtin -fno-common -fno-stack-protector
       -mmacosx-version-min=13.0 -DKERNEL -DKERNEL_PRIVATE -DDRIVER_PRIVATE -DAPPLE -DNeXT
       -DDEBUG=1 -DAPPLE_KEXT_ASSERTIONS=1 -DPRODUCT_NAME=PanelWatermarkFix -DMODULE_VERSION=1.7.0
       -isystem "$sdk/Headers" -I"$lilu" -O2)
cpp=(-std=gnu++17 -nostdinc++ -fno-exceptions -fno-rtti -fapple-kext)
clang "${flags[@]}" -c "$tmp/info.c" -o "$tmp/info.o"
clang++ "${flags[@]}" "${cpp[@]}" -c "$root/PanelWatermarkFix.cpp" -o "$tmp/fix.o"
clang++ "${flags[@]}" "${cpp[@]}" -c "$lilu/Library/plugin_start.cpp" -o "$tmp/start.o"
clang++ -arch x86_64 -mkernel -nostdlib -static -Xlinker -kext -Xlinker -export_dynamic -mmacosx-version-min=13.0 \
    "$tmp/info.o" "$tmp/fix.o" "$tmp/start.o" "$sdk/Library/x86_64/libkmod.a" -lcc_kext \
    -o "$out/Contents/MacOS/PanelWatermarkFix"
python3 - "$root/../panel-divide/PanelWatermarkFix.kext/Contents/Info.plist" "$out/Contents/Info.plist" <<'PY'
from pathlib import Path
import plistlib, sys
template, output = map(Path, sys.argv[1:])
info = plistlib.loads(template.read_bytes())
for key in ('CFBundleVersion', 'CFBundleShortVersionString'):
    info[key] = '1.7.0'
info['OSBundleLibraries']['com.apple.iokit.IOPCIFamily'] = '2.9'
output.write_bytes(plistlib.dumps(info))
PY
codesign -f -s - "$out"
codesign --verify --strict "$out"

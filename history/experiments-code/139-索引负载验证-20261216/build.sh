set -eu
/usr/bin/python3 prepare.py
clang++ -std=c++17 -O2 -fobjc-arc -framework Foundation -framework Metal probe.mm -o probe
clang -O2 -Werror -dynamiclib -I"$(echo ../138-*/候选/source)" -fblocks -fno-objc-arc -fobjc-weak -framework Foundation -framework Metal -framework IOSurface -framework CoreFoundation meter.m -o meter.dylib
codesign -f -s - meter.dylib
